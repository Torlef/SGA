# Sistema de Gestión Áulica
**UNRN · Sede Andina San Carlos de Bariloche · Ingeniería en Computación**  
Alumnos: Navone, Torletti, Catalán · Profesora: Britos · Materia: Ingeniería de Software

---

## Requisitos
- Python 3.11 o superior
- pip

---

## Instalación y ejecución

### Opción 1: Ejecutable (recomendado)
Descargar la carpeta `SGA` desde `dist/SGA/` y ejecutar `SGA.exe` con doble-click. El navegador se abre automáticamente.

Para ver logs en consola:
```bash
SGA.exe --debug
```

**Contenido de la carpeta:**
- `SGA.exe` - Ejecutable principal
- `_internal/` - Dependencias empaquetadas
- La base de datos se crea automáticamente junto al `.exe`

### Opción 2: Desde código fuente

#### 1. Crear entorno virtual (recomendado)
```bash
python -m venv venv

# Windows:
venv\Scripts\activate

# Linux/Mac:
source venv/bin/activate
```

#### 2. Instalar dependencias
```bash
pip install -r requirements.txt
```

#### 3. Ejecutar la aplicación
```bash
python app.py
```

#### 4. Abrir en el navegador
```
http://127.0.0.1:5000
```

---

## Estructura del proyecto
```
sistema_aulico/
├── app.py                      # Punto de entrada Flask
├── requirements.txt            # Dependencias Python
├── requirements-dev.txt        # Dependencias de desarrollo (pytest, Ruff, Black)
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
│   ├── espacios/               # Locaciones, aulas, equipamientos y estados
│   ├── academico/              # Carreras, materias, docentes y periodos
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
├── tests/                      # Suite pytest
├── herramientas/               # Calidad, complejidad y nombres
└── reportes/                   # Reportes Excel generados
```

---

## Funcionalidades implementadas

| RF / RN | Descripción | Estado |
|---------|-------------|--------|
| RF-01 a RF-05 | CRUD de Locaciones con horarios por día | (hecho) |
| RF-06 a RF-10 | CRUD de Aulas con equipamiento y aulas abribles | (hecho) |
| RF-11 a RF-13 | CRUD de Asignaciones | (hecho) |
| RF-14 / RN-01 | Verificación de superposición horaria (bloquea) | (hecho) |
| RF-14 / RN-02 | Verificación de horario de locación (bloquea) | (hecho) |
| RF-15 / RN-03 | Advertencia de capacidad (no bloquea) | (hecho) |
| RF-16 | Advertencia de equipamiento insuficiente | (hecho) |
| Asignaciones completas | Cupo, auxiliar, promoción, nota, modalidad y tipo de comisión editables | (hecho) |
| RF-17 | Sugerencia automática de aulas disponibles (AJAX) | (hecho) |
| RF-18 / RN-04 | Prioridad de Secretaría Académica (flag) | (hecho) |
| RF-19 / RN-08 | Aulas abribles (adyacente y adyacente 2, capacidad sumada) | (hecho) |
| RF-21 a RF-23 | Virtualización y reversión de clases | (hecho) |
| RF-25 a RF-27 | Calendario mensual interactivo con FullCalendar local (sin conexión) | (hecho) |
| RF-28 | Exportación a CSV | (hecho) |
| RF-29 | Acceso directo sin inicio de sesión ni cuentas de usuario | (hecho) |
| RNF-09 | Persistencia en SQLite | (hecho) |
| Importación Excel | Parser flexible, carrera seleccionable y opción "Sin carrera" | (hecho) |
| Detección de conflictos | Panel con conflictos en horarios (visible sin filtro) | (hecho) |
| Dashboard con estadísticas | Incluye contador de conflictos encontrados | (hecho) |
| Materias virtuales | Sin aula física, con link manual de Zoom/Meet | (hecho) |
| Aulas de posgrado | Advertencia al asignar grado en aula de posgrado (RN-09) | (hecho) |
| Estados de aula | Vista de ocupación por periodo | (hecho) |
| Reportes Excel | Generación de reportes con hojas por cuatrimestre+locación | (hecho) |
| Colores por materia | Asignación automática de colores únicos en calendario | (hecho) |
| Color propio | Eventos y asignaciones sin materia pueden tener color propio | (hecho) |
| Ayuda integrada | Guía de uso general desde Administración | (hecho) |
| Validación equipamiento | Previene equipamiento duplicado en aulas | (hecho) |
| Docentes | Carreras, materias, aulas preferidas, disponibilidad y horarios preferidos; valida choques y franjas | (hecho) |
| Materias | Editor de código, nombre, carrera y docentes con avisos de datos incompletos | (hecho) |
| Carreras | CRUD con código, régimen y duración en años (1 a 8); referencia: tecnicaturas 3, licenciaturas 4, ingenierías 5, medicina 8 | (hecho) |
| Clases virtuales | Se marcan por asignación; no ocupan disponibilidad física y van a hoja "Virtuales" | (hecho) |
| Aulas combinadas | Hasta dos aulas adyacentes se desactivan mientras se usa la combinada | (hecho) |
| Eliminación segura | Vista de alcance y doble confirmación para locaciones y aulas | (hecho) |
| Seguridad | CSRF, cookies `HttpOnly`/`SameSite`, cabeceras y límite de subida de 10 MB | (hecho) |
| Errores | Páginas propias para 400, 403, 404, 413 y 500 | (hecho) |
| Operación | Waitress fuera de `--debug`, log rotativo `sga.log` y SQLite en WAL con claves foráneas | (hecho) |
| Migraciones | Alembic con revisión inicial y migraciones incrementales | (hecho) |
| Diagnóstico | Horarios/aulas duplicadas, colores, períodos y docentes sin disponibilidad | (hecho) |
| Respaldos | Copia antes de borrar, al iniciar cada 24 h, restauración desde `/backups` y auditoría | (hecho) |

---

## Funcionamiento sin conexión

El calendario y los assets funcionan sin internet:

- FullCalendar y su locale español se sirven desde `static/vendor/fullcalendar/`.
- No se usan CDNs, fuentes externas ni APIs externas.
- La CSP solo permite recursos locales.
- `sga.spec` empaqueta la carpeta `static/`; el ZIP debe conservar
  `static/vendor/fullcalendar/`.

---

## Importación desde Excel

El sistema soporta 3 formatos distintos de Excel usados por distintas carreras de UNRN:

1. **Electrónica/Viveros:** Columnas en orden Codigo-Materia-Regimen-Comision-Dia-Lugar-Aula-Horario-Cupo-Docente-Auxiliar-Promociona
2. **Computación/Ambiental:** Columnas en orden Codigo-Materia-Comision-Dia-Lugar-Aula-Horario-Cupo-Docente-Auxiliar-Promociona (sin Regimen)
3. **ITEL/Audiovisual:** Columnas en orden Materia-Codigo-Regimen-Comision-Dia-Lugar-Aula-Horario-Profesor-Auxiliar-Promociona-Cupo

### Instrucciones
1. Ir a http://127.0.0.1:5000/importar
2. Arrastrar el archivo .xlsx a la zona de carga (o seleccionar con botón)
3. Click en "Subir y previsualizar"
4. Revisar preview de materias y comisiones
5. Click en "Confirmar importación"

El sistema crea automáticamente: Carrera, Periodo, Locaciones, Aulas, Materias y Asignaciones.

---

## Calendario mensual

El calendario muestra todas las asignaciones en una vista mensual interactiva. Permite exportar las asignaciones filtradas a `.ics` para importarlas en Google Calendar u Outlook, y ofrece una vista imprimible. La barra superior permite alternar entre tema claro (por defecto) y oscuro con un interruptor deslizante de sol y luna y una transición suave de fondo de 0,3 s.

### Funcionalidades
- Vista mensual y semanal con navegación entre meses
- Selectores de mes y año integrados en el título del calendario
- Cada evento muestra: Materia + Aula + Horario
- Click en evento para ver detalles completos (docente, capacidad, asistentes, etc.)
- Botón "Editar asignación" que redirige al formulario de edición
- Filtros por locación y periodo
- **Colores personalizables:** cada materia tiene un color único; los eventos y las asignaciones sin materia pueden tener color propio.
- **Selector de color en modal:** Click en evento → selector de color → guardar. La etiqueta indica "Color de la materia" o "Color de la asignación" según corresponda.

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

## Datos de ejemplo
Al iniciar por primera vez, el sistema carga automáticamente:
- 3 locaciones: Anasagasti, Tacuarí, Escuelas
- Horarios Lunes-Viernes 08:00-22:00, Sábado 08:00-14:00
- 4 tipos de equipamiento base (Proyector, Computadoras, Aire acondicionado, Pizarrón)

Las aulas se cargan vía importación de Excel.

---

## Desarrollo

```bash
# Instalar dependencias de desarrollo (pytest, Ruff, Black y PyInstaller)
pip install -r requirements-dev.txt

# Ejecutar los tests
pytest tests/ -q

# E2E con navegador (excluidos por defecto)
pytest -m e2e -o addopts="" -q

# Mutación curada
python herramientas/mutacion.py
```

La suite principal excluye los E2E con `-m 'not e2e'`. La cobertura se mide
sobre sentencias y ramas; la verificación contra la línea base está en
`herramientas/verificar_objetivo.py`. La configuración de formato y lint está
en `pyproject.toml`.

---

## Generar ejecutable para entrega

### Usando build.bat (recomendado)

Doble-click en `build.bat` o ejecutar desde terminal:

```bash
build.bat
```

**Qué hace:**
1. Verifica el entorno virtual
2. Instala PyInstaller si falta
3. Limpia builds anteriores
4. Compila el ejecutable (modo onedir)
5. Limpia archivos temporales

**Resultado:**
- Carpeta `dist/SGA/` lista para distribuir
- Contiene `SGA.exe` + `_internal/` con todas las dependencias

**Para distribuir:**
Comprimir la carpeta `dist/SGA/` completa y entregar al usuario final.

### Compilación manual

```bash
venv\Scripts\activate
pip install pyinstaller
pyinstaller sga.spec --clean --noconfirm
```

El ejecutable se genera en `dist/SGA/`.
