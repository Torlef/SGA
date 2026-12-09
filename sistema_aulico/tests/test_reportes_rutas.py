"""Tests de las rutas HTTP de generacion y descarga de reportes."""

import os

from openpyxl import Workbook

from models.database import Reporte, db


class TestGenerarReporte:
    """Generacion de reportes desde el formulario."""

    def test_genera_reporte_y_registra_la_descarga(
        self,
        client,
        monkeypatch,
        tmp_path,
        asignacion_ejemplo,
        seed_data,
        carrera_materia_periodo,
    ):
        from routes import reportes as rutas

        monkeypatch.setattr(rutas, "get_data_path", lambda: str(tmp_path))
        periodo = carrera_materia_periodo["periodo"]
        locacion = seed_data["locaciones"][0]

        response = client.post(
            "/reportes/generar",
            data={
                "idPeriodo": str(periodo.idPeriodo),
                "locaciones": [str(locacion.id_locacion)],
            },
        )

        assert response.status_code == 302
        reporte = Reporte.query.one()
        assert reporte.idPeriodo == periodo.idPeriodo
        assert reporte.idLocacion == locacion.id_locacion
        assert os.path.exists(reporte.rutaArchivo)

    def test_sin_periodo_muestra_error(
        self, client, seed_data, tmp_path, monkeypatch
    ):
        from routes import reportes as rutas

        monkeypatch.setattr(rutas, "get_data_path", lambda: str(tmp_path))
        locacion = seed_data["locaciones"][0]

        response = client.post(
            "/reportes/generar",
            data={"locaciones": [str(locacion.id_locacion)]},
            follow_redirects=True,
        )

        html = response.get_data(as_text=True)
        assert "seleccionar un periodo" in html.lower()
        assert Reporte.query.count() == 0

    def test_sin_locaciones_muestra_error(
        self, client, seed_data, tmp_path, monkeypatch
    ):
        from routes import reportes as rutas

        monkeypatch.setattr(rutas, "get_data_path", lambda: str(tmp_path))

        response = client.post(
            "/reportes/generar",
            data={"idPeriodo": "1"},
            follow_redirects=True,
        )

        html = response.get_data(as_text=True)
        assert "al menos una locacion" in html.lower()
        assert Reporte.query.count() == 0

    def test_sin_datos_muestra_advertencia(
        self,
        client,
        monkeypatch,
        tmp_path,
        seed_data,
        carrera_materia_periodo,
    ):
        from routes import reportes as rutas

        monkeypatch.setattr(rutas, "get_data_path", lambda: str(tmp_path))
        periodo = carrera_materia_periodo["periodo"]
        locacion = seed_data["locaciones"][1]

        response = client.post(
            "/reportes/generar",
            data={
                "idPeriodo": str(periodo.idPeriodo),
                "locaciones": [str(locacion.id_locacion)],
            },
            follow_redirects=True,
        )

        html = response.get_data(as_text=True)
        assert "no hay datos" in html.lower()
        assert Reporte.query.count() == 0


class TestDescargarReporte:
    """Descarga del archivo Excel de un reporte."""

    def test_descarga_reporte_existente(
        self, client, tmp_path, seed_data, carrera_materia_periodo
    ):
        periodo = carrera_materia_periodo["periodo"]
        locacion = seed_data["locaciones"][0]
        ruta = os.path.join(str(tmp_path), "reporte.xlsx")
        Workbook().save(ruta)
        reporte = Reporte(
            idPeriodo=periodo.idPeriodo,
            idLocacion=locacion.id_locacion,
            nombreHoja="Reporte",
            rutaArchivo=ruta,
        )
        db.session.add(reporte)
        db.session.commit()

        response = client.get(f"/reportes/{reporte.idReporte}/descargar")

        assert response.status_code == 200
        assert "attachment" in response.headers["Content-Disposition"]
        assert response.data

    def test_archivo_faltante_redirige_con_error(
        self, client, tmp_path, seed_data, carrera_materia_periodo
    ):
        periodo = carrera_materia_periodo["periodo"]
        locacion = seed_data["locaciones"][0]
        reporte = Reporte(
            idPeriodo=periodo.idPeriodo,
            idLocacion=locacion.id_locacion,
            nombreHoja="Reporte",
            rutaArchivo=os.path.join(str(tmp_path), "no_existe.xlsx"),
        )
        db.session.add(reporte)
        db.session.commit()

        response = client.get(
            f"/reportes/{reporte.idReporte}/descargar",
            follow_redirects=True,
        )

        html = response.get_data(as_text=True)
        assert "no existe" in html.lower()
