@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creando entorno virtual .venv...
    py -3 -m venv .venv
)

".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('PyInstaller') else 1)"
if errorlevel 1 (
    echo Instalando PyInstaller...
    ".venv\Scripts\python.exe" -m pip install pyinstaller
)

if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"

".venv\Scripts\pyinstaller.exe" --noconfirm --onedir --windowed --name "Grand-Militia" --add-data "assets;assets" main.py
if errorlevel 1 (
    echo Error al crear el ejecutable.
    exit /b 1
)

echo.
echo Compilacion finalizada. La carpeta lista para comprimir y compartir esta en:
echo %~dp0dist\Grand-Militia\
pause
