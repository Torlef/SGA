"""Tests de las rutas HTTP de creacion y restauracion de respaldos."""


def test_crear_backup_exige_confirmacion(client):
    response = client.post("/backups/crear", follow_redirects=True)

    html = response.get_data(as_text=True)
    assert "Debes confirmar" in html


def test_crear_backup_con_confirmacion(client, monkeypatch):
    from modulos.admin import respaldos

    monkeypatch.setattr(
        respaldos, "_crear_respaldo", lambda *args, **kwargs: "respaldo.db"
    )

    response = client.post(
        "/backups/crear",
        data={"confirmar": "si"},
        follow_redirects=True,
    )

    html = response.get_data(as_text=True)
    assert "Respaldo creado correctamente." in html


def test_crear_backup_fallido_muestra_error(client, monkeypatch):
    from modulos.admin import respaldos

    monkeypatch.setattr(
        respaldos, "_crear_respaldo", lambda *args, **kwargs: None
    )

    response = client.post(
        "/backups/crear",
        data={"confirmar": "si"},
        follow_redirects=True,
    )

    html = response.get_data(as_text=True)
    assert "No se pudo crear el respaldo." in html


def test_restaurar_backup_exige_confirmacion(client):
    response = client.post(
        "/backups/backup_test.db/restaurar",
        follow_redirects=True,
    )

    html = response.get_data(as_text=True)
    assert "Debes confirmar" in html


def test_restaurar_backup_con_confirmacion(client, monkeypatch):
    from modulos.admin import respaldos

    monkeypatch.setattr(
        respaldos,
        "_restaurar_respaldo",
        lambda nombre: (True, f"Respaldo '{nombre}' restaurado."),
    )

    response = client.post(
        "/backups/backup_test.db/restaurar",
        data={"confirmar": "si"},
        follow_redirects=True,
    )

    html = response.get_data(as_text=True)
    assert "restaurado" in html.lower()


def test_restaurar_backup_fallido_muestra_error(client, monkeypatch):
    from modulos.admin import respaldos

    monkeypatch.setattr(
        respaldos,
        "_restaurar_respaldo",
        lambda nombre: (False, "No se pudo restaurar."),
    )

    response = client.post(
        "/backups/backup_test.db/restaurar",
        data={"confirmar": "si"},
        follow_redirects=True,
    )

    html = response.get_data(as_text=True)
    assert "No se pudo restaurar." in html


def test_restaurar_nombre_invalido(client, monkeypatch, tmp_path):
    from data import respaldos as servicio_respaldos

    monkeypatch.setattr(
        servicio_respaldos, "get_data_path", lambda: str(tmp_path)
    )

    response = client.post(
        "/backups/nombre-invalido/restaurar",
        data={"confirmar": "si"},
        follow_redirects=True,
    )

    html = response.get_data(as_text=True)
    assert "Nombre de respaldo inválido." in html


def test_restaurar_respaldo_inexistente(client, monkeypatch, tmp_path):
    from data import respaldos as servicio_respaldos

    monkeypatch.setattr(
        servicio_respaldos, "get_data_path", lambda: str(tmp_path)
    )

    response = client.post(
        "/backups/backup_inexistente.db/restaurar",
        data={"confirmar": "si"},
        follow_redirects=True,
    )

    html = response.get_data(as_text=True)
    assert "El respaldo no existe." in html
