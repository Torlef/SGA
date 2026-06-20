# Sistema de Gestión Áulica
**UNRN · Sede Andina San Carlos de Bariloche · Ingeniería en Computación**  
Alumnos: Navone, Torletti, Catalan · Profesora: Britos · Materia: Ingeniería de Software

---

## Requisitos
- Python 3.10 o superior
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
├── gestion_aulica.db           # Base de datos SQLite (se crea sola)
├── models/
│   └── database.py             # Modelos SQLAlchemy (12 modelos)
├── routes/
│   └── rutas.py                # Rutas Flask (controladores)
├── services/
│   ├── logica.py               # Lógica de negocio y reglas (RN-01 a RN-09)
│   ├── parser_excel.py         # Parser flexible de Excel (3 formatos)
│   └── reportes.py             # Generador de reportes Excel
├── templates/
│   ├── base.html               # Template base con CSS y JS embebido
│   ├── index.html              # Dashboard
│   ├── locaciones.html         # Listado de locaciones
│   ├── locacion_form.html      # Formulario de locación
│   ├── aulas.html              # Listado de aulas
│   ├── aula_form.html          # Formulario de aula
│   ├── aulas_estados.html      # Estados de aula por periodo
│   ├── equipamientos.html      # Catálogo de equipamientos
│   ├── asignaciones.html       # Listado de asignaciones
│   ├── asignacion_form.html    # Formulario de asignación
│   ├── calendario.html         # Calendario mensual interactivo
│   ├── conflictos.html         # Panel de conflictos horarios
│   ├── importar.html           # Upload de Excel
│   ├── importar_preview.html   # Preview de importación
│   └── reportes.html           # Gestión de reportes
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
| RF-17 | Sugerencia automática de aulas disponibles (AJAX) | (hecho) |
| RF-18 / RN-04 | Prioridad de Secretaría Académica (flag) | (hecho) |
| RF-19 / RN-08 | Aulas abribles (registro de adyacente) | (hecho) |
| RF-21 a RF-23 | Virtualización y reversión de clases | (hecho) |
| RF-25 a RF-27 | Calendario mensual interactivo (FullCalendar.js) | (hecho) |
| RF-28 | Exportación a CSV | (hecho) |
| RF-29 | Acceso diferenciado (pendiente auth) | (pendiente) |
| RNF-09 | Persistencia en SQLite | (hecho) |
| Importación Excel | Parser flexible para 3 formatos de Excel | (hecho) |
| Detección de conflictos | Panel con conflictos en horarios (visible sin filtro) | (hecho) |
| Dashboard con estadísticas | Incluye contador de conflictos encontrados | (hecho) |
| Materias virtuales | Sin aula física, con link manual de Zoom/Meet | (hecho) |
| Aulas de posgrado | Advertencia al asignar grado en aula de posgrado (RN-09) | (hecho) |
| Estados de aula | Vista de ocupación por periodo | (hecho) |
| Reportes Excel | Generación de reportes con hojas por cuatrimestre+locación | (hecho) |
| Colores por materia | Asignación automática de colores únicos en calendario | (hecho) |
| Validación equipamiento | Previene equipamiento duplicado en aulas | (hecho) |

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

## Datos de ejemplo
Al iniciar por primera vez, el sistema carga automáticamente:
- 3 locaciones: Anasagasti, Tacuarí, Escuelas
- Horarios Lunes-Viernes 08:00-22:00, Sábado 08:00-14:00
- 4 tipos de equipamiento base (Proyector, Computadoras, Aire acondicionado, Pizarrón)

Las aulas se cargan vía importación de Excel.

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
