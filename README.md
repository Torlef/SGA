# SGA - Sistema de Gestión Áulica
**UNRN · Sede Andina San Carlos de Bariloche · Ingeniería en Computación**  
Alumnos: Navone, Torletti, Catalan · Profesora: Britos · Materia: Ingeniería de Software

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
- `SGA.exe` - Ejecutable principal (7.6 MB)
- `_internal/` - Dependencias empaquetadas (Python, Flask, SQLAlchemy, etc.)
- La base de datos `gestion_aulica.db` se crea automáticamente junto al `.exe` al ejecutar por primera vez

### Opción 2: Desde código fuente

#### Requisitos
- Python 3.10 o superior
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
├── sga.spec                    # Configuracion PyInstaller
├── gestion_aulica.db           # Base de datos SQLite (se crea sola)
├── models/
│   └── database.py             # Modelos SQLAlchemy (12 modelos)
├── routes/
│   └── rutas.py                # Rutas Flask (controladores)
├── services/
│   ├── logica.py               # Logica de negocio y reglas (RN-01 a RN-09)
│   ├── parser_excel.py         # Parser flexible de Excel (3 formatos)
│   └── reportes.py             # Generador de reportes Excel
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

- **CRUD completo:** Locaciones, aulas, equipamientos, asignaciones
- **Calendario mensual:** Vista interactiva con FullCalendar.js y colores personalizables por materia
- **Importacion desde Excel:** Parser flexible para 3 formatos (drag & drop) con deduplicacion automatica de asignaciones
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
- Click en evento para ver detalles completos (docente, capacidad, asistentes, etc.)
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
- **Modelos:** Los 12 modelos SQLAlchemy y sus métodos `to_dict()`
- **Rutas:** Integración de endpoints principales
- **Reportes:** Generador de reportes Excel

### Ejecutar tests

```bash
cd sistema_aulico

# Activar entorno virtual (si no esta activo)
venv\Scripts\activate

# Ejecutar todos los tests
pytest tests/ -v

# Ejecutar con cobertura
pytest tests/ -v --cov=services --cov=models --cov=routes
```

### Estructura de tests
```
tests/
├── conftest.py           # Fixtures compartidas (app, client, seed_data)
├── test_parser_excel.py  # ~84 tests de funciones puras (incluye extraer_metadata y normalizar_valor_celda)
├── test_logica.py        # ~35 tests de reglas de negocio
├── test_models.py        # ~20 tests de modelos
├── test_routes.py        # ~15 tests de integracion
└── test_reportes.py      # ~10 tests de generacion Excel
```

Los tests usan SQLite en memoria para ejecutarse de forma aislada y rápida, sin afectar la base de datos de desarrollo.

**Total: 205 tests**


