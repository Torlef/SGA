# Cambios del sistema de asignaciones

Este documento junta dos grupos de cambios:

- **Parte A – Validación robusta de entradas** (cambios propios del autor del proyecto).
- **Parte B – Asignación por Carrera → Materia** (nueva funcionalidad).

Ruta base de todos los archivos: `sistema_aulico/`.
Las líneas indicadas son las **actuales** del proyecto con ambos grupos aplicados (en `validacion.py`, `asignaciones.py` y `sesiones.py` la Parte B corrió la numeración respecto de la Parte A).

---

# PARTE A – Validación robusta de entradas

**Objetivo:** que datos mal escritos en los formularios (horas con formato inválido, números no numéricos, fechas fuera del período, auxiliares inválidos) no provoquen errores 500, sino mensajes claros para el usuario y el formulario repintado con lo ya cargado.

## `core/utilidades.py` (+70 / −3)
| Líneas | Cambio | Por qué |
|---|---|---|
| ~13–52 | Nuevos `DatoInvalido` (excepción con mensaje legible), `PATRON_HORA` y `normalizar_hora()`. | Unificar el formato `HH:MM` y tener una excepción propia para datos mal ingresados. |
| ~79–158 | `_entero_formulario` y `_fecha_formulario` lanzan `DatoInvalido` con mensaje claro. Nuevos `_entero_requerido()` (l.99) y `_hora_formulario()` (l.119). | Antes un `int()` o una fecha inválida rompían la petición. Ahora el error se captura y se muestra al usuario. |

## `modulos/programacion/validacion.py` (+67 / −6)
| Líneas | Cambio | Por qué |
|---|---|---|
| ~42–70 | Nueva `_errores_horas()`; `_errores_datos_asignacion` la usa (formato, rango y comparación en minutos). | Comparar horas como texto fallaba con casos como `9:00` vs `10:00`. Comparar en minutos es correcto. |
| ~108 | `_leer_equipamientos_requeridos` rechaza ids no numéricos. | Evita un error al recibir un id manipulado o vacío. |
| ~263 | `_errores_docentes_asignacion` ya no falla con un auxiliar inválido. | Un auxiliar inexistente producía excepción en lugar de un error de validación. |
| ~294–340 | `_errores_periodo_asignacion` llama a la nueva `_errores_fechas_en_periodo()`. | Controla que las fechas de la asignación caigan dentro del período (los eventos quedan exentos). |

## `modulos/programacion/asignaciones.py`
| Líneas | Cambio | Por qué |
|---|---|---|
| imports (~21–36) | Imports nuevos. | Usar los helpers seguros. |
| ~101–155 | `_datos_formulario_asignacion` usa los helpers seguros en vez de `int()` y `request.form[...]`. | Evitar `KeyError`/`ValueError`. |
| ~167 | `_normalizar_dia_extra` valida el formato de hora y compara en minutos. | Mismo criterio que arriba para los días adicionales. |
| ~375 | Nueva `_formulario_con_dato_invalido()`. | Repintar el formulario con el error y los valores enviados. |
| ~519 y ~596 | `nueva_asignacion` y `editar_asignacion` capturan `DatoInvalido`. `_errores_entre_sesiones` solo corre si no hay errores previos (l.526 y 605). | Antes podía fallar al comparar horas inválidas. |

## `modulos/programacion/sesiones.py` (+14 / −3 en la Parte A)
| Líneas | Cambio | Por qué |
|---|---|---|
| ~11–22 | Imports. | Usar `DatoInvalido` y `normalizar_hora`. |
| ~130 | `_sesion_desde_listas` normaliza las horas. | Formato uniforme `HH:MM`. |
| ~410 | `nueva_asignacion_multiple` captura `DatoInvalido` de los datos comunes. | Mostrar el error en vez de fallar. |

## `modulos/programacion/excepciones.py` (+26 / −4)
| Líneas | Cambio | Por qué |
|---|---|---|
| ~8–20 | Imports. | — |
| ~66 | `_error_horario_excepcion` valida formato y compara en minutos. | Mismo criterio de horas. |
| ~123 | Nueva `_hora_o_none()`. | Leer la hora de forma segura. |
| ~151–152 | `agregar_excepcion` usa `_hora_o_none()` en lugar del texto crudo. | Evita guardar horas con formato inválido. |

---

# PARTE B – Asignación por Carrera → Materia

**Objetivo:** antes el formulario ofrecía todas las materias cargadas y se buscaba solo por código. Ahora se elige primero la **carrera** y luego el **código de materia**, y la lista muestra solo las materias de esa carrera.

**Motivo técnico adicional:** `Materia.codigoSiu` no es único entre carreras. Con solo el código, dos carreras que compartan uno (ej. `MAT1`) generaban ambigüedad y se vinculaba la primera materia encontrada.

> No hay cambios de modelos ni migraciones: `Asignacion` ya tenía la columna `idCarrera`, solo que el formulario no la cargaba.

## `modulos/programacion/asignaciones.py`
| Líneas | Cambio | Por qué |
|---|---|---|
| ~135 (`_datos_formulario_asignacion`) | Se lee `idCarrera` del formulario (`None` si el tipo de uso es evento). | Los eventos no pertenecen a una carrera. Queda guardado en `Asignacion.idCarrera`. |
| ~322 (`PALABRAS_CAMPO_ASIGNACION`) | Nueva entrada `("carrera", ("idCarrera",))`. | El error se marca junto al campo Carrera. |

## `modulos/programacion/validacion.py`
| Líneas | Cambio | Por qué |
|---|---|---|
| ~30 | Import de `Carrera`. | Lo usan la nueva validación y el contexto. |
| ~344 | Nueva `_errores_carrera_materia(id_carrera, codigo)`: valida que la carrera exista y que la materia pertenezca a ella. Sin carrera, no valida. | Validación en el servidor, independiente del JavaScript. Mantiene compatibilidad con importaciones y datos viejos. |
| ~385 | `_errores_campos_asignacion` la invoca. | Aplica al crear y al editar. |
| ~467 | `_contexto_asignacion` agrega `carreras` y `materias_js`. | Datos para el selector y el filtrado en las plantillas. |
| ~586 | `_actualizar_materia` completa `idCarrera` si faltaba. | Coherencia entre carrera y materia. |
| ~609 | `_crear_asignacion_sesion` llama a `_actualizar_materia`. | Corrige un hueco previo: al crear una asignación simple no se vinculaba `idMateria` (solo al editar). |

## `modulos/programacion/sesiones.py`
| Líneas | Cambio | Por qué |
|---|---|---|
| ~28 | Import de `_errores_carrera_materia`. | Reutilizar la validación. |
| ~46 (`_datos_comunes_sesiones`) | Se lee `idCarrera`. | Mismo criterio que el formulario simple. |
| ~419 (`nueva_asignacion_multiple`) | Se valida carrera/materia y `_materia_por_siu` recibe la carrera elegida. | Antes tomaba la primera coincidencia por código y pisaba `idCarrera`. |

## `templates/scheduling/asignacion_form.html`
| Líneas | Cambio | Por qué |
|---|---|---|
| ~13 | Variable `carrera_actual`. | Preseleccionar la carrera al editar o repintar. |
| ~95 | Nuevo `<select name="idCarrera">` antes del código de materia. | Paso previo pedido: primero carrera. |
| ~476 | `<datalist id="materias-disponibles">` queda vacío; lo llena el JS. | Antes se renderizaban todas las materias. |
| ~476–535 | Funciones `llenarMateriasDeCarrera()`, `cambiarCarrera()`, `carreraInicialDesdeMateria()` y constante `MATERIAS_JS`. | Filtran por carrera, limpian el código si deja de ser válido y deducen la carrera en asignaciones viejas. |
| ~567 | `toggleCodigo()` atenúa también el campo Carrera para eventos. | Coherencia visual. |
| ~794 | Llamadas de inicialización. | Lista filtrada al cargar. |

## `templates/scheduling/asignaciones_multiple.html`
Mismos cambios que el formulario anterior (select de carrera ~l.35, datalist vacío ~l.261, funciones de filtrado ~l.261–300, inicialización ~l.377), con el estilo `var` propio de ese archivo.

---

# Tests

| Archivo | Cambio | Por qué |
|---|---|---|
| `tests/test_asignacion_por_carrera.py` (**nuevo**) | 3 tests: el formulario ofrece carreras y materias agrupadas; se rechaza una materia de otra carrera; con código repetido se vincula la materia de la carrera elegida. | Cubren la Parte B. |
| `tests/test_robustez.py` | A 2 tests se les agregan las materias `EQP01` y `VIRT04` en la carrera usada. | Enviaban `idCarrera` con códigos ajenos a esa carrera; antes la carrera se ignoraba y ahora se rechaza correctamente. |

Resultado con ambas partes aplicadas: `914 passed, 1 skipped`.

# Compatibilidad
- Sin migraciones ni cambios de base de datos.
- Si un formulario llega sin carrera (importaciones, scripts), el comportamiento es el anterior.
