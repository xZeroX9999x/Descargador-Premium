@echo off
REM setup.bat — Instalador rápido para Windows

echo ═══════════════════════════════════════════
echo   Descargador Premium — Instalación
echo ═══════════════════════════════════════════
echo.

REM Verificar Python
python --version >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo ❌ Python no encontrado. Descárgalo de https://python.org
    echo    Asegúrate de marcar "Add Python to PATH" durante la instalación.
    pause
    exit /b 1
)

for /f "tokens=*" %%i in ('python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"') do set PYVER=%%i
echo ✅ Python %PYVER% detectado

REM Crear entorno virtual
if not exist "venv" (
    echo 📦 Creando entorno virtual...
    python -m venv venv
) else (
    echo 📦 Entorno virtual ya existe
)

REM Activar entorno virtual
call venv\Scripts\activate.bat
echo ✅ Entorno virtual activado

REM Instalar dependencias
echo 📥 Instalando dependencias...
pip install --upgrade pip -q
pip install -r requirements.txt -q

echo.
echo ═══════════════════════════════════════════
echo   ✅ Instalación completada
echo ═══════════════════════════════════════════
echo.
echo Uso:
echo   venv\Scripts\activate
echo   python descargador_premium.py "https://uploaded.net/file/ID"
echo.
pause
