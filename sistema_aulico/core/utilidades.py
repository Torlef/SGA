"""Utilidades de formularios compartidas por las rutas del SGA."""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from typing import Any

from flask import request, url_for

from core.blueprint import bp
from core.constantes import CUPO_MAXIMO, MINUTOS_POR_HORA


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


def hora_a_minutos(hora_str: str) -> int:
    """Convierte una hora en formato HH:MM a minutos desde medianoche.

    Args:
        hora_str: Hora en formato HH:MM (por ejemplo, ``"14:30"``).

    Returns:
        int: Cantidad de minutos desde medianoche.
    """
    horas, minutos = map(int, hora_str.split(":"))
    return horas * MINUTOS_POR_HORA + minutos


def normalizar_texto(texto: object) -> str:
    """Normaliza un texto quitando acentos y espacios extra.

    Args:
        texto: Valor a normalizar.

    Returns:
        str: Texto en minusculas, sin acentos ni espacios extra. Retorna
            una cadena vacia si el valor no es un string.
    """
    if not texto or not isinstance(texto, str):
        return ""
    texto = texto.strip().lower()
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(
        caracter for caracter in texto if not unicodedata.combining(caracter)
    )
    return re.sub(r"\s+", " ", texto)


def registrar_contexto_plantillas() -> None:
    """Registra helpers de paginacion y limites para las plantillas."""

    @bp.app_context_processor
    def _inyectar_contexto() -> dict[str, Any]:
        """Expone helpers comunes a todas las plantillas.

        Returns:
            dict: Helpers y constantes disponibles en Jinja.
        """

        def url_pagina(numero: int) -> str:
            """Genera la URL de una pagina conservando los filtros.

            Args:
                numero: Numero de pagina solicitado.

            Returns:
                str: URL de la pagina indicada.
            """
            argumentos = request.args.to_dict()
            argumentos["page"] = numero
            return url_for(request.endpoint, **argumentos)

        return {"url_pagina": url_pagina, "cupo_maximo": CUPO_MAXIMO}
