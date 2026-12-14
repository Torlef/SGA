from datetime import date
from unittest.mock import MagicMock

import pytest
from openpyxl import Workbook

from core.colores import (
    color_para_codigo,
    color_texto_contraste,
    normalizar_color,
)
from data.modelos import (
    Asignacion,
    AsignacionEquipamientoRequerido,
    Aula,
    Carrera,
    Docente,
    HorarioLocacion,
    Materia,
    db,
)
from modulos.academico import docentes_excel
from modulos.academico.docentes_excel import (
    HEADERS,
    _buscar_carrera,
    _docente_por_legajo,
    _leer_columna,
    _materia_por_texto,
    generar_planilla_docentes,
    importar_planilla_docentes,
)
from modulos.academico.materias import (
    _buscar_materia_destino,
    aplicar_reasignacion,
    planificar_reasignacion,
)
from modulos.programacion import parser_excel_filas
from modulos.programacion.logica import (
    _aula_cumple,
    _incompatibles_por_aula,
    _recurrencias_se_superponen,
    deshacer_virtualizacion,
    detectar_conflictos_periodo,
    obtener_alternativas_conflicto,
    sugerir_horarios,
    validar_asignacion,
    verificar_disponibilidad,
)
from modulos.programacion.parser_excel import (
    _abrir_excel,
    _es_fila_encabezado,
    _extraer_periodo,
    _leer_datos_materia,
    _leer_horario,
    _normalizar_regimen,
    _parsear_comision,
    encontrar_fila_headers,
    limpiar_nombre_materia,
    parsear_excel,
)
from modulos.reportes.reportes import (
    _crear_reporte_virtual,
    generar_reporte_completo,
)


def _asignacion(periodo, aula=None, **cambios):
    datos = {
        "tipo_uso": "grado",
        "materia_codigo": "M1",
        "dia_semana": 1,
        "hora_inicio": "10:00",
        "hora_fin": "12:00",
        "fecha_inicio": date(2025, 8, 4),
        "fecha_fin": date(2025, 11, 28),
        "cantidad_asistentes": 10,
        "idPeriodo": periodo.idPeriodo,
        "id_aula": aula.id_aula if aula is not None else None,
    }
    datos.update(cambios)
    asignacion = Asignacion(**datos)
    db.session.add(asignacion)
    db.session.commit()
    return asignacion


def _guardar_planilla(tmp_path, filas, nombre="docentes.xlsx"):
    libro = Workbook()
    hoja = libro.active
    for columna, header in enumerate(HEADERS, 1):
        hoja.cell(row=1, column=columna, value=header)
    for fila, valores in enumerate(filas, 2):
        for columna, valor in enumerate(valores, 1):
            hoja.cell(row=fila, column=columna, value=valor)
    ruta = tmp_path / nombre
    libro.save(ruta)
    return ruta


def _guardar_excel(tmp_path, filas, nombre="datos.xlsx"):
    libro = Workbook()
    hoja = libro.active
    for fila, valores in enumerate(filas, 1):
        for columna, valor in enumerate(valores, 1):
            hoja.cell(row=fila, column=columna, value=valor)
    ruta = tmp_path / nombre
    libro.save(ruta)
    return ruta


def test_color_para_codigo_vacio():
    assert color_para_codigo(None) == "#b32626"


def test_normalizar_color_valido():
    assert normalizar_color("#ABCDEF", "X") == "#abcdef"


def test_color_texto_contraste_usa_oscuro_sobre_fondo_claro():
    assert color_texto_contraste("#ffffff") == "#1a1a1a"


def test_color_texto_contraste_usa_claro_sobre_fondo_oscuro():
    assert color_texto_contraste("#8B1A1A") == "#ffffff"
    assert color_texto_contraste("#000000") == "#ffffff"


def test_color_texto_contraste_usa_claro_si_el_color_no_es_valido():
    assert color_texto_contraste(None) == "#ffffff"


def test_generar_planilla_con_docente(app, carrera_materia_periodo):
    carrera = carrera_materia_periodo["carrera"]
    materia = carrera_materia_periodo["materia"]
    docente = Docente(nombre="Ana", legajo="1001", activo=True)
    docente.carreras = [carrera]
    docente.materias = [materia]
    db.session.add(docente)
    db.session.commit()

    libro = generar_planilla_docentes([docente])
    hoja = libro.active
    assert hoja["A2"].value == "Ana"
    assert hoja["B2"].value == "1001"
    assert hoja["G2"].value == carrera.nombre
    assert hoja["H2"].value == materia.codigoSiu


def test_generar_planilla_activa_wrap_en_celdas_largas(app):
    carrera = Carrera(nombre="Ingeniería con un nombre de carrera muy largo")
    docente = Docente(nombre="Ana", legajo="1001", activo=True)
    docente.carreras = [carrera]
    db.session.add(docente)
    db.session.commit()

    libro = generar_planilla_docentes([docente])
    hoja = libro.active

    assert hoja["G2"].alignment.wrap_text is True
    assert hoja["A2"].alignment.wrap_text is not True


def test_buscar_carrera_por_codigo(app, carrera_materia_periodo):
    carrera = carrera_materia_periodo["carrera"]
    assert _buscar_carrera("ic") is carrera
    assert _buscar_carrera("") is None


def test_buscar_materia_por_nombre_y_vacio(app, carrera_materia_periodo):
    materia = carrera_materia_periodo["materia"]
    assert _materia_por_texto("") is None
    assert _materia_por_texto("Programación I") is materia
    assert _materia_por_texto("Inexistente") is None


def test_docente_por_legajo_conflicto(app):
    docente = Docente(nombre="Ana", legajo="1001", activo=True)
    db.session.add(docente)
    db.session.commit()

    encontrado, error = _docente_por_legajo("Ana", "1002")
    assert encontrado is None
    assert "1001" in error

    encontrado, error = _docente_por_legajo("Ana", "")
    assert encontrado is docente
    assert error is None


def test_leer_columna_fuera_de_rango():
    assert _leer_columna(("a",), {"nombre": 5}, "Nombre") is None


def test_importar_planilla_vacia(monkeypatch, app):
    libro = MagicMock()
    libro.active.iter_rows.return_value = []
    monkeypatch.setattr(
        docentes_excel, "load_workbook", lambda *args, **kwargs: libro
    )

    resumen = importar_planilla_docentes("vacia.xlsx")
    assert resumen["creados"] == 0
    assert resumen["actualizados"] == 0
    assert len(resumen["advertencias"]) == 1
    libro.close.assert_called_once()


def test_importar_omite_filas_sin_nombre(app, tmp_path):
    ruta = _guardar_planilla(
        tmp_path,
        [
            ["", "L-009", "", "", "SI", "", "", ""],
            ["Nuevo Docente", "L-010", "", "", "SI", "", "", ""],
        ],
    )

    resumen = importar_planilla_docentes(ruta)
    assert resumen["creados"] == 1
    assert resumen["filas"] == 1


def test_planificar_carrera_inexistente(app):
    with pytest.raises(ValueError):
        planificar_reasignacion([], 9999)


def test_buscar_destino_nombre_vacio(app, carrera_materia_periodo):
    carrera = carrera_materia_periodo["carrera"]
    materia = Materia(nombre="   ", idCarrera=carrera.idCarrera)
    db.session.add(materia)
    db.session.commit()

    destino, motivo = _buscar_materia_destino(materia, carrera.idCarrera)
    assert destino is None
    assert motivo is None


def test_buscar_destino_ignora_la_misma_materia(app, carrera_materia_periodo):
    carrera = carrera_materia_periodo["carrera"]
    materia = Materia(nombre="Unica", idCarrera=carrera.idCarrera)
    db.session.add(materia)
    db.session.commit()

    destino, motivo = _buscar_materia_destino(materia, carrera.idCarrera)
    assert destino is None
    assert motivo is None


def test_planificar_omite_materia_de_la_misma_carrera(
    app, carrera_materia_periodo
):
    carrera = carrera_materia_periodo["carrera"]
    materia = carrera_materia_periodo["materia"]

    plan = planificar_reasignacion([materia.idMateria], carrera.idCarrera)
    assert len(plan["omitir"]) == 1
    assert plan["omitir"][0]["materia"] is materia


def test_fusionar_conserva_cupo_y_color(app):
    origen_carrera = Carrera(nombre="Sin carrera", codigo="SIN")
    destino_carrera = Carrera(nombre="Real", codigo="RE")
    db.session.add_all([origen_carrera, destino_carrera])
    db.session.commit()
    origen = Materia(
        codigoSiu="B1001",
        nombre="Materia origen",
        idCarrera=origen_carrera.idCarrera,
        cupo=50,
        color="#112233",
    )
    destino = Materia(
        codigoSiu="B1001",
        nombre="Materia destino",
        idCarrera=destino_carrera.idCarrera,
        cupo=10,
        color="invalido",
    )
    db.session.add_all([origen, destino])
    db.session.commit()

    plan = planificar_reasignacion(
        [origen.idMateria], destino_carrera.idCarrera
    )
    assert len(plan["fusionar"]) == 1
    accion = plan["fusionar"][0]
    assert accion["advertencia"] is not None

    resumen = aplicar_reasignacion(plan)
    assert resumen["fusionadas"] == 1
    guardada = db.session.get(Materia, destino.idMateria)
    assert guardada.cupo == 50
    assert guardada.color == "#112233"


def test_aplicar_reasignacion_sin_carrera(app):
    with pytest.raises(ValueError):
        aplicar_reasignacion({"mover": [], "fusionar": [], "omitir": []})


def test_encontrar_headers_inexistente(app):
    libro = Workbook()
    hoja = libro.active
    hoja["A1"] = "Hola"
    assert encontrar_fila_headers(hoja) == (None, None)


def test_limpiar_nombre_no_string():
    assert limpiar_nombre_materia(123) == 123


def test_extraer_periodo_no_string():
    assert _extraer_periodo(None) is None
    assert _extraer_periodo(2025) is None


def test_es_fila_encabezado_codigo_materia():
    assert _es_fila_encabezado(["Codigo y Materia"]) is True


def test_es_fila_encabezado_asignatura_dia():
    assert _es_fila_encabezado(["Asignatura y Dia"]) is True


def test_normalizar_regimen_anual():
    assert _normalizar_regimen("Anual") == "anual"


def test_leer_datos_materia_sin_codigo():
    assert _leer_datos_materia([None, None], {"codigo": 0}) is None


def test_leer_datos_materia_sin_nombre():
    resultado = _leer_datos_materia(
        ["B1001", None], {"codigo": 0, "materia": 1}
    )
    assert resultado == ("B1001", None, None, "cuatrimestral")


def test_leer_horario_sin_valor():
    assert _leer_horario([None], {"horario": 0}) is None


def test_leer_horario_invalido():
    assert _leer_horario(["sin horario"], {"horario": 0}) is None


def test_parsear_comision_sin_dia():
    assert _parsear_comision([None], {"dia": 0}, None) is None


def test_parsear_comision_sin_horario():
    assert _parsear_comision(["lunes"], {"dia": 0}, None) is None


def test_abrir_excel_sin_hojas(monkeypatch):
    libro = MagicMock()
    libro.sheetnames = []
    libro.active = None
    monkeypatch.setattr(
        parser_excel_filas, "load_workbook", lambda *args, **kwargs: libro
    )

    with pytest.raises(ValueError):
        _abrir_excel("archivo.xlsx")
    libro.close.assert_called_once()


def test_parsear_excel_sin_headers(tmp_path):
    ruta = _guardar_excel(tmp_path, [["Hola", "Mundo"]])
    with pytest.raises(ValueError):
        parsear_excel(ruta)


def test_parsear_excel_recorre_filas_especiales(tmp_path):
    filas = [
        ["CÓDIGO", "MATERIA", "DÍA", "HORARIO", "AULA"],
        ["1° AÑO"],
        [None, None, None, None, None],
        ["Codigo Materia", "Dia"],
        [None, None, "lunes", "10 a 12", None],
        ["B1001", "Materia uno", None, None, None],
        ["B1001", "Materia uno", "lunes", "10 a 12", "Aula 1"],
    ]
    ruta = _guardar_excel(tmp_path, filas)

    resultado = parsear_excel(ruta)
    assert len(resultado["materias"]) == 1
    materia = resultado["materias"][0]
    assert materia["codigoSiu"] == "B1001"
    assert len(materia["comisiones"]) == 1


def test_reporte_completo_solo_virtuales(
    app, seed_data, carrera_materia_periodo, tmp_path
):
    periodo = carrera_materia_periodo["periodo"]
    locacion = seed_data["locaciones"][0]
    _asignacion(periodo, None, modalidad="virtual")

    resultado = generar_reporte_completo(
        periodo.idPeriodo, [locacion.id_locacion], str(tmp_path)
    )
    assert resultado["hojas"] == ["Virtuales"]


def test_crear_reporte_virtual_agrega_primera_locacion(
    app, seed_data, carrera_materia_periodo
):
    periodo = carrera_materia_periodo["periodo"]
    locacion = seed_data["locaciones"][0]
    reportes = []

    _crear_reporte_virtual(
        periodo.idPeriodo,
        [9999, locacion.id_locacion],
        reportes,
    )

    assert len(reportes) == 1
    assert reportes[0].nombreHoja == "Virtuales"
    assert reportes[0].idLocacion == locacion.id_locacion


def test_recurrencias_distinto_dia_no_superponen():
    assert not _recurrencias_se_superponen(
        date(2025, 8, 4),
        date(2025, 11, 28),
        1,
        1,
        date(2025, 8, 4),
        date(2025, 11, 28),
        2,
        1,
    )


def test_verificar_disponibilidad_aula_inexistente(app):
    resultado = verificar_disponibilidad(9999, 1, "10:00", "12:00")
    assert resultado["ok"] is False


def test_verificar_disponibilidad_fechas_distintas(
    app, aula_con_equipamiento, carrera_materia_periodo
):
    periodo = carrera_materia_periodo["periodo"]
    aula = aula_con_equipamiento["aula"]
    _asignacion(
        periodo,
        aula,
        fecha_inicio=date(2025, 1, 6),
        fecha_fin=date(2025, 1, 27),
    )

    resultado = verificar_disponibilidad(
        aula.id_aula,
        1,
        "10:00",
        "12:00",
        fecha_inicio=date(2025, 8, 4),
        fecha_fin=date(2025, 11, 28),
    )
    assert resultado["ok"] is True


def test_incompatibles_por_aula_abrible(app, seed_data):
    locacion = seed_data["locaciones"][0]
    principal = Aula(
        nombre="Combinable",
        id_locacion=locacion.id_locacion,
        capacidad=20,
        abrible=True,
    )
    adyacente = Aula(
        nombre="Adyacente",
        id_locacion=locacion.id_locacion,
        capacidad=20,
    )
    db.session.add_all([principal, adyacente])
    db.session.commit()
    principal.id_aula_adyacente = adyacente.id_aula
    db.session.commit()

    incompatibles = _incompatibles_por_aula([principal, adyacente])
    assert adyacente.id_aula in incompatibles[principal.id_aula]
    assert principal.id_aula in incompatibles[adyacente.id_aula]


def test_aula_cumple_sin_horario(aula_con_equipamiento):
    aula = aula_con_equipamiento["aula"]

    assert not _aula_cumple(
        aula, {}, {}, {}, "10:00", "12:00", 600, 720, 10, None
    )


def test_aula_cumple_con_equipamiento(aula_con_equipamiento):
    aula = aula_con_equipamiento["aula"]
    equipamiento = aula_con_equipamiento["equipamiento"]
    horario = HorarioLocacion.query.filter_by(
        id_locacion=aula.id_locacion, dia_semana=1
    ).first()

    cumple = _aula_cumple(
        aula,
        {aula.id_aula: {aula.id_aula}},
        {},
        {aula.id_locacion: horario},
        "10:00",
        "12:00",
        600,
        720,
        10,
        [{"id_equipamiento": equipamiento.id_equipamiento, "cantidad": 1}],
    )
    assert cumple is True


def test_deshacer_virtualizacion_inexistente(app):
    resultado = deshacer_virtualizacion(9999)
    assert resultado["ok"] is False


def test_validar_asignacion_fuera_de_horario(aula_con_equipamiento):
    aula = aula_con_equipamiento["aula"]

    resultado = validar_asignacion(aula.id_aula, 1, "07:00", "08:00", 10)
    assert resultado["valido"] is False
    assert any("fuera del horario" in error for error in resultado["errores"])


def test_validar_asignacion_aula_posgrado(aula_posgrado):
    resultado = validar_asignacion(
        aula_posgrado.id_aula, 1, "10:00", "12:00", 10, tipo_uso="grado"
    )
    assert any("posgrado" in aviso for aviso in resultado["advertencias"])


def test_conflictos_combinadas_adyacente_inexistente(
    app, seed_data, carrera_materia_periodo
):
    periodo = carrera_materia_periodo["periodo"]
    locacion = seed_data["locaciones"][0]
    aula = Aula(
        nombre="Combinable",
        id_locacion=locacion.id_locacion,
        capacidad=20,
        abrible=True,
        id_aula_adyacente=9999,
    )
    db.session.add(aula)
    db.session.commit()
    _asignacion(periodo, aula)

    assert detectar_conflictos_periodo(periodo.idPeriodo) == []


def test_conflictos_docente_no_superpuestos(
    app, aula_con_equipamiento, carrera_materia_periodo
):
    periodo = carrera_materia_periodo["periodo"]
    aula = aula_con_equipamiento["aula"]
    docente = Docente(nombre="Docente", activo=True)
    db.session.add(docente)
    db.session.commit()
    _asignacion(
        periodo,
        aula,
        id_docente=docente.id_docente,
        hora_inicio="08:00",
        hora_fin="10:00",
    )
    _asignacion(
        periodo,
        aula,
        id_docente=docente.id_docente,
        hora_inicio="11:00",
        hora_fin="13:00",
    )

    conflictos = detectar_conflictos_periodo(periodo.idPeriodo)
    assert conflictos == []


def test_obtener_alternativas_inexistente(app):
    resultado = obtener_alternativas_conflicto(9999)

    assert resultado["aulas"] == []
    assert "no existe" in resultado["motivo"]


def test_obtener_alternativas_devuelve_motivo_de_capacidad(
    app, aula_con_equipamiento, carrera_materia_periodo, seed_data
):
    locacion = seed_data["locaciones"][0]
    for nombre in ("S1", "S2"):
        db.session.add(
            Aula(
                nombre=nombre,
                id_locacion=locacion.id_locacion,
                capacidad=30,
            )
        )
    db.session.commit()
    asignacion = _asignacion(
        carrera_materia_periodo["periodo"],
        Aula.query.filter_by(nombre="S1").one(),
        cantidad_asistentes=50,
        dia_semana=3,
        hora_inicio="08:00",
        hora_fin="10:00",
    )

    resultado = obtener_alternativas_conflicto(asignacion.id_asignacion)

    assert resultado["aulas"] == []
    assert "capacidad insuficiente" in resultado["motivo"]


def test_obtener_alternativas_devuelve_motivo_de_equipamiento(
    app, aula_con_equipamiento, carrera_materia_periodo, seed_data
):
    aula = aula_con_equipamiento["aula"]
    locacion = seed_data["locaciones"][0]
    db.session.add(
        Aula(
            nombre="SIN-EQ",
            id_locacion=locacion.id_locacion,
            capacidad=40,
        )
    )
    db.session.commit()
    asignacion = _asignacion(
        carrera_materia_periodo["periodo"],
        aula,
        dia_semana=4,
        hora_inicio="08:00",
        hora_fin="10:00",
    )
    db.session.add(
        AsignacionEquipamientoRequerido(
            id_asignacion=asignacion.id_asignacion,
            id_equipamiento=seed_data["equipamientos"][1].id_equipamiento,
            cantidad_requerida=5,
        )
    )
    db.session.commit()

    resultado = obtener_alternativas_conflicto(asignacion.id_asignacion)

    assert resultado["aulas"] == []
    assert "equipamiento requerido" in resultado["motivo"]


def test_obtener_alternativas_descarta_aula_de_posgrado(
    app, aula_posgrado, carrera_materia_periodo
):
    asignacion = _asignacion(
        carrera_materia_periodo["periodo"],
        None,
        cantidad_asistentes=10,
        dia_semana=1,
        hora_inicio="08:00",
        hora_fin="10:00",
    )

    resultado = obtener_alternativas_conflicto(asignacion.id_asignacion)

    assert resultado["aulas"] == []
    assert "posgrado" in resultado["motivo"]


def test_obtener_alternativas_motivo_fuera_del_horario(
    app, aula_con_equipamiento, carrera_materia_periodo, seed_data
):
    locacion = seed_data["locaciones"][1]
    aula = Aula(
        nombre="SABADO",
        id_locacion=locacion.id_locacion,
        capacidad=40,
    )
    db.session.add(aula)
    db.session.commit()
    asignacion = _asignacion(
        carrera_materia_periodo["periodo"],
        aula,
        dia_semana=6,
        hora_inicio="13:00",
        hora_fin="15:00",
    )

    resultado = obtener_alternativas_conflicto(asignacion.id_asignacion)

    assert resultado["aulas"] == []
    assert "horario" in resultado["motivo"]


def test_obtener_alternativas_excluye_el_aula_actual(
    app,
    aula_con_equipamiento,
    carrera_materia_periodo,
    seed_data,
    aula_posgrado,
):
    aula = aula_con_equipamiento["aula"]
    locacion = seed_data["locaciones"][0]
    db.session.add(
        Aula(
            nombre="LIBRE",
            id_locacion=locacion.id_locacion,
            capacidad=40,
        )
    )
    db.session.commit()
    asignacion = _asignacion(
        carrera_materia_periodo["periodo"],
        aula,
        dia_semana=5,
        hora_inicio="08:00",
        hora_fin="10:00",
    )

    resultado = obtener_alternativas_conflicto(asignacion.id_asignacion)

    nombres = [alternativa["nombre"] for alternativa in resultado["aulas"]]
    assert aula.nombre not in nombres
    assert "LIBRE" in nombres
    assert resultado["motivo"] is None


def test_sugerir_horarios_asignacion_inexistente(app):
    assert sugerir_horarios(9999) == []


def test_sugerir_horarios_duracion_invalida(
    app, aula_con_equipamiento, carrera_materia_periodo
):
    periodo = carrera_materia_periodo["periodo"]
    aula = aula_con_equipamiento["aula"]
    asignacion = _asignacion(
        periodo,
        aula,
        hora_inicio="12:00",
        hora_fin="10:00",
    )

    assert sugerir_horarios(asignacion.id_asignacion) == []


def test_sugerir_horarios_aula_inexistente(app, carrera_materia_periodo):
    periodo = carrera_materia_periodo["periodo"]
    asignacion = _asignacion(periodo, None, id_aula=9999)

    assert sugerir_horarios(asignacion.id_asignacion) == []


def test_sugerir_horarios_sin_horario(
    app, aula_con_equipamiento, carrera_materia_periodo
):
    periodo = carrera_materia_periodo["periodo"]
    aula = aula_con_equipamiento["aula"]
    asignacion = _asignacion(periodo, aula, dia_semana=7)

    assert sugerir_horarios(asignacion.id_asignacion) == []
