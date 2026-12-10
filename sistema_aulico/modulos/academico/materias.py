"""Reasignacion de materias desde "Sin carrera" a una carrera real.

El flujo calcula un plan antes de aplicar cambios para que el usuario vea
que materias se mueven y cuales se fusionan con una existente.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from sqlalchemy import func

from core.colores import es_color_valido
from data.modelos import Asignacion, Carrera, Docente, Materia, db
from modulos.programacion.parser_excel import normalizar_texto


def _buscar_materia_destino(
    materia: Materia,
    id_carrera_destino: int,
) -> tuple[Materia | None, str | None]:
    """Busca una materia equivalente en la carrera destino.

    Args:
        materia: Materia origen.
        id_carrera_destino: Carrera a la que se quiere mover.

    Returns:
        tuple: Materia destino y motivo de coincidencia. Ambos son ``None``
            cuando no existe una materia equivalente.
    """
    if materia.codigoSiu:
        coincidencia = Materia.query.filter(
            Materia.idCarrera == id_carrera_destino,
            Materia.idMateria != materia.idMateria,
            func.lower(Materia.codigoSiu) == materia.codigoSiu.lower(),
        ).first()
        if coincidencia:
            return coincidencia, "mismo código"

    nombreOrigen = normalizar_texto(materia.nombre)
    if not nombreOrigen:
        return None, None

    candidatas = Materia.query.filter_by(idCarrera=id_carrera_destino).all()
    for candidata in candidatas:
        if candidata.idMateria == materia.idMateria:
            continue
        if normalizar_texto(candidata.nombre) == nombreOrigen:
            return candidata, "mismo nombre"

    return None, None


def planificar_reasignacion(
    ids_materias: Iterable[int],
    id_carrera_destino: int,
) -> dict[str, Any]:
    """Calcula que materias se mueven, fusionan u omiten.

    Args:
        ids_materias: IDs de las materias de origen.
        id_carrera_destino: Carrera real de destino.

    Returns:
        dict: Plan con las claves ``carrera``, ``mover``, ``fusionar`` y
            ``omitir``.

    Raises:
        ValueError: Si la carrera no existe o es "Sin carrera".
    """
    carrera = db.session.get(Carrera, id_carrera_destino)
    if not carrera:
        raise ValueError("La carrera de destino no existe.")
    if carrera.codigo == "SIN":
        raise ValueError("No se puede reasignar a la carrera 'Sin carrera'.")

    plan: dict[str, Any] = {
        "carrera": carrera,
        "mover": [],
        "fusionar": [],
        "omitir": [],
    }

    idsValidos = [int(idMateria) for idMateria in ids_materias]
    materias = Materia.query.filter(Materia.idMateria.in_(idsValidos)).all()

    for materia in materias:
        asignaciones = Asignacion.query.filter_by(
            idMateria=materia.idMateria
        ).count()

        if materia.idCarrera == carrera.idCarrera:
            plan["omitir"].append(
                {
                    "materia": materia,
                    "motivo": "Ya pertenece a la carrera destino.",
                }
            )
            continue

        destino, motivo = _buscar_materia_destino(
            materia,
            carrera.idCarrera,
        )
        if destino:
            advertencia = None
            nombreDestino = normalizar_texto(destino.nombre)
            nombreOrigen = normalizar_texto(materia.nombre)
            if nombreDestino != nombreOrigen:
                advertencia = (
                    f"Se conserva el nombre '{destino.nombre}' de la "
                    f"materia destino en lugar de '{materia.nombre}'."
                )
            plan["fusionar"].append(
                {
                    "origen": materia,
                    "destino": destino,
                    "asignaciones": asignaciones,
                    "motivo": motivo,
                    "advertencia": advertencia,
                }
            )
        else:
            plan["mover"].append(
                {
                    "materia": materia,
                    "asignaciones": asignaciones,
                }
            )

    return plan


def _mover_materia(materia: Materia, carrera: Carrera) -> None:
    """Mueve una materia y sus asignaciones a otra carrera.

    Args:
        materia: Materia a mover.
        carrera: Carrera de destino.
    """
    materia.idCarrera = carrera.idCarrera
    Asignacion.query.filter_by(idMateria=materia.idMateria).update(
        {"idCarrera": carrera.idCarrera},
        synchronize_session="fetch",
    )


def _unir_docentes(origen: Materia, destino: Materia) -> None:
    """Une los docentes de la materia origen en la destino.

    Args:
        origen: Materia que se fusiona.
        destino: Materia que se conserva.
    """
    idsDocentes = {
        docente.id_docente
        for docente in list(origen.docentes) + list(destino.docentes)
    }
    if not idsDocentes:
        return
    destino.docentes = Docente.query.filter(
        Docente.id_docente.in_(idsDocentes)
    ).all()


def _unir_atributos(origen: Materia, destino: Materia) -> None:
    """Conserva el cupo mayor y un color valido al fusionar materias.

    Args:
        origen: Materia que se fusiona.
        destino: Materia que se conserva.
    """
    cupos = [cupo for cupo in (origen.cupo, destino.cupo) if cupo]
    if cupos:
        destino.cupo = max(cupos)
    if not es_color_valido(destino.color) and es_color_valido(origen.color):
        destino.color = origen.color


def _fusionar_materia(origen: Materia, destino: Materia) -> None:
    """Fusiona una materia origen en la destino.

    Args:
        origen: Materia que se fusiona y elimina.
        destino: Materia que se conserva.
    """
    Asignacion.query.filter_by(idMateria=origen.idMateria).update(
        {
            "idMateria": destino.idMateria,
            "idCarrera": destino.idCarrera,
            "materia_codigo": destino.codigoSiu or origen.codigoSiu,
        },
        synchronize_session="fetch",
    )
    _unir_docentes(origen, destino)
    _unir_atributos(origen, destino)
    origen.docentes = []
    db.session.delete(origen)


def aplicar_reasignacion(plan: dict[str, Any]) -> dict[str, int]:
    """Ejecuta el plan de reasignacion y fusion de materias.

    Args:
        plan: Diccionario devuelto por ``planificar_reasignacion``.

    Returns:
        dict: Contadores con materias movidas, fusionadas y omitidas.

    Raises:
        ValueError: Si el plan no incluye la carrera de destino.
    """
    carrera = plan.get("carrera")
    if carrera is None:
        raise ValueError("El plan de reasignacion no tiene carrera de destino.")
    resumen = {"movidas": 0, "fusionadas": 0, "omitidas": 0}
    for accion in plan["mover"]:
        _mover_materia(accion["materia"], carrera)
        resumen["movidas"] += 1
    for accion in plan["fusionar"]:
        _fusionar_materia(accion["origen"], accion["destino"])
        resumen["fusionadas"] += 1
    resumen["omitidas"] = len(plan["omitir"])
    db.session.commit()
    return resumen
