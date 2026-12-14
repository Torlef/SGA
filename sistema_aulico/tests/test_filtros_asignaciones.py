"""Tests de filtros y orden del listado de asignaciones."""

from datetime import date

from data.modelos import Asignacion, Carrera, Docente, Periodo, db


def _filas(html):
    """Devuelve solo el contenido de la tabla de asignaciones."""
    if "<tbody" not in html:
        return ""
    return html.split("<tbody", 1)[1].split("</tbody>", 1)[0]


def _asignacion(
    periodo,
    *,
    codigo,
    dia=1,
    inicio="10:00",
    fin="12:00",
    carrera=None,
    docente=None,
    modalidad="presencial",
):
    """Crea una asignacion con los campos usados por los filtros."""
    return Asignacion(
        id_aula=None,
        tipo_uso="grado",
        materia_codigo=codigo,
        dia_semana=dia,
        hora_inicio=inicio,
        hora_fin=fin,
        fecha_inicio=date(2025, 8, 4),
        fecha_fin=date(2025, 11, 28),
        cantidad_asistentes=20,
        idCarrera=carrera.idCarrera if carrera else None,
        id_docente=docente.id_docente if docente else None,
        idPeriodo=periodo.idPeriodo,
        modalidad=modalidad,
    )


def test_filtra_por_anio_plan_y_busqueda_de_materia(
    client, app, carrera_materia_periodo
):
    materia = carrera_materia_periodo["materia"]
    periodo = carrera_materia_periodo["periodo"]
    materia.anioPlan = 2
    db.session.add(
        _asignacion(
            periodo,
            codigo=materia.codigoSiu,
            carrera=carrera_materia_periodo["carrera"],
        )
    )
    db.session.commit()
    asignacion = Asignacion.query.one()
    asignacion.idMateria = materia.idMateria
    db.session.commit()

    html = client.get(f"/asignaciones?anioPlan=2&q={materia.nombre}").get_data(
        as_text=True
    )

    assert materia.codigoSiu in _filas(html)
    assert "Recursada" not in _filas(html)


def test_filtra_solo_sin_docente(client, app, carrera_materia_periodo):
    periodo = carrera_materia_periodo["periodo"]
    db.session.add(
        _asignacion(
            periodo,
            codigo="SIND101",
            carrera=carrera_materia_periodo["carrera"],
        )
    )
    db.session.commit()

    html = client.get("/asignaciones?sin_docente=1").get_data(as_text=True)

    assert "SIND101" in _filas(html)


def _preparar(app, carrera_materia_periodo):
    """Crea dos carreras, dos docentes y tres asignaciones."""
    periodo = carrera_materia_periodo["periodo"]
    carreraA = carrera_materia_periodo["carrera"]
    carreraB = Carrera(nombre="Otra carrera", codigo="OC")
    docenteA = Docente(nombre="Docente A")
    docenteB = Docente(nombre="Docente B")
    db.session.add_all([carreraB, docenteA, docenteB])
    db.session.flush()
    db.session.add_all(
        [
            _asignacion(
                periodo,
                codigo="AAA",
                carrera=carreraA,
                docente=docenteA,
                dia=1,
                inicio="10:00",
            ),
            _asignacion(
                periodo,
                codigo="BBB",
                carrera=carreraB,
                docente=docenteB,
                dia=2,
                inicio="08:00",
                modalidad="virtual",
            ),
            _asignacion(
                periodo,
                codigo="CCC",
                carrera=carreraA,
                docente=docenteB,
                dia=3,
                inicio="14:00",
            ),
        ]
    )
    db.session.commit()
    return {
        "periodo": periodo,
        "carreraA": carreraA,
        "carreraB": carreraB,
        "docenteA": docenteA,
        "docenteB": docenteB,
    }


def test_filtra_por_carrera(client, app, carrera_materia_periodo):
    datos = _preparar(app, carrera_materia_periodo)

    html = client.get(
        f"/asignaciones?carrera={datos['carreraB'].idCarrera}"
    ).get_data(as_text=True)

    assert "BBB" in _filas(html)
    assert "AAA" not in _filas(html)


def test_filtra_por_docente(client, app, carrera_materia_periodo):
    datos = _preparar(app, carrera_materia_periodo)

    html = client.get(
        f"/asignaciones?docente={datos['docenteA'].id_docente}"
    ).get_data(as_text=True)

    assert "AAA" in _filas(html)
    assert "BBB" not in _filas(html)


def test_filtra_por_modalidad(client, app, carrera_materia_periodo):
    _preparar(app, carrera_materia_periodo)

    html = client.get("/asignaciones?modalidad=virtual").get_data(as_text=True)

    assert "BBB" in _filas(html)
    assert "AAA" not in _filas(html)


def test_filtra_por_periodo(client, app, carrera_materia_periodo):
    datos = _preparar(app, carrera_materia_periodo)

    html = client.get(
        f"/asignaciones?periodo={datos['periodo'].idPeriodo}"
    ).get_data(as_text=True)

    filas = _filas(html)
    assert "AAA" in filas and "BBB" in filas and "CCC" in filas


def test_modalidad_invalida_se_ignora(client, app, carrera_materia_periodo):
    _preparar(app, carrera_materia_periodo)

    response = client.get("/asignaciones?modalidad=inventada")

    assert response.status_code == 200
    assert "AAA" in _filas(response.get_data(as_text=True))


def test_ordena_por_materia_ascendente_y_descendente(
    client, app, carrera_materia_periodo
):
    _preparar(app, carrera_materia_periodo)

    ascendente = client.get(
        "/asignaciones?orden=materia&dir=asc&sin_aula=1"
    ).get_data(as_text=True)
    descendente = client.get(
        "/asignaciones?orden=materia&dir=desc&sin_aula=1"
    ).get_data(as_text=True)

    filasAscendente = _filas(ascendente)
    filasDescendente = _filas(descendente)
    assert filasAscendente.index("AAA") < filasAscendente.index("BBB")
    assert filasDescendente.index("BBB") < filasDescendente.index("AAA")


def test_ordenes_validos_responden(client, app, carrera_materia_periodo):
    _preparar(app, carrera_materia_periodo)

    for orden in ("dia", "docente", "aula", "carrera", "desconocido"):
        response = client.get(f"/asignaciones?orden={orden}&sin_aula=1")
        html = response.get_data(as_text=True)
        assert response.status_code == 200
        assert "AAA" in _filas(html)


def test_paginacion_conserva_filtros(client, app, carrera_materia_periodo):
    datos = _preparar(app, carrera_materia_periodo)

    html = client.get(
        f"/asignaciones?carrera={datos['carreraA'].idCarrera}"
        "&per_page=1&page=1"
    ).get_data(as_text=True)

    assert f"carrera={datos['carreraA'].idCarrera}" in html
    assert "page=2" in html


def test_filtro_por_periodo_inexistente_no_rompe(
    client, app, carrera_materia_periodo
):
    _preparar(app, carrera_materia_periodo)

    response = client.get("/asignaciones?periodo=9999")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "AAA" not in _filas(html)


def test_periodo_adicional_no_afecta_otros(
    client, app, carrera_materia_periodo
):
    _preparar(app, carrera_materia_periodo)
    otro = Periodo(nombre="Otro", anio=2026, cuatrimestre=1)
    db.session.add(otro)
    db.session.commit()

    html = client.get(f"/asignaciones?periodo={otro.idPeriodo}").get_data(
        as_text=True
    )

    filas = _filas(html)
    assert "AAA" not in filas
    assert "BBB" not in filas
    assert "CCC" not in filas
