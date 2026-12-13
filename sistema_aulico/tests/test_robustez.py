"""Tests de robustez, rendimiento y seguridad.

Cubre confirmaciones de borrado, normalizacion de colores, almacenamiento
de importaciones, lista blanca de tipo de uso, CSRF e indices.
"""

import io
import os
import sqlite3
from datetime import date

from app import _normalizar_colores_materias
from data.modelos import (
    Asignacion,
    AsignacionEquipamientoRequerido,
    AuditoriaBackup,
    Aula,
    AulaEquipamiento,
    Carrera,
    Docente,
    Equipamiento,
    Locacion,
    Materia,
    db,
)
from modulos.programacion.logica import verificar_disponibilidad
from modulos.reportes.reportes import generar_reporte_completo


def _assert_vista_eliminacion(vista, aula, asignacion):
    """Verifica el alcance mostrado antes de eliminar una locacion."""
    html = vista.get_data(as_text=True)
    assert vista.status_code == 200
    assert aula.nombre in html
    assert "no se puede deshacer" in html
    assert asignacion.materia_codigo in html


def _assert_locacion_eliminada(locacion, aula, asignacion):
    """Verifica que la locacion y sus dependencias se eliminaron."""
    assert db.session.get(Locacion, locacion.id_locacion) is None
    assert db.session.get(Aula, aula.id_aula) is None
    assert db.session.get(Asignacion, asignacion.id_asignacion) is None


def test_eliminar_locacion_muestra_alcance_y_exige_confirmacion(
    client, seed_data, aula_con_equipamiento, asignacion_ejemplo
):
    locacion = seed_data["locaciones"][0]
    aula = aula_con_equipamiento["aula"]

    vista = client.get(f"/locaciones/{locacion.id_locacion}/eliminar")
    _assert_vista_eliminacion(vista, aula, asignacion_ejemplo)

    sin_confirmar = client.post(f"/locaciones/{locacion.id_locacion}/eliminar")
    assert sin_confirmar.status_code == 302
    assert db.session.get(Locacion, locacion.id_locacion) is not None

    confirmado = client.post(
        f"/locaciones/{locacion.id_locacion}/eliminar",
        data={"confirmar": "si"},
    )
    assert confirmado.status_code == 302
    _assert_locacion_eliminada(locacion, aula, asignacion_ejemplo)


def test_eliminar_locacion_sin_aulas(client, seed_data):
    locacion = seed_data["locaciones"][1]

    assert Aula.query.filter_by(id_locacion=locacion.id_locacion).count() == 0
    response = client.post(
        f"/locaciones/{locacion.id_locacion}/eliminar",
        data={"confirmar": "si"},
    )

    assert response.status_code == 302
    assert db.session.get(Locacion, locacion.id_locacion) is None


def test_preview_locacion_incluye_docentes_con_aulas_preferidas(
    client, seed_data, aula_con_equipamiento
):
    locacion = seed_data["locaciones"][0]
    aula = aula_con_equipamiento["aula"]

    docente = Docente(nombre="Docente Preferente")
    docente.aulas_preferidas.append(aula)
    db.session.add(docente)
    db.session.commit()

    response = client.get(f"/locaciones/{locacion.id_locacion}/eliminar")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Docente Preferente" in html


def test_eliminar_aula_muestra_equipamiento_y_exige_confirmacion(
    client, aula_con_equipamiento, asignacion_ejemplo
):
    aula = aula_con_equipamiento["aula"]
    equipamiento = aula_con_equipamiento["equipamiento"]

    vista = client.get(f"/aulas/{aula.id_aula}/eliminar")
    html = vista.get_data(as_text=True)

    assert vista.status_code == 200
    assert equipamiento.nombre in html
    assert asignacion_ejemplo.materia_codigo in html
    assert "no se puede deshacer" in html

    client.post(f"/aulas/{aula.id_aula}/eliminar")
    assert db.session.get(Aula, aula.id_aula) is not None

    client.post(f"/aulas/{aula.id_aula}/eliminar", data={"confirmar": "si"})
    assert db.session.get(Aula, aula.id_aula) is None
    assert db.session.get(Asignacion, asignacion_ejemplo.id_asignacion) is None
    assert AulaEquipamiento.query.filter_by(id_aula=aula.id_aula).count() == 0


def test_normaliza_colores_hsl_a_hexadecimal(app, carrera_materia_periodo):
    materia = carrera_materia_periodo["materia"]
    materia.color = "hsl(120, 50%, 50%)"
    db.session.commit()

    _normalizar_colores_materias()
    db.session.refresh(materia)

    assert materia.color.startswith("#")
    assert len(materia.color) == 7


def test_importar_guarda_datos_fuera_de_la_sesion(
    client, monkeypatch, tmp_path
):
    from modulos.programacion import importacion as rutas

    monkeypatch.setattr(rutas, "get_data_path", lambda: str(tmp_path))
    monkeypatch.setattr(
        rutas,
        "parsear_excel",
        lambda ruta: {"carrera": "Test", "periodo": None, "materias": []},
    )

    response = client.post(
        "/importar",
        data={"archivo": (io.BytesIO(b"contenido"), "test.xlsx")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    with client.session_transaction() as sesion:
        nombre = sesion.get("datosImportacionArchivo")
        assert nombre
        assert "datosImportacion" not in sesion

    ruta = os.path.join(str(tmp_path), "importaciones", nombre)
    assert os.path.exists(ruta)
    os.remove(ruta)


def test_guardar_y_cargar_importacion_en_archivo(app, monkeypatch, tmp_path):
    from modulos.programacion import importacion as rutas

    monkeypatch.setattr(rutas, "get_data_path", lambda: str(tmp_path))

    with app.test_request_context("/"):
        rutas._guardar_datos_importacion({"carrera": "Test", "materias": []})
        nombre = rutas.session["datosImportacionArchivo"]
        ruta = os.path.join(str(tmp_path), "importaciones", nombre)

        assert os.path.exists(ruta)
        assert rutas._cargar_datos_importacion() == {
            "carrera": "Test",
            "materias": [],
        }
        assert "datosImportacion" not in rutas.session

        rutas._borrar_datos_importacion()
        assert not os.path.exists(ruta)


def test_rechaza_tipo_uso_fuera_de_lista_blanca(
    client, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    carrera = carrera_materia_periodo["carrera"]
    periodo = carrera_materia_periodo["periodo"]

    response = client.post(
        "/asignaciones/nueva",
        data={
            "id_aula": str(aula.id_aula),
            "tipo_uso": "inventado",
            "materia_codigo": "MAT01",
            "docente_responsable": "Docente",
            "dia_semana": "1",
            "hora_inicio": "10:00",
            "hora_fin": "12:00",
            "fecha_inicio": "2025-08-04",
            "fecha_fin": "2025-11-28",
            "cantidad_asistentes": "20",
            "idCarrera": str(carrera.idCarrera),
            "idPeriodo": str(periodo.idPeriodo),
        },
    )

    assert response.status_code == 200
    assert Asignacion.query.count() == 0
    assert "tipo de uso" in response.get_data(as_text=True)


def test_post_sin_csrf_es_rechazado(app):
    app.config["TESTING"] = False
    try:
        client = app.test_client()

        response = client.post(
            "/equipamientos/nuevo", data={"nombre": "Sin token"}
        )
        assert response.status_code == 400

        with client.session_transaction() as sesion:
            sesion["_csrf_token"] = "token-valido"

        response = client.post(
            "/equipamientos/nuevo",
            data={"nombre": "Con token", "_csrf_token": "token-valido"},
        )
        assert response.status_code == 302
    finally:
        app.config["TESTING"] = True


def test_diagnostico_detecta_inconsistencias(
    client, seed_data, carrera_materia_periodo, aula_con_equipamiento
):
    materia = carrera_materia_periodo["materia"]
    materia.color = "hsl(120, 50%, 50%)"
    db.session.commit()

    periodo = carrera_materia_periodo["periodo"]
    asignacion = Asignacion(
        id_aula=None,
        tipo_uso="grado",
        materia_codigo="SINPERIODO",
        dia_semana=1,
        hora_inicio="10:00",
        hora_fin="12:00",
        fecha_inicio=date(2025, 8, 4),
        fecha_fin=date(2025, 11, 28),
        cantidad_asistentes=20,
        virtualizada=False,
        idPeriodo=periodo.idPeriodo,
    )
    db.session.add(asignacion)
    db.session.commit()

    response = client.get("/diagnostico")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Presencial sin aula" in html
    assert "Asignaciones sin materia" in html
    assert "SINPERIODO" in html
    assert materia.codigoSiu in html


def test_diagnostico_excluye_eventos_sin_materia(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]
    evento = Asignacion(
        id_aula=aula.id_aula,
        tipo_uso="evento",
        evento_codigo="EVENTOSINMATERIA",
        dia_semana=1,
        hora_inicio="10:00",
        hora_fin="12:00",
        fecha_inicio=date(2025, 8, 4),
        fecha_fin=date(2025, 8, 4),
        cantidad_asistentes=10,
        virtualizada=False,
        idPeriodo=periodo.idPeriodo,
        modalidad="presencial",
    )
    db.session.add(evento)
    db.session.commit()

    html = client.get("/diagnostico").get_data(as_text=True)

    assert "<h2>Asignaciones sin materia</h2>" not in html
    assert "EVENTOSINMATERIA" not in html


def test_diagnostico_lista_materias_sin_asignaciones(
    client, seed_data, carrera_materia_periodo
):
    carrera = carrera_materia_periodo["carrera"]
    materia = Materia(
        codigoSiu="SIN101",
        nombre="Materia Sin Asignaciones",
        idCarrera=carrera.idCarrera,
        modalidad="virtual",
    )
    db.session.add(materia)
    db.session.commit()

    html = client.get("/diagnostico").get_data(as_text=True)

    assert "Materias sin asignaciones" in html
    assert "SIN101" in html


def test_crear_respaldo_de_base(app, monkeypatch, tmp_path):
    from data import respaldos as servicio_respaldos
    from modulos.admin import respaldos

    monkeypatch.setattr(
        servicio_respaldos, "get_data_path", lambda: str(tmp_path)
    )
    origen = os.path.join(str(tmp_path), "origen.db")
    conexion = sqlite3.connect(origen)
    conexion.execute("CREATE TABLE datos (valor TEXT)")
    conexion.execute("INSERT INTO datos (valor) VALUES ('ok')")
    conexion.commit()
    conexion.close()

    anterior = app.config["SQLALCHEMY_DATABASE_URI"]
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{origen}"
    try:
        destino = respaldos._crear_respaldo("test")
    finally:
        app.config["SQLALCHEMY_DATABASE_URI"] = anterior

    assert destino is not None
    assert os.path.exists(destino)
    assert "backups" in destino


def test_advertir_duplicados_sin_datos(app, capsys):
    from app import _advertir_duplicados

    _advertir_duplicados()
    assert "[WARN]" not in capsys.readouterr().out


def test_paginacion_de_asignaciones(
    client, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]

    for indice in range(3):
        db.session.add(
            Asignacion(
                id_aula=aula.id_aula,
                tipo_uso="grado",
                materia_codigo=f"PAG{indice}",
                dia_semana=1,
                hora_inicio=f"0{8 + indice}:00",
                hora_fin=f"0{9 + indice}:00",
                fecha_inicio=date(2025, 8, 4),
                fecha_fin=date(2025, 11, 28),
                cantidad_asistentes=20,
                idPeriodo=periodo.idPeriodo,
            )
        )
    db.session.commit()

    response = client.get("/asignaciones?per_page=2&page=2")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Página 2 de 2" in html


def test_paginacion_de_docentes(client, seed_data):
    for indice in range(3):
        db.session.add(Docente(nombre=f"Docente paginado {indice}"))
    db.session.commit()

    response = client.get("/docentes?per_page=2&page=2")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Página 2 de 2" in html


def test_importacion_real_end_to_end(client, monkeypatch, tmp_path):
    from openpyxl import Workbook

    from modulos.programacion import importacion as rutas

    monkeypatch.setattr(rutas, "get_data_path", lambda: str(tmp_path))

    workbook = Workbook()
    hoja = workbook.active
    hoja["A1"] = "Programación académica"
    hoja["A2"] = "Ingeniería de Prueba"
    hoja["A4"] = "1er cuatrimestre 2026"

    headers = [
        "Código",
        "Materia",
        "Régimen",
        "Comisión",
        "Día",
        "Lugar",
        "Aula",
        "Horario",
        "Cupo",
        "Docente",
        "Auxiliar",
        "Promociona",
    ]
    for columna, valor in enumerate(headers, 1):
        hoja.cell(row=5, column=columna, value=valor)

    fila = [
        "TST101",
        "Materia de Prueba",
        "cuatrimestral",
        "Teórico",
        "Lunes",
        "Anasagasti",
        "A101",
        "10:00 a 12:00",
        30,
        "Pérez, Juan",
        "",
        "NO",
    ]
    for columna, valor in enumerate(fila, 1):
        hoja.cell(row=6, column=columna, value=valor)

    ruta = os.path.join(str(tmp_path), "importacion.xlsx")
    workbook.save(ruta)

    with open(ruta, "rb") as archivo:
        response = client.post(
            "/importar",
            data={"archivo": (archivo, "importacion.xlsx")},
            content_type="multipart/form-data",
        )
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'name="idCarrera" required' not in html

    response = client.post("/importar/confirmar")
    assert response.status_code == 302
    assert Carrera.query.filter_by(nombre="Ingeniería de Prueba").first()
    assert Materia.query.filter_by(codigoSiu="TST101").first()
    assert Asignacion.query.filter_by(materia_codigo="TST101").first()


def test_importacion_sin_carrera_usa_sin_asignar(client, monkeypatch, tmp_path):
    from openpyxl import Workbook

    from modulos.programacion import importacion as rutas

    monkeypatch.setattr(rutas, "get_data_path", lambda: str(tmp_path))

    workbook = Workbook()
    hoja = workbook.active
    hoja["A1"] = "Programación académica"
    hoja["A4"] = "1er cuatrimestre 2026"

    headers = [
        "Código",
        "Materia",
        "Régimen",
        "Comisión",
        "Día",
        "Lugar",
        "Aula",
        "Horario",
        "Cupo",
        "Docente",
        "Auxiliar",
        "Promociona",
    ]
    for columna, valor in enumerate(headers, 1):
        hoja.cell(row=5, column=columna, value=valor)

    fila = [
        "TST202",
        "Materia Sin Carrera",
        "cuatrimestral",
        "Teórico",
        "Martes",
        "Anasagasti",
        "A102",
        "10:00 a 12:00",
        25,
        "Gómez, Ana",
        "",
        "NO",
    ]
    for columna, valor in enumerate(fila, 1):
        hoja.cell(row=6, column=columna, value=valor)

    ruta = os.path.join(str(tmp_path), "sin_carrera.xlsx")
    workbook.save(ruta)

    with open(ruta, "rb") as archivo:
        response = client.post(
            "/importar",
            data={"archivo": (archivo, "sin_carrera.xlsx")},
            content_type="multipart/form-data",
        )
    assert response.status_code == 200
    assert "Sin carrera / Sin asignar" in response.get_data(as_text=True)

    response = client.post("/importar/confirmar", data={"idCarrera": "sin"})
    assert response.status_code == 302

    carrera = Carrera.query.filter_by(codigo="SIN").one()
    materia = Materia.query.filter_by(codigoSiu="TST202").one()
    assert materia.idCarrera == carrera.idCarrera


def test_reporte_por_locacion_incluye_hoja_virtuales(
    tmp_path, asignacion_ejemplo, carrera_materia_periodo, aula_con_equipamiento
):
    from openpyxl import load_workbook

    periodo = carrera_materia_periodo["periodo"]
    locacion = aula_con_equipamiento["locacion"]

    virtual = Asignacion(
        id_aula=None,
        tipo_uso="grado",
        materia_codigo="VIR101",
        dia_semana=2,
        hora_inicio="14:00",
        hora_fin="16:00",
        fecha_inicio=date(2025, 8, 4),
        fecha_fin=date(2025, 11, 28),
        cantidad_asistentes=20,
        virtualizada=True,
        idPeriodo=periodo.idPeriodo,
    )
    db.session.add(virtual)
    db.session.commit()

    resultado = generar_reporte_completo(
        periodo.idPeriodo, [locacion.id_locacion], str(tmp_path)
    )

    assert resultado is not None
    assert resultado["totalFilas"] == 2

    libro = load_workbook(resultado["rutaArchivo"])
    assert "Virtuales" in libro.sheetnames


def test_pagina_backups_muestra_listado(client, monkeypatch, tmp_path):

    from data import respaldos as servicio_respaldos

    monkeypatch.setattr(
        servicio_respaldos, "get_data_path", lambda: str(tmp_path)
    )
    response = client.get("/backups")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Respaldos de la base" in html


def test_restaurar_respaldo(app, monkeypatch, tmp_path):
    from data import respaldos as servicio_respaldos
    from modulos.admin import respaldos

    monkeypatch.setattr(
        servicio_respaldos, "get_data_path", lambda: str(tmp_path)
    )
    directorio = os.path.join(str(tmp_path), "backups")
    os.makedirs(directorio)

    live = os.path.join(str(tmp_path), "live.db")
    conexion = sqlite3.connect(live)
    conexion.execute("CREATE TABLE datos (valor TEXT)")
    conexion.execute("INSERT INTO datos (valor) VALUES ('actual')")
    conexion.commit()
    conexion.close()

    respaldo = os.path.join(directorio, "backup_test.db")
    conexion = sqlite3.connect(respaldo)
    conexion.execute("CREATE TABLE datos (valor TEXT)")
    conexion.execute("INSERT INTO datos (valor) VALUES ('restaurado')")
    conexion.commit()
    conexion.close()

    anterior = app.config["SQLALCHEMY_DATABASE_URI"]
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{live}"
    try:
        ok, mensaje = respaldos._restaurar_respaldo("backup_test.db")
        lista = respaldos._listar_respaldos()
    finally:
        app.config["SQLALCHEMY_DATABASE_URI"] = anterior

    conexion = sqlite3.connect(live)
    valor = conexion.execute("SELECT valor FROM datos").fetchone()[0]
    conexion.close()

    assert ok is True
    assert "restaurado" in mensaje
    assert valor == "restaurado"
    assert any("antes_de_restaurar" in respaldo["nombre"] for respaldo in lista)
    assert AuditoriaBackup.query.filter_by(accion="restaurar").count() == 1


def test_restaurar_aborta_si_falla_respaldo_previo(app, monkeypatch, tmp_path):
    from data import respaldos as servicio_respaldos
    from modulos.admin import respaldos

    monkeypatch.setattr(
        servicio_respaldos, "get_data_path", lambda: str(tmp_path)
    )
    directorio = os.path.join(str(tmp_path), "backups")
    os.makedirs(directorio)

    live = os.path.join(str(tmp_path), "live.db")
    conexion = sqlite3.connect(live)
    conexion.execute("CREATE TABLE datos (valor TEXT)")
    conexion.execute("INSERT INTO datos (valor) VALUES ('actual')")
    conexion.commit()
    conexion.close()

    respaldo = os.path.join(directorio, "backup_test.db")
    conexion = sqlite3.connect(respaldo)
    conexion.execute("CREATE TABLE datos (valor TEXT)")
    conexion.execute("INSERT INTO datos (valor) VALUES ('restaurado')")
    conexion.commit()
    conexion.close()

    monkeypatch.setattr(
        respaldos, "_crear_respaldo", lambda *args, **kwargs: None
    )

    anterior = app.config["SQLALCHEMY_DATABASE_URI"]
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{live}"
    try:
        ok, mensaje = respaldos._restaurar_respaldo("backup_test.db")
    finally:
        app.config["SQLALCHEMY_DATABASE_URI"] = anterior

    conexion = sqlite3.connect(live)
    valor = conexion.execute("SELECT valor FROM datos").fetchone()[0]
    conexion.close()

    assert ok is False
    assert "canceló" in mensaje
    assert valor == "actual"


def test_restaurar_rechaza_respaldo_corrupto(app, monkeypatch, tmp_path):
    from data import respaldos as servicio_respaldos
    from modulos.admin import respaldos

    monkeypatch.setattr(
        servicio_respaldos, "get_data_path", lambda: str(tmp_path)
    )
    directorio = os.path.join(str(tmp_path), "backups")
    os.makedirs(directorio)

    live = os.path.join(str(tmp_path), "live.db")
    conexion = sqlite3.connect(live)
    conexion.execute("CREATE TABLE datos (valor TEXT)")
    conexion.execute("INSERT INTO datos (valor) VALUES ('actual')")
    conexion.commit()
    conexion.close()

    respaldo = os.path.join(directorio, "backup_roto.db")
    with open(respaldo, "wb") as archivo:
        archivo.write(b"esto no es una base sqlite")

    anterior = app.config["SQLALCHEMY_DATABASE_URI"]
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{live}"
    try:
        ok, mensaje = respaldos._restaurar_respaldo("backup_roto.db")
    finally:
        app.config["SQLALCHEMY_DATABASE_URI"] = anterior

    assert ok is False
    assert "dañado" in mensaje


def test_restaurar_aborta_si_la_base_esta_bloqueada(app, monkeypatch, tmp_path):
    from data import respaldos as servicio_respaldos
    from modulos.admin import respaldos

    monkeypatch.setattr(
        servicio_respaldos, "get_data_path", lambda: str(tmp_path)
    )
    directorio = os.path.join(str(tmp_path), "backups")
    os.makedirs(directorio)

    live = os.path.join(str(tmp_path), "live.db")
    conexion = sqlite3.connect(live)
    conexion.execute("CREATE TABLE datos (valor TEXT)")
    conexion.execute("INSERT INTO datos (valor) VALUES ('actual')")
    conexion.commit()
    conexion.close()

    respaldo = os.path.join(directorio, "backup_test.db")
    conexion = sqlite3.connect(respaldo)
    conexion.execute("CREATE TABLE datos (valor TEXT)")
    conexion.execute("INSERT INTO datos (valor) VALUES ('restaurado')")
    conexion.commit()
    conexion.close()

    bloqueo = sqlite3.connect(live, timeout=0)
    bloqueo.execute("BEGIN EXCLUSIVE")
    bloqueo.execute("INSERT INTO datos (valor) VALUES ('bloqueo')")

    anterior = app.config["SQLALCHEMY_DATABASE_URI"]
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{live}"
    try:
        ok, mensaje = respaldos._restaurar_respaldo("backup_test.db")
    finally:
        app.config["SQLALCHEMY_DATABASE_URI"] = anterior
        bloqueo.rollback()
        bloqueo.close()

    conexion = sqlite3.connect(live)
    valor = conexion.execute("SELECT valor FROM datos").fetchone()[0]
    conexion.close()

    assert ok is False
    assert "canceló" in mensaje
    assert valor == "actual"


def test_cache_de_conflictos_se_invalida(
    app, asignacion_ejemplo, carrera_materia_periodo, aula_con_equipamiento
):
    from modulos.admin.panel import (
        CACHE_CONFLICTOS,
        _invalidar_cache_conflictos,
        _total_conflictos_cacheado,
    )

    CACHE_CONFLICTOS["total"] = None
    CACHE_CONFLICTOS["expira"] = 0
    assert _total_conflictos_cacheado() == 0

    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]
    db.session.add(
        Asignacion(
            id_aula=aula.id_aula,
            tipo_uso="grado",
            materia_codigo="CACHE01",
            dia_semana=1,
            hora_inicio="11:00",
            hora_fin="13:00",
            fecha_inicio=date(2025, 8, 4),
            fecha_fin=date(2025, 11, 28),
            cantidad_asistentes=20,
            idPeriodo=periodo.idPeriodo,
        )
    )
    db.session.commit()

    assert _total_conflictos_cacheado() == 0

    _invalidar_cache_conflictos()
    assert _total_conflictos_cacheado() == 1
    _invalidar_cache_conflictos()


def test_importar_preview_detecta_conflictos(
    client, monkeypatch, tmp_path, asignacion_ejemplo, carrera_materia_periodo
):
    from modulos.programacion import importacion as rutas

    monkeypatch.setattr(rutas, "get_data_path", lambda: str(tmp_path))
    monkeypatch.setattr(
        rutas,
        "parsear_excel",
        lambda ruta: {
            "carrera": carrera_materia_periodo["carrera"].nombre,
            "periodo": {
                "nombre": carrera_materia_periodo["periodo"].nombre,
                "anio": carrera_materia_periodo["periodo"].anio,
                "cuatrimestre": carrera_materia_periodo["periodo"].cuatrimestre,
            },
            "materias": [
                {
                    "codigoSiu": "CON101",
                    "nombre": "Materia Conflictiva",
                    "regimen": "cuatrimestral",
                    "anioPlan": 1,
                    "comisiones": [
                        {
                            "tipo": "Teórico",
                            "dia": 1,
                            "locacion": "Anasagasti",
                            "aula": "B103",
                            "horaInicio": "10:00",
                            "horaFin": "12:00",
                            "cupo": 20,
                            "docente": "",
                            "auxiliar": "",
                            "promociona": "NO",
                            "esVirtual": False,
                        }
                    ],
                }
            ],
        },
    )

    response = client.post(
        "/importar",
        data={"archivo": (io.BytesIO(b"x"), "conflicto.xlsx")},
        content_type="multipart/form-data",
    )
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Conflictos detectados" in html
    assert "choca" in html
    assert 'id="tabla-comisiones"' in html
    assert 'id="filtro-comisiones"' in html
    assert 'data-materia="Materia Conflictiva"' in html
    assert "comisiones visibles" in html


def test_reporte_completo_agrega_hoja_virtuales(
    tmp_path, asignacion_ejemplo, carrera_materia_periodo, aula_con_equipamiento
):
    from openpyxl import load_workbook

    periodo = carrera_materia_periodo["periodo"]
    locacion = aula_con_equipamiento["locacion"]

    virtual = Asignacion(
        id_aula=None,
        tipo_uso="grado",
        materia_codigo="VIRT02",
        dia_semana=2,
        hora_inicio="14:00",
        hora_fin="16:00",
        fecha_inicio=date(2025, 8, 4),
        fecha_fin=date(2025, 11, 28),
        cantidad_asistentes=20,
        virtualizada=True,
        idPeriodo=periodo.idPeriodo,
    )
    db.session.add(virtual)
    db.session.commit()

    resultado = generar_reporte_completo(
        periodo.idPeriodo, [locacion.id_locacion], str(tmp_path)
    )

    assert resultado is not None
    assert "Virtuales" in resultado["hojas"]

    workbook = load_workbook(resultado["rutaArchivo"])
    assert "Virtuales" in workbook.sheetnames


def test_rechaza_capacidad_de_aula_mayor_a_200(client, seed_data):
    locacion = seed_data["locaciones"][0]
    antes = Aula.query.count()

    response = client.post(
        "/aulas/nueva",
        data={
            "nombre": "Aula 201",
            "id_locacion": str(locacion.id_locacion),
            "capacidad": "201",
        },
    )

    assert response.status_code == 200
    assert Aula.query.count() == antes
    assert "capacidad" in response.get_data(as_text=True).lower()


def test_rechaza_cupo_de_asignacion_mayor_a_200(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    carrera = carrera_materia_periodo["carrera"]
    periodo = carrera_materia_periodo["periodo"]
    materia = carrera_materia_periodo["materia"]
    antes = Asignacion.query.count()

    response = client.post(
        "/asignaciones/nueva",
        data={
            "id_aula": str(aula.id_aula),
            "tipo_uso": "grado",
            "materia_codigo": materia.codigoSiu,
            "dia_semana": "1",
            "hora_inicio": "10:00",
            "hora_fin": "12:00",
            "fecha_inicio": "2025-08-04",
            "fecha_fin": "2025-11-28",
            "cantidad_asistentes": "20",
            "cupo": "201",
            "idCarrera": str(carrera.idCarrera),
            "idPeriodo": str(periodo.idPeriodo),
        },
    )

    assert response.status_code == 200
    assert Asignacion.query.count() == antes
    assert "cupo" in response.get_data(as_text=True).lower()


def test_asignacion_guarda_equipamiento_requerido(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    equipamiento = seed_data["equipamientos"][1]
    carrera = carrera_materia_periodo["carrera"]
    periodo = carrera_materia_periodo["periodo"]
    materia = carrera_materia_periodo["materia"]

    response = client.post(
        "/asignaciones/nueva",
        data={
            "id_aula": str(aula.id_aula),
            "tipo_uso": "grado",
            "materia_codigo": materia.codigoSiu,
            "dia_semana": "1",
            "hora_inicio": "10:00",
            "hora_fin": "12:00",
            "fecha_inicio": "2025-08-04",
            "fecha_fin": "2025-11-28",
            "cantidad_asistentes": "20",
            "idCarrera": str(carrera.idCarrera),
            "idPeriodo": str(periodo.idPeriodo),
            "equip_req_id[]": [str(equipamiento.id_equipamiento)],
            "equip_req_cantidad[]": ["2"],
        },
    )

    assert response.status_code == 302
    asignacion = Asignacion.query.filter_by(
        materia_codigo=materia.codigoSiu
    ).one()
    requerimiento = AsignacionEquipamientoRequerido.query.filter_by(
        id_asignacion=asignacion.id_asignacion
    ).one()
    assert requerimiento.cantidad_requerida == 2


def test_no_elimina_equipamiento_requerido_por_asignacion(
    client, asignacion_ejemplo, seed_data
):
    equipamiento = seed_data["equipamientos"][1]
    requerimiento = AsignacionEquipamientoRequerido(
        id_asignacion=asignacion_ejemplo.id_asignacion,
        id_equipamiento=equipamiento.id_equipamiento,
        cantidad_requerida=1,
    )
    db.session.add(requerimiento)
    db.session.commit()

    response = client.post(
        f"/equipamientos/{equipamiento.id_equipamiento}/eliminar",
        follow_redirects=True,
    )

    html = response.get_data(as_text=True)
    assert "requerido por una asignación" in html
    assert (
        db.session.get(Equipamiento, equipamiento.id_equipamiento) is not None
    )


def test_rechaza_cantidad_de_equipamiento_invalida(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    equipamiento = seed_data["equipamientos"][0]
    carrera = carrera_materia_periodo["carrera"]
    periodo = carrera_materia_periodo["periodo"]
    materia = carrera_materia_periodo["materia"]

    response = client.post(
        "/asignaciones/nueva",
        data={
            "id_aula": str(aula.id_aula),
            "tipo_uso": "grado",
            "materia_codigo": materia.codigoSiu,
            "dia_semana": "1",
            "hora_inicio": "10:00",
            "hora_fin": "12:00",
            "fecha_inicio": "2025-08-04",
            "fecha_fin": "2025-11-28",
            "cantidad_asistentes": "20",
            "idCarrera": str(carrera.idCarrera),
            "idPeriodo": str(periodo.idPeriodo),
            "equip_req_id[]": [str(equipamiento.id_equipamiento)],
            "equip_req_cantidad[]": ["0"],
        },
    )

    assert response.status_code == 200
    assert (
        Asignacion.query.filter_by(materia_codigo=materia.codigoSiu).first()
        is None
    )
    assert "cantidad" in response.get_data(as_text=True).lower()


def test_modalidad_virtual_no_bloquea_aula_real(
    client, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    carrera = carrera_materia_periodo["carrera"]
    periodo = carrera_materia_periodo["periodo"]
    materia = carrera_materia_periodo["materia"]

    db.session.add(
        Asignacion(
            id_aula=aula.id_aula,
            tipo_uso="grado",
            materia_codigo="FIS01",
            dia_semana=1,
            hora_inicio="10:00",
            hora_fin="12:00",
            fecha_inicio=date(2025, 8, 4),
            fecha_fin=date(2025, 11, 28),
            cantidad_asistentes=20,
            idPeriodo=periodo.idPeriodo,
        )
    )
    db.session.commit()

    response = client.post(
        "/asignaciones/nueva",
        data={
            "id_aula": str(aula.id_aula),
            "tipo_uso": "grado",
            "modalidad": "virtual",
            "materia_codigo": materia.codigoSiu,
            "dia_semana": "1",
            "hora_inicio": "10:00",
            "hora_fin": "12:00",
            "fecha_inicio": "2025-08-04",
            "fecha_fin": "2025-11-28",
            "cantidad_asistentes": "20",
            "cupo": "35",
            "auxiliar": "Auxiliar Test",
            "promociona": "SI",
            "nota": "7",
            "idCarrera": str(carrera.idCarrera),
            "idPeriodo": str(periodo.idPeriodo),
        },
    )

    assert response.status_code == 302
    virtual = Asignacion.query.filter_by(materia_codigo=materia.codigoSiu).one()
    assert virtual.virtualizada is True
    assert virtual.modalidad == "virtual"
    assert virtual.cupo == 35
    assert virtual.auxiliar == "Auxiliar Test"
    assert virtual.promociona == "SI"
    assert virtual.nota == "7"


def test_aula_combinada_bloquea_sus_componentes(
    app, seed_data, carrera_materia_periodo
):
    locacion = seed_data["locaciones"][0]
    periodo = carrera_materia_periodo["periodo"]
    aula_a = Aula(
        nombre="202-A", id_locacion=locacion.id_locacion, capacidad=20
    )
    aula_b = Aula(
        nombre="202-B", id_locacion=locacion.id_locacion, capacidad=20
    )
    combinada = Aula(
        nombre="202",
        id_locacion=locacion.id_locacion,
        capacidad=40,
        abrible=True,
    )
    db.session.add_all([aula_a, aula_b, combinada])
    db.session.flush()
    combinada.id_aula_adyacente = aula_a.id_aula
    combinada.id_aula_adyacente2 = aula_b.id_aula
    db.session.commit()

    db.session.add(
        Asignacion(
            id_aula=aula_a.id_aula,
            tipo_uso="grado",
            materia_codigo="COMB01",
            dia_semana=1,
            hora_inicio="10:00",
            hora_fin="12:00",
            fecha_inicio=date(2025, 8, 4),
            fecha_fin=date(2025, 11, 28),
            cantidad_asistentes=15,
            idPeriodo=periodo.idPeriodo,
        )
    )
    db.session.commit()

    assert (
        verificar_disponibilidad(combinada.id_aula, 1, "10:00", "12:00")["ok"]
        is False
    )
    assert (
        verificar_disponibilidad(aula_b.id_aula, 1, "10:00", "12:00")["ok"]
        is True
    )


def test_asignacion_virtual_no_ocupa_disponibilidad(
    app, seed_data, carrera_materia_periodo
):
    locacion = seed_data["locaciones"][0]
    periodo = carrera_materia_periodo["periodo"]
    real = Aula(nombre="Real 1", id_locacion=locacion.id_locacion, capacidad=30)
    db.session.add(real)
    db.session.flush()

    db.session.add(
        Asignacion(
            id_aula=real.id_aula,
            tipo_uso="grado",
            materia_codigo="VIRT03",
            dia_semana=1,
            hora_inicio="10:00",
            hora_fin="12:00",
            fecha_inicio=date(2025, 8, 4),
            fecha_fin=date(2025, 11, 28),
            cantidad_asistentes=20,
            virtualizada=True,
            idPeriodo=periodo.idPeriodo,
        )
    )
    db.session.commit()

    assert (
        verificar_disponibilidad(real.id_aula, 1, "10:00", "12:00")["ok"]
        is True
    )


def test_alembic_migra_una_base_existente(tmp_path):
    from alembic import command
    from alembic.config import Config

    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ruta_db = os.path.join(str(tmp_path), "existente.db")

    config = Config(os.path.join(raiz, "alembic.ini"))
    config.set_main_option(
        "script_location", os.path.join(raiz, "data", "migrations")
    )
    config.set_main_option("sqlalchemy.url", f"sqlite:///{ruta_db}")

    command.upgrade(config, "340218fe79b2")

    conexion = sqlite3.connect(ruta_db)
    conexion.execute(
        "INSERT INTO locacion (nombre, direccion) VALUES ('Legacy', 'Calle 1')"
    )
    conexion.commit()
    conexion.close()

    command.upgrade(config, "head")

    conexion = sqlite3.connect(ruta_db)
    columnas = [
        columna[1]
        for columna in conexion.execute("PRAGMA table_info(asignacion)")
    ]
    tablas = [
        fila[0]
        for fila in conexion.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    ]
    locaciones = conexion.execute("SELECT COUNT(*) FROM locacion").fetchone()[0]
    conexion.close()

    assert "id_docente" in columnas
    assert "usuario" not in tablas
    assert "auditoria_backup" in tablas
    assert locaciones == 1


def test_alembic_crea_esquema_en_base_nueva(tmp_path):
    from alembic import command
    from alembic.config import Config

    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ruta_db = os.path.join(str(tmp_path), "nueva.db")

    config = Config(os.path.join(raiz, "alembic.ini"))
    config.set_main_option(
        "script_location", os.path.join(raiz, "data", "migrations")
    )
    config.set_main_option("sqlalchemy.url", f"sqlite:///{ruta_db}")

    command.upgrade(config, "head")

    conexion = sqlite3.connect(ruta_db)
    columnas = [
        columna[1]
        for columna in conexion.execute("PRAGMA table_info(asignacion)")
    ]
    versiones = conexion.execute(
        "SELECT version_num FROM alembic_version"
    ).fetchall()
    conexion.close()

    assert "id_docente" in columnas
    assert versiones


def test_restaurar_respaldo_con_wal_activo(app, monkeypatch, tmp_path):
    from data import respaldos as servicio_respaldos
    from modulos.admin import respaldos

    monkeypatch.setattr(
        servicio_respaldos, "get_data_path", lambda: str(tmp_path)
    )
    live = os.path.join(str(tmp_path), "live.db")

    conexion = sqlite3.connect(live)
    conexion.execute("PRAGMA journal_mode=WAL")
    conexion.execute("CREATE TABLE datos (valor TEXT)")
    conexion.execute("INSERT INTO datos (valor) VALUES ('antes')")
    conexion.commit()
    conexion.close()

    anterior = app.config["SQLALCHEMY_DATABASE_URI"]
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{live}"
    try:
        respaldo = respaldos._crear_respaldo("test_wal")
        assert respaldo is not None

        conexion = sqlite3.connect(live)
        conexion.execute("PRAGMA journal_mode=WAL")
        conexion.execute("INSERT INTO datos (valor) VALUES ('despues')")
        conexion.commit()
        conexion.close()

        ok, mensaje = respaldos._restaurar_respaldo(os.path.basename(respaldo))
        assert respaldos._verificar_base_sqlite(live) is True
    finally:
        app.config["SQLALCHEMY_DATABASE_URI"] = anterior

    conexion = sqlite3.connect(live)
    valores = [fila[0] for fila in conexion.execute("SELECT valor FROM datos")]
    integridad = conexion.execute("PRAGMA integrity_check").fetchone()[0]
    conexion.close()

    assert ok is True
    assert "restaurado" in mensaje
    assert valores == ["antes"]
    assert integridad == "ok"
