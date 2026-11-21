@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creando entorno virtual .venv...
    py -3 -m venv .venv
    if errorlevel 1 (
        echo No se encontro Python 3 ni el launcher py.
        exit /b 1
    )
)

".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
".venv\Scripts\python.exe" -m pip install pyinstaller

if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"

".venv\Scripts\pyinstaller.exe" --noconfirm --clean --onefile --windowed --name "Grand-Militia" --add-data "assets;assets" main.py
if errorlevel 1 (
    echo Error al crear el ejecutable.
    exit /b 1
)

echo.
echo Compilacion finalizada. Comparte este unico archivo:
echo %~dp0dist\Grand-Militia.exe
echo El archivo incluye Python, Pygame y todos los recursos necesarios.
pause
