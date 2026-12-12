"""Pruebas de estabilidad de los endpoints publicos del SGA."""

ENDPOINTS_ESPERADOS = {
    "main.actualizar_color_asignacion",
    "main.actualizar_color_materia",
    "main.agregar_excepcion",
    "main.api_asignaciones_json",
    "main.api_sugerir_aulas",
    "main.asignaciones",
    "main.asignaciones_masivas",
    "main.aulas",
    "main.ayuda",
    "main.backups",
    "main.calendario",
    "main.carreras",
    "main.confirmar_importacion",
    "main.conflictos",
    "main.crear_backup",
    "main.descargar_reporte",
    "main.deshacer_virt",
    "main.diagnostico",
    "main.docentes",
    "main.editar_asignacion",
    "main.editar_aula",
    "main.editar_carrera",
    "main.editar_docente",
    "main.editar_locacion",
    "main.editar_materia",
    "main.editar_periodo",
    "main.eliminar_asignacion",
    "main.eliminar_aula",
    "main.eliminar_carrera",
    "main.eliminar_docente",
    "main.eliminar_equipamiento",
    "main.eliminar_excepcion",
    "main.eliminar_locacion",
    "main.equipamientos",
    "main.estados_aulas",
    "main.exportar_csv",
    "main.exportar_calendario_ics",
    "main.generar_reporte",
    "main.health",
    "main.importar",
    "main.index",
    "main.locaciones",
    "main.materias",
    "main.materias_sin_carrera",
    "main.mover_horario",
    "main.nueva_asignacion",
    "main.nueva_asignacion_multiple",
    "main.nueva_aula",
    "main.nueva_carrera",
    "main.nueva_locacion",
    "main.nueva_materia",
    "main.nuevo_docente",
    "main.nuevo_equipamiento",
    "main.nuevo_periodo",
    "main.periodos",
    "main.planilla_docentes",
    "main.reasignar",
    "main.reasignar_materias_carrera",
    "main.reporte_docentes",
    "main.reportes",
    "main.resolver_aulas_duplicadas",
    "main.resolver_horarios_duplicados",
    "main.restaurar_backup",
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
