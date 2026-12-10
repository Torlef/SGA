"""Tests de cobertura del arranque, rutas base y configuracion."""

import os
import sys
from pathlib import Path

from core import paths

RAIZ = Path(__file__).resolve().parents[1]


def _crear(
    tmp_path,
    monkeypatch,
    *,
    secret="clave-de-prueba",
    admin_password="admin-de-prueba",
):
    """Crea la aplicacion con rutas temporales y variables controladas."""
    import app as app_module

    monkeypatch.setattr(app_module, "get_base_path", lambda: str(RAIZ))
    monkeypatch.setattr(app_module, "get_data_path", lambda: str(tmp_path))
    monkeypatch.setattr(app_module, "_cargar_env_local", lambda: None)
    if secret is None:
        monkeypatch.delenv("SGA_SECRET_KEY", raising=False)
    else:
        monkeypatch.setenv("SGA_SECRET_KEY", secret)
    if admin_password is None:
        monkeypatch.delenv("SGA_ADMIN_PASSWORD", raising=False)
    else:
        monkeypatch.setenv("SGA_ADMIN_PASSWORD", admin_password)
    return app_module.create_app()


def _log(tmp_path):
    """Lee el log de arranque escrito en el directorio temporal."""
    return (tmp_path / "sga.log").read_text(encoding="utf-8")


def test_get_base_path_empaquetado(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", r"C:\bundle", raising=False)

    assert paths.get_base_path() == r"C:\bundle"


def test_get_data_path_empaquetado(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\dist\SGA.exe", raising=False)

    assert paths.get_data_path() == r"C:\dist"


def test_paths_en_ejecucion_normal(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)

    esperado = os.path.abspath(
        os.path.join(os.path.dirname(paths.__file__), os.pardir)
    )
    assert paths.get_base_path() == esperado
    assert paths.get_data_path() == esperado


def test_cargar_env_local_lee_archivo(tmp_path, monkeypatch):
    import app as app_module

    base = tmp_path / "base"
    base.mkdir()
    monkeypatch.setattr(app_module, "get_data_path", lambda: str(tmp_path))
    monkeypatch.setattr(app_module, "get_base_path", lambda: str(base))
    monkeypatch.delenv("SGA_TEST_LOCAL", raising=False)
    monkeypatch.setenv("SGA_TEST_EXISTENTE", "original")
    (tmp_path / ".env").write_text(
        "# comentario\n"
        "\n"
        "SGA_TEST_LOCAL=valor\n"
        "SGA_TEST_EXISTENTE=nuevo\n"
        "SGA_TEST_INVALIDO\n",
        encoding="utf-8",
    )

    app_module._cargar_env_local()

    assert os.environ["SGA_TEST_LOCAL"] == "valor"
    assert os.environ["SGA_TEST_EXISTENTE"] == "original"


def test_create_app_sin_secret_genera_clave(tmp_path, monkeypatch):
    aplicacion = _crear(tmp_path, monkeypatch, secret=None)

    assert aplicacion.config["SECRET_KEY"]
    assert "SGA_SECRET_KEY no está definida" in _log(tmp_path)


def test_create_app_genera_password_inicial(tmp_path, monkeypatch):
    _crear(tmp_path, monkeypatch, admin_password=None)

    assert "Contraseña inicial generada" in _log(tmp_path)


def test_create_app_no_duplica_admin(tmp_path, monkeypatch):
    from data.modelos import Usuario

    _crear(tmp_path, monkeypatch)
    aplicacion = _crear(tmp_path, monkeypatch)

    with aplicacion.app_context():
        assert Usuario.query.count() == 1


def test_advertir_duplicados_registra_aviso(tmp_path, monkeypatch):
    import app as app_module

    aplicacion = _crear(tmp_path, monkeypatch)

    class _Consulta:
        def group_by(self, *argumentos, **opciones):
            return self

        def having(self, *argumentos, **opciones):
            return self

        def count(self):
            return 1

    class _Sesion:
        def query(self, *argumentos, **opciones):
            return _Consulta()

    class _Db:
        session = _Sesion()

    monkeypatch.setattr(app_module, "db", _Db())

    with aplicacion.app_context():
        app_module._advertir_duplicados()

    assert "Datos duplicados" in _log(tmp_path)


def test_respaldar_al_iniciar_registra_error(tmp_path, monkeypatch):
    import app as app_module

    aplicacion = _crear(tmp_path, monkeypatch)

    def fallar():
        raise RuntimeError("fallo de respaldo")

    monkeypatch.setattr("data.respaldos.respaldar_al_iniciar", fallar)

    with aplicacion.app_context():
        app_module._respaldar_al_iniciar()

    assert "No se pudo crear el respaldo automatico." in _log(tmp_path)
