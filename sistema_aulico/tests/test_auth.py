"""Tests de autenticacion y roles."""

from data.modelos import AuditoriaBackup, Usuario, db


def crear_usuario(nombre, password, rol, activo=True):
    """Crea un usuario de prueba."""
    usuario = Usuario(nombre=nombre, rol=rol, activo=activo)
    usuario.set_password(password)
    db.session.add(usuario)
    db.session.commit()
    return usuario


def habilitar_auth(app):
    """Activa la autenticacion durante un test."""
    app.config["AUTH_ENABLED"] = True


def deshabilitar_auth(app):
    """Restaura la autenticacion al estado de tests."""
    app.config["AUTH_ENABLED"] = False


def test_sin_sesion_redirige_al_login(app, client):
    habilitar_auth(app)
    try:
        response = client.get("/")
        assert response.status_code == 302
        assert "/login" in response.headers["Location"]
    finally:
        deshabilitar_auth(app)


def test_login_correcto_permite_acceso(app, client):
    crear_usuario("direccion_test", "clave-segura", "direccion")
    habilitar_auth(app)
    try:
        response = client.post(
            "/login",
            data={"nombre": "direccion_test", "password": "clave-segura"},
        )
        assert response.status_code == 302

        response = client.get("/")
        assert response.status_code == 200
    finally:
        deshabilitar_auth(app)


def test_login_incorrecto_rechazado(app, client):
    crear_usuario("docente_test", "clave-segura", "docente")
    habilitar_auth(app)
    try:
        response = client.post(
            "/login",
            data={"nombre": "docente_test", "password": "incorrecta"},
        )
        assert response.status_code == 401
    finally:
        deshabilitar_auth(app)


def test_rate_limit_bloquea_intentos_repetidos(app, client):
    from modulos.autenticacion.rutas import INTENTOS_LOGIN

    crear_usuario("rate_limit_test", "clave-segura", "direccion")
    app.config["LOGIN_MAX_INTENTOS"] = 3
    app.config["LOGIN_VENTANA"] = 60
    app.config["LOGIN_BLOQUEO"] = 60
    INTENTOS_LOGIN.clear()
    habilitar_auth(app)
    try:
        for _ in range(3):
            client.post(
                "/login",
                data={"nombre": "rate_limit_test", "password": "incorrecta"},
            )

        response = client.post(
            "/login",
            data={"nombre": "rate_limit_test", "password": "clave-segura"},
        )
        assert response.status_code == 429
    finally:
        INTENTOS_LOGIN.clear()
        deshabilitar_auth(app)
        app.config["LOGIN_MAX_INTENTOS"] = 5
        app.config["LOGIN_VENTANA"] = 300
        app.config["LOGIN_BLOQUEO"] = 300


def test_docente_solo_puede_leer(app, client):
    crear_usuario("docente_lectura", "clave-segura", "docente")
    habilitar_auth(app)
    try:
        client.post(
            "/login",
            data={"nombre": "docente_lectura", "password": "clave-segura"},
        )

        assert client.get("/").status_code == 200
        assert (
            client.post(
                "/equipamientos/nuevo", data={"nombre": "Equipo nuevo"}
            ).status_code
            == 403
        )
    finally:
        deshabilitar_auth(app)


def test_secretaria_no_accede_a_usuarios(app, client):
    crear_usuario("secretaria_test", "clave-segura", "secretaria")
    habilitar_auth(app)
    try:
        client.post(
            "/login",
            data={"nombre": "secretaria_test", "password": "clave-segura"},
        )

        assert client.get("/aulas").status_code == 200
        assert client.get("/usuarios").status_code == 403
    finally:
        deshabilitar_auth(app)


def test_direccion_puede_crear_usuarios(app, client):
    crear_usuario("direccion_crea", "clave-segura", "direccion")
    habilitar_auth(app)
    try:
        client.post(
            "/login",
            data={"nombre": "direccion_crea", "password": "clave-segura"},
        )

        response = client.post(
            "/usuarios/nuevo",
            data={
                "nombre": "usuario_nuevo",
                "password": "otra-clave",
                "rol": "docente",
            },
        )

        assert response.status_code == 302
        assert (
            Usuario.query.filter_by(nombre="usuario_nuevo").first() is not None
        )
    finally:
        deshabilitar_auth(app)


def iniciar_sesion(client, nombre, password):
    """Inicia sesion con las credenciales indicadas."""
    return client.post(
        "/login",
        data={"nombre": nombre, "password": password},
    )


def test_logout_cierra_la_sesion(app, client):
    crear_usuario("logout_test", "clave-segura", "direccion")
    habilitar_auth(app)
    try:
        iniciar_sesion(client, "logout_test", "clave-segura")
        assert client.get("/").status_code == 200

        response = client.get("/logout")

        assert response.status_code == 302
        assert "/login" in response.headers["Location"]
        assert client.get("/").status_code == 302
    finally:
        deshabilitar_auth(app)


def test_login_de_usuario_inactivo_es_rechazado(app, client):
    crear_usuario("inactivo", "clave-segura", "direccion", activo=False)
    habilitar_auth(app)
    try:
        response = iniciar_sesion(client, "inactivo", "clave-segura")

        assert response.status_code == 401
    finally:
        deshabilitar_auth(app)


def test_editar_usuario_cambia_rol_estado_y_clave(app, client):
    crear_usuario("direccion_edita", "clave-segura", "direccion")
    usuario = crear_usuario("usuario_edita", "clave-vieja", "docente")
    habilitar_auth(app)
    try:
        iniciar_sesion(client, "direccion_edita", "clave-segura")

        response = client.post(
            f"/usuarios/{usuario.id_usuario}/editar",
            data={
                "nombre": "usuario_edita",
                "rol": "secretaria",
                "activo": "on",
                "password": "clave-nueva",
            },
        )

        assert response.status_code == 302
        db.session.expire_all()
        actualizado = db.session.get(Usuario, usuario.id_usuario)
        assert actualizado.rol == "secretaria"
        assert actualizado.activo is True
        assert actualizado.check_password("clave-nueva") is True
    finally:
        deshabilitar_auth(app)


def test_editar_usuario_rechaza_nombre_duplicado(app, client):
    crear_usuario("direccion_dup", "clave-segura", "direccion")
    usuario = crear_usuario("usuario_a", "clave-segura", "docente")
    crear_usuario("usuario_b", "clave-segura", "docente")
    habilitar_auth(app)
    try:
        iniciar_sesion(client, "direccion_dup", "clave-segura")

        response = client.post(
            f"/usuarios/{usuario.id_usuario}/editar",
            data={"nombre": "usuario_b", "rol": "docente", "activo": "on"},
        )

        assert response.status_code == 200
        db.session.expire_all()
        assert db.session.get(Usuario, usuario.id_usuario).nombre == (
            "usuario_a"
        )
    finally:
        deshabilitar_auth(app)


def test_eliminar_usuario(app, client):
    crear_usuario("direccion_elimina", "clave-segura", "direccion")
    usuario = crear_usuario("usuario_eliminar", "clave-segura", "docente")
    habilitar_auth(app)
    try:
        iniciar_sesion(client, "direccion_elimina", "clave-segura")

        response = client.post(f"/usuarios/{usuario.id_usuario}/eliminar")

        assert response.status_code == 302
        assert db.session.get(Usuario, usuario.id_usuario) is None
    finally:
        deshabilitar_auth(app)


def test_eliminar_usuario_conserva_la_auditoria(app, client):
    crear_usuario("direccion_audita", "clave-segura", "direccion")
    usuario = crear_usuario("usuario_auditado", "clave-segura", "docente")
    registro = AuditoriaBackup(
        id_usuario=usuario.id_usuario,
        usuario_nombre=usuario.nombre,
        accion="crear",
        archivo="backup_prueba.db",
    )
    db.session.add(registro)
    db.session.commit()
    habilitar_auth(app)
    try:
        iniciar_sesion(client, "direccion_audita", "clave-segura")

        response = client.post(f"/usuarios/{usuario.id_usuario}/eliminar")

        assert response.status_code == 302
        db.session.expire_all()
        assert db.session.get(Usuario, usuario.id_usuario) is None
        auditoria = db.session.get(AuditoriaBackup, registro.id_auditoria)
        assert auditoria.id_usuario is None
    finally:
        deshabilitar_auth(app)


def test_no_puede_eliminar_su_propio_usuario(app, client):
    direccion = crear_usuario("direccion_propia", "clave-segura", "direccion")
    habilitar_auth(app)
    try:
        iniciar_sesion(client, "direccion_propia", "clave-segura")

        response = client.post(
            f"/usuarios/{direccion.id_usuario}/eliminar",
            follow_redirects=True,
        )

        assert "eliminar tu propio usuario" in response.get_data(as_text=True)
        assert db.session.get(Usuario, direccion.id_usuario) is not None
    finally:
        deshabilitar_auth(app)


def test_login_respeta_next_seguro(app, client):
    crear_usuario("login_next", "clave-segura", "direccion")
    habilitar_auth(app)
    try:
        response = client.post(
            "/login",
            data={
                "nombre": "login_next",
                "password": "clave-segura",
                "next": "/aulas",
            },
        )
        assert response.status_code == 302
        assert "/aulas" in response.headers["Location"]

        client.get("/logout")
        response = client.post(
            "/login",
            data={
                "nombre": "login_next",
                "password": "clave-segura",
                "next": "//sitio-externo.example",
            },
        )
        assert response.headers["Location"] == "/"
    finally:
        deshabilitar_auth(app)


def test_direccion_puede_listar_usuarios(app, client):
    crear_usuario("direccion_lista", "clave-segura", "direccion")
    habilitar_auth(app)
    try:
        iniciar_sesion(client, "direccion_lista", "clave-segura")

        response = client.get("/usuarios")

        assert response.status_code == 200
        assert "direccion_lista" in response.get_data(as_text=True)
    finally:
        deshabilitar_auth(app)


def test_direccion_puede_ver_formularios_de_usuario(app, client):
    crear_usuario("direccion_form", "clave-segura", "direccion")
    usuario = crear_usuario("usuario_form", "clave-segura", "docente")
    habilitar_auth(app)
    try:
        iniciar_sesion(client, "direccion_form", "clave-segura")

        assert client.get("/usuarios/nuevo").status_code == 200
        assert (
            client.get(f"/usuarios/{usuario.id_usuario}/editar").status_code
            == 200
        )
    finally:
        deshabilitar_auth(app)


def test_secretaria_no_accede_a_respaldos(app, client):
    crear_usuario("secretaria_backups", "clave-segura", "secretaria")
    habilitar_auth(app)
    try:
        iniciar_sesion(client, "secretaria_backups", "clave-segura")

        assert client.get("/backups").status_code == 403
    finally:
        deshabilitar_auth(app)


def test_perfil_requiere_sesion(app, client):
    habilitar_auth(app)
    try:
        response = client.get("/perfil")

        assert response.status_code == 302
        assert "/login" in response.headers["Location"]
    finally:
        deshabilitar_auth(app)


def test_perfil_permite_cambiar_la_contrasena(app, client):
    usuario = crear_usuario("perfil_cambia", "clave-vieja", "direccion")
    habilitar_auth(app)
    try:
        iniciar_sesion(client, "perfil_cambia", "clave-vieja")

        response = client.post(
            "/perfil",
            data={
                "password_actual": "clave-vieja",
                "password_nueva": "clave-nueva",
                "password_confirmacion": "clave-nueva",
            },
        )

        assert response.status_code == 302
        db.session.expire_all()
        actualizado = db.session.get(Usuario, usuario.id_usuario)
        assert actualizado.check_password("clave-nueva") is True
        assert actualizado.check_password("clave-vieja") is False
    finally:
        deshabilitar_auth(app)


def test_perfil_rechaza_la_contrasena_actual_incorrecta(app, client):
    crear_usuario("perfil_actual", "clave-vieja", "secretaria")
    habilitar_auth(app)
    try:
        iniciar_sesion(client, "perfil_actual", "clave-vieja")

        response = client.post(
            "/perfil",
            data={
                "password_actual": "incorrecta",
                "password_nueva": "clave-nueva",
                "password_confirmacion": "clave-nueva",
            },
            follow_redirects=True,
        )

        assert "La contraseña actual no es correcta" in response.get_data(
            as_text=True
        )
    finally:
        deshabilitar_auth(app)


def test_perfil_rechaza_confirmacion_distinta(app, client):
    crear_usuario("perfil_confirma", "clave-vieja", "secretaria")
    habilitar_auth(app)
    try:
        iniciar_sesion(client, "perfil_confirma", "clave-vieja")

        response = client.post(
            "/perfil",
            data={
                "password_actual": "clave-vieja",
                "password_nueva": "clave-nueva",
                "password_confirmacion": "otra-clave",
            },
            follow_redirects=True,
        )

        assert "no coinciden" in response.get_data(as_text=True)
    finally:
        deshabilitar_auth(app)


def test_docente_puede_cambiar_su_contrasena(app, client):
    usuario = crear_usuario("docente_perfil", "clave-vieja", "docente")
    habilitar_auth(app)
    try:
        iniciar_sesion(client, "docente_perfil", "clave-vieja")

        response = client.post(
            "/perfil",
            data={
                "password_actual": "clave-vieja",
                "password_nueva": "clave-nueva",
                "password_confirmacion": "clave-nueva",
            },
        )

        assert response.status_code == 302
        db.session.expire_all()
        actualizado = db.session.get(Usuario, usuario.id_usuario)
        assert actualizado.check_password("clave-nueva") is True
    finally:
        deshabilitar_auth(app)
