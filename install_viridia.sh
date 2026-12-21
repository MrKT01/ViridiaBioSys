#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
PROJECT="$HOME/Botanical_Intelligence"
SOURCE="$(cd "$(dirname "$0")" && pwd)"
STAMP="$(date +%Y%m%d_%H%M%S)"
BACKUP="$HOME/Viridia_backup_${STAMP}.tar.gz"

if [ ! -f "$SOURCE/main.py" ] || [ ! -f "$SOURCE/morphology.py" ] || [ ! -f "$SOURCE/viridia_api.py" ]; then
  echo "ERROR: ZIP incompleto. No se modificó el proyecto."
  exit 1
fi
if [ ! -d "$PROJECT" ] || [ ! -f "$PROJECT/main.py" ]; then
  echo "ERROR: No encuentro $PROJECT. Primero recupera tu proyecto original."
  exit 1
fi

echo "1/4 Creando respaldo completo..."
tar -czf "$BACKUP" -C "$PROJECT" --exclude='__pycache__' --exclude='*.pyc' .
echo "Respaldo: $BACKUP"

echo "2/4 Integrando ViridiaBioSys 6.0..."
# No se incluyen ni eliminan database/ ni backups/ del proyecto existente.
cp -a "$SOURCE/." "$PROJECT/"

echo "3/4 Comprobando dependencias..."
if ! python -c 'import PIL' >/dev/null 2>&1; then
  echo "Pillow no está instalado. Ejecuta: pkg install python-pillow -y"
  echo "Luego vuelve a ejecutar este instalador si la comprobación falló."
  exit 1
fi

cd "$PROJECT"
python -m py_compile main.py viridia_api.py morphology.py core.py memory.py resolver.py semillero.py
mkdir -p "$PREFIX/bin"
cat > "$PREFIX/bin/viridia" <<'LAUNCHER'
#!/data/data/com.termux/files/usr/bin/bash
cd "$HOME/Botanical_Intelligence"
exec python main.py "$@"
LAUNCHER
chmod +x "$PREFIX/bin/viridia"

echo "4/4 Instalación integrada y compilación correcta."
echo "Pruebas: cd ~/Botanical_Intelligence && python -m unittest discover -v"
echo "Iniciar: viridia   (o python ~/Botanical_Intelligence/main.py)"
echo "Abrir: http://127.0.0.1:8000"
echo "Respaldo: $BACKUP"
