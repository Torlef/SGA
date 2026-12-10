"""Autenticacion, CSRF, roles y usuarios del SGA."""

from __future__ import annotations

import hmac
import secrets
import time
from typing import Any

from flask import (
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask.typing import ResponseReturnValue

from core.blueprint import bp
from core.constantes import (
    CUPO_MAXIMO,
    ENDPOINTS_PERFIL,
    ENDPOINTS_SOLO_LECTURA,
    INTENTOS_LOGIN,
    LOGIN_BLOQUEO_SEGUNDOS,
    LOGIN_INTENTOS_DEFECTO,
    LOGIN_VENTANA_SEGUNDOS,
    LONGITUD_MINIMA_PASSWORD,
    LONGITUD_TOKEN_CSRF,
    ROLES_VALIDOS,
)
from data.modelos import AuditoriaBackup, Usuario, db


def _clave_login() -> str:
    """Retorna la clave de rate limiting del login.

    Returns:
        str: IP del cliente o "desconocido".
    """
    return request.remote_addr or "desconocido"


def _login_bloqueado(clave: str) -> bool:
    """Indica si la IP esta bloqueada por intentos fallidos.

    Args:
        clave: Clave del cliente.

    Returns:
        bool: True si el cliente esta bloqueado.
    """
    datos = INTENTOS_LOGIN.get(clave)
    if not datos:
        return False
    ahora = time.time()
    if datos.get("bloqueado_hasta", 0) > ahora:
        return True
    ventana = current_app.config.get("LOGIN_VENTANA", LOGIN_VENTANA_SEGUNDOS)
    datos["fallos"] = [
        instante
        for instante in datos.get("fallos", [])
        if ahora - instante < ventana
    ]
    return False


def _registrar_fallo_login(clave: str) -> None:
    """Registra un intento fallido y bloquea si supera el maximo.

    Args:
        clave: Clave del cliente.
    """
    datos = INTENTOS_LOGIN.setdefault(
        clave, {"fallos": [], "bloqueado_hasta": 0}
    )
    datos["fallos"].append(time.time())
    maximo = current_app.config.get(
        "LOGIN_MAX_INTENTOS", LOGIN_INTENTOS_DEFECTO
    )
    if len(datos["fallos"]) >= maximo:
        bloqueo = current_app.config.get(
            "LOGIN_BLOQUEO", LOGIN_BLOQUEO_SEGUNDOS
        )
        datos["bloqueado_hasta"] = time.time() + bloqueo
        datos["fallos"] = []


def _limpiar_intentos_login(clave: str) -> None:
    """Limpia los intentos fallidos tras un login correcto.

    Args:
        clave: Clave del cliente.
    """
    INTENTOS_LOGIN.pop(clave, None)


def _obtener_csrf_token() -> str:
    """Obtiene o crea el token CSRF de la sesion actual.

    Returns:
        str: Token CSRF vigente.
    """
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(LONGITUD_TOKEN_CSRF)
        session["_csrf_token"] = token
    return token


@bp.before_app_request
def _verificar_csrf() -> None:
    """Rechaza POST sin token CSRF valido fuera de los tests."""
    if request.method in ("GET", "HEAD", "OPTIONS", "TRACE"):
        return
    if current_app.config.get("TESTING"):
        return
    if not current_app.config.get("CSRF_ENABLED", True):
        return
    tokenSesion = session.get("_csrf_token")
    tokenEnviado = request.form.get("_csrf_token") or request.headers.get(
        "X-CSRFToken"
    )
    if (
        not tokenSesion
        or not tokenEnviado
        or (not hmac.compare_digest(tokenSesion, tokenEnviado))
    ):
        abort(400, description="Token CSRF inválido o ausente.")


@bp.app_context_processor
def _inyectar_csrf_token() -> dict[str, Any]:
    """Expone csrf_token() a todas las plantillas.

    Returns:
        dict: Funcion auxiliar para las plantillas.
    """
    return {"csrf_token": _obtener_csrf_token}


def _usuario_sesion() -> Usuario | None:
    """Obtiene el usuario guardado en la sesion.

    Returns:
        Usuario | None: Usuario de la sesion, o ``None`` si no hay.
    """
    idUsuario = session.get("usuario_id")
    if not idUsuario:
        return None
    return db.session.get(Usuario, idUsuario)


def _endpoint_publico(endpoint: str) -> bool:
    """Indica si un endpoint no requiere autenticacion.

    Args:
        endpoint: Nombre del endpoint de Flask.

    Returns:
        bool: ``True`` si el endpoint es publico.
    """
    return endpoint in ("main.login", "main.logout", "main.health", "static")


def _es_endpoint_direccion(endpoint: str) -> bool:
    """Indica si un endpoint es exclusivo del rol direccion.

    Args:
        endpoint: Nombre del endpoint de Flask.

    Returns:
        bool: ``True`` si administra usuarios o respaldos.
    """
    return (
        endpoint.startswith("main.usuarios")
        or endpoint.startswith("main.backups")
        or endpoint.startswith("main.crear_backup")
        or endpoint.startswith("main.restaurar")
    )


def _lectura_permitida(endpoint: str) -> bool:
    """Indica si un docente puede acceder al endpoint en modo lectura.

    Args:
        endpoint: Nombre del endpoint de Flask.

    Returns:
        bool: ``True`` si es GET y esta en los endpoints de solo lectura.
    """
    return request.method == "GET" and endpoint in ENDPOINTS_SOLO_LECTURA


def _autorizar_rol(usuario: Usuario, endpoint: str) -> None:
    """Aplica las restricciones por rol del usuario.

    Args:
        usuario: Usuario autenticado.
        endpoint: Nombre del endpoint de Flask.
    """
    if usuario.rol not in ROLES_VALIDOS:
        abort(403)
    if endpoint in ENDPOINTS_PERFIL:
        return
    if usuario.rol == "docente" and not _lectura_permitida(endpoint):
        abort(403)
    if _es_endpoint_direccion(endpoint) and usuario.rol != "direccion":
        abort(403)


@bp.before_app_request
def _verificar_auth() -> None:
    """Exige sesion iniciada y aplica restricciones por rol."""
    if not current_app.config.get("AUTH_ENABLED", False):
        return
    endpoint = request.endpoint or ""
    if _endpoint_publico(endpoint):
        return
    usuario = _usuario_sesion()
    g.usuario = usuario
    if not usuario or not usuario.activo:
        if request.path.startswith("/api/"):
            abort(401)
        return redirect(url_for("main.login", next=request.full_path))
    _autorizar_rol(usuario, endpoint)


@bp.app_context_processor
def _inyectar_usuario() -> dict[str, Any]:
    """Expone el usuario actual y helpers a las plantillas.

    Returns:
        dict: Datos del usuario y helpers para las plantillas.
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

    return {
        "current_user": getattr(g, "usuario", None),
        "url_pagina": url_pagina,
        "cupo_maximo": CUPO_MAXIMO,
    }


def _sesion_activa() -> bool:
    """Indica si hay una sesion con usuario existente.

    Returns:
        bool: ``True`` si la sesion apunta a un usuario guardado.
    """
    idUsuario = session.get("usuario_id")
    return bool(idUsuario and db.session.get(Usuario, idUsuario))


def _credenciales_validas(
    usuario: Usuario | None,
    password: str,
) -> bool:
    """Verifica que el usuario exista, este activo y la clave coincida.

    Args:
        usuario: Usuario encontrado por nombre.
        password: Contrasena enviada en el formulario.

    Returns:
        bool: ``True`` si las credenciales son validas.
    """
    return bool(usuario and usuario.activo and usuario.check_password(password))


def _destino_login() -> ResponseReturnValue:
    """Redirige al destino solicitado o al inicio.

    Returns:
        ResponseReturnValue: Redireccion segura.
    """
    destino = request.form.get("next") or request.args.get("next")
    if not destino or not destino.startswith("/") or destino.startswith("//"):
        destino = url_for("main.index")
    return redirect(destino)


def _procesar_login() -> ResponseReturnValue:
    """Valida las credenciales y abre la sesion.

    Returns:
        ResponseReturnValue: Formulario con error o redireccion.
    """
    clave = _clave_login()
    if _login_bloqueado(clave):
        flash(
            "Demasiados intentos fallidos. Esperá unos minutos "
            "antes de reintentar.",
            "error",
        )
        return (render_template("auth/login.html"), 429)
    nombre = request.form.get("nombre", "").strip()
    password = request.form.get("password", "")
    usuario = Usuario.query.filter_by(nombre=nombre).first()
    if not _credenciales_validas(usuario, password):
        _registrar_fallo_login(clave)
        flash("Usuario o contraseña incorrectos.", "error")
        return (render_template("auth/login.html"), 401)
    _limpiar_intentos_login(clave)
    session["usuario_id"] = usuario.id_usuario
    return _destino_login()


@bp.route("/login", methods=["GET", "POST"])
def login() -> ResponseReturnValue:
    """Inicia sesion con nombre de usuario y contrasena.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    if _sesion_activa():
        return redirect(url_for("main.index"))
    if request.method == "POST":
        return _procesar_login()
    return render_template("auth/login.html")


@bp.route("/logout")
def logout() -> ResponseReturnValue:
    """Cierra la sesion actual.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    session.pop("usuario_id", None)
    session.pop("_csrf_token", None)
    flash("Sesión cerrada.", "success")
    return redirect(url_for("main.login"))


@bp.route("/perfil", methods=["GET", "POST"])
def perfil() -> ResponseReturnValue:
    """Permite a cada usuario cambiar su propia contrasena.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    usuario = _usuario_sesion()
    if not usuario:
        return redirect(url_for("main.login", next=url_for("main.perfil")))

    if request.method == "POST":
        passwordActual = request.form.get("password_actual", "")
        passwordNueva = request.form.get("password_nueva", "")
        passwordConfirmacion = request.form.get("password_confirmacion", "")
        error = _validar_cambio_password(
            usuario,
            passwordActual,
            passwordNueva,
            passwordConfirmacion,
        )
        if error:
            flash(error, "error")
            return render_template("auth/perfil.html", usuario=usuario)
        usuario.set_password(passwordNueva)
        db.session.commit()
        flash("Contraseña actualizada.", "success")
        return redirect(url_for("main.perfil"))

    return render_template("auth/perfil.html", usuario=usuario)


def _validar_cambio_password(
    usuario: Usuario,
    passwordActual: str,
    passwordNueva: str,
    passwordConfirmacion: str,
) -> str | None:
    """Valida los datos del formulario de cambio de contrasena.

    Args:
        usuario: Usuario que cambia su contrasena.
        passwordActual: Contrasena actual ingresada.
        passwordNueva: Contrasena nueva ingresada.
        passwordConfirmacion: Repeticion de la contrasena nueva.

    Returns:
        str | None: Mensaje de error, o ``None`` si los datos son validos.
    """
    if not usuario.check_password(passwordActual):
        return "La contraseña actual no es correcta."
    if len(passwordNueva) < LONGITUD_MINIMA_PASSWORD:
        return (
            "La nueva contraseña debe tener al menos "
            f"{LONGITUD_MINIMA_PASSWORD} caracteres."
        )
    if passwordNueva != passwordConfirmacion:
        return "La nueva contraseña y su confirmación no coinciden."
    if usuario.check_password(passwordNueva):
        return "La nueva contraseña debe ser distinta de la actual."
    return None


@bp.route("/usuarios")
def usuarios() -> ResponseReturnValue:
    """Lista los usuarios del sistema.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    lista = Usuario.query.order_by(Usuario.nombre).all()
    return render_template("auth/usuarios.html", usuarios=lista)


@bp.route("/usuarios/nuevo", methods=["GET", "POST"])
def nuevo_usuario() -> ResponseReturnValue:
    """Crea un usuario con rol y contrasena.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        password = request.form.get("password", "")
        rol = request.form.get("rol", "docente")
        if not nombre or not password:
            flash("Nombre y contraseña son obligatorios.", "error")
            return render_template("auth/usuario_form.html", usuario=None)
        if Usuario.query.filter_by(nombre=nombre).first():
            flash("Ya existe un usuario con ese nombre.", "error")
            return render_template("auth/usuario_form.html", usuario=None)
        if rol not in ROLES_VALIDOS:
            flash("Rol inválido.", "error")
            return render_template("auth/usuario_form.html", usuario=None)
        usuario = Usuario(nombre=nombre, rol=rol, activo=True)
        usuario.set_password(password)
        db.session.add(usuario)
        db.session.commit()
        flash(f"Usuario '{nombre}' creado.", "success")
        return redirect(url_for("main.usuarios"))
    return render_template("auth/usuario_form.html", usuario=None)


@bp.route("/usuarios/<int:id>/editar", methods=["GET", "POST"])
def editar_usuario(id: int) -> ResponseReturnValue:
    """Edita rol, estado o contrasena de un usuario.

    Args:
        id: ID del usuario a editar.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    usuario = db.get_or_404(Usuario, id)
    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        rol = request.form.get("rol", usuario.rol)
        password = request.form.get("password", "")
        if not nombre:
            flash("El nombre es obligatorio.", "error")
            return render_template("auth/usuario_form.html", usuario=usuario)
        duplicado = Usuario.query.filter(
            Usuario.nombre == nombre, Usuario.id_usuario != id
        ).first()
        if duplicado:
            flash("Ya existe un usuario con ese nombre.", "error")
            return render_template("auth/usuario_form.html", usuario=usuario)
        if rol not in ROLES_VALIDOS:
            flash("Rol inválido.", "error")
            return render_template("auth/usuario_form.html", usuario=usuario)
        usuario.nombre = nombre
        usuario.rol = rol
        usuario.activo = "activo" in request.form
        if password:
            usuario.set_password(password)
        db.session.commit()
        flash("Usuario actualizado.", "success")
        return redirect(url_for("main.usuarios"))
    return render_template("auth/usuario_form.html", usuario=usuario)


@bp.route("/usuarios/<int:id>/eliminar", methods=["POST"])
def eliminar_usuario(id: int) -> ResponseReturnValue:
    """Elimina un usuario, salvo el que tiene la sesion actual.

    Args:
        id: ID del usuario a eliminar.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    usuario = db.get_or_404(Usuario, id)
    if usuario.id_usuario == session.get("usuario_id"):
        flash("No podés eliminar tu propio usuario.", "error")
        return redirect(url_for("main.usuarios"))
    AuditoriaBackup.query.filter_by(id_usuario=usuario.id_usuario).update(
        {"id_usuario": None}, synchronize_session=False
    )
    db.session.delete(usuario)
    db.session.commit()
    flash("Usuario eliminado.", "success")
    return redirect(url_for("main.usuarios"))
