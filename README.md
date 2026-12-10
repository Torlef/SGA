# SGA - Sistema de Gestión Áulica
**UNRN · Sede Andina San Carlos de Bariloche · Ingeniería en Computación**  
Alumnos: Navone, Torletti, Catalán · Profesora: Britos · Materia: Ingeniería de Software

---

## Descripción
Sistema web de gestión de aulas académicas para UNRN (Universidad Nacional de Río Negro), Sede Andina, Bariloche. Permite administrar locaciones, aulas, equipamientos y asignaciones de clases con verificación automática de conflictos horarios, importación desde Excel y generación de reportes.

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
├── pyproject.toml              # Configuracion de Black y Ruff
├── sga.spec                    # Configuracion PyInstaller
├── gestion_aulica.db           # Base de datos SQLite (se crea sola)
├── models/
│   └── database.py             # Modelos SQLAlchemy (16 modelos)
├── routes/
│   ├── __init__.py             # Registro de modulos de rutas
│   ├── autenticacion.py        # Login, CSRF, roles, perfil y usuarios
│   ├── comun.py                # Blueprint, constantes y helpers compartidos
│   ├── panel.py                # Dashboard y cache de conflictos
│   ├── reportes.py             # Generacion y descarga de reportes
│   ├── respaldos.py            # Respaldos, restauracion y auditoria
│   ├── locaciones.py           # Locaciones y horarios de apertura
│   ├── aulas.py                # Aulas, equipamientos y estados
│   ├── docentes.py             # Docentes y planilla Excel
│   ├── academia.py             # Materias, periodos y "Sin carrera"
│   ├── asignaciones.py         # Asignaciones, sesiones y CSV
│   ├── conflictos.py           # Conflictos y reubicacion de clases
│   ├── importacion.py          # Importacion desde Excel
│   ├── diagnostico.py          # Diagnostico y duplicados
│   ├── calendario.py           # Calendario y API JSON
│   └── errores.py              # Paginas de error 400, 403, 404, 413 y 500
├── services/
│   ├── logica.py               # Logica de negocio y reglas (RN-01 a RN-09)
│   ├── parser_excel.py         # Parser flexible de Excel (3 formatos)
│   ├── reportes.py             # Generador de reportes Excel
│   ├── registro.py             # Logging rotativo a archivo y consola
│   └── seguridad.py            # Cookies y cabeceras de seguridad
├── templates/
│   ├── base.html               # Template base con CSS y JS embebido
│   ├── index.html              # Dashboard
│   ├── calendario.html         # Calendario mensual interactivo
│   ├── locaciones.html         # Listado de locaciones
│   ├── locacion_form.html      # Formulario de locacion
│   ├── aulas.html              # Listado de aulas
│   ├── aula_form.html          # Formulario de aula
│   ├── aulas_estados.html      # Estados de aula por periodo
│   ├── equipamientos.html      # Catalogo de equipamientos
│   ├── asignaciones.html       # Listado de asignaciones
│   ├── asignacion_form.html    # Formulario de asignacion
│   ├── conflictos.html         # Panel de conflictos horarios
│   ├── importar.html           # Upload de Excel (drag & drop)
│   ├── importar_preview.html   # Preview de importacion
│   └── reportes.html           # Gestion de reportes
├── dist/                       # Ejecutable compilado (onedir)
│   └── SGA/
│       ├── SGA.exe             # Ejecutable principal
│       └── _internal/          # Dependencias empaquetadas
└── reportes/                   # Reportes Excel generados
```

---

## Funcionalidades principales

- **CRUD completo:** Locaciones, aulas, equipamientos, docentes, asignaciones
- **Asignaciones completas:** código, régimen, día, lugar, modalidad, aula, horario, período obligatorio, cupo, auxiliar, promoción, nota y docentes. Al elegir el período se completan las fechas del cuatrimestre y el código de materia tiene autocompletado. La base también exige un período para toda asignación.
- **RF-16 equipamiento requerido:** El formulario carga equipamiento y cantidad; avisa si el aula no lo tiene.
- **Docentes:** Carreras, materias, aulas preferidas, disponibilidad y horarios preferidos. La disponibilidad bloquea choques del docente y advierte fuera de sus franjas.
- **Autenticación y roles:** Dirección, secretaría y docente con permisos diferenciados.
- **Perfil de usuario:** Cada usuario cambia su propia contraseña desde `/perfil`, verificando la actual.
- **Diagnóstico de datos:** Página con inconsistencias de horarios, aulas, colores, períodos y docentes.
- **Respaldos:** Copia automática antes de borrar locaciones o aulas y al iniciar la aplicación cada 24 horas.
- **Paginación:** Búsqueda y páginas en asignaciones y docentes.
- **Editor de materias:** Cambia código, nombre, carrera, docentes y modalidad declarada (presencial, virtual o híbrida), que es obligatoria; avisa materias sin docentes, sin código o con datos duplicados.
- **Año de plan:** el listado de materias muestra una columna "Año plan" y permite filtrar por año.
- **Modalidad por clase:** cada asignación se marca como presencial, virtual o híbrida. Solo la presencial bloquea el aula; virtual e híbrida pueden conservar un aula de referencia. Una materia híbrida puede combinar sesiones presenciales y virtuales en días distintos. Los reportes completos agregan una hoja "Virtuales".
- **Carga de varias sesiones:** una pantalla permite cargar de una vez varias sesiones de la misma materia, con distinto día, horario, modalidad, aula, frecuencia y rango de fechas. Rechaza duplicados y superposiciones.
- **Frecuencia de clases:** cada asignación puede repetirse cada 1, 2, 3 o 4 semanas.
- **Fechas reales del período:** se editan en `/periodos` y el formulario de asignación las usa para completar el rango del cuatrimestre.
- **Evento de un solo día:** los eventos pueden fijarse a una fecha específica y usar el aula elegida solo para ese día.
- **Aulas combinadas:** Hasta dos aulas adyacentes se desactivan mientras se usa el aula combinada.
- **Auditoría de respaldos:** Registra usuario, fecha, acción, archivo y detalle; respaldo manual con doble confirmación.
- **Eliminación segura:** Locaciones y aulas muestran todo lo que se va a borrar y piden doble confirmación.
- **Seguridad:** Token CSRF en formularios, escape de los datos del calendario, login, roles, rate limiting, `SGA_SECRET_KEY` por entorno, cookies `HttpOnly` y `SameSite=Lax`, cabeceras de seguridad y límite de subida de 10 MB.
- **Páginas de error:** Respuestas propias para 400, 403, 404, 413 y 500.
- **Operación:** Servidor Waitress fuera de `--debug`, log rotativo `sga.log` y SQLite en modo WAL con claves foráneas y `busy_timeout`.
- **Calendario mensual:** Vista interactiva con FullCalendar.js, colores personalizables y eventos presenciales, virtuales e híbridos. Las clases sin aula se muestran como "Virtual (sin aula)" o "Sin aula". Incluye filtro "Solo sin aula" además del filtro por locación.
- **Importacion desde Excel:** Parser flexible para 3 formatos (drag & drop) con deduplicacion automatica de asignaciones
- **Carrera seleccionable al importar:** Usar la detectada, elegir una existente o "Sin carrera / Sin asignar"
- **Cache del dashboard:** El conteo de conflictos se reutiliza 60 segundos y se invalida al guardar cambios
- **Deteccion de conflictos:** Panel con conflictos en horarios y alternativas de reubicacion
- **Dashboard con estadísticas:** Incluye contador de conflictos encontrados
- **Materias virtuales:** Sin aula fisica, con link manual de Zoom/Meet
- **Reportes Excel:** Generacion con hojas por cuatrimestre+locacion
- **Validaciones automaticas:** Superposicion horaria, horario de locacion, capacidad, equipamiento duplicado
- **Sugerencias AJAX:** Sugiere aulas disponibles en tiempo real
- **Exportacion CSV:** Todas las asignaciones en formato CSV
- **Estados de aula:** Vista con dia de semana, horario y codigo de materia para cada asignacion activa

---

## Calendario mensual

El calendario muestra todas las asignaciones en una vista mensual interactiva.

### Funcionalidades
- Vista mensual y semanal con navegación entre meses
- Cada evento muestra: Materia + Aula + Horario
- Al pasar el mouse se muestra un resumen con modalidad, aula y horario
- Click en evento para ver detalles completos (docente, modalidad, capacidad, asistentes, etc.)
- Las clases virtuales o híbridas también aparecen, tengan o no aula física
- Filtro "Solo sin aula" para ver únicamente las clases sin espacio físico
- Botón "Editar asignación" que redirige al formulario de edición
- Filtros por locación y periodo
- **Colores personalizables por materia:** Cada materia tiene un color único (generado automáticamente o personalizado por el usuario)
- **Selector de color en modal:** Click en evento → selector de color → guardar para personalizar

### Validaciones automáticas
El calendario detecta y muestra alertas visuales para:
- **Errores de datos** (carteles rojos): Días de semana inválidos o fechas inconsistentes
- **Conflictos de horarios** (carteles naranjas): Aulas con asignaciones que se superponen en fecha y hora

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

El proyecto incluye una suite de tests con pytest que cubre:
- **Parser de Excel:** Funciones puras de parseo y normalización
- **Lógica de negocio:** Reglas de negocio (RN-01 a RN-09) y validaciones
- **Modelos:** Los 16 modelos SQLAlchemy y sus métodos `to_dict()`
- **Rutas:** Cobertura HTTP de todas las rutas, incluidas acciones, validaciones y errores
- **Reportes:** Generador de reportes Excel y sus rutas de generación y descarga
- **Respaldos:** Creación, restauración y auditoría

### Ejecutar tests

```bash
cd sistema_aulico

# Activar entorno virtual (si no esta activo)
venv\Scripts\activate

# Instalar dependencias de desarrollo (incluye pytest)
pip install -r requirements-dev.txt

# Ejecutar todos los tests
pytest tests/ -v
```

### Estructura de tests
```
tests/
├── conftest.py                    # Fixtures compartidas (app, client, seed_data)
├── test_parser_excel.py           # 104 tests del parser (modalidad, legajo y formatos)
├── test_logica.py                 # 71 tests de reglas de negocio
├── test_models.py                 # 44 tests de modelos
├── test_routes.py                 # 24 tests de integracion
├── test_reportes.py               # 13 tests de generacion Excel
├── test_reportes_rutas.py         # 6 tests de las rutas de reportes
├── test_respaldos_rutas.py        # 8 tests de las rutas de respaldos
├── test_regresiones.py            # 27 tests de regresion
├── test_docentes.py               # 17 tests del modulo de docentes
├── test_docentes_planilla.py      # 4 tests de la planilla Excel de docentes
├── test_materias.py               # 12 tests del editor de materias
├── test_materias_reasignacion.py  # 5 tests de reasignacion y fusion
├── test_aulas_combinadas.py       # 4 tests de conflictos y capacidad combinada
├── test_importacion_modalidad.py  # 9 tests de importacion y confirmacion
├── test_duplicados.py             # 8 tests de resolucion de duplicados
├── test_advertencias_disponibilidad.py # 3 tests de advertencias docentes
├── test_robustez.py               # 34 tests de borrados, importacion, respaldos y CSRF
├── test_sesiones_multiples.py     # 11 tests de sesiones, frecuencias y periodos
├── test_eventos.py                # 4 tests de eventos con fecha específica
├── test_interfaz.py               # 11 tests de formularios y filtros renderizados
├── test_endpoints.py              # 1 test de estabilidad de endpoints
├── test_asignaciones_rutas.py     # 5 tests de acciones sobre asignaciones
├── test_calendario_api.py         # 10 tests de la API del calendario y colores
├── test_crud_rutas.py             # 18 tests de edicion, validacion y 404
├── test_errores.py                # 5 tests de paginas de error y archivos invalidos
├── test_app.py                    # 13 tests del armado, seguridad y operacion
└── test_auth.py                   # 23 tests de login, roles, perfil y usuarios
```

Los tests usan SQLite en memoria para ejecutarse de forma aislada y rápida, sin afectar la base de datos de desarrollo. Los archivos temporales de importación, reportes y respaldos se crean en directorios de pytest (`tmp_path`), nunca en los directorios reales del proyecto.

**Total: 494 tests**

### Prueba E2E con navegador

La prueba de navegador del evento de un solo día está en
`sistema_aulico/tests/e2e/`. Levanta un servidor temporal con una base
temporal, ejecuta Playwright contra Microsoft Edge y apaga el servidor:

```powershell
cd sistema_aulico
python tests\e2e\probar_evento_playwright.py
```

Requiere un Python con Playwright. Las capturas y el log quedan en
`tests/e2e/artifacts/`, excluidos por `.gitignore`.


