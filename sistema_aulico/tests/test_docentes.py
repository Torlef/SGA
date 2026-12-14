"""Tests del modulo de docentes.

Cubre alta, edicion, borrado y validacion de franjas horarias. La
disponibilidad se usa en las validaciones de asignaciones; las preferencias
son informativas y no alteran la deteccion de conflictos por aula.
"""

from datetime import date

from sqlalchemy import text

from data.modelos import (
    Asignacion,
    Aula,
    Carrera,
    DisponibilidadDocente,
    Docente,
    DocenteHorarioPreferido,
    Materia,
    db,
)
from modulos.academico.docentes import _error_franjas, _leer_franjas
from modulos.programacion.logica import (
    detectar_conflictos_periodo,
    sugerir_horarios,
    validar_asignacion,
)


def datos_docente(carrera, materia, aula):
    """Arma el formulario completo de un docente de prueba."""
    return {
        "nombre": "Juan Pérez",
        "email": "juan@unrn.edu.ar",
        "telefono": "294 123 4567",
        "legajo": "1001",
        "activo": "on",
        "carreras": [str(carrera.idCarrera)],
        "materias": [str(materia.idMateria)],
        "aulas_preferidas": [str(aula.id_aula)],
        "disponibilidad_dia[]": ["1", "3"],
        "disponibilidad_inicio[]": ["08:00", "13:00"],
        "disponibilidad_fin[]": ["12:00", "17:00"],
        "preferido_dia[]": ["1"],
        "preferido_inicio[]": ["08:00"],
        "preferido_fin[]": ["10:00"],
    }


def crear_docente(client, carrera, materia, aula):
    """Crea un docente por la ruta y lo devuelve."""
    client.post("/docentes/nuevo", data=datos_docente(carrera, materia, aula))
    return Docente.query.one()


def _assert_relaciones_docente(docente, carrera, materia, aula):
    """Verifica las relaciones cargadas del docente."""
    assert docente.nombre == "Juan Pérez"
    assert docente.legajo == "1001"
    assert docente.activo is True
    assert [c.idCarrera for c in docente.carreras] == [carrera.idCarrera]
    assert [m.idMateria for m in docente.materias] == [materia.idMateria]
    assert [a.id_aula for a in docente.aulas_preferidas] == [aula.id_aula]


def _assert_franjas_docente(docente):
    """Verifica las franjas de disponibilidad y preferidas."""
    assert (
        DisponibilidadDocente.query.filter_by(
            id_docente=docente.id_docente
        ).count()
        == 2
    )
    assert (
        DocenteHorarioPreferido.query.filter_by(
            id_docente=docente.id_docente
        ).count()
        == 1
    )


class TestAltaDocente:
    def test_crea_docente_con_relaciones_y_franjas(
        self, client, seed_data, carrera_materia_periodo, aula_con_equipamiento
    ):
        carrera = carrera_materia_periodo["carrera"]
        materia = carrera_materia_periodo["materia"]
        aula = aula_con_equipamiento["aula"]

        response = client.post(
            "/docentes/nuevo",
            data=datos_docente(carrera, materia, aula),
        )

        assert response.status_code == 302
        docente = Docente.query.one()
        _assert_relaciones_docente(docente, carrera, materia, aula)
        _assert_franjas_docente(docente)

    def test_listado_muestra_el_docente(
        self, client, seed_data, carrera_materia_periodo, aula_con_equipamiento
    ):
        crear_docente(
            client,
            carrera_materia_periodo["carrera"],
            carrera_materia_periodo["materia"],
            aula_con_equipamiento["aula"],
        )

        response = client.get("/docentes")
        html = response.get_data(as_text=True)

        assert response.status_code == 200
        assert "Juan Pérez" in html
        assert "08:00-12:00" in html

    def test_formularios_de_alta_y_edicion(
        self, client, seed_data, carrera_materia_periodo, aula_con_equipamiento
    ):
        assert client.get("/docentes/nuevo").status_code == 200

        docente = crear_docente(
            client,
            carrera_materia_periodo["carrera"],
            carrera_materia_periodo["materia"],
            aula_con_equipamiento["aula"],
        )
        response = client.get(f"/docentes/{docente.id_docente}/editar")
        html = response.get_data(as_text=True)

        assert response.status_code == 200
        assert "Juan Pérez" in html
        assert "disponibilidad_dia[]" in html
        assert "preferido_dia[]" in html

    def test_formulario_nuevo_preselecciona_carrera(
        self, client, seed_data, carrera_materia_periodo
    ):
        carrera = carrera_materia_periodo["carrera"]
        html = client.get(
            f"/docentes/nuevo?carrera={carrera.idCarrera}"
        ).get_data(as_text=True)

        fragmento = html.split(
            f'name="carreras" value="{carrera.idCarrera}"', 1
        )[1][:80]
        assert "checked" in fragmento


class TestEdicionDocente:
    def test_reemplaza_las_franjas_anteriores(
        self, client, seed_data, carrera_materia_periodo, aula_con_equipamiento
    ):
        carrera = carrera_materia_periodo["carrera"]
        materia = carrera_materia_periodo["materia"]
        aula = aula_con_equipamiento["aula"]
        docente = crear_docente(client, carrera, materia, aula)

        datos = datos_docente(carrera, materia, aula)
        datos["nombre"] = "Juan Pérez Carlos"
        datos["disponibilidad_dia[]"] = ["5"]
        datos["disponibilidad_inicio[]"] = ["18:00"]
        datos["disponibilidad_fin[]"] = ["22:00"]
        datos["preferido_dia[]"] = []
        datos["preferido_inicio[]"] = []
        datos["preferido_fin[]"] = []

        response = client.post(
            f"/docentes/{docente.id_docente}/editar", data=datos
        )

        assert response.status_code == 302
        actualizado = db.session.get(Docente, docente.id_docente)
        assert actualizado.nombre == "Juan Pérez Carlos"
        franjas = DisponibilidadDocente.query.filter_by(
            id_docente=docente.id_docente
        ).all()
        assert len(franjas) == 1
        assert franjas[0].dia_semana == 5
        assert franjas[0].hora_inicio == "18:00"
        assert (
            DocenteHorarioPreferido.query.filter_by(
                id_docente=docente.id_docente
            ).count()
            == 0
        )


class TestEliminarDocente:
    def test_elimina_franjas_asociadas(
        self, client, seed_data, carrera_materia_periodo, aula_con_equipamiento
    ):
        docente = crear_docente(
            client,
            carrera_materia_periodo["carrera"],
            carrera_materia_periodo["materia"],
            aula_con_equipamiento["aula"],
        )

        response = client.post(f"/docentes/{docente.id_docente}/eliminar")

        assert response.status_code == 302
        assert Docente.query.count() == 0
        assert DisponibilidadDocente.query.count() == 0
        assert DocenteHorarioPreferido.query.count() == 0


class TestValidacionDocente:
    def test_rechaza_franja_con_horas_invertidas(
        self, client, seed_data, carrera_materia_periodo, aula_con_equipamiento
    ):
        datos = datos_docente(
            carrera_materia_periodo["carrera"],
            carrera_materia_periodo["materia"],
            aula_con_equipamiento["aula"],
        )
        datos["disponibilidad_inicio[]"] = ["12:00"]
        datos["disponibilidad_fin[]"] = ["08:00"]

        response = client.post("/docentes/nuevo", data=datos)

        assert response.status_code == 200
        assert Docente.query.count() == 0
        assert "posterior" in response.get_data(as_text=True)

    def test_rechaza_franja_repetida(
        self, client, seed_data, carrera_materia_periodo, aula_con_equipamiento
    ):
        datos = datos_docente(
            carrera_materia_periodo["carrera"],
            carrera_materia_periodo["materia"],
            aula_con_equipamiento["aula"],
        )
        datos["disponibilidad_dia[]"] = ["1", "1"]
        datos["disponibilidad_inicio[]"] = ["08:00", "08:00"]
        datos["disponibilidad_fin[]"] = ["12:00", "12:00"]

        response = client.post("/docentes/nuevo", data=datos)

        assert response.status_code == 200
        assert Docente.query.count() == 0
        assert "repetida" in response.get_data(as_text=True)

    def test_rechaza_franja_preferida_con_horas_invertidas(
        self, client, seed_data, carrera_materia_periodo, aula_con_equipamiento
    ):
        datos = datos_docente(
            carrera_materia_periodo["carrera"],
            carrera_materia_periodo["materia"],
            aula_con_equipamiento["aula"],
        )
        datos["preferido_inicio[]"] = ["12:00"]
        datos["preferido_fin[]"] = ["08:00"]

        response = client.post("/docentes/nuevo", data=datos)

        assert response.status_code == 200
        assert Docente.query.count() == 0
        assert "horarios preferidos" in response.get_data(as_text=True)

    def test_editar_rechaza_franja_preferida_invertida(
        self, client, seed_data, carrera_materia_periodo, aula_con_equipamiento
    ):
        docente = crear_docente(
            client,
            carrera_materia_periodo["carrera"],
            carrera_materia_periodo["materia"],
            aula_con_equipamiento["aula"],
        )
        datos = datos_docente(
            carrera_materia_periodo["carrera"],
            carrera_materia_periodo["materia"],
            aula_con_equipamiento["aula"],
        )
        datos["preferido_inicio[]"] = ["12:00"]
        datos["preferido_fin[]"] = ["08:00"]
        datos["disponibilidad_inicio[]"] = ["12:00"]
        datos["disponibilidad_fin[]"] = ["08:00"]

        response = client.post(
            f"/docentes/{docente.id_docente}/editar", data=datos
        )

        assert response.status_code == 200
        assert "horarios preferidos" in response.get_data(as_text=True)

    def test_fusiona_franjas_superpuestas(
        self, client, seed_data, carrera_materia_periodo, aula_con_equipamiento
    ):
        datos = datos_docente(
            carrera_materia_periodo["carrera"],
            carrera_materia_periodo["materia"],
            aula_con_equipamiento["aula"],
        )
        datos["disponibilidad_dia[]"] = ["1", "1"]
        datos["disponibilidad_inicio[]"] = ["08:00", "11:00"]
        datos["disponibilidad_fin[]"] = ["12:00", "15:00"]
        datos["fusionar_franjas"] = "on"

        client.post("/docentes/nuevo", data=datos)

        docente = Docente.query.one()
        franjas = DisponibilidadDocente.query.filter_by(
            id_docente=docente.id_docente
        ).all()
        assert len(franjas) == 1
        assert franjas[0].hora_inicio == "08:00"
        assert franjas[0].hora_fin == "15:00"

    def test_rechaza_superpuestas_sin_fusionar(
        self, client, seed_data, carrera_materia_periodo, aula_con_equipamiento
    ):
        datos = datos_docente(
            carrera_materia_periodo["carrera"],
            carrera_materia_periodo["materia"],
            aula_con_equipamiento["aula"],
        )
        datos["disponibilidad_dia[]"] = ["1", "1"]
        datos["disponibilidad_inicio[]"] = ["08:00", "11:00"]
        datos["disponibilidad_fin[]"] = ["12:00", "15:00"]
        datos.pop("fusionar_franjas", None)

        response = client.post("/docentes/nuevo", data=datos)

        assert response.status_code == 200
        assert Docente.query.count() == 0
        assert "superpuestas" in response.get_data(as_text=True)

    def test_rechaza_legajo_duplicado(
        self, client, seed_data, carrera_materia_periodo, aula_con_equipamiento
    ):
        crear_docente(
            client,
            carrera_materia_periodo["carrera"],
            carrera_materia_periodo["materia"],
            aula_con_equipamiento["aula"],
        )

        datos = datos_docente(
            carrera_materia_periodo["carrera"],
            carrera_materia_periodo["materia"],
            aula_con_equipamiento["aula"],
        )
        datos["nombre"] = "Otro Docente"

        response = client.post("/docentes/nuevo", data=datos)

        assert response.status_code == 200
        assert Docente.query.count() == 1
        assert "legajo" in response.get_data(as_text=True).lower()


class TestBorradoRelacionado:
    def test_eliminar_aula_limpia_la_preferencia(
        self, client, seed_data, carrera_materia_periodo, aula_con_equipamiento
    ):
        aula = aula_con_equipamiento["aula"]
        crear_docente(
            client,
            carrera_materia_periodo["carrera"],
            carrera_materia_periodo["materia"],
            aula,
        )

        response = client.post(
            f"/aulas/{aula.id_aula}/eliminar", data={"confirmar": "si"}
        )

        assert response.status_code == 302
        assert (
            db.session.execute(
                text("SELECT COUNT(*) FROM docente_aula_preferida")
            ).scalar()
            == 0
        )


class TestDocenteSinImpactoEnConflictos:
    def test_la_disponibilidad_no_genera_conflictos(
        self,
        client,
        seed_data,
        asignacion_ejemplo,
        carrera_materia_periodo,
        aula_con_equipamiento,
    ):
        crear_docente(
            client,
            carrera_materia_periodo["carrera"],
            carrera_materia_periodo["materia"],
            aula_con_equipamiento["aula"],
        )

        assert detectar_conflictos_periodo(asignacion_ejemplo.idPeriodo) == []


def crear_docente_con_disponibilidad(
    client, carrera, materia, aula, dia=1, inicio="08:00", fin="12:00"
):
    """Crea un docente y reemplaza su disponibilidad por una sola franja."""
    datos = datos_docente(carrera, materia, aula)
    datos["disponibilidad_dia[]"] = [str(dia)]
    datos["disponibilidad_inicio[]"] = [inicio]
    datos["disponibilidad_fin[]"] = [fin]
    client.post("/docentes/nuevo", data=datos)
    return Docente.query.one()


def crear_asignacion_docente(
    aula, periodo, docente, codigo, hora_inicio, hora_fin
):
    """Crea una asignacion asociada a un docente."""
    asignacion = Asignacion(
        id_aula=aula.id_aula,
        id_docente=docente.id_docente,
        tipo_uso="grado",
        materia_codigo=codigo,
        dia_semana=1,
        hora_inicio=hora_inicio,
        hora_fin=hora_fin,
        fecha_inicio=date(2025, 8, 4),
        fecha_fin=date(2025, 11, 28),
        cantidad_asistentes=20,
        idPeriodo=periodo.idPeriodo,
    )
    db.session.add(asignacion)
    db.session.commit()
    return asignacion


class TestConflictosDeDocente:
    def test_detecta_docente_en_dos_aulas(
        self, client, seed_data, carrera_materia_periodo, aula_con_equipamiento
    ):
        carrera = carrera_materia_periodo["carrera"]
        materia = carrera_materia_periodo["materia"]
        periodo = carrera_materia_periodo["periodo"]
        aula = aula_con_equipamiento["aula"]
        docente = crear_docente_con_disponibilidad(
            client, carrera, materia, aula
        )

        otra_aula = Aula(
            nombre="Aula Docente 2",
            id_locacion=aula.id_locacion,
            capacidad=30,
        )
        db.session.add(otra_aula)
        db.session.commit()

        crear_asignacion_docente(
            aula, periodo, docente, "DOC01", "10:00", "12:00"
        )
        crear_asignacion_docente(
            otra_aula, periodo, docente, "DOC02", "11:00", "13:00"
        )

        conflictos = detectar_conflictos_periodo(periodo.idPeriodo)

        assert len(conflictos) == 1
        assert conflictos[0]["tipo"] == "docente"

    def test_valida_choque_de_docente(
        self, client, seed_data, carrera_materia_periodo, aula_con_equipamiento
    ):
        carrera = carrera_materia_periodo["carrera"]
        materia = carrera_materia_periodo["materia"]
        periodo = carrera_materia_periodo["periodo"]
        aula = aula_con_equipamiento["aula"]
        docente = crear_docente_con_disponibilidad(
            client, carrera, materia, aula
        )

        otra_aula = Aula(
            nombre="Aula Docente 3",
            id_locacion=aula.id_locacion,
            capacidad=30,
        )
        db.session.add(otra_aula)
        db.session.commit()
        crear_asignacion_docente(
            aula, periodo, docente, "DOC03", "10:00", "12:00"
        )

        resultado = validar_asignacion(
            otra_aula.id_aula,
            1,
            "11:00",
            "13:00",
            20,
            id_docente=docente.id_docente,
            fecha_inicio=date(2025, 8, 4),
            fecha_fin=date(2025, 11, 28),
        )

        assert resultado["valido"] is False
        assert any("docente" in error.lower() for error in resultado["errores"])

    def test_advierte_fuera_de_disponibilidad(
        self, client, seed_data, carrera_materia_periodo, aula_con_equipamiento
    ):
        carrera = carrera_materia_periodo["carrera"]
        materia = carrera_materia_periodo["materia"]
        aula = aula_con_equipamiento["aula"]
        docente = crear_docente_con_disponibilidad(
            client, carrera, materia, aula, inicio="08:00", fin="12:00"
        )

        resultado = validar_asignacion(
            aula.id_aula,
            1,
            "13:00",
            "14:00",
            20,
            id_docente=docente.id_docente,
        )

        assert resultado["valido"] is True
        assert any(
            "disponible" in aviso.lower() for aviso in resultado["advertencias"]
        )

    def test_sugerencias_respetan_docente_ocupado(
        self, client, seed_data, carrera_materia_periodo, aula_con_equipamiento
    ):
        carrera = carrera_materia_periodo["carrera"]
        materia = carrera_materia_periodo["materia"]
        periodo = carrera_materia_periodo["periodo"]
        aula = aula_con_equipamiento["aula"]
        docente = crear_docente_con_disponibilidad(
            client, carrera, materia, aula, inicio="08:00", fin="16:00"
        )

        otra_aula = Aula(
            nombre="Aula Docente 4",
            id_locacion=aula.id_locacion,
            capacidad=30,
        )
        db.session.add(otra_aula)
        db.session.commit()

        crear_asignacion_docente(
            aula, periodo, docente, "DOC04", "12:00", "14:00"
        )
        crear_asignacion_docente(
            otra_aula, periodo, docente, "DOC05", "08:00", "10:00"
        )

        asignacion = Asignacion.query.filter_by(materia_codigo="DOC04").one()
        sugerencias = sugerir_horarios(asignacion.id_asignacion)

        assert sugerencias
        assert {"hora_inicio": "08:00", "hora_fin": "10:00"} not in sugerencias
        assert all(
            sugerencia["hora_fin"] <= "16:00" for sugerencia in sugerencias
        )

    def test_formulario_guarda_docente(
        self, client, seed_data, carrera_materia_periodo, aula_con_equipamiento
    ):
        carrera = carrera_materia_periodo["carrera"]
        materia = carrera_materia_periodo["materia"]
        periodo = carrera_materia_periodo["periodo"]
        aula = aula_con_equipamiento["aula"]
        docente = crear_docente_con_disponibilidad(
            client, carrera, materia, aula, inicio="08:00", fin="16:00"
        )

        response = client.post(
            "/asignaciones/nueva",
            data={
                "id_aula": str(aula.id_aula),
                "id_docente": str(docente.id_docente),
                "tipo_uso": "grado",
                "materia_codigo": materia.codigoSiu,
                "docente_responsable": "Juan Pérez",
                "dia_semana": "1",
                "hora_inicio": "09:00",
                "hora_fin": "11:00",
                "fecha_inicio": "2025-08-04",
                "fecha_fin": "2025-11-28",
                "cantidad_asistentes": "20",
                "idPeriodo": str(periodo.idPeriodo),
            },
        )

        assert response.status_code == 302
        asignacion = Asignacion.query.filter_by(
            materia_codigo=materia.codigoSiu
        ).one()
        assert asignacion.id_docente == docente.id_docente


def test_leer_franjas_ignora_filas_incompletas(app):
    datos = {
        "disponibilidad_dia[]": ["1", "2"],
        "disponibilidad_inicio[]": ["08:00", ""],
        "disponibilidad_fin[]": ["12:00", "14:00"],
    }

    with app.test_request_context("/", method="POST", data=datos):
        franjas = _leer_franjas("disponibilidad")

    assert franjas == [(1, "08:00", "12:00")]


def test_error_franjas_permite_rangos_contiguos():
    franjas = [(1, "08:00", "10:00"), (1, "10:00", "12:00")]

    assert _error_franjas(franjas, "disponibilidad") is None


class TestCoherenciaCarrerasMaterias:
    """Las materias del docente deben pertenecer a sus carreras."""

    def _carreras_y_materias(self):
        """Crea tres carreras con una materia cada una."""
        carreras = [
            Carrera(nombre=f"Carrera {letra}", codigo=f"C{letra}")
            for letra in ("A", "B", "C")
        ]
        db.session.add_all(carreras)
        db.session.flush()
        materias = [
            Materia(
                codigoSiu=f"C{letra}101",
                nombre=f"Materia de {letra}",
                idCarrera=carrera.idCarrera,
                modalidad="presencial",
            )
            for letra, carrera in zip(("A", "B", "C"), carreras, strict=True)
        ]
        db.session.add_all(materias)
        db.session.commit()
        return carreras, materias

    def test_agrega_la_carrera_de_una_materia_no_seleccionada(
        self, client, app
    ):
        carreras, materias = self._carreras_y_materias()

        response = client.post(
            "/docentes/nuevo",
            data={
                "nombre": "Juan Pérez",
                "carreras": [
                    str(carreras[0].idCarrera),
                    str(carreras[1].idCarrera),
                ],
                "materias": [
                    str(materias[0].idMateria),
                    str(materias[1].idMateria),
                    str(materias[2].idMateria),
                ],
            },
        )

        assert response.status_code == 302
        docente = Docente.query.one()
        idsCarreras = {carrera.idCarrera for carrera in docente.carreras}
        assert idsCarreras == {
            carreras[0].idCarrera,
            carreras[1].idCarrera,
            carreras[2].idCarrera,
        }
        assert len(docente.materias) == 3

    def test_formulario_marca_la_carrera_de_cada_materia(
        self, client, seed_data, carrera_materia_periodo
    ):
        html = client.get("/docentes/nuevo").get_data(as_text=True)

        assert 'data-id-carrera="' in html
        assert 'id="aviso-materias-docente"' in html
        assert "aplicarFiltroCarrerasDocente" in html
        assert ".check-list label.oculto-filtro" in html
        assert "selector-aplicado" in html
