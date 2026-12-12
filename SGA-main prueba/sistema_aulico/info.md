# Instrucciones rapidas

## Opcion 1: Ejecutable
1. Ir a `dist/SGA/`
2. Doble-click en `SGA.exe` para ejecutar
3. El navegador se abre automaticamente en http://127.0.0.1:5000
4. Para ver logs: ejecutar desde terminal con `SGA.exe --debug`

No requiere Python ni dependencias instaladas.

**Contenido de la carpeta:**
- `SGA.exe` - Ejecutable principal
- `_internal/` - Dependencias empaquetadas

## Opcion 2: Desde codigo fuente
```bash
pip install -r requirements.txt
python app.py
```
Abrir http://127.0.0.1:5000 en el navegador.

## Generar ejecutable
Doble-click en `build.bat` o ejecutar desde terminal:
```bash
build.bat
```

El ejecutable se genera en `dist/SGA/`.
