import io
import os
import time
from datetime import date
from types import SimpleNamespace

from flask import get_flashed_messages, session

from data.modelos import Asignacion, Docente, Materia, db
from modulos.programacion import asignaciones as rutas_asignaciones
from modulos.programacion import importacion as rutas_importacion
from modulos.programacion import sesiones as rutas_sesiones
from modulos.programacion import validacion as rutas_validacion


def _crear_asignacion(
    periodo,
    aula,
    materia="CON101",
    dia=2,
    inicio="10:00",
    fin="12:00",
    modalidad="presencial",
    virtualizada=False,
    docente=None,
    fecha_inicio=date(2025, 8, 5),
    fecha_fin=date(2025, 11, 25),
):
    asignacion = Asignacion(
        id_aula=aula.id_aula if aula else None,
        tipo_uso="grado",
        materia_codigo=materia,
        docente_responsable=docente.nombre if docente else "Docente",
        id_docente=docente.id_docente if docente else None,
        dia_semana=dia,
        hora_inicio=inicio,
        hora_fin=fin,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
        cantidad_asistentes=20,
        virtualizada=virtualizada,
        modalidad=modalidad,
        frecuencia_semanas=1,
        idPeriodo=periodo.idPeriodo,
    )
    db.session.add(asignacion)
    db.session.commit()
    return asignacion


def _formulario(periodo, aula, **cambios):
    datos = {
        "tipo_uso": "grado",
        "id_aula": str(aula.id_aula) if aula else "",
        "idPeriodo": str(periodo.idPeriodo),
        "dia_semana": "2",
        "hora_inicio": "09:00",
        "hora_fin": "11:00",
        "fecha_inicio": "2025-08-05",
        "fecha_fin": "2025-11-25",
        "cantidad_asistentes": "20",
        "modalidad": "presencial",
    }
    datos.update(cambios)
    return datos


def _payload_multiple(periodo, sesiones, **comunes):
    datos = {
        "tipo_uso": "grado",
        "materia_codigo": "",
        "idPeriodo": str(periodo.idPeriodo),
        "cantidad_asistentes": "20",
        "dia_semana[]": [],
        "hora_inicio[]": [],
        "hora_fin[]": [],
        "modalidad[]": [],
        "id_aula[]": [],
        "frecuencia_semanas[]": [],
        "fecha_inicio[]": [],
        "fecha_fin[]": [],
        "linkVirtual[]": [],
    }
    datos.update(comunes)
    for sesion in sesiones:
        datos["dia_semana[]"].append(str(sesion["dia"]))
        datos["hora_inicio[]"].append(sesion["inicio"])
        datos["hora_fin[]"].append(sesion["fin"])
        datos["modalidad[]"].append(sesion["modalidad"])
        datos["id_aula[]"].append(
            str(sesion["id_aula"]) if sesion.get("id_aula") else ""
        )
        datos["frecuencia_semanas[]"].append(str(sesion.get("frecuencia", 1)))
        datos["fecha_inicio[]"].append(sesion["desde"])
        datos["fecha_fin[]"].append(sesion["hasta"])
        datos["linkVirtual[]"].append(sesion.get("link", ""))
    return datos


def test_filtros_de_asignaciones(client, asignacion_ejemplo):
    locacion = asignacion_ejemplo.aula.locacion
    response = client.get(
        "/asignaciones",
        query_string={
            "locacion": locacion.id_locacion,
            "tipo": "grado",
            "dia": 1,
            "q": "Test",
        },
    )
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Test" in html


def test_errores_datos_asignacion_cantidad_excesiva():
    errores = rutas_validacion._errores_datos_asignacion(
        1,
        "10:00",
        "11:00",
        date(2025, 8, 4),
        date(2025, 11, 28),
        201,
    )

    assert len(errores) == 1
    assert "no puede superar" in errores[0]


def _leer_equipamientos(app, datos):
    with app.test_request_context(
        "/asignaciones/nueva", method="POST", data=datos
    ):
        return rutas_validacion._leer_equipamientos_requeridos()


def test_leer_equipamientos_requeridos_ignora_id_vacio(app):
    requerimientos, error = _leer_equipamientos(
        app,
        {
            "equip_req_id[]": ["", "7"],
            "equip_req_cantidad[]": ["3", "2"],
        },
    )

    assert error is None
    assert requerimientos == [{"id_equipamiento": 7, "cantidad": 2}]


def test_leer_equipamientos_requeridos_sin_cantidad(app):
    requerimientos, error = _leer_equipamientos(
        app, {"equip_req_id[]": ["7"], "equip_req_cantidad[]": [""]}
    )

    assert requerimientos is None
    assert "debe tener una cantidad" in error


def test_leer_equipamientos_requeridos_cantidad_invalida(app):
    requerimientos, error = _leer_equipamientos(
        app, {"equip_req_id[]": ["7"], "equip_req_cantidad[]": ["x"]}
    )

    assert requerimientos is None
    assert "número entero" in error


def test_leer_equipamientos_requeridos_repetidos(app):
    requerimientos, error = _leer_equipamientos(
        app,
        {
            "equip_req_id[]": ["7", "7"],
            "equip_req_cantidad[]": ["1", "1"],
        },
    )

    assert requerimientos is None
    assert "repetir" in error


def _sesiones(app, datos):
    with app.test_request_context(
        "/asignaciones/nueva-multiple", method="POST", data=datos
    ):
        return rutas_sesiones._sesiones_formulario_multiple()


def test_sesiones_formulario_multiple_sin_datos(app):
    sesiones, errores = _sesiones(app, {})

    assert sesiones == []
    assert any("al menos una sesión" in error for error in errores)


def test_sesiones_formulario_multiple_sin_dia_horario(app):
    sesiones, errores = _sesiones(
        app,
        {
            "dia_semana[]": [""],
            "hora_inicio[]": [""],
            "hora_fin[]": [""],
            "fecha_inicio[]": ["2025-08-05"],
            "fecha_fin[]": ["2025-11-25"],
        },
    )

    assert sesiones == []
    assert any("al menos una sesión" in error for error in errores)


def test_sesiones_formulario_multiple_dia_invalido(app):
    sesiones, errores = _sesiones(
        app,
        {
            "dia_semana[]": ["abc"],
            "hora_inicio[]": ["10:00"],
            "hora_fin[]": ["12:00"],
            "fecha_inicio[]": ["2025-08-05"],
            "fecha_fin[]": ["2025-11-25"],
        },
    )

    assert sesiones == []
    assert any("Sesión 1" in error for error in errores)


def test_sesiones_formulario_multiple_limite(app):
    sesiones, errores = _sesiones(
        app,
        {
            "dia_semana[]": [""] * 21,
            "hora_inicio[]": [""] * 21,
            "hora_fin[]": [""] * 21,
        },
    )

    assert sesiones == []
    assert any("hasta 20 sesiones" in error for error in errores)


def test_sesiones_se_pisan_detecta_diferencias():
    base = {
        "modalidad": "presencial",
        "id_aula": 1,
        "dia_semana": 2,
        "hora_inicio": "10:00",
        "hora_fin": "12:00",
        "fecha_inicio": date(2025, 8, 5),
        "fecha_fin": date(2025, 10, 28),
        "frecuencia_semanas": 1,
    }

    assert not rutas_sesiones._sesiones_se_pisan(base, {**base, "id_aula": 2})
    assert not rutas_sesiones._sesiones_se_pisan(
        base, {**base, "dia_semana": 3}
    )
    assert not rutas_sesiones._sesiones_se_pisan(
        base,
        {**base, "hora_inicio": "13:00", "hora_fin": "15:00"},
    )
    assert rutas_sesiones._sesiones_se_pisan(base, dict(base))


def test_errores_campos_asignacion_detecta_varios(app):
    datos = {
        "linkVirtual": "zoom.us/j/1",
        "tipo_uso": "grado",
        "modalidad": "otra",
        "frecuencia_semanas": 5,
        "idPeriodo": 99999,
        "cupo": None,
    }

    errores = rutas_validacion._errores_campos_asignacion(datos)

    assert any("link virtual" in error for error in errores)
    assert any("modalidad" in error for error in errores)
    assert any("frecuencia" in error for error in errores)
    assert any("no existe" in error for error in errores)


def test_modalidad_actual_usa_presencial_por_defecto():
    asignacion = SimpleNamespace(virtualizada=False, modalidad=None)

    assert rutas_asignaciones._modalidad_actual(asignacion) == "presencial"


def test_actualizar_virtualizacion_presencial_y_virtual():
    presencial = SimpleNamespace(
        virtualizada=True, fecha_virtualizacion=date(2025, 1, 1)
    )
    rutas_asignaciones._actualizar_virtualizacion(
        presencial, {"modalidad": "presencial"}
    )
    assert presencial.virtualizada is False
    assert presencial.fecha_virtualizacion is None

    virtual = SimpleNamespace(virtualizada=False, fecha_virtualizacion=None)
    rutas_asignaciones._actualizar_virtualizacion(
        virtual, {"modalidad": "virtual"}
    )
    assert virtual.virtualizada is True
    assert virtual.fecha_virtualizacion == date.today()


def test_flashes_modalidad_advierte_hibrida_sin_aula(app):
    with app.test_request_context("/asignaciones/nueva", method="POST"):
        rutas_asignaciones._flashes_modalidad(
            {
                "modalidad": "hibrida",
                "id_aula": None,
                "linkVirtual": None,
            }
        )
        mensajes = get_flashed_messages()

    assert any("sin aula de referencia" in mensaje for mensaje in mensajes)


def test_errores_comunes_sesiones(carrera_materia_periodo):
    errores = rutas_sesiones._errores_comunes_sesiones(
        {
            "tipo_uso": "raro",
            "idPeriodo": None,
            "cantidad_asistentes": 0,
        }
    )

    assert len(errores) == 3

    errores = rutas_sesiones._errores_comunes_sesiones(
        {
            "tipo_uso": "grado",
            "idPeriodo": 99999,
            "cantidad_asistentes": 10,
        }
    )

    assert any("no existe" in error for error in errores)


def test_multiples_crea_con_materia_existente(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    periodo = carrera_materia_periodo["periodo"]
    materia = carrera_materia_periodo["materia"]
    datos = _payload_multiple(
        periodo,
        [
            {
                "dia": 4,
                "inicio": "14:00",
                "fin": "16:00",
                "modalidad": "virtual",
                "desde": "2025-08-07",
                "hasta": "2025-11-27",
                "link": "https://zoom.us/j/9",
            }
        ],
        materia_codigo=materia.codigoSiu,
    )

    response = client.post("/asignaciones/nueva-multiple", data=datos)

    assert response.status_code == 302
    creada = Asignacion.query.filter_by(materia_codigo=materia.codigoSiu).one()
    assert creada.idCarrera == materia.idCarrera


def test_multiples_rechaza_sesion_con_conflicto(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]
    materia = carrera_materia_periodo["materia"]
    _crear_asignacion(periodo, aula, materia=materia.codigoSiu)
    datos = _payload_multiple(
        periodo,
        [
            {
                "dia": 2,
                "inicio": "10:00",
                "fin": "12:00",
                "modalidad": "presencial",
                "id_aula": aula.id_aula,
                "desde": "2025-08-05",
                "hasta": "2025-11-25",
            }
        ],
        materia_codigo=materia.codigoSiu,
    )

    response = client.post("/asignaciones/nueva-multiple", data=datos)

    assert response.status_code == 200
    assert "Sesión 1" in response.get_data(as_text=True)


def test_multiples_rechaza_duplicado_existente(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    periodo = carrera_materia_periodo["periodo"]
    materia = carrera_materia_periodo["materia"]
    _crear_asignacion(
        periodo,
        None,
        materia=materia.codigoSiu,
        modalidad="virtual",
        virtualizada=True,
    )
    datos = _payload_multiple(
        periodo,
        [
            {
                "dia": 2,
                "inicio": "10:00",
                "fin": "12:00",
                "modalidad": "virtual",
                "desde": "2025-08-05",
                "hasta": "2025-11-25",
            }
        ],
        materia_codigo=materia.codigoSiu,
    )

    response = client.post("/asignaciones/nueva-multiple", data=datos)

    assert response.status_code == 200
    assert "idéntica" in response.get_data(as_text=True)


def test_nueva_rechaza_conflicto_de_negocio(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]
    _crear_asignacion(
        periodo,
        aula,
        dia=5,
        inicio="15:00",
        fin="17:00",
        fecha_inicio=date(2025, 8, 8),
        fecha_fin=date(2025, 11, 28),
    )
    datos = _formulario(
        periodo,
        aula,
        dia_semana="5",
        hora_inicio="15:00",
        hora_fin="17:00",
        fecha_inicio="2025-08-08",
        fecha_fin="2025-11-28",
    )

    response = client.post("/asignaciones/nueva", data=datos)

    assert response.status_code == 200
    assert "ocupada" in response.get_data(as_text=True)


def test_editar_rechaza_errores_de_formulario(
    client, asignacion_ejemplo, carrera_materia_periodo
):
    periodo = carrera_materia_periodo["periodo"]
    aula = asignacion_ejemplo.aula
    datos = _formulario(periodo, aula, cantidad_asistentes="0")

    response = client.post(
        f"/asignaciones/{asignacion_ejemplo.id_asignacion}/editar",
        data=datos,
    )

    assert response.status_code == 200
    assert "mayor que cero" in response.get_data(as_text=True)


def test_editar_rechaza_conflicto_de_negocio(
    client, asignacion_ejemplo, carrera_materia_periodo
):
    aula = asignacion_ejemplo.aula
    periodo = carrera_materia_periodo["periodo"]
    _crear_asignacion(
        periodo,
        aula,
        dia=3,
        inicio="14:00",
        fin="16:00",
        fecha_inicio=date(2025, 8, 6),
        fecha_fin=date(2025, 11, 26),
    )
    datos = _formulario(
        periodo,
        aula,
        dia_semana="3",
        hora_inicio="14:00",
        hora_fin="16:00",
        fecha_inicio="2025-08-06",
        fecha_fin="2025-11-26",
    )

    response = client.post(
        f"/asignaciones/{asignacion_ejemplo.id_asignacion}/editar",
        data=datos,
    )

    assert response.status_code == 200
    assert "ocupada" in response.get_data(as_text=True)


def test_editar_advierte_capacidad(
    client, asignacion_ejemplo, carrera_materia_periodo
):
    periodo = carrera_materia_periodo["periodo"]
    aula = asignacion_ejemplo.aula
    datos = _formulario(
        periodo,
        aula,
        dia_semana="1",
        hora_inicio="10:00",
        hora_fin="12:00",
        cantidad_asistentes="5",
    )

    response = client.post(
        f"/asignaciones/{asignacion_ejemplo.id_asignacion}/editar",
        data=datos,
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert "demasiado grande" in response.get_data(as_text=True)


def test_exportar_csv_incluye_materia_y_locacion(client, asignacion_ejemplo):
    response = client.get("/exportar/csv")
    texto = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Programación I" in texto
    assert "Anasagasti" in texto


def test_exportar_csv_usa_punto_y_coma_y_encabezado_acentuado(
    client, asignacion_ejemplo
):
    response = client.get("/exportar/csv")
    texto = response.get_data(as_text=True)

    lineas = texto.splitlines()
    encabezado = lineas[0].lstrip("\ufeff")
    assert "Día" in encabezado
    assert encabezado.count(";") == 13
    assert encabezado.count(",") == 0
    primera = lineas[1]
    assert primera.count(";") == 13
    assert "," not in primera


def test_importar_sin_archivo_o_extension_invalida(client):
    response = client.post("/importar", data={})
    assert response.status_code == 302

    response = client.post(
        "/importar",
        data={"archivo": (io.BytesIO(b"datos"), "datos.csv")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 302


def test_link_virtual_override_invalido():
    advertencias = {"sin_link": 0, "link_invalido": 0, "sin_locacion": 0}

    assert (
        rutas_importacion._link_virtual_override("ftp://servidor", advertencias)
        is None
    )
    assert advertencias["link_invalido"] == 1

    assert rutas_importacion._link_virtual_override(None, advertencias) is None
    assert advertencias["sin_link"] == 1


def test_link_presencial_override_sin_locacion_y_link_invalido():
    advertencias = {"sin_link": 0, "link_invalido": 0, "sin_locacion": 0}
    comision = {"aula": "B103"}

    link = rutas_importacion._link_presencial_override(
        comision, None, "https://zoom.us/j/1", advertencias
    )

    assert comision["aula"] is None
    assert link == "https://zoom.us/j/1"
    assert advertencias["sin_locacion"] == 1

    link = rutas_importacion._link_presencial_override(
        comision, "Anasagasti", "zoom.us/j/1", advertencias
    )

    assert link is None
    assert advertencias["link_invalido"] == 1


def test_conflictos_importacion_contra_existentes(
    app, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]
    docente = Docente(nombre="Docente Conflicto", legajo="900")
    db.session.add(docente)
    db.session.commit()
    _crear_asignacion(
        periodo,
        aula,
        dia=3,
        inicio="08:00",
        fin="09:00",
        docente=docente,
    )
    _crear_asignacion(
        periodo,
        aula,
        dia=2,
        inicio="10:00",
        fin="12:00",
        docente=docente,
    )
    datos = {
        "periodo": {"nombre": periodo.nombre},
        "materias": [
            {
                "codigoSiu": "X1001",
                "nombre": "Materia X",
                "comisiones": [
                    {
                        "dia": 2,
                        "horaInicio": "10:00",
                        "horaFin": "12:00",
                        "locacion": aula.locacion.nombre,
                        "aula": aula.nombre,
                        "docente": docente.nombre,
                        "legajo": docente.legajo,
                        "modalidad": "presencial",
                    }
                ],
            }
        ],
    }

    conflictos = rutas_importacion._detectar_conflictos_importacion(datos)
    mensajes = [conflicto["mensaje"] for conflicto in conflictos]

    assert any("choca con la asignación" in m for m in mensajes)
    assert any("choca con el docente" in m for m in mensajes)


def test_conflictos_entre_comisiones_y_unicos():
    comision_a = {
        "codigo": "A",
        "dia": 2,
        "inicio": "10:00",
        "fin": "11:00",
        "locacion": "Anasagasti",
        "aula": "B103",
        "docente": "Docente Uno",
        "modalidad": "presencial",
    }
    comision_b = {
        "codigo": "B",
        "dia": 2,
        "inicio": "10:30",
        "fin": "11:30",
        "locacion": "Anasagasti",
        "aula": "B103",
        "docente": "docente uno",
        "modalidad": "presencial",
    }
    comision_c = {**comision_b, "dia": 3}

    assert rutas_importacion._se_superponen_comisiones(comision_a, comision_b)
    assert not rutas_importacion._se_superponen_comisiones(
        comision_a, comision_c
    )

    mensajes = rutas_importacion._conflictos_entre_comisiones(
        [comision_a, comision_b]
    )

    assert len(mensajes) == 2
    assert rutas_importacion._conflictos_unicos(["x", "x", "y"]) == [
        {"mensaje": "x"},
        {"mensaje": "y"},
    ]


def test_limpiar_importaciones_antiguas(app, monkeypatch, tmp_path):
    directorio = tmp_path / "importaciones"
    directorio.mkdir()
    viejo = directorio / "import_viejo.json"
    viejo.write_text("{}", encoding="utf-8")
    otro = directorio / "nota.txt"
    otro.write_text("x", encoding="utf-8")
    antiguo = time.time() - 7200
    os.utime(viejo, (antiguo, antiguo))
    monkeypatch.setattr(
        rutas_importacion,
        "_directorio_importaciones",
        lambda: str(directorio),
    )

    rutas_importacion._limpiar_importaciones_antiguas(1)

    assert not viejo.exists()
    assert otro.exists()

    roto = directorio / "import_roto.json"
    roto.write_text("{}", encoding="utf-8")
    os.utime(roto, (antiguo, antiguo))

    def _falla_al_borrar(*args, **kwargs):
        raise OSError("no se puede borrar")

    monkeypatch.setattr(rutas_importacion.os, "remove", _falla_al_borrar)
    rutas_importacion._limpiar_importaciones_antiguas(1)

    assert roto.exists()


def test_cargar_y_borrar_datos_importacion(app, monkeypatch, tmp_path):
    monkeypatch.setattr(
        rutas_importacion,
        "_directorio_importaciones",
        lambda: str(tmp_path),
    )

    with app.test_request_context("/importar/confirmar", method="POST"):
        session["datosImportacionArchivo"] = "no_existe.json"
        assert rutas_importacion._cargar_datos_importacion() is None
        session.pop("datosImportacionArchivo")
        rutas_importacion._borrar_datos_importacion()


def test_carrera_por_nombre_y_seleccion_invalida(
    carrera_materia_periodo,
):
    carrera = carrera_materia_periodo["carrera"]

    encontrada = rutas_importacion._carrera_por_nombre(carrera.nombre)

    assert encontrada.idCarrera == carrera.idCarrera
    assert rutas_importacion._carrera_seleccionada("abc") is None


def test_obtener_periodo_sin_periodo_crea_y_reutiliza(app):
    periodo = rutas_importacion._obtener_periodo_importacion({"periodo": None})
    repetido = rutas_importacion._obtener_periodo_importacion({"periodo": None})

    assert periodo.nombre == "Sin período"
    assert repetido.idPeriodo == periodo.idPeriodo


def test_cupo_materia_y_materia_hibrida(carrera_materia_periodo):
    carrera = carrera_materia_periodo["carrera"]

    assert rutas_importacion._cupo_materia([{"cupo": None}]) is None

    datos = {
        "codigoSiu": "NEW1001",
        "nombre": "Materia Nueva",
        "regimen": "cuatrimestral",
        "anioPlan": 2,
        "comisiones": [
            {"modalidad": "virtual"},
            {"modalidad": "presencial"},
        ],
    }
    materia, creada = rutas_importacion._crear_materia_importacion(
        datos, carrera
    )

    assert creada is True
    assert materia.modalidad == "hibrida"


def test_crear_materia_existente_completa_anio_plan(
    carrera_materia_periodo,
):
    carrera = carrera_materia_periodo["carrera"]
    materia = Materia(
        codigoSiu="EX1001",
        nombre="Materia Existente",
        idCarrera=carrera.idCarrera,
        anioPlan=None,
    )
    db.session.add(materia)
    db.session.commit()
    datos = {
        "codigoSiu": "EX1001",
        "nombre": "Materia Existente",
        "regimen": "cuatrimestral",
        "anioPlan": 3,
        "comisiones": [],
    }

    resultado, creada = rutas_importacion._crear_materia_importacion(
        datos, carrera
    )

    assert creada is False
    assert resultado.anioPlan == 3


def test_flashes_importacion_advertencias(app):
    with app.test_request_context("/importar/confirmar", method="POST"):
        rutas_importacion._flashes_importacion(
            {"sin_link": 0, "link_invalido": 1, "sin_locacion": 1}
        )
        mensajes = get_flashed_messages()

    assert any("link(s)" in mensaje for mensaje in mensajes)
    assert any("sin locación" in mensaje for mensaje in mensajes)


def test_codigos_duplicados_importacion_informa_nombres_alternativos():
    datos = {
        "materias": [
            {
                "codigoSiu": "DUP101",
                "nombre": "Materia Original",
                "nombres_alternativos": ["Materia Duplicada"],
            }
        ]
    }

    duplicados = rutas_importacion._codigos_duplicados_importacion(datos)

    assert duplicados == [
        {
            "codigo": "DUP101",
            "principal": "Materia Original",
            "alternativos": ["Materia Duplicada"],
        }
    ]


def test_confirmar_importacion_sin_periodo_no_importa(
    client, monkeypatch, carrera_materia_periodo
):
    carrera = carrera_materia_periodo["carrera"]
    datos = {"carrera": carrera.nombre, "periodo": None, "materias": []}
    monkeypatch.setattr(
        rutas_importacion, "_cargar_datos_importacion", lambda: datos
    )
    monkeypatch.setattr(
        rutas_importacion, "_carrera_importacion", lambda _datos: carrera
    )

    response = client.post("/importar/confirmar", data={})

    assert response.status_code == 200
    assert "no tiene período" in response.get_data(as_text=True)
    assert Asignacion.query.count() == 0
