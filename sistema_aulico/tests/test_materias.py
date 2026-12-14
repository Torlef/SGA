"""Tests del editor de materias."""

from data.modelos import Asignacion, Carrera, Docente, Materia, db
from modulos.academico.academia import (
    _asignar_materias_carrera,
    _carrera_sin_asignar,
    _error_materia,
    _error_plan_materia,
)


def crear_docente_modelo(nombre="Docente Materia"):
    docente = Docente(nombre=nombre)
    db.session.add(docente)
    db.session.commit()
    return docente


class TestEditorMaterias:
    def test_listado_avisa_materias_sin_docentes(
        self, client, seed_data, carrera_materia_periodo
    ):
        response = client.get("/materias")
        html = response.get_data(as_text=True)

        assert response.status_code == 200
        assert "sin docentes" in html.lower()

    def test_filtra_y_muestra_anio_plan(
        self, client, seed_data, carrera_materia_periodo
    ):
        carrera = carrera_materia_periodo["carrera"]
        db.session.add(
            Materia(
                codigoSiu="ANI101",
                nombre="Materia de Primer Año",
                idCarrera=carrera.idCarrera,
                modalidad="presencial",
                anioPlan=1,
            )
        )
        db.session.add(
            Materia(
                codigoSiu="ANI102",
                nombre="Materia de Segundo Año",
                idCarrera=carrera.idCarrera,
                modalidad="presencial",
                anioPlan=2,
            )
        )
        db.session.commit()

        html = client.get("/materias?anioPlan=1").get_data(as_text=True)

        assert "ANI101" in html
        assert "ANI102" not in html
        assert "Año plan" in html

    def test_crear_materia_con_carrera_y_docentes(
        self, client, seed_data, carrera_materia_periodo
    ):
        carrera = carrera_materia_periodo["carrera"]
        docente = crear_docente_modelo()

        response = client.post(
            "/materias/nueva",
            data={
                "codigoSiu": "NEW101",
                "nombre": "Materia Nueva",
                "idCarrera": str(carrera.idCarrera),
                "regimen": "cuatrimestral",
                "modalidad": "presencial",
                "docentes": [str(docente.id_docente)],
            },
        )

        assert response.status_code == 302
        materia = Materia.query.filter_by(codigoSiu="NEW101").one()
        assert materia.idCarrera == carrera.idCarrera
        assert [d.id_docente for d in materia.docentes] == [docente.id_docente]

    def test_rechaza_codigo_duplicado(
        self, client, seed_data, carrera_materia_periodo
    ):
        carrera = carrera_materia_periodo["carrera"]
        materia = carrera_materia_periodo["materia"]

        response = client.post(
            "/materias/nueva",
            data={
                "codigoSiu": materia.codigoSiu,
                "nombre": "Otro nombre",
                "idCarrera": str(carrera.idCarrera),
                "regimen": "cuatrimestral",
                "modalidad": "presencial",
            },
        )

        assert response.status_code == 200
        assert "código" in response.get_data(as_text=True).lower()
        assert Materia.query.filter_by(codigoSiu=materia.codigoSiu).count() == 1

    def test_rechaza_nombre_duplicado(
        self, client, seed_data, carrera_materia_periodo
    ):
        carrera = carrera_materia_periodo["carrera"]
        materia = carrera_materia_periodo["materia"]

        response = client.post(
            "/materias/nueva",
            data={
                "codigoSiu": "OTR101",
                "nombre": materia.nombre,
                "idCarrera": str(carrera.idCarrera),
                "regimen": "cuatrimestral",
                "modalidad": "presencial",
            },
        )

        assert response.status_code == 200
        assert "nombre" in response.get_data(as_text=True).lower()
        assert Materia.query.filter_by(codigoSiu="OTR101").first() is None

    def test_crear_materia_con_cupo(
        self, client, seed_data, carrera_materia_periodo
    ):
        carrera = carrera_materia_periodo["carrera"]

        response = client.post(
            "/materias/nueva",
            data={
                "codigoSiu": "CUP101",
                "nombre": "Materia con Cupo",
                "idCarrera": str(carrera.idCarrera),
                "regimen": "cuatrimestral",
                "modalidad": "presencial",
                "cupo": "150",
            },
        )

        assert response.status_code == 302
        assert Materia.query.filter_by(codigoSiu="CUP101").one().cupo == 150

    def test_rechaza_cupo_mayor_a_200(
        self, client, seed_data, carrera_materia_periodo
    ):
        carrera = carrera_materia_periodo["carrera"]

        response = client.post(
            "/materias/nueva",
            data={
                "codigoSiu": "CUP102",
                "nombre": "Materia Cupo Excedido",
                "idCarrera": str(carrera.idCarrera),
                "regimen": "cuatrimestral",
                "modalidad": "presencial",
                "cupo": "201",
            },
        )

        assert response.status_code == 200
        assert "cupo" in response.get_data(as_text=True).lower()
        assert Materia.query.filter_by(codigoSiu="CUP102").first() is None

    def test_crear_materia_virtual_se_muestra_en_el_listado(
        self, client, seed_data, carrera_materia_periodo
    ):
        carrera = carrera_materia_periodo["carrera"]

        response = client.post(
            "/materias/nueva",
            data={
                "codigoSiu": "VIR101",
                "nombre": "Materia Virtual",
                "idCarrera": str(carrera.idCarrera),
                "regimen": "cuatrimestral",
                "modalidad": "virtual",
            },
        )

        assert response.status_code == 302
        materia = Materia.query.filter_by(codigoSiu="VIR101").one()
        assert materia.modalidad == "virtual"
        assert materia.esVirtual is True
        listado = client.get("/materias").get_data(as_text=True)
        assert "badge-virtual" in listado

    def test_crear_materia_hibrida_se_muestra_en_el_listado(
        self, client, seed_data, carrera_materia_periodo
    ):
        carrera = carrera_materia_periodo["carrera"]

        response = client.post(
            "/materias/nueva",
            data={
                "codigoSiu": "HIB101",
                "nombre": "Materia Híbrida",
                "idCarrera": str(carrera.idCarrera),
                "regimen": "cuatrimestral",
                "modalidad": "hibrida",
            },
        )

        assert response.status_code == 302
        materia = Materia.query.filter_by(codigoSiu="HIB101").one()
        assert materia.modalidad == "hibrida"
        assert materia.esVirtual is False
        listado = client.get("/materias").get_data(as_text=True)
        assert "badge-hibrida" in listado

    def test_crear_materia_sin_modalidad_es_bloqueante(
        self, client, seed_data, carrera_materia_periodo
    ):
        carrera = carrera_materia_periodo["carrera"]

        response = client.post(
            "/materias/nueva",
            data={
                "codigoSiu": "SIN102",
                "nombre": "Materia Sin Modalidad",
                "idCarrera": str(carrera.idCarrera),
                "regimen": "cuatrimestral",
            },
        )

        assert response.status_code == 200
        assert "modalidad" in response.get_data(as_text=True).lower()
        assert Materia.query.filter_by(codigoSiu="SIN102").first() is None

    def test_editar_materia_cambia_modalidad(
        self, client, seed_data, carrera_materia_periodo
    ):
        materia = carrera_materia_periodo["materia"]
        datos = {
            "codigoSiu": materia.codigoSiu,
            "nombre": materia.nombre,
            "idCarrera": str(materia.idCarrera),
            "regimen": materia.regimen,
            "modalidad": "virtual",
        }

        response = client.post(
            f"/materias/{materia.idMateria}/editar", data=datos
        )
        assert response.status_code == 302
        actualizada = db.session.get(Materia, materia.idMateria)
        assert actualizada.modalidad == "virtual"
        assert actualizada.esVirtual is True

        datos["modalidad"] = "presencial"
        response = client.post(
            f"/materias/{materia.idMateria}/editar", data=datos
        )
        assert response.status_code == 302
        actualizada = db.session.get(Materia, materia.idMateria)
        assert actualizada.modalidad == "presencial"
        assert actualizada.esVirtual is False

    def test_editar_materia_actualiza_asignaciones(
        self, client, seed_data, carrera_materia_periodo, asignacion_ejemplo
    ):
        materia = carrera_materia_periodo["materia"]
        docente = crear_docente_modelo()

        otra_carrera = Carrera(nombre="Carrera Nueva", codigo="CN")
        db.session.add(otra_carrera)
        db.session.commit()

        response = client.post(
            f"/materias/{materia.idMateria}/editar",
            data={
                "codigoSiu": "EDI101",
                "nombre": "Materia Editada",
                "idCarrera": str(otra_carrera.idCarrera),
                "regimen": "anual",
                "modalidad": "presencial",
                "docentes": [str(docente.id_docente)],
            },
        )

        assert response.status_code == 302
        actualizada = db.session.get(Materia, materia.idMateria)
        assert actualizada.codigoSiu == "EDI101"
        assert actualizada.nombre == "Materia Editada"
        assert actualizada.idCarrera == otra_carrera.idCarrera
        assert actualizada.regimen == "anual"
        assert [d.id_docente for d in actualizada.docentes] == [
            docente.id_docente
        ]

        asignacion = db.session.get(
            Asignacion, asignacion_ejemplo.id_asignacion
        )
        assert asignacion.materia_codigo == "EDI101"
        assert asignacion.idCarrera == otra_carrera.idCarrera

    def test_formulario_materia_muestra_selector_de_color(
        self, client, seed_data, carrera_materia_periodo
    ):
        html = client.get("/materias/nueva").get_data(as_text=True)

        assert 'type="color"' in html
        assert 'name="color"' in html
        assert 'class="campo-color-materia"' in html
        assert "materia-color-valor" in html

    def test_formulario_materia_filtra_docentes_por_carrera(
        self, client, seed_data, carrera_materia_periodo
    ):
        crear_docente_modelo()
        html = client.get("/materias/nueva").get_data(as_text=True)

        assert "data-carreras=" in html
        assert 'id="aviso-docentes-materia"' in html
        assert 'id="aviso-auxiliares-materia"' in html
        assert "filtrarDocentesMateria" in html

    def test_crear_materia_sincroniza_la_carrera_de_docentes(
        self, client, seed_data, carrera_materia_periodo
    ):
        carrera = carrera_materia_periodo["carrera"]
        docente = crear_docente_modelo()
        assert docente.carreras == []

        response = client.post(
            "/materias/nueva",
            data={
                "codigoSiu": "SIN101",
                "nombre": "Materia sincronizada",
                "idCarrera": str(carrera.idCarrera),
                "regimen": "cuatrimestral",
                "modalidad": "presencial",
                "docentes": [str(docente.id_docente)],
            },
        )

        assert response.status_code == 302
        assert carrera in docente.carreras

    def test_materia_sin_carrera_no_sincroniza_docentes(
        self, client, seed_data
    ):
        sin_carrera = _carrera_sin_asignar()
        docente = crear_docente_modelo()
        db.session.commit()

        response = client.post(
            "/materias/nueva",
            data={
                "codigoSiu": "SIN103",
                "nombre": "Materia sin carrera",
                "idCarrera": str(sin_carrera.idCarrera),
                "regimen": "cuatrimestral",
                "modalidad": "presencial",
                "docentes": [str(docente.id_docente)],
            },
        )

        assert response.status_code == 302
        assert docente.carreras == []

    def test_materia_no_duplica_carrera_existente(
        self, client, seed_data, carrera_materia_periodo
    ):
        carrera = carrera_materia_periodo["carrera"]
        docente = crear_docente_modelo("Docente Con Carrera")
        docente.carreras.append(carrera)
        db.session.commit()

        response = client.post(
            "/materias/nueva",
            data={
                "codigoSiu": "SIN104",
                "nombre": "Materia con carrera repetida",
                "idCarrera": str(carrera.idCarrera),
                "regimen": "cuatrimestral",
                "modalidad": "presencial",
                "docentes": [str(docente.id_docente)],
            },
        )

        assert response.status_code == 302
        assert len(docente.carreras) == 1

    def test_formulario_materia_muestra_color_actual(
        self, client, seed_data, carrera_materia_periodo
    ):
        materia = carrera_materia_periodo["materia"]
        materia.color = "#123456"
        db.session.commit()

        html = client.get(f"/materias/{materia.idMateria}/editar").get_data(
            as_text=True
        )

        assert 'value="#123456"' in html
        assert ">#123456</output>" in html

    def test_crear_materia_guarda_color(
        self, client, seed_data, carrera_materia_periodo
    ):
        carrera = carrera_materia_periodo["carrera"]

        response = client.post(
            "/materias/nueva",
            data={
                "codigoSiu": "COL101",
                "nombre": "Materia con color",
                "idCarrera": str(carrera.idCarrera),
                "regimen": "cuatrimestral",
                "modalidad": "presencial",
                "color": "#123456",
            },
        )

        assert response.status_code == 302
        materia = Materia.query.filter_by(codigoSiu="COL101").one()
        assert materia.color == "#123456"

    def test_crear_materia_sin_color_genera_hex(
        self, client, seed_data, carrera_materia_periodo
    ):
        carrera = carrera_materia_periodo["carrera"]

        response = client.post(
            "/materias/nueva",
            data={
                "codigoSiu": "COL102",
                "nombre": "Materia sin color",
                "idCarrera": str(carrera.idCarrera),
                "regimen": "cuatrimestral",
                "modalidad": "presencial",
            },
        )

        assert response.status_code == 302
        materia = Materia.query.filter_by(codigoSiu="COL102").one()
        assert materia.color.startswith("#")
        assert len(materia.color) == 7

    def test_crear_materia_rechaza_color_invalido(
        self, client, seed_data, carrera_materia_periodo
    ):
        carrera = carrera_materia_periodo["carrera"]

        response = client.post(
            "/materias/nueva",
            data={
                "codigoSiu": "COL103",
                "nombre": "Materia color inválido",
                "idCarrera": str(carrera.idCarrera),
                "regimen": "cuatrimestral",
                "modalidad": "presencial",
                "color": "rojo",
            },
        )

        assert response.status_code == 200
        assert "hexadecimal" in response.get_data(as_text=True).lower()
        assert Materia.query.filter_by(codigoSiu="COL103").first() is None

    def test_editar_materia_guarda_color(
        self, client, seed_data, carrera_materia_periodo
    ):
        materia = carrera_materia_periodo["materia"]

        response = client.post(
            f"/materias/{materia.idMateria}/editar",
            data={
                "codigoSiu": materia.codigoSiu,
                "nombre": materia.nombre,
                "idCarrera": str(materia.idCarrera),
                "regimen": materia.regimen,
                "modalidad": materia.modalidad,
                "color": "#abcdef",
            },
        )

        assert response.status_code == 302
        actualizada = db.session.get(Materia, materia.idMateria)
        assert actualizada.color == "#abcdef"

    def test_editar_materia_conserva_color_si_no_se_envia(
        self, client, seed_data, carrera_materia_periodo
    ):
        materia = carrera_materia_periodo["materia"]
        materia.color = "#112233"
        db.session.commit()

        response = client.post(
            f"/materias/{materia.idMateria}/editar",
            data={
                "codigoSiu": materia.codigoSiu,
                "nombre": materia.nombre,
                "idCarrera": str(materia.idCarrera),
                "regimen": materia.regimen,
                "modalidad": materia.modalidad,
            },
        )

        assert response.status_code == 302
        actualizada = db.session.get(Materia, materia.idMateria)
        assert actualizada.color == "#112233"

    def test_editar_materia_rechaza_color_invalido(
        self, client, seed_data, carrera_materia_periodo
    ):
        materia = carrera_materia_periodo["materia"]
        materia.color = "#112233"
        db.session.commit()

        response = client.post(
            f"/materias/{materia.idMateria}/editar",
            data={
                "codigoSiu": materia.codigoSiu,
                "nombre": materia.nombre,
                "idCarrera": str(materia.idCarrera),
                "regimen": materia.regimen,
                "modalidad": materia.modalidad,
                "color": "rojo",
            },
        )

        assert response.status_code == 200
        assert "hexadecimal" in response.get_data(as_text=True).lower()
        actualizada = db.session.get(Materia, materia.idMateria)
        assert actualizada.color == "#112233"

    def test_editar_materia_sin_color_genera_hex(
        self, client, seed_data, carrera_materia_periodo
    ):
        materia = carrera_materia_periodo["materia"]
        materia.color = None
        db.session.commit()

        response = client.post(
            f"/materias/{materia.idMateria}/editar",
            data={
                "codigoSiu": materia.codigoSiu,
                "nombre": materia.nombre,
                "idCarrera": str(materia.idCarrera),
                "regimen": materia.regimen,
                "modalidad": materia.modalidad,
            },
        )

        assert response.status_code == 302
        actualizada = db.session.get(Materia, materia.idMateria)
        assert actualizada.color.startswith("#")
        assert len(actualizada.color) == 7


def test_validar_materia_sin_codigo_en_edicion_no_duplica(
    app, carrera_materia_periodo
):
    materia = carrera_materia_periodo["materia"]

    resultado = _error_materia(
        None,
        "Nombre no repetido",
        id_materia=materia.idMateria,
        modalidad="presencial",
    )

    assert resultado is None


def test_asignar_materias_carrera_ignora_materias_ajenas(
    app, carrera_materia_periodo
):
    carrera = carrera_materia_periodo["carrera"]
    materia = carrera_materia_periodo["materia"]
    otra = Carrera(nombre="Otra carrera", codigo="OT")
    db.session.add(otra)
    db.session.flush()
    ajena = Materia(
        codigoSiu="OTR01",
        nombre="Materia ajena",
        idCarrera=otra.idCarrera,
        modalidad="presencial",
    )
    db.session.add(ajena)
    db.session.commit()

    with app.test_request_context(
        "/",
        method="POST",
        data={"materias": [str(materia.idMateria)]},
    ):
        _asignar_materias_carrera(carrera)

    assert materia.idCarrera == carrera.idCarrera
    assert ajena.idCarrera == otra.idCarrera


def test_materia_con_anio_mayor_que_la_carrera_es_rechazada(client, app):
    carrera = Carrera(nombre="Carrera corta", codigo="CC", anios=4)
    db.session.add(carrera)
    db.session.commit()

    response = client.post(
        "/materias/nueva",
        data={
            "codigoSiu": "CC101",
            "nombre": "Materia del quinto año",
            "idCarrera": str(carrera.idCarrera),
            "regimen": "cuatrimestral",
            "modalidad": "presencial",
            "anioPlan": "5",
            "cuatrimestrePlan": "1",
        },
    )

    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "año del plan" in html
    assert "máximo 4" in html
    assert Materia.query.count() == 0


def test_materia_con_anio_dentro_de_la_carrera_se_crea(client, app):
    carrera = Carrera(nombre="Carrera normal", codigo="CN", anios=4)
    db.session.add(carrera)
    db.session.commit()

    response = client.post(
        "/materias/nueva",
        data={
            "codigoSiu": "CN101",
            "nombre": "Materia del cuarto año",
            "idCarrera": str(carrera.idCarrera),
            "regimen": "cuatrimestral",
            "modalidad": "presencial",
            "anioPlan": "4",
            "cuatrimestrePlan": "1",
        },
    )

    assert response.status_code == 302
    assert Materia.query.filter_by(codigoSiu="CN101").one()


def test_error_plan_materia_con_carrera_inexistente(app):
    assert _error_plan_materia(2, None, None, id_carrera=9999) is None
    assert _error_plan_materia(7, None, None, id_carrera=None) is None
