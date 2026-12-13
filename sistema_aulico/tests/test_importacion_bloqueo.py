"""Tests del bloqueo opcional de importacion y archivos bloqueados."""

import io

from data.modelos import Carrera
from modulos.programacion.importacion_conflictos import (
    _aula_de_comision,
    _conflictos_par_comisiones,
)


def _contexto_minimo():
    """Contexto minimo para renderizar el preview sin datos reales."""
    return {
        "datos": {"carrera": None, "periodo": None, "materias": []},
        "comisiones": [],
        "locaciones": [],
        "dias": {},
        "carreras": [],
        "totalComisiones": 0,
        "virtuales": 0,
        "hibridas": 0,
        "sin_locacion": 0,
        "sin_link": 0,
        "docentes_faltantes": [],
        "conflictos": [{"mensaje": "Choque de prueba"}],
    }


def _preparar_bloqueo(monkeypatch):
    from modulos.programacion import importacion as rutas

    monkeypatch.setattr(
        rutas, "_cargar_datos_importacion", lambda: {"materias": []}
    )
    monkeypatch.setattr(
        rutas,
        "_detectar_conflictos_importacion",
        lambda datos: [{"mensaje": "Choque de prueba"}],
    )
    monkeypatch.setattr(
        rutas, "_contexto_preview", lambda datos, carreras: _contexto_minimo()
    )


def test_confirmar_bloquea_si_hay_conflictos(client, app, monkeypatch):
    _preparar_bloqueo(monkeypatch)

    response = client.post(
        "/importar/confirmar", data={"bloquear_conflictos": "si"}
    )

    assert response.status_code == 200
    assert "se bloqueó" in response.get_data(as_text=True)
    assert "Choque de prueba" in response.get_data(as_text=True)
    assert Carrera.query.count() == 0


def test_mensaje_archivo_permiso_denegado():
    from modulos.programacion import importacion as rutas

    mensaje = rutas._mensaje_error_archivo(PermissionError())

    assert "abierto en Excel" in mensaje


def test_mensaje_archivo_bloqueado_por_windows():
    from modulos.programacion import importacion as rutas

    error = OSError("bloqueado")
    error.winerror = 32

    mensaje = rutas._mensaje_error_archivo(error)

    assert "abierto en Excel" in mensaje


def test_mensaje_archivo_otro_error_de_windows():
    from modulos.programacion import importacion as rutas

    error = OSError("otro")
    error.winerror = 5

    mensaje = rutas._mensaje_error_archivo(error)

    assert "Error al parsear el Excel" in mensaje


def test_mensaje_archivo_generico():
    from modulos.programacion import importacion as rutas

    mensaje = rutas._mensaje_error_archivo(ValueError("formato inválido"))

    assert "formato inválido" in mensaje


def test_mensaje_archivo_planilla_de_docentes():
    from modulos.programacion import importacion as rutas

    error = ValueError(
        "Esta planilla es de docentes. Importala desde Docentes > Planilla."
    )

    mensaje = rutas._mensaje_error_archivo(error)

    assert mensaje == (
        "Esta planilla es de docentes. Importala desde Docentes > Planilla."
    )


def test_importar_avisa_si_el_archivo_esta_bloqueado(client, monkeypatch):
    from modulos.programacion import importacion as rutas

    def fallar(archivo):
        raise PermissionError("bloqueado")

    monkeypatch.setattr(rutas, "_parsear_archivo_subido", fallar)

    response = client.post(
        "/importar",
        data={"archivo": (io.BytesIO(b"x"), "abierto.xlsx")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )

    assert "abierto en Excel" in response.get_data(as_text=True)


def test_preview_muestra_bloqueo_de_conflictos(client, monkeypatch, tmp_path):
    from modulos.programacion import importacion as rutas

    monkeypatch.setattr(rutas, "get_data_path", lambda: str(tmp_path))
    monkeypatch.setattr(
        rutas,
        "parsear_excel",
        lambda ruta: {"carrera": "Test", "periodo": None, "materias": []},
    )

    response = client.post(
        "/importar",
        data={"archivo": (io.BytesIO(b"x"), "test.xlsx")},
        content_type="multipart/form-data",
    )

    assert "Bloquear la importación si hay conflictos" in response.get_data(
        as_text=True
    )


def test_aula_de_comision_sin_locacion_devuelve_none():
    comision = {"locacion": None, "aula": "B103"}

    assert _aula_de_comision(comision) is None


def test_conflictos_par_comisiones_sin_aula_ni_docente_comun():
    comision_a = {
        "dia": "Lunes",
        "inicio": "10:00",
        "fin": "12:00",
        "modalidad": "presencial",
        "locacion": "Anasagasti",
        "aula": "B103",
        "docente": "Ana Pérez",
        "codigo": "MAT01",
    }
    comision_b = {
        **comision_a,
        "aula": "B202",
        "docente": "Bruno Gómez",
        "codigo": "MAT02",
    }

    assert _conflictos_par_comisiones(comision_a, comision_b) == []
