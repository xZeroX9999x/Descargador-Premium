#!/usr/bin/env bash
# setup.sh — Instalador rápido para Linux/macOS

set -e

echo "═══════════════════════════════════════════"
echo "  Descargador Premium — Instalación"
echo "═══════════════════════════════════════════"
echo ""

# Verificar Python
if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3 no encontrado. Instálalo primero:"
    echo "   Ubuntu/Debian: sudo apt install python3 python3-pip python3-venv"
    echo "   macOS:         brew install python3"
    exit 1
fi

PYTHON_VERSION=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
echo "✅ Python $PYTHON_VERSION detectado"

# Crear entorno virtual
if [ ! -d "venv" ]; then
    echo "📦 Creando entorno virtual..."
    python3 -m venv venv
else
    echo "📦 Entorno virtual ya existe"
fi

# Activar entorno virtual
source venv/bin/activate
echo "✅ Entorno virtual activado"

# Instalar dependencias
echo "📥 Instalando dependencias..."
pip install --upgrade pip -q
pip install -r requirements.txt -q

echo ""
echo "═══════════════════════════════════════════"
echo "  ✅ Instalación completada"
echo "═══════════════════════════════════════════"
echo ""
echo "Uso:"
echo "  source venv/bin/activate"
echo "  python descargador_premium.py \"https://uploaded.net/file/ID\""
echo ""
