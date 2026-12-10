"""Blueprint principal y utilidades compartidas de las rutas del SGA."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from flask import Blueprint, request

from services.logica import horarios_se_superponen

bp = Blueprint("main", __name__)

TIPOS_USO_VALIDOS = {"grado", "posgrado", "evento"}
MODALIDADES_VALIDAS = {"presencial", "virtual", "hibrida"}
CUPO_MAXIMO = 200
ROLES_VALIDOS = {"direccion", "secretaria", "docente"}
DIAS_POR_SEMANA = 7
SEGUNDOS_POR_HORA = 3600
MAX_EQUIPAMIENTO_ITEM = 20
HORAS_RETENCION_IMPORTACIONES = 24
RESPALDOS_A_CONSERVAR = 20
MINIMO_DUPLICADOS = 2
RESPALDOS_A_MOSTRAR = 50
ESPERA_BLOQUEO_BASE = 0.5
PAGINACION_POR_DEFECTO = 25
PAGINACION_MAXIMA = 100
FRECUENCIAS_VALIDAS = {1, 2, 3, 4}
MAXIMO_SESIONES = 20
LOGIN_VENTANA_SEGUNDOS = 300
LOGIN_INTENTOS_DEFECTO = 5
LOGIN_BLOQUEO_SEGUNDOS = 300
LONGITUD_TOKEN_CSRF = 32
LONGITUD_TOKEN_IMPORTACION = 16
LONGITUD_MINIMA_PASSWORD = 8
LIMITE_SUBIDA_MB = 10
CAPACIDAD_AULA_PREDETERMINADA = 30
CUPO_PREDETERMINADO = 30
MESES_POR_CUATRIMESTRE = 6
FIN_PRIMER_CUATRIMESTRE = 30
FIN_SEGUNDO_CUATRIMESTRE = 31
INICIO_HORA_ISO = 11
FIN_HORA_ISO = 16
ENDPOINTS_SOLO_LECTURA = {
    "main.index",
    "main.calendario",
    "main.api_asignaciones_json",
    "main.conflictos",
    "main.exportar_csv",
}
ENDPOINTS_PERFIL = {"main.perfil"}
INTENTOS_LOGIN: dict[str, dict[str, Any]] = {}


def _hora_desde_iso(marca: str) -> str:
    """Extrae la hora HH:MM de una marca temporal ISO 8601.

    Args:
        marca: Marca temporal en formato ISO, por ejemplo
            ``2025-08-04T15:00:00``.

    Returns:
        str: Hora en formato HH:MM.
    """
    return marca[INICIO_HORA_ISO:FIN_HORA_ISO]


def _entero_opcional(valor: Any) -> int | None:
    """Convierte un valor a entero o -1 si es invalido.

    Args:
        valor: Valor a convertir.

    Returns:
        int | None: Entero, None si esta vacio o -1 si es invalido.
    """
    if valor in (None, ""):
        return None
    try:
        return int(valor)
    except (TypeError, ValueError):
        return -1


def _texto_opcional(campo: str) -> str | None:
    """Lee un campo de texto del formulario y lo devuelve limpio.

    Args:
        campo: Nombre del campo en ``request.form``.

    Returns:
        str | None: Texto sin espacios, o ``None`` si queda vacio.
    """
    return request.form.get(campo, "").strip() or None


def _entero_formulario(campo: str) -> int | None:
    """Lee un campo entero opcional del formulario.

    Args:
        campo: Nombre del campo en ``request.form``.

    Returns:
        int | None: Entero convertido, o ``None`` si el campo esta vacio.
    """
    valor = request.form.get(campo)
    return int(valor) if valor else None


def _fecha_formulario(campo: str) -> date:
    """Convierte un campo de fecha del formulario.

    Args:
        campo: Nombre del campo en ``request.form``.

    Returns:
        date: Fecha parseada con formato ``YYYY-MM-DD``.
    """
    return datetime.strptime(request.form[campo], "%Y-%m-%d").date()


def _fecha_opcional(campo: str) -> date | None:
    """Convierte un campo de fecha opcional.

    Args:
        campo: Nombre del campo en ``request.form``.

    Returns:
        date | None: Fecha parseada, o None si falta o es invalida.
    """
    valor = request.form.get(campo, "").strip()
    if not valor:
        return None
    try:
        return datetime.strptime(valor, "%Y-%m-%d").date()
    except ValueError:
        return None


def _horas_superpuestas(
    inicio_a: str, fin_a: str, inicio_b: str, fin_b: str
) -> bool:
    """Indica si dos rangos HH:MM se superponen.

    Args:
        inicio_a: Hora de inicio del primer rango.
        fin_a: Hora de fin del primer rango.
        inicio_b: Hora de inicio del segundo rango.
        fin_b: Hora de fin del segundo rango.

    Returns:
        bool: True si los rangos se superponen.
    """
    try:
        return horarios_se_superponen(inicio_a, fin_a, inicio_b, fin_b)
    except (TypeError, ValueError):
        return False


def _link_virtual_valido(link: str | None) -> bool:
    """Indica si un link virtual usa un esquema http o https.

    Args:
        link: URL opcional cargada en el formulario.

    Returns:
        bool: True si el link esta vacio o es http/https.
    """
    if not link:
        return True
    return link.startswith("http://") or link.startswith("https://")


def _ids_formulario(campo: str) -> list[int]:
    """Obtiene los IDs numericos seleccionados en un campo multiple.

    Args:
        campo: Nombre del campo del formulario.

    Returns:
        list: IDs validos como enteros.
    """
    return [
        int(valor) for valor in request.form.getlist(campo) if valor.isdigit()
    ]
