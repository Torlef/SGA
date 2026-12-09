"""Tests de las paginas de error y de la validacion de archivos."""

import io

from models.database import Usuario, db


def _crear_usuario(nombre, password, rol):
    """Crea un usuario de prueba."""
    usuario = Usuario(nombre=nombre, rol=rol, activo=True)
    usuario.set_password(password)
    db.session.add(usuario)
    db.session.commit()
    return usuario


def test_error_404_muestra_pagina_propia(client):
    response = client.get("/ruta-inexistente")

    assert response.status_code == 404
    assert "Página no encontrada" in response.get_data(as_text=True)


def test_error_403_muestra_pagina_propia(app, client):
    _crear_usuario("docente_error", "clave-segura", "docente")
    app.config["AUTH_ENABLED"] = True
    try:
        client.post(
            "/login",
            data={"nombre": "docente_error", "password": "clave-segura"},
        )

        response = client.get("/usuarios")

        assert response.status_code == 403
        assert "Acceso denegado" in response.get_data(as_text=True)
    finally:
        app.config["AUTH_ENABLED"] = False


def test_error_500_muestra_pagina_propia(app, client):
    @app.route("/error-forzado")
    def error_forzado():
        raise RuntimeError("fallo de prueba")

    app.config["PROPAGATE_EXCEPTIONS"] = False
    response = client.get("/error-forzado")

    assert response.status_code == 500
    assert "Error interno" in response.get_data(as_text=True)


def test_error_413_informa_el_limite(app, client):
    app.config["MAX_CONTENT_LENGTH"] = 10
    try:
        response = client.post(
            "/importar",
            data={"archivo": (io.BytesIO(b"x" * 100), "grande.xlsx")},
            content_type="multipart/form-data",
        )
    finally:
        app.config.pop("MAX_CONTENT_LENGTH", None)

    assert response.status_code == 413
    assert "supera el límite" in response.get_data(as_text=True)


def test_importar_rechaza_un_xlsx_corrupto(client):
    response = client.post(
        "/importar",
        data={"archivo": (io.BytesIO(b"no es un excel"), "roto.xlsx")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )

    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Error al parsear el Excel" in html
