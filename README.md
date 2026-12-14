# SGA - Sistema de Gestión Áulica
**UNRN · Sede Andina San Carlos de Bariloche · Ingeniería en Computación**  
Alumnos: Navone, Torletti, Catalán · Profesora: Britos · Materia: Ingeniería de Software

---

## Descripción
Sistema web de gestión de aulas académicas para UNRN (Universidad Nacional de Río Negro), Sede Andina, Bariloche. Permite administrar locaciones, aulas, equipamientos y asignaciones de clases con verificación automática de conflictos horarios, importación desde Excel y generación de reportes.

---

## Alcanes y límites del sistema
SGA está pensado para uso **local y de un solo usuario**, en la computadora
de quien administra las aulas. Antes de usarlo conviene tener en cuenta:

- **Sin inicio de sesión ni roles.** Quien abre la aplicación puede ver y
  modificar todo. No hay cuentas, permisos ni modo de solo lectura.
- **Solo escucha en `127.0.0.1`.** No es accesible desde otras computadoras.
  No lo expongan en una red ni en internet: no tiene control de acceso.
- **Base SQLite local.** Los datos viven en `gestion_aulica.db`, junto al
  ejecutable o al código. Está pensada para una persona editando a la vez,
  no para varios usuarios simultáneos.
- **Sin conexión a servicios externos.** Todo funciona offline.
Para compartir la información con otras personas, usen la exportación a
CSV, Excel o `.ics` desde la propia aplicación.

---

## Instalación y ejecución

### Opción 1: Ejecutable (recomendado)
La carpeta `SGA` se encuentra en `sistema_aulico/dist/SGA/`.

1. Copiar la carpeta completa `SGA` a la ubicación deseada
2. Ejecutar `SGA.exe` con doble-click (el navegador se abre automáticamente)
3. Para ver logs en consola: `SGA.exe --debug`

No requiere Python ni instalación de dependencias.

**Contenido de la carpeta:**
- `SGA.exe` - Ejecutable principal
- `_internal/` - Dependencias empaquetadas (Python, Flask, SQLAlchemy, etc.)
- La base de datos `gestion_aulica.db` se crea automáticamente junto al `.exe` al ejecutar por primera vez

### Opción 2: Desde código fuente

#### Requisitos
- Python 3.11 o superior
- pip

#### Pasos
```bash
cd sistema_aulico

# Crear entorno virtual (recomendado)
python -m venv venv
venv\Scripts\activate        # Windows
source venv/bin/activate     # Linux/Mac

# Instalar dependencias
pip install -r requirements.txt

# Ejecutar
python app.py
```

Abrir en el navegador: http://127.0.0.1:5000

---

## Estructura del proyecto
```
sistema_aulico/
├── app.py                      # Punto de entrada Flask
├── requirements.txt            # Dependencias Python
├── requirements-dev.txt        # Dependencias de desarrollo (pytest, Ruff, Black)
├── pyproject.toml              # Configuracion de Black, Ruff y cobertura
├── sga.spec                    # Configuracion PyInstaller
├── alembic.ini                 # Configuracion de migraciones
├── gestion_aulica.db           # Base de datos SQLite (se crea sola)
├── core/                       # Infraestructura y utilidades compartidas
│   ├── blueprint.py            # Blueprint principal "main"
│   ├── constantes.py           # Constantes globales
│   ├── utilidades.py           # Helpers de formularios y utilidades puras
│   ├── paths.py                # Rutas de ejecucion y PyInstaller
│   ├── seguridad.py            # Cookies y cabeceras
│   ├── registro.py             # Logging rotativo
│   └── colores.py              # Colores de materias y calendario
├── data/
│   ├── modelos.py              # Agregador de modelos SQLAlchemy
│   ├── modelos_base.py         # db, configuracion SQLite y DIAS_SEMANA
│   ├── modelos_espacios.py     # Locaciones, aulas y equipamientos
│   ├── modelos_programacion.py # Asignaciones y excepciones
│   ├── modelos_academicos.py   # Carreras, materias, periodos y docentes
│   ├── modelos_admin.py        # Auditoria y reportes
│   ├── semillas.py             # Horarios de apertura por defecto
│   ├── respaldos.py            # Servicio de copia, purga y auditoria
│   └── migrations/             # Migraciones Alembic
├── modulos/
│   ├── __init__.py             # Registro de modulos de rutas
│   ├── espacios/               # Locaciones, aulas, equipamientos y estados
│   ├── academico/              # Carreras, materias, dictados y docentes
│   │   ├── academia.py          # Carreras, materias y periodos
│   │   ├── dictados.py          # Dictados por materia, periodo y comision
│   │   ├── docentes.py          # Docentes y auxiliares
│   │   ├── docentes_excel.py    # Planilla de docentes
│   │   ├── materias.py          # Reasignacion de materias
│   │   ├── periodos.py          # Periodos academicos
│   │   └── validaciones.py      # Validacion de codigos, legajos y contactos
│   ├── programacion/           # Asignaciones, conflictos, calendario e importacion
│   │   ├── logica.py           # Fachada de reglas
│   │   ├── reglas/             # Reglas por dominio
│   │   ├── importacion.py      # Rutas y almacenamiento
│   │   ├── importacion_comisiones.py
│   │   ├── importacion_conflictos.py
│   │   ├── importacion_confirmacion.py
│   │   ├── parser_excel.py     # Fachada del parser
│   │   ├── parser_excel_columnas.py
│   │   ├── parser_excel_valores.py
│   │   ├── parser_excel_metadata.py
│   │   └── parser_excel_filas.py
│   ├── reportes/               # Reportes generales y por docente
│   └── admin/                  # Respaldos, ayuda, panel, errores y salud
├── templates/
│   ├── base.html               # Template base con CSS y JS embebido
│   ├── _macros.html            # Macros compartidas
│   ├── error.html              # Paginas de error HTTP
│   ├── spaces/                 # Locaciones, aulas y equipamientos
│   ├── academic/               # Docentes, materias, carreras y periodos
│   ├── scheduling/             # Asignaciones, calendario, importacion y diagnostico
│   ├── reporting/              # Reportes
│   └── admin/                  # Panel, respaldos y ayuda
├── static/                     # Logo oficial UNRN y FullCalendar local
├── tests/                      # Suite pytest y pruebas E2E
├── herramientas/               # Calidad, complejidad y nombres
├── dist/                       # Ejecutable compilado (onedir)
│   └── SGA/
│       ├── SGA.exe             # Ejecutable principal
│       └── _internal/          # Dependencias empaquetadas
└── reportes/                   # Reportes Excel generados
```

---

## Funcionalidades principales

- **CRUD completo:** Locaciones, aulas, equipamientos, docentes, asignaciones
- **Asignaciones completas:** código, régimen, día, lugar, modalidad, aula, horario, período obligatorio, cupo, auxiliar, promoción, nota y docentes. Al elegir el período se completan las fechas del cuatrimestre. La materia se busca por código, nombre, carrera y año. El tipo Evento oculta los campos que no corresponden y puede no tener materia. En grado o posgrado se rechaza un código de materia inexistente. La base exige un período para toda asignación.
- **RF-16 equipamiento requerido:** El formulario carga equipamiento y cantidad; avisa si el aula no lo tiene.
- **Docentes:** Nombre y apellido, legajo opcional de 1 a 5 números, carreras, materias, aulas preferidas, datos de contacto validados, disponibilidad y horarios preferidos. La disponibilidad bloquea choques del docente y advierte fuera de sus franjas.
- **Acceso directo:** el sistema no pide inicio de sesión ni maneja cuentas; todas las secciones están disponibles al abrir la aplicación.
- **Diagnóstico de datos:** Página con inconsistencias de horarios, aulas, colores, períodos y docentes.
- **Respaldos:** Copia automática antes de borrar locaciones o aulas y al iniciar la aplicación cada 24 horas.
- **Paginación:** Búsqueda y páginas en asignaciones y docentes.
- **Editor de materias:** Cambia código, nombre, carrera, docentes y modalidad declarada (presencial, virtual o híbrida), que es obligatoria; avisa materias sin docentes, sin código o con datos duplicados.
- **CRUD de carreras:** Crear, renombrar y eliminar carreras desde `/carreras`. Una carrera con materias no se puede eliminar: primero hay que reasignar sus materias.
- **Bloqueo opcional de importación:** El preview permite bloquear la confirmación si hay conflictos de aula o docente. Sin el bloqueo, la importación sigue siendo aditiva.
- **Aviso de archivo bloqueado:** Si el Excel está abierto en Excel o bloqueado por otro programa, la importación avisa y pide cerrarlo antes de reintentar.
- **Reporte de carga docente:** `/reportes/docentes` genera un Excel con una hoja por docente, materias, comisiones, aulas, días, horarios y total de horas semanales; se puede acotar por carrera, año de plan y tipo. El reporte general también filtra por carrera, año de plan, tipo, modalidad y docente.
- **Excepciones de la serie:** cada asignación recurrente permite cancelar o reubicar una fecha puntual sin crear otra asignación; el calendario y los conflictos respetan la excepción solo esa fecha.
- **Operaciones masivas:** el listado de asignaciones permite mover a un aula, cambiar la modalidad o eliminar varias filas en lote, validando conflictos y sin aplicar cambios parciales.
- **Filtros y orden:** asignaciones permite filtrar por carrera, año de plan, materia, docente, modalidad, período y estado, y ordenar por día, materia, docente, aula o carrera conservando los filtros al paginar. Materias, docentes, carreras, aulas, calendario y conflictos tienen filtros equivalentes, con chips de filtros activos y contador de resultados.
- **Búsqueda y selección:** selector de materias con búsqueda por código, nombre, carrera y año, materias recientes, listas múltiples con modal, estado vacío, foco contenido y paginación de materias. Las materias sin código se muestran como "Sin código" y se pueden seleccionar.
- **Acciones masivas:** barra fija con contador y opción de seleccionar todo lo filtrado, no solo la página visible.
- **Menú lateral desplegable:** Navegación agrupada en Espacios, Académico, Programación y Administración, con animación de apertura, soporte de teclado y modo off-canvas en pantallas chicas.
- **Ayuda integrada:** Administración incluye una guía de uso general con inicio, espacios, académico, programación, calendario, diagnóstico, importación, reportes, respaldos y temas.
- **Año y período de la materia:** el editor y el listado muestran año de plan, cuatrimestre del plan y período habitual de dictado. Si una asignación usa otro período, se advierte como recursada.
- **Modalidad por clase:** cada asignación se marca como presencial, virtual o híbrida. Solo la presencial bloquea el aula; virtual e híbrida pueden conservar un aula de referencia. Una materia híbrida puede combinar sesiones presenciales y virtuales en días distintos. Los reportes completos agregan una hoja "Virtuales".
- **Carga de varias sesiones:** una pantalla permite cargar de una vez varias sesiones de la misma materia, con distinto día, horario, modalidad, aula, frecuencia y rango de fechas. Rechaza duplicados y superposiciones.
- **Frecuencia de clases:** cada asignación puede repetirse cada 1, 2, 3 o 4 semanas.
- **Fechas reales del período:** se editan en `/periodos` y el formulario de asignación las usa para completar el rango del cuatrimestre.
- **Evento de un solo día:** los eventos pueden fijarse a una fecha específica y usar el aula elegida solo para ese día.
- **Períodos automáticos:** el nombre se genera como `Anual 2025`, `1er cuatrimestre 2025` o `2do cuatrimestre 2025`; no se escribe a mano y se valida que no se repita el año/tipo.
- **Docentes y auxiliares por materia:** cada materia separa docentes y auxiliares, con un máximo de 5 de cada uno y sin repetir la misma persona en ambos roles.
- **Materias y docentes desde la carrera:** al crear o editar una carrera se pueden seleccionar sus materias y docentes; las materias que se desmarcan pasan a "Sin carrera" y la relación con docentes se refleja en su formulario.
- **Dictados:** cada materia puede tener una oferta por período y comisión, con docente, cupo y modalidad por defecto. Las asignaciones se vinculan al dictado y se puede propagar un cambio de docente, cupo o modalidad.
- **Integridad de datos:** los códigos de materia y legajos docentes tienen índices únicos en la base; el diagnóstico y la normalización segura ayudan a mantenerlos. Las materias sin código se muestran como "Sin código", se pueden usar en asignaciones y quedan marcadas en el diagnóstico sin bloquear la carga.
- **Tablas largas:** las tablas con scroll interno muestran un degradado y una flecha cuando quedan filas por ver.
- **Aula extensible:** Hasta dos aulas adyacentes se desactivan mientras se usa el aula combinada. En el formulario se llama "Aula extensible" y las adyacentes solo aparecen al marcarla.
- **Equipamientos:** El catálogo se puede ordenar por número o por nombre haciendo clic en los encabezados. Cada aula admite hasta 15 equipamientos distintos.
- **Confirmaciones en pantalla:** Las acciones destructivas usan un cartel modal propio, no el `confirm()` del navegador.
- **Errores de formulario:** Cada campo inválido se marca y el foco va al primer error.
- **Selección múltiple con checkboxes:** Docentes, materias, carreras y aulas preferidas se eligen con casillas, no con listas grises de Ctrl+clic.
- **Filtro "Solo sin aula":** muestra las clases virtuales o sin espacio físico asignado, con un interruptor visual y texto explicativo.
- **Logo institucional:** el logo oficial de la UNRN se muestra arriba a la derecha y se adapta al tema oscuro; el pie del menú lleva el copyright.
- **Auditoría de respaldos:** Registra fecha, acción, archivo y detalle; respaldo manual con doble confirmación.
- **Eliminación segura:** Locaciones y aulas muestran todo lo que se va a borrar y piden doble confirmación.
- **Seguridad:** Token CSRF en formularios, escape de los datos del calendario, `SGA_SECRET_KEY` por entorno, cookies `HttpOnly` y `SameSite=Lax`, cabeceras de seguridad y límite de subida de 10 MB.
- **Páginas de error:** Respuestas propias para 400, 403, 404, 413 y 500.
- **Operación:** Servidor Waitress fuera de `--debug`, log rotativo `sga.log` y SQLite en modo WAL con claves foráneas y `busy_timeout`.
- **Calendario mensual:** Vista interactiva con FullCalendar local, sin CDN, colores personalizables por materia o por asignación y eventos presenciales, virtuales e híbridos. Los selectores de mes y año están integrados en el título. Las clases sin aula se muestran como "Virtual (sin aula)" o "Sin aula". Incluye filtro "Solo sin aula" además del filtro por locación.
- **Importacion desde Excel:** Parser flexible para 3 formatos (drag & drop) con deduplicacion automatica de asignaciones. La planilla de docentes se importa desde `/docentes/planilla`, no desde esta pantalla.
- **Validaciones del preview:** si falta el periodo no se puede confirmar, los codigos repetidos con nombres distintos se informan y las carreras no detectadas se avisan antes de importar.
- **Carrera seleccionable al importar:** Usar la detectada, elegir una existente o "Sin carrera / Sin asignar"
- **Cache del dashboard:** El conteo de conflictos se reutiliza 60 segundos y se invalida al guardar cambios
- **Deteccion de conflictos:** Panel con conflictos en horarios y alternativas de reubicacion
- **Dashboard con estadísticas:** tarjetas de locaciones, aulas, asignaciones, clases virtualizadas y conflictos que abren la sección correspondiente, con acceso a la guía de uso
- **Materias virtuales:** Sin aula fisica, con link manual de Zoom/Meet
- **Reportes Excel:** Generacion con hojas por cuatrimestre+locacion
- **Validaciones automaticas:** Superposicion horaria, horario de locacion, capacidad, equipamiento duplicado
- **Sugerencias AJAX:** Sugiere aulas disponibles en tiempo real
- **Exportacion CSV:** Todas las asignaciones en formato CSV
- **Estados de aula:** Vista con dia de semana, horario y codigo de materia para cada asignacion activa

---

## Funcionamiento sin conexión

El sistema no depende de CDNs ni de servicios externos:

- FullCalendar y su locale español están en `static/vendor/fullcalendar/`.
- El logo UNRN, el favicon y todos los assets se sirven localmente.
- La interfaz usa fuentes del sistema.
- La API del calendario, el Excel, los reportes y los respaldos son locales.
- La CSP solo permite scripts propios y embebidos.
- `sga.spec` incluye `static/`; el ZIP de `dist/SGA` debe conservar
  `static/vendor/fullcalendar/`.

Se verificó el calendario bloqueando solicitudes externas en el navegador.

---

## Calendario mensual

El calendario muestra todas las asignaciones en una vista mensual interactiva. Permite exportar las asignaciones filtradas a `.ics` para importarlas en Google Calendar u Outlook, y ofrece una vista imprimible. La barra superior permite alternar entre tema claro (por defecto) y oscuro con un interruptor deslizante de sol y luna y una transición suave de fondo de 0,3 s.

### Funcionalidades
- Vista mensual y semanal con navegación entre meses
- Selectores de mes y año integrados en el título del calendario
- Cada evento muestra: Materia + Aula + Horario
- Al pasar el mouse se muestra un resumen con modalidad, aula y horario
- Click en evento para ver detalles completos (docente, modalidad, capacidad, asistentes, etc.)
- Las clases virtuales o híbridas también aparecen, tengan o no aula física
- Filtro "Solo sin aula" para ver únicamente las clases sin espacio físico
- Botón "Editar asignación" que redirige al formulario de edición
- Filtros por locación y periodo
- **Colores personalizables:** cada materia tiene un color único; los eventos y las asignaciones sin materia pueden tener color propio.
- **Selector de color en modal:** Click en evento → selector de color → guardar. La etiqueta indica "Color de la materia" o "Color de la asignación" según corresponda.

### Validaciones automáticas
El calendario detecta y muestra alertas visuales para:
- **Errores de datos** (carteles rojos): Días de semana inválidos o fechas inconsistentes
- **Conflictos de horarios** (carteles naranjas): Aulas con asignaciones que se superponen en fecha y hora

### Entradas y fechas
- Las horas se validan y normalizan a `HH:MM`; un valor como `9:00` se guarda como `09:00`.
- Las fechas de una clase de grado o posgrado deben estar dentro del período cuando el período tiene fechas cargadas. Los eventos pueden quedar fuera.
- Días, horas, fechas, IDs y cantidades mal formados se informan en el formulario y no generan error 500.

### Uso
1. Ir a http://127.0.0.1:5000/calendario
2. Seleccionar locación y/o periodo en los filtros
3. Navegar entre meses con los botones de navegación
4. Click en un evento para ver detalles completos
5. Click en "Editar asignación" para modificar la asignación

---

## Generar ejecutable para entrega

### Usando el script automático (recomendado)

Ejecutar `build.bat` desde `sistema_aulico/`:

```bash
cd sistema_aulico
build.bat
```

**Qué hace el script:**
1. Verifica que exista el entorno virtual (`venv/`)
2. Instala PyInstaller si no está presente
3. Limpia builds anteriores (`build/`, `dist/`)
4. Compila el ejecutable usando `sga.spec` (modo onedir)
5. Limpia archivos temporales (`build/`)

**Resultado:**
- Carpeta `dist/SGA/` con el ejecutable y todas las dependencias
- Lista para comprimir y distribuir

### Distribución

Para entregar el sistema:
1. Comprimir la carpeta `dist/SGA/` completa (ej: `SGA.zip`)
2. El usuario descomprime en cualquier ubicación
3. Ejecuta `SGA.exe` con doble-click

**Modo onedir:** El ejecutable usa una carpeta con el `.exe` principal y una subcarpeta `_internal/` con todas las dependencias. Ventajas:
- Arranque más rápido que onefile
- Menos falsos positivos de antivirus
- La base de datos se crea junto al `.exe`

### Compilación manual (avanzado)

```bash
cd sistema_aulico
venv\Scripts\activate
pip install pyinstaller
pyinstaller sga.spec --clean --noconfirm
```

El ejecutable se genera en `sistema_aulico/dist/SGA/`.

---

## Convenciones de código

### Estilo
- **Idioma:** Español en variables, funciones, modelos, rutas y docstrings
- **Nomenclatura:**
  - Archivos y funciones: `snake_case` (parser_excel.py, verificar_disponibilidad)
  - Clases: `PascalCase` (Locacion, Asignacion)
  - Variables locales: `camelCase` (idAula, horaInicio)
  - Constantes: `snake_case` MAYÚSCULAS (PATRONES_COLUMNAS)
  - Columnas BD: `snake_case` (id_aula, hora_inicio)

### Documentación
- **Docstrings:** Estilo Google en español, al inicio de funciones, clases y módulos
- **Sin comentarios inline:** Toda la documentación va en docstrings, no usar comentarios dentro del código
- **Variables descriptivas:** Nombres claros que expliquen su propósito sin necesidad de comentarios

### Reglas estrictas
- **Sin emojis:** No usar emojis en código, mensajes, templates ni documentación
- **Sin variables de una letra:** Evitar `x`, `i`, `j`, `k`, `tmp` excepto en loops muy cortos y obvios
- **Sin nombres excesivamente largos:** Buscar equilibrio entre claridad y concisión

---

## Tests

La suite incluye pruebas unitarias, de rutas, de servicios, de plantillas y
de extremo a extremo. Cubre:

- **Parser de Excel:** funciones puras de parseo y normalización.
- **Lógica de negocio:** reglas RN-01 a RN-09, disponibilidad y validaciones.
- **Modelos:** los 17 modelos SQLAlchemy y sus métodos `to_dict()`.
- **Rutas:** cobertura HTTP de todas las rutas, incluidas acciones,
  validaciones y errores.
- **Plantillas:** compilación, render real, cruce con `render_template` y
  ausencia de recursos externos.
- **Reportes y respaldos:** generación, descarga, creación y restauración.
- **E2E:** importación completa, conflicto RN-01 y navegación con navegador
  real.

### Ejecutar tests

```bash
cd sistema_aulico

# Activar entorno virtual (si no esta activo)
venv\Scripts\activate

# Instalar dependencias de desarrollo (incluye pytest, Playwright y mutmut)
pip install -r requirements-dev.txt

# Suite principal (excluye los E2E por marcador)
pytest tests/ -q

# E2E con el Edge del sistema, headless
pytest -m e2e -o addopts="" -q

# Mutación curada de reglas y parser
python herramientas/mutacion.py

# Verificación contra la línea base de cobertura
python herramientas/verificar_objetivo.py --md COBERTURA_OBJETIVO.local.md
```

### Estructura de tests

```text
tests/
├── conftest.py                    # Fixtures compartidas y registro de plantillas
├── test_plantillas.py             # Smoke tests de Jinja y recursos externos
├── test_parser_excel.py           # Parser de Excel y formatos
├── test_logica.py                 # Reglas de negocio
├── test_models.py                 # Modelos y to_dict()
├── test_routes.py                 # Integración de rutas
├── test_reportes.py               # Generación Excel
├── test_reportes_rutas.py         # Rutas de reportes
├── test_respaldos_rutas.py        # Rutas de respaldos
├── test_regresiones.py            # Regresiones
├── test_docentes.py               # Módulo de docentes
├── test_docentes_planilla.py      # Planilla Excel de docentes
├── test_materias.py               # Editor de materias
├── test_materias_reasignacion.py  # Reasignación y fusión
├── test_aulas_combinadas.py       # Conflictos y capacidad combinada
├── test_importacion_modalidad.py  # Importación y confirmación
├── test_duplicados.py             # Resolución de duplicados
├── test_advertencias_disponibilidad.py # Advertencias docentes
├── test_robustez.py               # Borrados, importación, respaldos y CSRF
├── test_sesiones_multiples.py     # Sesiones, frecuencias y períodos
├── test_validacion_entradas.py    # Horas, fechas y entradas mal formadas
├── test_eventos.py                # Eventos con fecha específica
├── test_interfaz.py               # Formularios, menú y filtros renderizados
├── test_endpoints.py              # Estabilidad de endpoints
├── test_asignaciones_rutas.py     # Acciones sobre asignaciones
├── test_calendario_api.py         # API del calendario y colores
├── test_crud_rutas.py             # Edición, validación y 404
├── test_errores.py                # Páginas de error y archivos inválidos
├── test_app.py                    # Armado, seguridad y operación
├── test_salud.py                  # Endpoint /health
├── test_cob_arranque.py           # Arranque, paths y configuración
├── test_cob_asignaciones_importacion.py # Asignaciones e importación
├── test_cob_rutas_a.py            # Aulas, locaciones, respaldos y diagnóstico
├── test_cob_rutas_b.py            # Docentes, academia y calendario
├── test_cob_servicios.py          # Cobertura de servicios
├── test_carreras.py               # CRUD de carreras
├── test_importacion_bloqueo.py    # Bloqueo y archivos bloqueados
├── test_reportes_docentes.py      # Reporte de carga docente
├── test_filtros_asignaciones.py   # Filtros y orden
├── test_asignaciones_masivas.py   # Operaciones masivas
├── test_excepciones.py            # Excepciones de ocurrencias
├── test_mejoras_aulas_ui.py       # Aulas, equipos y confirmaciones
├── test_materias_roles.py         # Docentes y auxiliares
├── test_carreras_materias.py      # Materias desde carreras
├── test_periodos_nombres.py       # Nombres y tipos de período
├── test_mejoras_asignaciones.py   # Mejoras de asignaciones
└── e2e/                           # Playwright y servidor temporal
    ├── soporte.py                 # Helpers de servidor y navegador
    ├── conftest.py                # Fixtures de sesión y página
    ├── servidor_temporal.py       # Servidor con base temporal
    ├── test_importacion_e2e.py    # Importar, confirmar, calendario y reporte
    ├── test_conflicto_e2e.py      # RN-01 visible en pantalla
    └── test_navegacion_e2e.py     # Rutas, consola limpia y sin desborde
```

Los tests usan SQLite en memoria para ejecutarse de forma aislada y rápida.
Los archivos temporales de importación, reportes y respaldos se crean en
directorios de pytest (`tmp_path`), nunca en los directorios reales del
proyecto.

**Total: 1106 tests.**

### Cobertura y ramas

La cobertura se mide con `pytest-cov` sobre `app`, `core`, `data` y `modulos`,
con sentencias y ramas. La corrida completa exige 100 %:

```powershell
.\venv\Scripts\python.exe -m pytest tests/ -q --cov-branch --cov-fail-under=100
```

La línea base y la autoverificación quedan en
`COBERTURA_OBJETIVO.local.md`, que no se versiona. El script
`herramientas/verificar_objetivo.py` corre la suite con ramas, ejecuta Ruff,
Black, complejidad, nombres y dependencias, reescribe el bloque `AUTO` y sale
con código 1 si detecta una regresión. Nunca actualiza la línea base.

### Plantillas

`tests/test_plantillas.py` compila las 35 plantillas, registra con la señal
`template_rendered` las que renderiza la suite, cruza los literales de
`render_template("...")` contra el sistema de archivos con `ast`, verifica que
no queden `{{ }}` sin resolver y que no haya recursos externos en `src`,
`href` ni CSS. `StrictUndefined` se activa solo dentro del test y se restaura.

### E2E con navegador

Los tres flujos usan el Edge del sistema (`channel="msedge"`, headless), no
descargan navegadores y comparten el arranque del servidor en
`tests/e2e/soporte.py`:

1. importación completa: Excel, preview, confirmación, listado, calendario y
   descarga del reporte XLSX;
2. conflicto RN-01: la segunda asignación superpuesta se bloquea y el mensaje
   aparece en pantalla;
3. navegación: ocho rutas, cero errores de consola y sin desborde horizontal
   a 1024 px.

Los E2E se excluyen por defecto con `-m 'not e2e'` para que la suite principal
siga siendo rápida. Las capturas y los logs quedan en `tests/e2e/artifacts/`,
excluidos por `.gitignore`.

### Mutación

`herramientas/mutacion.py` aplica 36 mutantes curados sobre `reglas/` y
`parser_excel_valores.py`, corre las pruebas dirigidas en una copia temporal y
reporta muertos y vivos. El objetivo es 90 %; la corrida de cierre alcanza
100 %. La corrida completa de `mutmut` sobre todo `reglas/` no se usa como
criterio porque los dos archivos de prueba dirigidos no cubren todas las
funciones y el tiempo de ejecución deja de ser razonable.

### Política de pruebas

- Las pruebas nuevas se agregan al archivo del dominio que corresponde; no se
  crean archivos por métrica. Los `test_cob_*` existentes quedan como suites
  de regresión de cobertura y no reciben casos nuevos.
- Los tests de rutas usan `client`; los de servicios usan `app` cuando
  necesitan contexto de base.
- No se agregan `skip` ni `xfail` permanentes. Los `skipif` solo se usan para
  diferencias reales de plataforma.
- Un test que mockea una función interna debe nombrar la capa que prueba
  (ruta o servicio) y no la función mockeada como si fuera el sujeto.



