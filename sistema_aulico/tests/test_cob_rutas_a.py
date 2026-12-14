import os
import sqlite3
import types
from datetime import date

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from core.constantes import RESPALDOS_A_CONSERVAR
from data.modelos import (
    Asignacion,
    AuditoriaBackup,
    Aula,
    Equipamiento,
    HorarioLocacion,
    Locacion,
    db,
)
from modulos.admin import respaldos
from modulos.espacios import aulas
from modulos.programacion import diagnostico


def _crear_db(ruta, valor="actual"):
    conexion = sqlite3.connect(str(ruta))
    conexion.execute("CREATE TABLE datos (valor TEXT)")
    conexion.execute("INSERT INTO datos (valor) VALUES (?)", (valor,))
    conexion.commit()
    conexion.close()


def _crear_respaldo_en(directorio, nombre, valor="respaldo"):
    os.makedirs(directorio, exist_ok=True)
    ruta = os.path.join(directorio, nombre)
    _crear_db(ruta, valor)
    return ruta


def _crear_aula(nombre, locacion, capacidad=30):
    aula = Aula(
        nombre=nombre,
        id_locacion=locacion.id_locacion,
        capacidad=capacidad,
    )
    db.session.add(aula)
    db.session.commit()
    return aula


def _crear_asignacion(
    periodo,
    aula,
    codigo="X1001",
    dia=1,
    inicio="10:00",
    fin="12:00",
    asistentes=30,
    virtualizada=False,
    modalidad="presencial",
):
    asignacion = Asignacion(
        id_aula=aula.id_aula if aula else None,
        tipo_uso="grado",
        materia_codigo=codigo,
        docente_responsable="Docente",
        dia_semana=dia,
        hora_inicio=inicio,
        hora_fin=fin,
        fecha_inicio=date(2025, 8, 4),
        fecha_fin=date(2025, 11, 28),
        cantidad_asistentes=asistentes,
        idPeriodo=periodo.idPeriodo,
        virtualizada=virtualizada,
        modalidad=modalidad,
    )
    db.session.add(asignacion)
    db.session.commit()
    return asignacion


def _recrear_horario_sin_unique():
    db.session.execute(text("DROP TABLE horario_locacion"))
    db.session.execute(text("""
        CREATE TABLE horario_locacion (
            id_horario INTEGER PRIMARY KEY AUTOINCREMENT,
            id_locacion INTEGER NOT NULL,
            dia_semana INTEGER NOT NULL,
            hora_apertura VARCHAR(5) NOT NULL,
            hora_cierre VARCHAR(5) NOT NULL
        )
    """))
    db.session.commit()


def _recrear_aula_sin_unique():
    db.session.execute(text("DROP TABLE aula"))
    db.session.execute(text("""
        CREATE TABLE aula (
            id_aula INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre VARCHAR(100) NOT NULL,
            id_locacion INTEGER NOT NULL,
            capacidad INTEGER NOT NULL,
            abrible BOOLEAN,
            id_aula_adyacente INTEGER,
            id_aula_adyacente_2 INTEGER,
            esPosgrado BOOLEAN
        )
    """))
    db.session.commit()


def _locacion_con_horarios_duplicados(dia=1):
    _recrear_horario_sin_unique()
    locacion = Locacion(nombre="Locacion Duplicada", direccion="Calle 1")
    db.session.add(locacion)
    db.session.commit()
    db.session.add_all(
        [
            HorarioLocacion(
                id_locacion=locacion.id_locacion,
                dia_semana=dia,
                hora_apertura="08:00",
                hora_cierre="12:00",
            ),
            HorarioLocacion(
                id_locacion=locacion.id_locacion,
                dia_semana=dia,
                hora_apertura="10:00",
                hora_cierre="18:00",
            ),
        ]
    )
    db.session.commit()
    return locacion


def _aulas_duplicadas(nombre="B103"):
    _recrear_aula_sin_unique()
    locacion = Locacion(nombre="Locacion Aulas", direccion="Calle 2")
    db.session.add(locacion)
    db.session.commit()
    primera = Aula(
        nombre=nombre, id_locacion=locacion.id_locacion, capacidad=30
    )
    segunda = Aula(
        nombre=nombre, id_locacion=locacion.id_locacion, capacidad=20
    )
    db.session.add_all([primera, segunda])
    db.session.commit()
    return locacion, primera, segunda


def _forzar_commit_fallido(monkeypatch, modulo):
    def lanzar():
        raise IntegrityError("INSERT", {}, Exception("duplicado"))

    monkeypatch.setattr(modulo.db.session, "commit", lanzar)


def test_aulas_filtra_por_capacidad_minima(
    client, seed_data, aula_con_equipamiento
):
    response = client.get("/aulas?capacidad_min=10")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "B103" in html


def test_nueva_aula_con_cantidad_no_numerica(client, seed_data):
    locacion = seed_data["locaciones"][0]
    equipamiento = seed_data["equipamientos"][0]

    response = client.post(
        "/aulas/nueva",
        data={
            "nombre": "C201",
            "id_locacion": str(locacion.id_locacion),
            "capacidad": "30",
            "equip_id[]": [str(equipamiento.id_equipamiento)],
            "equip_cantidad[]": ["abc"],
        },
    )

    assert response.status_code == 200
    assert Aula.query.filter_by(nombre="C201").first() is None


def test_nueva_aula_con_integrity_error(client, seed_data, monkeypatch):
    locacion = seed_data["locaciones"][0]
    _forzar_commit_fallido(monkeypatch, aulas)

    response = client.post(
        "/aulas/nueva",
        data={
            "nombre": "C202",
            "id_locacion": str(locacion.id_locacion),
            "capacidad": "30",
        },
    )

    assert response.status_code == 200
    assert "Ya existe un aula" in response.get_data(as_text=True)


def test_editar_aula_con_equipamiento_repetido(
    client, seed_data, aula_con_equipamiento
):
    aula = aula_con_equipamiento["aula"]
    locacion = aula_con_equipamiento["locacion"]
    equipamiento = seed_data["equipamientos"][0]

    response = client.post(
        f"/aulas/{aula.id_aula}/editar",
        data={
            "nombre": aula.nombre,
            "id_locacion": str(locacion.id_locacion),
            "capacidad": "40",
            "equip_id[]": [
                str(equipamiento.id_equipamiento),
                str(equipamiento.id_equipamiento),
            ],
            "equip_cantidad[]": ["1", "1"],
        },
    )

    assert response.status_code == 200
    assert "Equipamiento inválido" in response.get_data(as_text=True)


def test_editar_aula_con_integrity_error(
    client, aula_con_equipamiento, monkeypatch
):
    aula = aula_con_equipamiento["aula"]
    locacion = aula_con_equipamiento["locacion"]
    _forzar_commit_fallido(monkeypatch, aulas)

    response = client.post(
        f"/aulas/{aula.id_aula}/editar",
        data={
            "nombre": "B103 editada",
            "id_locacion": str(locacion.id_locacion),
            "capacidad": "40",
        },
    )

    assert response.status_code == 302


def test_estados_aulas_con_filtro_y_virtuales(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    locacion = aula_con_equipamiento["locacion"]
    periodo = carrera_materia_periodo["periodo"]
    aula = aula_con_equipamiento["aula"]
    aulaVirtual = _crear_aula("B104", locacion)
    _crear_aula("B105", locacion)
    _crear_asignacion(periodo, aula, codigo="ACTIVA")
    _crear_asignacion(periodo, aulaVirtual, codigo="VIRT", virtualizada=True)
    _crear_asignacion(periodo, None, codigo="SIN", virtualizada=True)

    response = client.get(
        f"/aulas/estados?periodo={periodo.idPeriodo}"
        f"&locacion={locacion.id_locacion}"
    )

    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Ocupada" in html
    assert "Disponible" in html
    assert "No asignada" in html


def test_nuevo_equipamiento_duplicado(client, seed_data):
    response = client.post(
        "/equipamientos/nuevo",
        data={"nombre": "Proyector"},
        follow_redirects=True,
    )

    assert "Ya existe ese equipamiento." in response.get_data(as_text=True)


def test_eliminar_equipamiento_sin_uso(client, seed_data):
    equipamiento = Equipamiento(nombre="Temporal")
    db.session.add(equipamiento)
    db.session.commit()
    id_equipamiento = equipamiento.id_equipamiento

    response = client.post(
        f"/equipamientos/{id_equipamiento}/eliminar",
        follow_redirects=True,
    )

    assert "Equipamiento eliminado." in response.get_data(as_text=True)
    assert db.session.get(Equipamiento, id_equipamiento) is None


def test_nueva_locacion_omite_horario_incompleto(client, seed_data):
    response = client.post(
        "/locaciones/nueva",
        data={
            "nombre": "Locacion Con Hueco",
            "direccion": "Calle 3",
            "dia_semana[]": ["1", ""],
            "hora_apertura[]": ["08:00", ""],
            "hora_cierre[]": ["22:00", ""],
        },
    )

    creada = Locacion.query.filter_by(nombre="Locacion Con Hueco").first()
    assert response.status_code == 302
    assert creada is not None
    assert len(creada.horarios) == 1


def test_nueva_locacion_duplicada(client, seed_data):
    locacion = seed_data["locaciones"][0]

    response = client.post(
        "/locaciones/nueva",
        data={
            "nombre": locacion.nombre,
            "direccion": "Otra direccion",
            "dia_semana[]": ["1"],
            "hora_apertura[]": ["08:00"],
            "hora_cierre[]": ["22:00"],
        },
        follow_redirects=True,
    )

    assert "Ya existe una locación" in response.get_data(as_text=True)
    assert Locacion.query.filter_by(nombre=locacion.nombre).count() == 1


def test_nueva_locacion_rechaza_nombre_similar_con_tilde(client, seed_data):
    response = client.post(
        "/locaciones/nueva",
        data={
            "nombre": "tacuari",
            "direccion": "Otra direccion",
            "dia_semana[]": ["1"],
            "hora_apertura[]": ["08:00"],
            "hora_cierre[]": ["22:00"],
        },
        follow_redirects=True,
    )

    assert "Ya existe una locación" in response.get_data(as_text=True)
    assert Locacion.query.filter_by(nombre="tacuari").count() == 0


def test_nueva_locacion_rechaza_nombre_en_mayusculas(client, seed_data):
    response = client.post(
        "/locaciones/nueva",
        data={
            "nombre": "TACUARI",
            "direccion": "Otra direccion",
            "dia_semana[]": ["1"],
            "hora_apertura[]": ["08:00"],
            "hora_cierre[]": ["22:00"],
        },
        follow_redirects=True,
    )

    assert "Ya existe una locación" in response.get_data(as_text=True)
    assert Locacion.query.filter_by(nombre="TACUARI").count() == 0


def test_nueva_locacion_permite_nombre_con_sufijo(client, seed_data):
    response = client.post(
        "/locaciones/nueva",
        data={
            "nombre": "Anasagasti 2",
            "direccion": "Otra direccion",
            "dia_semana[]": ["1"],
            "hora_apertura[]": ["08:00"],
            "hora_cierre[]": ["22:00"],
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert Locacion.query.filter_by(nombre="Anasagasti 2").count() == 1


def test_nueva_locacion_con_integrity_error(client, seed_data, monkeypatch):
    from modulos.espacios import locaciones

    _forzar_commit_fallido(monkeypatch, locaciones)

    response = client.post(
        "/locaciones/nueva",
        data={
            "nombre": "Locacion Rota",
            "direccion": "Calle 4",
            "dia_semana[]": ["1"],
            "hora_apertura[]": ["08:00"],
            "hora_cierre[]": ["22:00"],
        },
    )

    assert response.status_code == 200
    assert "No se pudo crear la locación" in response.get_data(as_text=True)


def test_editar_locacion_con_horario_invalido(client, seed_data):
    locacion = seed_data["locaciones"][0]

    response = client.post(
        f"/locaciones/{locacion.id_locacion}/editar",
        data={
            "nombre": locacion.nombre,
            "direccion": locacion.direccion,
            "dia_semana[]": ["1"],
            "hora_apertura[]": ["18:00"],
            "hora_cierre[]": ["10:00"],
        },
        follow_redirects=True,
    )

    assert "posterior a la apertura" in response.get_data(as_text=True)


def test_editar_locacion_con_integrity_error(client, seed_data, monkeypatch):
    from modulos.espacios import locaciones

    locacion = seed_data["locaciones"][0]
    _forzar_commit_fallido(monkeypatch, locaciones)

    response = client.post(
        f"/locaciones/{locacion.id_locacion}/editar",
        data={
            "nombre": "Anasagasti Cambiada",
            "direccion": "Calle 5",
            "dia_semana[]": ["1"],
            "hora_apertura[]": ["08:00"],
            "hora_cierre[]": ["22:00"],
        },
        follow_redirects=True,
    )

    assert "No se pudo actualizar la locación" in (
        response.get_data(as_text=True)
    )


def test_listar_respaldos_ignora_archivos_invalidos(app, monkeypatch, tmp_path):
    from data import respaldos as servicio_respaldos

    monkeypatch.setattr(
        servicio_respaldos, "get_data_path", lambda: str(tmp_path)
    )
    directorio = os.path.join(str(tmp_path), "backups")
    os.makedirs(directorio)
    with open(os.path.join(directorio, "nota.txt"), "w") as archivo:
        archivo.write("x")
    os.makedirs(os.path.join(directorio, "backup_carpeta.db"))

    assert respaldos._listar_respaldos() == []


def test_auditoria_respaldo_registra_la_accion(app):
    respaldos._registrar_auditoria_backup("crear", "backup_x.db")

    registro = AuditoriaBackup.query.one()
    assert registro.accion == "crear"
    assert registro.archivo == "backup_x.db"


def test_copiar_base_con_destino_invalido(app, tmp_path):
    origen = os.path.join(str(tmp_path), "origen.db")
    _crear_db(origen)
    destino = os.path.join(str(tmp_path), "faltante", "destino.db")

    ok, error = respaldos._copiar_base_sqlite(origen, destino)

    assert ok is False
    assert error


def test_ruta_db_archivo_inexistente(app, monkeypatch, tmp_path):
    ruta = os.path.join(str(tmp_path), "no_existe.db")
    monkeypatch.setitem(
        app.config, "SQLALCHEMY_DATABASE_URI", f"sqlite:///{ruta}"
    )

    assert respaldos._ruta_db_archivo() is None


def test_purgar_respaldos_protege_el_indicado(app, tmp_path):
    directorio = os.path.join(str(tmp_path), "backups")
    os.makedirs(directorio)
    rutas = []
    for indice in range(RESPALDOS_A_CONSERVAR + 2):
        ruta = os.path.join(directorio, f"backup_{indice:02d}.db")
        with open(ruta, "w"):
            pass
        os.utime(ruta, (1000 + indice, 1000 + indice))
        rutas.append(ruta)

    respaldos._purgar_respaldos(directorio, rutas[1])

    assert os.path.exists(rutas[1])
    assert not os.path.exists(rutas[0])
    assert len(respaldos._archivos_respaldo(directorio)) == (
        RESPALDOS_A_CONSERVAR + 1
    )


def test_descartar_respaldo_elimina_archivo(app, tmp_path):
    destino = os.path.join(str(tmp_path), "backup_roto.db")
    with open(destino, "w") as archivo:
        archivo.write("x")

    respaldos._descartar_respaldo(destino, "error")

    assert not os.path.exists(destino)


def test_base_activa_en_memoria(app):
    destino, error = respaldos._base_activa()

    assert destino is None
    assert error


def test_base_activa_sin_archivo(app, monkeypatch, tmp_path):
    ruta = os.path.join(str(tmp_path), "no_existe.db")
    monkeypatch.setitem(
        app.config, "SQLALCHEMY_DATABASE_URI", f"sqlite:///{ruta}"
    )

    destino, error = respaldos._base_activa()

    assert destino is None
    assert error


def test_revertir_restauracion_sin_copia(app, tmp_path):
    destino = os.path.join(str(tmp_path), "live.db")
    _crear_db(destino)
    seguridad = os.path.join(str(tmp_path), "faltante", "seguridad.db")

    mensaje = respaldos._revertir_restauracion(
        "backup_x.db", seguridad, destino
    )

    assert "no se pudo recuperar" in mensaje


def test_revertir_restauracion_recupera(app, tmp_path):
    seguridad = os.path.join(str(tmp_path), "seguridad.db")
    _crear_db(seguridad, "viejo")
    destino = os.path.join(str(tmp_path), "live.db")
    _crear_db(destino)

    mensaje = respaldos._revertir_restauracion(
        "backup_x.db", seguridad, destino
    )

    assert "Se recuperó el estado anterior" in mensaje


def test_restaurar_sin_base_activa(app, monkeypatch, tmp_path):
    from data import respaldos as servicio_respaldos

    monkeypatch.setattr(
        servicio_respaldos, "get_data_path", lambda: str(tmp_path)
    )
    directorio = os.path.join(str(tmp_path), "backups")
    _crear_respaldo_en(directorio, "backup_ok.db")
    monkeypatch.setitem(
        app.config, "SQLALCHEMY_DATABASE_URI", "sqlite:///:memory:"
    )

    ok, mensaje = respaldos._restaurar_respaldo("backup_ok.db")

    assert ok is False
    assert "base activa" in mensaje


def test_restaurar_falla_copia(app, monkeypatch, tmp_path):
    from data import respaldos as servicio_respaldos

    monkeypatch.setattr(
        servicio_respaldos, "get_data_path", lambda: str(tmp_path)
    )
    directorio = os.path.join(str(tmp_path), "backups")
    _crear_respaldo_en(directorio, "backup_ok.db")
    live = os.path.join(str(tmp_path), "live.db")
    _crear_db(live)
    monkeypatch.setitem(
        app.config, "SQLALCHEMY_DATABASE_URI", f"sqlite:///{live}"
    )
    monkeypatch.setattr(
        respaldos,
        "_crear_respaldo",
        lambda *args, **kwargs: os.path.join(str(tmp_path), "seg.db"),
    )
    monkeypatch.setattr(
        respaldos,
        "_copiar_base_sqlite",
        lambda origen, destino: (False, "fallo"),
    )

    ok, mensaje = respaldos._restaurar_respaldo("backup_ok.db")

    assert ok is False
    assert "fallo" in mensaje


def test_restaurar_revierte_copia_danada(app, monkeypatch, tmp_path):
    from data import respaldos as servicio_respaldos

    monkeypatch.setattr(
        servicio_respaldos, "get_data_path", lambda: str(tmp_path)
    )
    directorio = os.path.join(str(tmp_path), "backups")
    _crear_respaldo_en(directorio, "backup_ok.db")
    live = os.path.join(str(tmp_path), "live.db")
    _crear_db(live)
    monkeypatch.setitem(
        app.config, "SQLALCHEMY_DATABASE_URI", f"sqlite:///{live}"
    )
    monkeypatch.setattr(
        respaldos,
        "_crear_respaldo",
        lambda *args, **kwargs: os.path.join(str(tmp_path), "seg.db"),
    )

    def copia_danada(origen, destino):
        with open(destino, "wb") as archivo:
            archivo.write(b"no es sqlite")
        return True, None

    monkeypatch.setattr(respaldos, "_copiar_base_sqlite", copia_danada)

    ok, mensaje = respaldos._restaurar_respaldo("backup_ok.db")

    assert ok is False
    assert "verificación de integridad" in mensaje


def test_restaurar_dispose_del_engine(app, monkeypatch, tmp_path):
    from data import respaldos as servicio_respaldos

    monkeypatch.setattr(
        servicio_respaldos, "get_data_path", lambda: str(tmp_path)
    )
    directorio = os.path.join(str(tmp_path), "backups")
    _crear_respaldo_en(directorio, "backup_ok.db")
    live = os.path.join(str(tmp_path), "live.db")
    _crear_db(live)
    monkeypatch.setitem(
        app.config, "SQLALCHEMY_DATABASE_URI", f"sqlite:///{live}"
    )
    disposiciones = []
    falso_db = types.SimpleNamespace(
        session=db.session,
        engine=types.SimpleNamespace(
            url=types.SimpleNamespace(database=live),
            dispose=lambda: disposiciones.append(True),
        ),
    )
    monkeypatch.setattr(respaldos, "db", falso_db)

    ok, mensaje = respaldos._restaurar_respaldo("backup_ok.db")

    assert ok is True
    assert disposiciones == [True]


def test_reasignar_reporta_conflictos(
    client, asignacion_ejemplo, carrera_materia_periodo
):
    aula = asignacion_ejemplo.aula
    alternativa = _crear_aula("B104", aula.locacion)
    _crear_asignacion(
        carrera_materia_periodo["periodo"], alternativa, codigo="CHOC"
    )

    response = client.post(
        f"/asignaciones/{asignacion_ejemplo.id_asignacion}/reasignar",
        data={"id_aula_nueva": str(alternativa.id_aula)},
        follow_redirects=True,
    )

    assert "ya está ocupada" in response.get_data(as_text=True)


def test_reasignar_muestra_advertencias(client, asignacion_ejemplo):
    aula = asignacion_ejemplo.aula
    alternativa = _crear_aula("B104", aula.locacion, capacidad=5)

    response = client.post(
        f"/asignaciones/{asignacion_ejemplo.id_asignacion}/reasignar",
        data={"id_aula_nueva": str(alternativa.id_aula)},
        follow_redirects=True,
    )

    assert "ADVERTENCIA" in response.get_data(as_text=True)


def test_mover_horario_sin_formato(client, asignacion_ejemplo):
    response = client.post(
        f"/asignaciones/{asignacion_ejemplo.id_asignacion}/mover_horario",
        data={"horario": "sinformato"},
        follow_redirects=True,
    )

    assert "Debes seleccionar un horario alternativo" in (
        response.get_data(as_text=True)
    )


def test_mover_horario_sin_aula(client, carrera_materia_periodo):
    asignacion = _crear_asignacion(
        carrera_materia_periodo["periodo"],
        None,
        codigo="VIRT",
        virtualizada=True,
        modalidad="virtual",
    )

    response = client.post(
        f"/asignaciones/{asignacion.id_asignacion}/mover_horario",
        data={"horario": "13:00|15:00"},
        follow_redirects=True,
    )

    assert "no tiene aula física" in response.get_data(as_text=True)


def test_mover_horario_invalido(client, asignacion_ejemplo):
    response = client.post(
        f"/asignaciones/{asignacion_ejemplo.id_asignacion}/mover_horario",
        data={"horario": "xx|yy"},
        follow_redirects=True,
    )

    assert "no es válido" in response.get_data(as_text=True)


def test_mover_horario_muestra_advertencias(client, asignacion_ejemplo):
    asignacion_ejemplo.aula.capacidad = 5
    db.session.commit()

    response = client.post(
        f"/asignaciones/{asignacion_ejemplo.id_asignacion}/mover_horario",
        data={"horario": "13:00|15:00"},
        follow_redirects=True,
    )

    assert "ADVERTENCIA" in response.get_data(as_text=True)


def test_asignacion_invalida_por_dia_y_sin_fechas(app):
    invalida = Asignacion(dia_semana=0)
    sin_fechas = Asignacion(dia_semana=1, fecha_inicio=None, fecha_fin=None)

    assert diagnostico._asignacion_invalida(invalida) is True
    assert diagnostico._asignacion_invalida(sin_fechas) is False


def test_respaldar_diagnostico_en_archivo(app, monkeypatch, tmp_path):
    ruta = os.path.join(str(tmp_path), "live.db")
    monkeypatch.setitem(
        app.config, "SQLALCHEMY_DATABASE_URI", f"sqlite:///{ruta}"
    )
    monkeypatch.setattr(
        diagnostico, "_crear_respaldo", lambda motivo: "respaldo.db"
    )

    assert diagnostico._respaldar_diagnostico("motivo") is True


def test_resolver_horarios_sin_duplicados(client, seed_data):
    locacion = seed_data["locaciones"][0]

    response = client.post(
        "/diagnostico/horarios-duplicados",
        data={"locacion": locacion.id_locacion, "dia": 2},
        follow_redirects=True,
    )

    assert "Ya no hay horarios duplicados" in (response.get_data(as_text=True))


def test_resolver_horarios_sin_seleccion(client):
    locacion = _locacion_con_horarios_duplicados()

    response = client.post(
        "/diagnostico/horarios-duplicados",
        data={
            "locacion": locacion.id_locacion,
            "dia": 1,
            "accion": "conservar",
        },
        follow_redirects=True,
    )

    assert "Seleccioná el horario que querés conservar" in (
        response.get_data(as_text=True)
    )


def test_resolver_horarios_falla_respaldo(client, monkeypatch):
    locacion = _locacion_con_horarios_duplicados()
    monkeypatch.setattr(
        diagnostico, "_respaldar_diagnostico", lambda motivo: False
    )

    response = client.post(
        "/diagnostico/horarios-duplicados",
        data={
            "locacion": locacion.id_locacion,
            "dia": 1,
            "accion": "conservar",
        },
        follow_redirects=True,
    )

    assert "No se pudo crear el respaldo previo" in (
        response.get_data(as_text=True)
    )


def test_resolver_aulas_sin_seleccion(client):
    locacion, primera, segunda = _aulas_duplicadas()

    response = client.post(
        "/diagnostico/aulas-duplicadas",
        data={
            "locacion": locacion.id_locacion,
            "nombre": "B103",
            "accion": "eliminar_vacias",
        },
        follow_redirects=True,
    )

    html = response.get_data(as_text=True)
    assert "eliminadas: 1" in html
    assert db.session.get(Aula, primera.id_aula) is not None
    assert db.session.get(Aula, segunda.id_aula) is None


def test_resolver_aulas_con_nombre_vacio(client):
    locacion, primera, segunda = _aulas_duplicadas()

    response = client.post(
        "/diagnostico/aulas-duplicadas",
        data={
            "locacion": locacion.id_locacion,
            "nombre": "B103",
            "accion": "renombrar",
            "id_aula_conservar": primera.id_aula,
            f"nombre_{segunda.id_aula}": "\u0301",
        },
        follow_redirects=True,
    )

    assert "no pueden quedar vacíos" in response.get_data(as_text=True)


def test_resolver_aulas_sin_duplicados(client, aula_con_equipamiento):
    aula = aula_con_equipamiento["aula"]

    response = client.post(
        "/diagnostico/aulas-duplicadas",
        data={
            "locacion": aula.id_locacion,
            "nombre": aula.nombre,
        },
        follow_redirects=True,
    )

    assert "Ya no hay aulas duplicadas" in response.get_data(as_text=True)


def test_resolver_aulas_falla_respaldo(client, monkeypatch):
    locacion, primera, segunda = _aulas_duplicadas()
    monkeypatch.setattr(
        diagnostico, "_respaldar_diagnostico", lambda motivo: False
    )

    response = client.post(
        "/diagnostico/aulas-duplicadas",
        data={
            "locacion": locacion.id_locacion,
            "nombre": "B103",
            "accion": "renombrar",
            "id_aula_conservar": primera.id_aula,
            f"nombre_{segunda.id_aula}": "B103 B",
        },
        follow_redirects=True,
    )

    assert "No se pudo crear el respaldo previo" in (
        response.get_data(as_text=True)
    )
