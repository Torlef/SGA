# Pruebas E2E con Playwright

Esta carpeta contiene una prueba de navegador real para el flujo de
**evento de un solo día**.

## Requisitos

- Python del entorno virtual del SGA (`sistema_aulico/venv`).
- Un Python con Playwright instalado para ejecutar la prueba.
- Microsoft Edge instalado, o definir `PLAYWRIGHT_CHANNEL` con otro canal.

Instalación de Playwright:

```powershell
pip install playwright
```

La prueba usa el canal `msedge`, así que no necesita descargar Chromium.
Si se quiere usar Chromium, ejecutar `playwright install chromium` y
definir `PLAYWRIGHT_CHANNEL=chromium`.

## Ejecución

Desde `sistema_aulico`:

```powershell
python tests\e2e\probar_evento_playwright.py
```

El script:

1. levanta un servidor temporal con base de datos en un directorio temporal;
2. crea un período y un aula de prueba;
3. abre el SGA en el navegador;
4. carga un evento de un solo día;
5. verifica el listado, el calendario y el tooltip;
6. apaga el servidor.

Si el Python que ejecuta el script no es el del SGA, se puede indicar:

```powershell
$env:SGA_PYTHON = "C:\ruta\al\venv\Scripts\python.exe"
python tests\e2e\probar_evento_playwright.py
```

Las capturas y el log del servidor se guardan en `tests/e2e/artifacts/`,
que está excluido por `.gitignore`.
