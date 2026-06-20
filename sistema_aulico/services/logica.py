"""
Capa de servicios / lógica de negocio - Sistema de Gestión Áulica
Implementa las Reglas de Negocio (RN) del SRS
"""

from models.database import db, HorarioLocacion, Aula, Asignacion, Equipamiento, AulaEquipamiento
from datetime import date


def _hora_a_minutos(hora_str: str) -> int:
    """Convierte una hora en formato HH:MM a minutos desde medianoche.
    
    Args:
        hora_str: Hora en formato HH:MM (ej: "14:30").
    
    Returns:
        int: Cantidad de minutos desde medianoche.
    """
    h, m = map(int, hora_str.split(":"))
    return h * 60 + m


def _horarios_se_superponen(inicio1, fin1, inicio2, fin2) -> bool:
    """Verifica si dos rangos horarios se superponen.
    
    Args:
        inicio1: Hora de inicio del primer rango (HH:MM).
        fin1: Hora de fin del primer rango (HH:MM).
        inicio2: Hora de inicio del segundo rango (HH:MM).
        fin2: Hora de fin del segundo rango (HH:MM).
    
    Returns:
        bool: True si los rangos se superponen, False en caso contrario.
    """
    i1, f1 = _hora_a_minutos(inicio1), _hora_a_minutos(fin1)
    i2, f2 = _hora_a_minutos(inicio2), _hora_a_minutos(fin2)
    return i1 < f2 and i2 < f1


def verificar_disponibilidad(id_aula: int, dia_semana: int, hora_inicio: str,
                              hora_fin: str, excluir_id: int = None) -> dict:
    """
    Verifica que el aula esté libre en el rango horario (RN-01).
    Retorna {"ok": True} o {"ok": False, "mensaje": "..."}
    """
    query = Asignacion.query.filter_by(
        id_aula=id_aula,
        dia_semana=dia_semana,
        virtualizada=False
    )
    if excluir_id:
        query = query.filter(Asignacion.id_asignacion != excluir_id)

    for asig in query.all():
        if _horarios_se_superponen(hora_inicio, hora_fin, asig.hora_inicio, asig.hora_fin):
            return {
                "ok": False,
                "mensaje": (f"El aula ya está ocupada de {asig.hora_inicio} a {asig.hora_fin} "
                            f"por '{asig.materia_codigo or asig.evento_codigo}'.")
            }
    return {"ok": True}


def verificar_horario_locacion(id_aula: int, dia_semana: int,
                                hora_inicio: str, hora_fin: str) -> dict:
    """
    Verifica que la asignación esté dentro del horario de la locación (RN-02).
    """
    aula = Aula.query.get(id_aula)
    if not aula:
        return {"ok": False, "mensaje": "Aula no encontrada."}

    horario = HorarioLocacion.query.filter_by(
        id_locacion=aula.id_locacion,
        dia_semana=dia_semana
    ).first()

    if not horario:
        return {"ok": False, "mensaje": f"La locación no tiene horario definido para ese día."}

    ini_asig = _hora_a_minutos(hora_inicio)
    fin_asig = _hora_a_minutos(hora_fin)
    ini_loc = _hora_a_minutos(horario.hora_apertura)
    fin_loc = _hora_a_minutos(horario.hora_cierre)

    if ini_asig < ini_loc or fin_asig > fin_loc:
        return {
            "ok": False,
            "mensaje": (f"El horario solicitado ({hora_inicio}–{hora_fin}) está fuera del "
                        f"horario de la locación ({horario.hora_apertura}–{horario.hora_cierre}).")
        }
    return {"ok": True}


def verificar_capacidad(id_aula: int, cantidad_asistentes: int) -> dict:
    """
    Retorna advertencia si la capacidad no es acorde (RN-03).
    No bloquea la asignación, solo advierte.
    """
    aula = Aula.query.get(id_aula)
    if not aula:
        return {"advertencia": False}

    diferencia = aula.capacidad - cantidad_asistentes

    if diferencia < 0:
        return {
            "advertencia": True,
            "mensaje": (f"[ADVERTENCIA] El aula tiene capacidad para {aula.capacidad} personas, "
                        f"pero se esperan {cantidad_asistentes} asistentes "
                        f"({abs(diferencia)} personas de exceso).")
        }
    elif diferencia > aula.capacidad * 0.5:
        return {
            "advertencia": True,
            "mensaje": (f"[ADVERTENCIA] El aula tiene capacidad para {aula.capacidad} personas, "
                        f"pero solo se esperan {cantidad_asistentes} asistentes. "
                        f"El aula puede ser demasiado grande.")
        }
    return {"advertencia": False}


def verificar_equipamiento(id_aula: int, equipamientos_requeridos: list) -> dict:
    """
    Advierte si el aula no cuenta con el equipamiento requerido (RF-16).
    equipamientos_requeridos: [{"id_equipamiento": X, "cantidad": Y}, ...]
    """
    if not equipamientos_requeridos:
        return {"advertencia": False}

    aula_equip = {
        ae.id_equipamiento: ae.cantidad
        for ae in AulaEquipamiento.query.filter_by(id_aula=id_aula).all()
    }

    faltantes = []
    for req in equipamientos_requeridos:
        id_eq = req.get("id_equipamiento")
        cant_req = req.get("cantidad", 1)
        cant_disp = aula_equip.get(id_eq, 0)
        if cant_disp < cant_req:
            equip = Equipamiento.query.get(id_eq)
            nombre = equip.nombre if equip else f"ID {id_eq}"
            faltantes.append(f"{nombre} (requerido: {cant_req}, disponible: {cant_disp})")

    if faltantes:
        return {
            "advertencia": True,
            "mensaje": "[ADVERTENCIA] Equipamiento insuficiente: " + ", ".join(faltantes)
        }
    return {"advertencia": False}


def sugerir_aulas(dia_semana: int, hora_inicio: str, hora_fin: str,
                  cantidad_asistentes: int, equipamientos_requeridos: list = None) -> list:
    """
    Sugiere aulas disponibles ordenadas por mayor capacidad (RF-17).
    """
    todas = Aula.query.order_by(Aula.capacidad.desc()).all()
    sugeridas = []

    for aula in todas:
        disp = verificar_disponibilidad(aula.id_aula, dia_semana, hora_inicio, hora_fin)
        if not disp["ok"]:
            continue

        hor = verificar_horario_locacion(aula.id_aula, dia_semana, hora_inicio, hora_fin)
        if not hor["ok"]:
            continue

        if aula.capacidad < cantidad_asistentes:
            continue

        if equipamientos_requeridos:
            equip = verificar_equipamiento(aula.id_aula, equipamientos_requeridos)
            if equip["advertencia"]:
                continue

        sugeridas.append(aula.to_dict())

    return sugeridas


def virtualizar_asignacion(id_asignacion: int) -> dict:
    """Marca una asignación como virtualizada, liberando el aula (RN-07)."""
    asig = Asignacion.query.get(id_asignacion)
    if not asig:
        return {"ok": False, "mensaje": "Asignación no encontrada."}
    if asig.virtualizada:
        return {"ok": False, "mensaje": "La asignación ya está virtualizada."}

    asig.virtualizada = True
    asig.fecha_virtualizacion = date.today()
    db.session.commit()
    return {"ok": True, "mensaje": "Asignación virtualizada correctamente. Aula liberada."}


def deshacer_virtualizacion(id_asignacion: int) -> dict:
    """Revierte la virtualización de una asignación (RF-23)."""
    asig = Asignacion.query.get(id_asignacion)
    if not asig:
        return {"ok": False, "mensaje": "Asignación no encontrada."}
    if not asig.virtualizada:
        return {"ok": False, "mensaje": "La asignación no está virtualizada."}

    conflicto = verificar_disponibilidad(
        asig.id_aula, asig.dia_semana, asig.hora_inicio, asig.hora_fin, excluir_id=id_asignacion
    )
    if not conflicto["ok"]:
        return {
            "ok": False,
            "mensaje": f"No se puede revertir: {conflicto['mensaje']}"
        }

    asig.virtualizada = False
    asig.fecha_virtualizacion = None
    db.session.commit()
    return {"ok": True, "mensaje": "Virtualización revertida. El aula vuelve a estar ocupada."}


def validar_asignacion(id_aula, dia_semana, hora_inicio, hora_fin,
                        cantidad_asistentes, equipamientos_requeridos=None,
                        excluir_id=None) -> dict:
    """
    Ejecuta todas las validaciones del SRS para una asignación.
    Retorna un dict con errores (bloquean) y advertencias (no bloquean).
    """
    errores = []
    advertencias = []

    disp = verificar_disponibilidad(id_aula, dia_semana, hora_inicio, hora_fin, excluir_id)
    if not disp["ok"]:
        errores.append(disp["mensaje"])

    hor = verificar_horario_locacion(id_aula, dia_semana, hora_inicio, hora_fin)
    if not hor["ok"]:
        errores.append(hor["mensaje"])

    cap = verificar_capacidad(id_aula, cantidad_asistentes)
    if cap.get("advertencia"):
        advertencias.append(cap["mensaje"])

    if equipamientos_requeridos:
        eq = verificar_equipamiento(id_aula, equipamientos_requeridos)
        if eq.get("advertencia"):
            advertencias.append(eq["mensaje"])

    return {
        "valido": len(errores) == 0,
        "errores": errores,
        "advertencias": advertencias,
    }


def detectar_conflictos_periodo(idPeriodo):
    """Detecta todas las superposiciones horarias en un periodo.

    Busca pares de asignaciones que comparten aula, dia y tienen
    horarios que se superponen, excluyendo las virtualizadas.

    Args:
        idPeriodo: ID del periodo a analizar.

    Returns:
        list: Lista de dicts con la estructura:
            {
                "asignacionA": Asignacion,
                "asignacionB": Asignacion,
                "aula": Aula,
                "dia": int,
                "mensaje": str
            }
    """
    asignaciones = Asignacion.query.filter_by(
        idPeriodo=idPeriodo,
        virtualizada=False
    ).filter(Asignacion.id_aula.isnot(None)).all()

    conflictos = []
    indicesRevisados = set()

    for indiceA in range(len(asignaciones)):
        for indiceB in range(indiceA + 1, len(asignaciones)):
            asignacionA = asignaciones[indiceA]
            asignacionB = asignaciones[indiceB]

            if asignacionA.id_aula != asignacionB.id_aula:
                continue
            if asignacionA.dia_semana != asignacionB.dia_semana:
                continue

            if _horarios_se_superponen(
                asignacionA.hora_inicio, asignacionA.hora_fin,
                asignacionB.hora_inicio, asignacionB.hora_fin
            ):
                par = (min(asignacionA.id_asignacion, asignacionB.id_asignacion),
                       max(asignacionA.id_asignacion, asignacionB.id_asignacion))
                if par in indicesRevisados:
                    continue
                indicesRevisados.add(par)

                if (asignacionA.idMateria == asignacionB.idMateria and
                    asignacionA.hora_inicio == asignacionB.hora_inicio and
                    asignacionA.hora_fin == asignacionB.hora_fin):
                    continue

                locacionNombre = asignacionA.aula.locacion.nombre if asignacionA.aula.locacion else ""
                codigoA = asignacionA.materia_codigo or asignacionA.evento_codigo or "Sin código"
                codigoB = asignacionB.materia_codigo or asignacionB.evento_codigo or "Sin código"
                dias = {1: "Lunes", 2: "Martes", 3: "Miércoles",
                        4: "Jueves", 5: "Viernes", 6: "Sábado", 7: "Domingo"}
                diaNombre = dias.get(asignacionA.dia_semana, str(asignacionA.dia_semana))

                conflictos.append({
                    "asignacionA": asignacionA,
                    "asignacionB": asignacionB,
                    "aula": asignacionA.aula,
                    "dia": asignacionA.dia_semana,
                    "mensaje": (
                        f"Conflicto en {asignacionA.aula.nombre} ({locacionNombre}) el "
                        f"{diaNombre}: "
                        f"{codigoA} ({asignacionA.hora_inicio}-{asignacionA.hora_fin}) "
                        f"se superpone con "
                        f"{codigoB} ({asignacionB.hora_inicio}-{asignacionB.hora_fin})"
                    )
                })

    return conflictos


def obtener_alternativas_conflicto(idAsignacion):
    """Obtiene aulas alternativas disponibles para una asignacion conflictiva.

    Usa la funcion sugerir_aulas() con los datos de la asignacion para
    encontrar aulas que no tengan conflicto de horario.

    Args:
        idAsignacion: ID de la asignacion que necesita reubicacion.

    Returns:
        list: Lista de dicts de aulas disponibles (formato de Aula.to_dict()).
    """
    asignacion = Asignacion.query.get(idAsignacion)
    if not asignacion:
        return []

    return sugerir_aulas(
        asignacion.dia_semana,
        asignacion.hora_inicio,
        asignacion.hora_fin,
        asignacion.cantidad_asistentes
    )


def verificar_posgrado(idAula, tipoUso):
    """Verifica si se esta asignando una materia de grado a un aula de posgrado.

    Args:
        idAula: ID del aula a verificar.
        tipoUso: Tipo de uso de la asignacion (grado, posgrado, evento).

    Returns:
        dict: Si el aula es de posgrado y el tipo no es posgrado,
            retorna {"advertencia": True, "mensaje": str}.
            En caso contrario retorna {"advertencia": False}.
    """
    aula = Aula.query.get(idAula)
    if not aula or not aula.esPosgrado:
        return {"advertencia": False}

    if tipoUso != "posgrado":
        return {
            "advertencia": True,
            "mensaje": (
                f"El aula {aula.nombre} es de posgrado. "
                f"Se esta asignando a una materia de {tipoUso}."
            )
        }

    return {"advertencia": False}


def calcular_estado_aula(idAula, idPeriodo):
    """Calcula el estado de un aula en un periodo especifico.

    Args:
        idAula: ID del aula a evaluar.
        idPeriodo: ID del periodo a evaluar.

    Returns:
        str: Estado del aula:
            - "ocupada": tiene asignaciones activas no virtualizadas
            - "disponible": existe pero no tiene asignaciones en el periodo
            - "no_asignada": no tiene ninguna asignacion en el periodo
    """
    asignacionesActivas = Asignacion.query.filter_by(
        id_aula=idAula,
        idPeriodo=idPeriodo,
        virtualizada=False
    ).count()

    if asignacionesActivas > 0:
        return "ocupada"

    asignacionesTotal = Asignacion.query.filter_by(
        id_aula=idAula,
        idPeriodo=idPeriodo
    ).count()

    if asignacionesTotal > 0:
        return "disponible"

    return "no_asignada"
