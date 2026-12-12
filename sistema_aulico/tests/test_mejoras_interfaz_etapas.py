"""Pruebas de chips, paginacion y acciones masivas por filtros."""

from datetime import date

from data.modelos import Asignacion, Carrera, Materia, db


def _materias(carrera, cantidad):
    for indice in range(cantidad):
        db.session.add(
            Materia(
                codigoSiu=f"PAG{indice + 1:03d}",
                nombre=f"Materia paginada {indice + 1}",
                idCarrera=carrera.idCarrera,
                modalidad="presencial",
            )
        )
    db.session.commit()


def _asignacion(periodo, carrera, codigo, modalidad="presencial"):
    return Asignacion(
        tipo_uso="grado",
        materia_codigo=codigo,
        dia_semana=1,
        hora_inicio="10:00",
        hora_fin="12:00",
        fecha_inicio=date(2025, 8, 4),
        fecha_fin=date(2025, 11, 28),
        cantidad_asistentes=20,
        idCarrera=carrera.idCarrera,
        idPeriodo=periodo.idPeriodo,
        modalidad=modalidad,
    )


def test_listados_muestran_resumen_de_filtros(
    client, app, carrera_materia_periodo
):
    html = client.get(
        f"/materias?carrera={carrera_materia_periodo['carrera'].idCarrera}"
    ).get_data(as_text=True)

    assert "data-resumen-filtros" in html
    assert 'data-total="1"' in html


def test_materias_pagina_y_conserva_filtros(
    client, app, carrera_materia_periodo
):
    carrera = carrera_materia_periodo["carrera"]
    _materias(carrera, 30)

    html = client.get(
        f"/materias?carrera={carrera.idCarrera}&per_page=10"
    ).get_data(as_text=True)
    assert "Página 1 de 4" in html
    assert 'data-total="31"' in html

    html = client.get(
        f"/materias?carrera={carrera.idCarrera}&per_page=10&page=2"
    ).get_data(as_text=True)
    assert "Página 2 de 4" in html


def test_formulario_masivo_tiene_seleccionar_todo(client, seed_data):
    html = client.get("/asignaciones").get_data(as_text=True)

    assert 'name="seleccionar_todo"' in html
    assert "Seleccionar todo lo filtrado" in html
    assert "barra-masiva" in html


def test_masivo_seleccionar_todo_respeta_filtros(
    client, app, carrera_materia_periodo
):
    periodo = carrera_materia_periodo["periodo"]
    carrera = carrera_materia_periodo["carrera"]
    otra = Carrera(nombre="Carrera masiva", codigo="MAS")
    db.session.add(otra)
    db.session.flush()
    db.session.add_all(
        [
            _asignacion(periodo, carrera, "MAS101"),
            _asignacion(periodo, otra, "MAS102"),
        ]
    )
    db.session.commit()

    response = client.post(
        f"/asignaciones/masivas?carrera={carrera.idCarrera}",
        data={
            "seleccionar_todo": "1",
            "accion": "modalidad",
            "modalidad": "virtual",
        },
    )

    assert response.status_code == 302
    primera = Asignacion.query.filter_by(materia_codigo="MAS101").one()
    segunda = Asignacion.query.filter_by(materia_codigo="MAS102").one()
    assert primera.modalidad == "virtual"
    assert segunda.modalidad == "presencial"
