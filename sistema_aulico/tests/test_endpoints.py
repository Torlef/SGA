"""Pruebas de estabilidad de los endpoints publicos del SGA."""

ENDPOINTS_ESPERADOS = {
    "main.actualizar_color_materia",
    "main.api_asignaciones_json",
    "main.api_sugerir_aulas",
    "main.asignaciones",
    "main.aulas",
    "main.backups",
    "main.calendario",
    "main.confirmar_importacion",
    "main.conflictos",
    "main.crear_backup",
    "main.descargar_reporte",
    "main.deshacer_virt",
    "main.diagnostico",
    "main.docentes",
    "main.editar_asignacion",
    "main.editar_aula",
    "main.editar_docente",
    "main.editar_locacion",
    "main.editar_materia",
    "main.editar_periodo",
    "main.editar_usuario",
    "main.eliminar_asignacion",
    "main.eliminar_aula",
    "main.eliminar_docente",
    "main.eliminar_equipamiento",
    "main.eliminar_locacion",
    "main.eliminar_usuario",
    "main.equipamientos",
    "main.estados_aulas",
    "main.exportar_csv",
    "main.generar_reporte",
    "main.importar",
    "main.index",
    "main.locaciones",
    "main.login",
    "main.logout",
    "main.materias",
    "main.materias_sin_carrera",
    "main.mover_horario",
    "main.nueva_asignacion",
    "main.nueva_asignacion_multiple",
    "main.nueva_aula",
    "main.nueva_locacion",
    "main.nueva_materia",
    "main.nuevo_docente",
    "main.nuevo_equipamiento",
    "main.nuevo_periodo",
    "main.nuevo_usuario",
    "main.perfil",
    "main.periodos",
    "main.planilla_docentes",
    "main.reasignar",
    "main.reasignar_materias_carrera",
    "main.reportes",
    "main.resolver_aulas_duplicadas",
    "main.resolver_horarios_duplicados",
    "main.restaurar_backup",
    "main.usuarios",
    "main.virtualizar",
}


def test_endpoints_publicos_estables(app):
    """Verifica que la separacion de rutas no renombre endpoints."""
    endpoints = {
        rule.endpoint
        for rule in app.url_map.iter_rules()
        if rule.endpoint != "static"
    }

    assert endpoints == ENDPOINTS_ESPERADOS
