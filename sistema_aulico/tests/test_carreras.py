"""Tests del CRUD de carreras."""

from sqlalchemy.exc import IntegrityError

from data.modelos import Carrera, Materia, db


def _error_integridad():
    """Genera un IntegrityError para simular una carrera duplicada."""
    raise IntegrityError("INSERT", {}, Exception("duplicado"))


def test_lista_carreras_vacia(client):
    response = client.get("/carreras")

    assert response.status_code == 200
    assert "No hay carreras registradas" in response.get_data(as_text=True)


def test_lista_carreras_con_datos(client, asignacion_ejemplo):
    response = client.get("/carreras")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Ingeniería en Computación" in html
    assert "IC" in html


def test_formulario_nueva_carrera(client):
    response = client.get("/carreras/nueva")

    assert response.status_code == 200
    assert "Nueva Carrera" in response.get_data(as_text=True)


def test_formulario_editar_carrera(client, carrera_materia_periodo):
    carrera = carrera_materia_periodo["carrera"]

    response = client.get(f"/carreras/{carrera.idCarrera}/editar")

    assert response.status_code == 200
    assert "Ingeniería en Computación" in response.get_data(as_text=True)


def test_nueva_carrera_crea(client, app):
    response = client.post(
        "/carreras/nueva",
        data={"nombre": "Ingeniería Industrial", "codigo": "II"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert "creada" in response.get_data(as_text=True)
    carrera = Carrera.query.filter_by(nombre="Ingeniería Industrial").one()
    assert carrera.codigo == "II"


def test_nueva_carrera_sin_codigo(client, app):
    client.post("/carreras/nueva", data={"nombre": "Ingeniería Civil"})

    carrera = Carrera.query.filter_by(nombre="Ingeniería Civil").one()
    assert carrera.codigo is None


def test_nueva_carrera_nombre_vacio(client):
    response = client.post("/carreras/nueva", data={"nombre": "  "})

    assert response.status_code == 200
    assert "obligatorio" in response.get_data(as_text=True)
    assert Carrera.query.count() == 0


def test_nueva_carrera_nombre_duplicado(client, carrera_materia_periodo):
    response = client.post(
        "/carreras/nueva",
        data={"nombre": "ingeniería en computación"},
    )

    assert response.status_code == 200
    assert "Ya existe una carrera con ese nombre" in response.get_data(
        as_text=True
    )
    assert Carrera.query.count() == 1


def test_nueva_carrera_codigo_duplicado(client, carrera_materia_periodo):
    response = client.post(
        "/carreras/nueva",
        data={"nombre": "Otra carrera", "codigo": "ic"},
    )

    assert response.status_code == 200
    assert "Ya existe una carrera con ese código" in response.get_data(
        as_text=True
    )
    assert Carrera.query.count() == 1


def test_nueva_carrera_integrity_error(client, app, monkeypatch):
    monkeypatch.setattr(db.session, "commit", _error_integridad)

    response = client.post(
        "/carreras/nueva", data={"nombre": "Carrera con choque"}
    )

    assert response.status_code == 200
    assert "Ya existe una carrera" in response.get_data(as_text=True)


def test_editar_carrera_renombra(client, carrera_materia_periodo):
    carrera = carrera_materia_periodo["carrera"]
    response = client.post(
        f"/carreras/{carrera.idCarrera}/editar",
        data={"nombre": "Computación Aplicada", "codigo": "CA"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert "actualizada" in response.get_data(as_text=True)
    db.session.refresh(carrera)
    assert carrera.nombre == "Computación Aplicada"
    assert carrera.codigo == "CA"


def test_editar_carrera_nombre_duplicado(client, app):
    primera = Carrera(nombre="Primera", codigo="P1")
    segunda = Carrera(nombre="Segunda", codigo="P2")
    db.session.add_all([primera, segunda])
    db.session.commit()

    response = client.post(
        f"/carreras/{segunda.idCarrera}/editar",
        data={"nombre": "Primera", "codigo": "P2"},
    )

    assert response.status_code == 200
    assert "Ya existe una carrera con ese nombre" in response.get_data(
        as_text=True
    )


def test_editar_carrera_codigo_duplicado(client, app):
    primera = Carrera(nombre="Primera", codigo="P1")
    segunda = Carrera(nombre="Segunda", codigo="P2")
    db.session.add_all([primera, segunda])
    db.session.commit()

    response = client.post(
        f"/carreras/{segunda.idCarrera}/editar",
        data={"nombre": "Segunda", "codigo": "P1"},
    )

    assert response.status_code == 200
    assert "Ya existe una carrera con ese código" in response.get_data(
        as_text=True
    )


def test_editar_carrera_integrity_error(
    client, carrera_materia_periodo, monkeypatch
):
    carrera = carrera_materia_periodo["carrera"]
    monkeypatch.setattr(db.session, "commit", _error_integridad)

    response = client.post(
        f"/carreras/{carrera.idCarrera}/editar",
        data={"nombre": "Con choque", "codigo": "CH"},
    )

    assert response.status_code == 200
    assert "Ya existe una carrera" in response.get_data(as_text=True)


def test_editar_carrera_inexistente(client):
    response = client.get("/carreras/9999/editar")

    assert response.status_code == 404


def test_eliminar_carrera_vacia(client, app):
    carrera = Carrera(nombre="Carrera vacía", codigo="CV")
    db.session.add(carrera)
    db.session.commit()

    response = client.post(
        f"/carreras/{carrera.idCarrera}/eliminar", follow_redirects=True
    )

    assert "eliminada" in response.get_data(as_text=True)
    assert db.session.get(Carrera, carrera.idCarrera) is None


def test_eliminar_carrera_con_materias(client, carrera_materia_periodo):
    carrera = carrera_materia_periodo["carrera"]

    response = client.post(
        f"/carreras/{carrera.idCarrera}/eliminar", follow_redirects=True
    )

    assert "materias asociadas" in response.get_data(as_text=True)
    assert db.session.get(Carrera, carrera.idCarrera) is not None


def test_eliminar_sin_carrera(client, app):
    carrera = Carrera(nombre="Sin carrera", codigo="SIN")
    db.session.add(carrera)
    db.session.commit()

    response = client.post(
        f"/carreras/{carrera.idCarrera}/eliminar", follow_redirects=True
    )

    assert "No se puede eliminar la carrera" in (
        response.get_data(as_text=True)
    )
    assert db.session.get(Carrera, carrera.idCarrera) is not None


def test_eliminar_carrera_inexistente(client):
    response = client.post("/carreras/9999/eliminar")

    assert response.status_code == 404


def test_eliminar_carrera_integrity_error(client, app, monkeypatch):
    carrera = Carrera(nombre="Con choque", codigo="CC")
    db.session.add(carrera)
    db.session.commit()
    monkeypatch.setattr(db.session, "commit", _error_integridad)

    response = client.post(
        f"/carreras/{carrera.idCarrera}/eliminar", follow_redirects=True
    )

    assert "No se pudo eliminar" in response.get_data(as_text=True)


def test_nueva_carrera_guarda_anios_y_regimen(client, app):
    response = client.post(
        "/carreras/nueva",
        data={
            "nombre": "Ingeniería en Telecomunicaciones",
            "codigo": "IT",
            "anios": "4",
            "regimen": "semestral",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    carrera = Carrera.query.filter_by(codigo="IT").one()
    assert carrera.anios == 4
    assert carrera.regimen == "semestral"


def test_nueva_carrera_sin_anios_usa_el_default(client, app):
    client.post(
        "/carreras/nueva",
        data={"nombre": "Carrera por defecto", "regimen": "cuatrimestral"},
    )

    carrera = Carrera.query.filter_by(nombre="Carrera por defecto").one()
    assert carrera.anios == 5
    assert carrera.regimen == "cuatrimestral"


def test_nueva_carrera_rechaza_anios_fuera_de_rango(client):
    response = client.post(
        "/carreras/nueva",
        data={"nombre": "Carrera larga", "anios": "9", "regimen": "anual"},
    )

    assert response.status_code == 200
    assert "cantidad de años" in response.get_data(as_text=True)
    assert Carrera.query.count() == 0


def test_nueva_carrera_rechaza_anios_no_numericos(client):
    response = client.post(
        "/carreras/nueva",
        data={"nombre": "Carrera rara", "anios": "abc", "regimen": "anual"},
    )

    assert response.status_code == 200
    assert "cantidad de años" in response.get_data(as_text=True)
    assert Carrera.query.count() == 0


def test_nueva_carrera_rechaza_regimen_desconocido(client):
    response = client.post(
        "/carreras/nueva",
        data={"nombre": "Carrera sin regimen", "regimen": "bimestral"},
    )

    assert response.status_code == 200
    assert "régimen" in response.get_data(as_text=True)
    assert Carrera.query.count() == 0


def test_listado_muestra_anios_y_regimen(client, app):
    client.post(
        "/carreras/nueva",
        data={
            "nombre": "Artes Audiovisuales",
            "codigo": "AA",
            "anios": "6",
            "regimen": "anual",
        },
    )

    html = client.get("/carreras").get_data(as_text=True)

    assert "<th>Años</th>" in html
    assert "<th>Régimen</th>" in html
    assert "<td>6</td>" in html
    assert "<td>Anual</td>" in html


def test_reduccion_de_anios_bloqueada_por_materias(client, app):
    carrera = Carrera(nombre="Carrera completa", codigo="CF")
    db.session.add(carrera)
    db.session.flush()
    for numero in range(1, 7):
        db.session.add(
            Materia(
                codigoSiu=f"CF{numero:03d}",
                nombre=f"Materia {numero}",
                idCarrera=carrera.idCarrera,
                anioPlan=5,
                modalidad="presencial",
            )
        )
    db.session.commit()

    response = client.post(
        f"/carreras/{carrera.idCarrera}/editar",
        data={
            "nombre": "Carrera completa",
            "codigo": "CF",
            "anios": "4",
            "regimen": "cuatrimestral",
        },
    )

    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "No se puede reducir la duración" in html
    assert "Materia 1" in html
    assert "1 más" in html
    db.session.refresh(carrera)
    assert carrera.anios == 5


def test_reduccion_de_anios_bloqueada_con_mas_de_cinco_materias(client, app):
    """Bloquea la reduccion cuando mas de cinco materias superan el anio."""
    carrera = Carrera(
        nombre="Carrera extensa",
        codigo="CG",
        anios=5,
        regimen="cuatrimestral",
    )
    db.session.add(carrera)
    db.session.flush()
    for numero in range(1, 8):
        db.session.add(
            Materia(
                codigoSiu=f"CG{numero:03d}",
                nombre=f"Materia {numero}",
                idCarrera=carrera.idCarrera,
                anioPlan=6,
                modalidad="presencial",
            )
        )
    db.session.commit()

    response = client.post(
        f"/carreras/{carrera.idCarrera}/editar",
        data={
            "nombre": "Carrera extensa",
            "codigo": "CG",
            "anios": "4",
            "regimen": "cuatrimestral",
        },
    )

    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "No se puede reducir la duración" in html
    assert "y 2 más" in html
    db.session.refresh(carrera)
    assert carrera.anios == 5


def test_reduccion_de_anios_bloqueada_sin_excedente(client, app):
    """Bloquea la reduccion sin sufijo con cinco o menos materias afectadas."""
    carrera = Carrera(
        nombre="Carrera acotada",
        codigo="CH",
        anios=5,
        regimen="cuatrimestral",
    )
    db.session.add(carrera)
    db.session.flush()
    for numero in range(1, 4):
        db.session.add(
            Materia(
                codigoSiu=f"CH{numero:03d}",
                nombre=f"Materia {numero}",
                idCarrera=carrera.idCarrera,
                anioPlan=6,
                modalidad="presencial",
            )
        )
    db.session.commit()

    response = client.post(
        f"/carreras/{carrera.idCarrera}/editar",
        data={
            "nombre": "Carrera acotada",
            "codigo": "CH",
            "anios": "4",
            "regimen": "cuatrimestral",
        },
    )

    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "No se puede reducir la duración" in html
    assert "superan ese año (Materia 1, Materia 2, Materia 3)." in html
    db.session.refresh(carrera)
    assert carrera.anios == 5


def test_aumento_de_anios_es_aceptado(client, carrera_materia_periodo):
    carrera = carrera_materia_periodo["carrera"]

    response = client.post(
        f"/carreras/{carrera.idCarrera}/editar",
        data={
            "nombre": carrera.nombre,
            "codigo": carrera.codigo or "",
            "anios": "8",
            "regimen": "anual",
        },
        follow_redirects=True,
    )

    assert "actualizada" in response.get_data(as_text=True)
    db.session.refresh(carrera)
    assert carrera.anios == 8
    assert carrera.regimen == "anual"
