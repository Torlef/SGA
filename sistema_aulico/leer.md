# Sistema de Gestión Áulica
**UNRN · Sede Andina San Carlos de Bariloche · Ingeniería en Computación**  
Alumnos: Navone, Torletti, Catalan · Profesora: Britos · Materia: Ingeniería de Software

---

## Requisitos
- Python 3.10 o superior
- pip

---

## Instalación y ejecución

### 1. Crear entorno virtual (recomendado)
```bash
python -m venv venv

# Windows:
venv\Scripts\activate

# Linux/Mac:
source venv/bin/activate
```

### 2. Instalar dependencias
```bash
pip install -r requirements.txt
```

### 3. Ejecutar la aplicación
```bash
python app.py
```

### 4. Abrir en el navegador
```
http://127.0.0.1:5000
```

---

## Estructura del proyecto
```
sistema_aulico/
├── app.py                   # Punto de entrada Flask
├── requirements.txt         # Dependencias Python
├── gestion_aulica.db        # Base de datos SQLite (se crea sola)
├── models/
│   └── database.py          # Modelos SQLAlchemy (entidades del SRS)
├── routes/
│   └── rutas.py             # Rutas Flask (controladores)
├── services/
│   └── logica.py            # Lógica de negocio y reglas (RN-01 a RN-08)
└── templates/
    ├── base.html
    ├── index.html
    ├── locaciones.html
    ├── locacion_form.html
    ├── aulas.html
    ├── aula_form.html
    ├── equipamientos.html
    ├── asignaciones.html
    ├── asignacion_form.html
    └── ocupacion.html
```

---

## Funcionalidades implementadas

| RF / RN | Descripción | Estado |
|---------|-------------|--------|
| RF-01 a RF-05 | CRUD de Locaciones con horarios por día | ✅ |
| RF-06 a RF-10 | CRUD de Aulas con equipamiento y aulas abribles | ✅ |
| RF-11 a RF-13 | CRUD de Asignaciones | ✅ |
| RF-14 / RN-01 | Verificación de superposición horaria (bloquea) | ✅ |
| RF-14 / RN-02 | Verificación de horario de locación (bloquea) | ✅ |
| RF-15 / RN-03 | Advertencia de capacidad (no bloquea) | ✅ |
| RF-16 | Advertencia de equipamiento insuficiente | ✅ |
| RF-17 | Sugerencia automática de aulas disponibles | ✅ |
| RF-18 / RN-04 | Prioridad de Secretaría Académica (flag) | ✅ |
| RF-19 / RN-08 | Aulas abribles (registro de adyacente) | ✅ |
| RF-21 a RF-23 | Virtualización y reversión de clases | ✅ |
| RF-25 a RF-27 | Vista de ocupación con filtros | ✅ |
| RF-28 | Exportación a CSV | ✅ |
| RF-29 | Acceso diferenciado (pendiente auth) | 🔜 |
| RNF-09 | Persistencia en SQLite | ✅ |

---

## Datos de ejemplo
Al iniciar por primera vez, el sistema carga automáticamente:
- 3 locaciones: Anasagasti, Tacuarí, Escuelas
- Horarios Lunes-Viernes 08:00-22:00, Sábado 08:00-14:00
- 5 aulas con equipamiento
- 4 tipos de equipamiento base
