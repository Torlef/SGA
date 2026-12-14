"""Tests del reporte Excel de carga horaria por docente."""

from datetime import date

from openpyxl import load_workbook

from data.modelos import Asignacion, Aula, Docente, Materia, db
from modulos.reportes.reportes_docentes import (
    _clave_docente,
    _horas_semanales,
    _nombre_hoja_docente,
    _valores_fila_docente,
    generar_reporte_docentes,
)


def _asignacion(
    periodo,
    materia,
    *,
    docente=None,
    aula=None,
    inicio="10:00",
    fin="12:00",
    codigo="MAT01",
    nombre_docente=None,
    modalidad="presencial",
):
    """Crea una asignacion de prueba para el reporte docente."""
    return Asignacion(
        id_aula=aula.id_aula if aula else None,
        tipo_uso="grado",
        materia_codigo=codigo,
        docente_responsable=nombre_docente,
        id_docente=docente.id_docente if docente else None,
        dia_semana=1,
        hora_inicio=inicio,
        hora_fin=fin,
        fecha_inicio=date(2025, 8, 4),
        fecha_fin=date(2025, 11, 28),
        cantidad_asistentes=20,
        idCarrera=materia.idCarrera if materia else None,
        idMateria=materia.idMateria if materia else None,
        idPeriodo=periodo.idPeriodo,
        modalidad=modalidad,
    )


def test_genera_reporte_con_una_hoja_por_docente(
    app, tmp_path, carrera_materia_periodo, aula_con_equipamiento
):
    materia = carrera_materia_periodo["materia"]
    periodo = carrera_materia_periodo["periodo"]
    aula = aula_con_equipamiento["aula"]
    docente = Docente(nombre="Ana Pérez", legajo="1")
    db.session.add(docente)
    db.session.flush()
    db.session.add_all(
        [
            _asignacion(
                periodo, materia, docente=docente, aula=aula, codigo="MAT01"
            ),
            _asignacion(
                periodo,
                materia,
                docente=docente,
                aula=aula,
                inicio="14:00",
                fin="16:00",
                codigo="MAT02",
            ),
        ]
    )
    db.session.commit()

    resultado = generar_reporte_docentes(periodo.idPeriodo, str(tmp_path))

    assert resultado is not None
    assert resultado["docentes"] == 1
    assert resultado["hojas"] == ["Ana Pérez"]
    libro = load_workbook(resultado["rutaArchivo"])
    hoja = libro["Ana Pérez"]
    assert hoja["A1"].value == "Docente"
    assert hoja["A2"].value == "Ana Pérez"
    assert hoja["B2"].value == "1"
    assert hoja["K2"].value == 2.0
    assert hoja["A4"].value == "Total"
    assert hoja["K4"].value == 4.0


def test_reporte_sin_periodo_devuelve_none(app, tmp_path):
    assert generar_reporte_docentes(9999, str(tmp_path)) is None


def test_reporte_sin_docentes_devuelve_none(
    app, tmp_path, carrera_materia_periodo
):
    periodo = carrera_materia_periodo["periodo"]

    assert generar_reporte_docentes(periodo.idPeriodo, str(tmp_path)) is None


def test_reporte_agrupa_docente_por_nombre(
    app, tmp_path, carrera_materia_periodo
):
    materia = carrera_materia_periodo["materia"]
    periodo = carrera_materia_periodo["periodo"]
    db.session.add(
        _asignacion(
            periodo,
            materia,
            nombre_docente="Docente de Texto",
            codigo="TXT01",
        )
    )
    db.session.commit()

    resultado = generar_reporte_docentes(periodo.idPeriodo, str(tmp_path))

    libro = load_workbook(resultado["rutaArchivo"])
    hoja = libro["Docente de Texto"]
    assert hoja["A2"].value == "Docente de Texto"
    assert hoja["B2"].value is None


def test_reporte_ignora_asignaciones_sin_docente(
    app, tmp_path, carrera_materia_periodo
):
    materia = carrera_materia_periodo["materia"]
    periodo = carrera_materia_periodo["periodo"]
    db.session.add(_asignacion(periodo, materia, codigo="SIN_DOCENTE"))
    db.session.commit()

    assert generar_reporte_docentes(periodo.idPeriodo, str(tmp_path)) is None


def test_reporte_desambigua_hojas_con_el_mismo_nombre(
    app, tmp_path, carrera_materia_periodo
):
    materia = carrera_materia_periodo["materia"]
    periodo = carrera_materia_periodo["periodo"]
    primera = Docente(nombre="Ana")
    segunda = Docente(nombre="Ana")
    db.session.add_all([primera, segunda])
    db.session.flush()
    db.session.add_all(
        [
            _asignacion(periodo, materia, docente=primera, codigo="A1"),
            _asignacion(periodo, materia, docente=segunda, codigo="A2"),
        ]
    )
    db.session.commit()

    resultado = generar_reporte_docentes(periodo.idPeriodo, str(tmp_path))

    assert sorted(resultado["hojas"]) == ["Ana", "Ana (2)"]


def test_reporte_sin_materias_asociadas(app, tmp_path, carrera_materia_periodo):
    periodo = carrera_materia_periodo["periodo"]
    db.session.add(
        _asignacion(
            periodo,
            None,
            nombre_docente="Docente sin materia",
            codigo="SM01",
        )
    )
    db.session.commit()

    resultado = generar_reporte_docentes(periodo.idPeriodo, str(tmp_path))

    assert resultado["docentes"] == 1
    libro = load_workbook(resultado["rutaArchivo"])
    hoja = libro["Docente sin materia"]
    assert hoja["D2"].value == "SM01"


def test_nombre_hoja_quita_caracteres_invalidos_y_desambigua():
    usados = {"ana"}

    assert _nombre_hoja_docente("Ana [A]", usados) == "Ana A"
    assert _nombre_hoja_docente("Ana", usados) == "Ana (2)"


def test_horas_semanales_validas_e_invalidas():
    valida = Asignacion(hora_inicio="10:00", hora_fin="12:30")
    invalida = Asignacion(hora_inicio=None, hora_fin="12:00")

    assert _horas_semanales(valida) == 2.5
    assert _horas_semanales(invalida) == 0.0


def test_clave_docente_sin_docente_devuelve_none():
    asignacion = Asignacion(
        id_docente=None,
        docente_responsable="   ",
    )

    assert _clave_docente(asignacion) is None


def test_valores_fila_sin_aula_ni_materia():
    aula = Aula(nombre="Sin locación")
    asignacion = Asignacion(
        idMateria=None,
        materia_codigo="LIBRE",
        docente_responsable="Texto",
        id_docente=None,
        dia_semana=2,
        hora_inicio="08:00",
        hora_fin="09:30",
        modalidad=None,
        tipoComision="Teórico",
        aula=aula,
    )

    valores = _valores_fila_docente(asignacion, {})

    assert valores[3] == "LIBRE"
    assert valores[8] == "Sin locación"
    assert valores[9] == ""
    assert valores[10] == 1.5


def test_valores_fila_sin_aula_usa_virtual_y_modalidad_materia():
    materia = Materia(nombre="Virtual", modalidad="virtual")
    asignacion = Asignacion(
        idMateria=1,
        materia_codigo="VIR",
        docente_responsable="Texto",
        id_docente=None,
        dia_semana=3,
        hora_inicio="10:00",
        hora_fin="12:00",
        modalidad=None,
        aula=None,
    )

    valores = _valores_fila_docente(asignacion, {1: materia})

    assert valores[8] == "Virtual"
    assert valores[9] == ""
    assert valores[5] == "Virtual"


def test_ruta_reporte_docentes_sin_periodo(client):
    response = client.get("/reportes/docentes", follow_redirects=True)

    assert "período" in response.get_data(as_text=True).lower()


def test_reporte_docentes_columna_carrera_ancha_y_con_wrap(
    app, tmp_path, carrera_materia_periodo, aula_con_equipamiento
):
    materia = carrera_materia_periodo["materia"]
    periodo = carrera_materia_periodo["periodo"]
    aula = aula_con_equipamiento["aula"]
    carrera = carrera_materia_periodo["carrera"]
    carrera.nombre = (
        "Ingeniería en Computación con Orientación en Tecnologías "
        "Distribuidas de Software"
    )
    docente = Docente(nombre="Docente Largo", legajo="3")
    db.session.add(docente)
    db.session.flush()
    db.session.add(
        _asignacion(
            periodo, materia, docente=docente, aula=aula, codigo="LAR01"
        )
    )
    db.session.commit()

    resultado = generar_reporte_docentes(periodo.idPeriodo, str(tmp_path))

    libro = load_workbook(resultado["rutaArchivo"])
    hoja = libro["Docente Largo"]
    assert hoja.column_dimensions["C"].width == 60
    assert hoja.column_dimensions["C"].width > 40
    assert hoja["C2"].value == carrera.nombre
    assert hoja["C2"].alignment.wrap_text is True


def test_ruta_reporte_docentes_sin_datos(client, app, monkeypatch):
    monkeypatch.setattr(
        "modulos.reportes.rutas.generar_reporte_docentes", lambda *args: None
    )

    response = client.get(
        "/reportes/docentes?idPeriodo=1", follow_redirects=True
    )

    assert "No hay asignaciones con docente" in response.get_data(as_text=True)


def test_ruta_reporte_docentes_descarga(client, app, tmp_path, monkeypatch):
    archivo = tmp_path / "docentes.xlsx"
    archivo.write_bytes(b"contenido")
    monkeypatch.setattr(
        "modulos.reportes.rutas.generar_reporte_docentes",
        lambda *args: {"rutaArchivo": str(archivo)},
    )

    response = client.get("/reportes/docentes?idPeriodo=1")

    assert response.status_code == 200
    assert response.headers["Content-Disposition"].startswith("attachment")
    assert response.data == b"contenido"
