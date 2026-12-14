@echo off
echo [SGA] Generando ejecutable...
echo [SGA] UNRN - Sede Andina
echo [SGA] Autores: Ezequiel Sebastian Navone, Francisco Torletti y Gaston Catalan
echo.

if not exist venv\Scripts\python.exe (
    echo [ERROR] No se encontro el entorno virtual. Ejecuta primero:
    echo   python -m venv venv
    echo   venv\Scripts\activate
    echo   pip install -r requirements.txt
    pause
    exit /b 1
)

set PYTHON=venv\Scripts\python.exe

%PYTHON% -m pip show pyinstaller >nul 2>&1
if errorlevel 1 (
    echo [INFO] Instalando PyInstaller...
    %PYTHON% -m pip install pyinstaller
)

echo [INFO] Respaldando base de datos y reportes...
set BACKUP_DIR=%TEMP%\sga_backup_%RANDOM%
mkdir "%BACKUP_DIR%" >nul 2>&1
if exist dist\SGA\gestion_aulica.db (
    copy dist\SGA\gestion_aulica.db "%BACKUP_DIR%\" >nul
    echo [OK] Base de datos respaldada
)
if exist dist\SGA\reportes (
    xcopy /E /I /Q dist\SGA\reportes "%BACKUP_DIR%\reportes" >nul
    echo [OK] Reportes respaldados
)

echo [INFO] Limpiando builds anteriores...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

echo [INFO] Compilando con PyInstaller (onedir)...
%PYTHON% -m PyInstaller sga.spec --clean --noconfirm

if errorlevel 1 (
    echo.
    echo [ERROR] Fallo la compilacion.
    pause
    exit /b 1
)

echo [INFO] Restaurando base de datos y reportes...
if exist "%BACKUP_DIR%\gestion_aulica.db" (
    copy "%BACKUP_DIR%\gestion_aulica.db" dist\SGA\ >nul
    echo [OK] Base de datos restaurada
)
if exist "%BACKUP_DIR%\reportes" (
    xcopy /E /I /Q "%BACKUP_DIR%\reportes" dist\SGA\reportes >nul
    echo [OK] Reportes restaurados
)

echo [INFO] Limpiando archivos temporales...
if exist build rmdir /s /q build
rmdir /s /q "%BACKUP_DIR%" >nul 2>&1

echo.
echo [OK] Ejecutable generado en dist\SGA\
echo.
echo Contenido de la carpeta:
echo   dist\SGA\SGA.exe          - Ejecutable principal
echo   dist\SGA\_internal\       - Dependencias empaquetadas
echo.
echo Para distribuir: comprimir la carpeta "dist\SGA" completa.
echo.
pause
