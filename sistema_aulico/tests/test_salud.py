"""Tests del endpoint de salud del SGA."""

from modulos.admin import salud


def test_health_responde_ok(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.get_json() == {
        "estado": "ok",
        "version": "1.0.0",
        "base": "ok",
    }


def test_health_no_requiere_sesion(app):
    app.config["AUTH_ENABLED"] = True
    client = app.test_client()

    response = client.get("/health")

    assert response.status_code == 200


def test_health_responde_503_si_la_base_falla(client, monkeypatch):
    class _BaseRota:
        class engine:
            @staticmethod
            def connect():
                raise RuntimeError("sin base")

    monkeypatch.setattr(salud, "db", _BaseRota())

    response = client.get("/health")

    assert response.status_code == 503
    assert response.get_json()["estado"] == "error"
    assert response.get_json()["base"] == "error"
