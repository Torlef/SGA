"""Tests de aulas extensibles, equipamientos y mejoras de interfaz."""

from pathlib import Path

from data.modelos import Aula, Carrera, Docente, Equipamiento, db
from modulos.espacios.aulas import _guardar_equipamientos_aula


def test_nueva_aula_muestra_aula_extensible(client, seed_data):
    html = client.get("/aulas/nueva").get_data(as_text=True)

    assert "Aula extensible" in html
    assert 'id="adyacentes"' in html
    assert 'id="adyacentes" class="oculto"' in html


def test_aula_no_extensible_ignora_adyacentes(client, seed_data):
    locacion = seed_data["locaciones"][0]
    adyacente = Aula(
        nombre="Adyacente",
        id_locacion=locacion.id_locacion,
        capacidad=20,
    )
    db.session.add(adyacente)
    db.session.commit()

    client.post(
        "/aulas/nueva",
        data={
            "nombre": "Sin extension",
            "id_locacion": str(locacion.id_locacion),
            "capacidad": "20",
            "id_aula_adyacente": str(adyacente.id_aula),
        },
    )

    creada = Aula.query.filter_by(nombre="Sin extension").one()
    assert creada.abrible is False
    assert creada.id_aula_adyacente is None


def test_aula_extensible_guarda_adyacente(client, seed_data):
    locacion = seed_data["locaciones"][0]
    adyacente = Aula(
        nombre="Adyacente 2",
        id_locacion=locacion.id_locacion,
        capacidad=20,
    )
    db.session.add(adyacente)
    db.session.commit()

    client.post(
        "/aulas/nueva",
        data={
            "nombre": "Extensible",
            "id_locacion": str(locacion.id_locacion),
            "capacidad": "40",
            "abrible": "on",
            "id_aula_adyacente": str(adyacente.id_aula),
        },
    )

    creada = Aula.query.filter_by(nombre="Extensible").one()
    assert creada.abrible is True
    assert creada.id_aula_adyacente == adyacente.id_aula


def test_limite_de_quince_equipamientos_distintos(client, seed_data):
    locacion = seed_data["locaciones"][0]
    equipos = [
        Equipamiento(nombre=f"Equipo limite {indice}") for indice in range(16)
    ]
    db.session.add_all(equipos)
    db.session.commit()
    antes = Aula.query.count()

    response = client.post(
        "/aulas/nueva",
        data={
            "nombre": "Aula con demasiados equipos",
            "id_locacion": str(locacion.id_locacion),
            "capacidad": "30",
            "equip_id[]": [str(equipo.id_equipamiento) for equipo in equipos],
            "equip_cantidad[]": ["1"] * 16,
        },
    )

    assert response.status_code == 200
    assert "15" in response.get_data(as_text=True)
    assert Aula.query.count() == antes


def test_equipamientos_ordenados_por_id_descendente(client, app):
    primero = Equipamiento(nombre="Equipo A")
    segundo = Equipamiento(nombre="Equipo B")
    db.session.add_all([primero, segundo])
    db.session.commit()

    html = client.get("/equipamientos?orden=id&dir=desc").get_data(as_text=True)

    assert html.index("Equipo B") < html.index("Equipo A")


def test_equipamientos_ordenados_por_nombre(client, app):
    primero = Equipamiento(nombre="Zeta")
    segundo = Equipamiento(nombre="Alfa")
    db.session.add_all([primero, segundo])
    db.session.commit()

    html = client.get("/equipamientos?orden=nombre&dir=asc").get_data(
        as_text=True
    )

    assert html.index("Alfa") < html.index("Zeta")


def test_equipamientos_orden_invalido_no_rompe(client, app):
    response = client.get("/equipamientos?orden=inventado")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Equipamientos" in html


def test_modal_de_confirmacion_reemplaza_al_del_navegador(client, app):
    equipo = Equipamiento(nombre="Proyector modal")
    db.session.add(equipo)
    db.session.commit()

    html = client.get("/equipamientos").get_data(as_text=True)

    assert 'id="modalConfirmacion"' in html
    assert 'data-confirm="¿Eliminar Proyector modal?"' in html
    assert 'onsubmit="return confirm' not in html


def test_docente_form_usa_checkboxes(
    client,
    seed_data,
    carrera_materia_periodo,
    aula_con_equipamiento,
):
    html = client.get("/docentes/nuevo").get_data(as_text=True)

    assert 'name="carreras"' in html
    assert 'name="materias"' in html
    assert 'name="aulas_preferidas"' in html
    assert 'type="checkbox"' in html
    assert "<select multiple" not in html


def test_materia_form_usa_checkboxes_para_docentes(
    client, seed_data, carrera_materia_periodo
):
    db.session.add(Docente(nombre="Docente checkbox"))
    db.session.commit()

    html = client.get("/materias/nueva").get_data(as_text=True)

    assert 'name="docentes"' in html
    assert 'type="checkbox"' in html


def test_carreras_usa_modal_de_confirmacion(client, app):
    carrera = Carrera(nombre="Carrera modal", codigo="CM")
    db.session.add(carrera)
    db.session.commit()

    html = client.get("/carreras").get_data(as_text=True)

    assert 'data-confirm="¿Eliminar esta carrera?' in html


def test_reportes_responde_200(client, seed_data):
    response = client.get("/reportes")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Reportes" in html


def test_logo_unrn_oficial(client, seed_data):
    html = client.get("/").get_data(as_text=True)
    ruta = Path(__file__).resolve().parents[1] / "static" / "unrn-logo.svg"

    assert "unrn-logo.svg" in html
    assert ruta.exists()


def test_filtro_solo_sin_aula_mejorado(client, seed_data):
    html = client.get("/asignaciones").get_data(as_text=True)

    assert 'class="toggle"' in html
    assert "Virtuales o sin espacio asignado" in html


def test_guardar_equipamientos_ignora_filas_vacias(app):
    datos = {"equip_id[]": [""], "equip_cantidad[]": ["2"]}

    with app.test_request_context("/", method="POST", data=datos):
        resultado = _guardar_equipamientos_aula(1)

    assert resultado is True


def test_equipamiento_sin_nombre_no_se_crea(client, app):
    response = client.post("/equipamientos/nuevo", data={"nombre": "   "})

    assert response.status_code == 302
    assert Equipamiento.query.count() == 0
