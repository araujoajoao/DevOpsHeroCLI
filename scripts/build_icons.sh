#!/usr/bin/env bash
# scripts/build_icons.sh - Gera TODOS os ícones do app a partir de uma arte-mestre universal
#
#   assets/icon-artwork.png ──render_app_icon.py──▶ assets/app-icon.png + assets/icon.svg (desktop)
#   (logo do README, sangria total)                  iOS AppIcon-1024.png, Expo icon.png,
#                                                    Android adaptive (fg/bg/monochrome),
#                                                    splash, emblema circular e favicon
#   assets/app-icon.png ─ sips + iconutil ─▶ assets/DevOpsHero.icns (macOS .app / .dmg)
#                       └ Pillow          ─▶ assets/DevOpsHero.ico  (Windows)
#
# Assim desktop, iOS, Android, instalador e README do GitHub mostram o mesmo ícone.
set -e

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )/.." >/dev/null 2>&1 && pwd )"
cd "$DIR"

PYTHON_EXEC="python3"
if [ -f "$DIR/.venv/bin/python" ]; then
    PYTHON_EXEC="$DIR/.venv/bin/python"
fi

MASTER_PNG="$DIR/assets/app-icon.png"
ICNS_OUTPUT="$DIR/assets/DevOpsHero.icns"
ICO_OUTPUT="$DIR/assets/DevOpsHero.ico"

echo -e "\033[1;34m⚡ [Icon Pipeline]\033[0m Renderizando ícones de todas as plataformas a partir de assets/icon-artwork.png..."
"$PYTHON_EXEC" "$DIR/scripts/render_app_icon.py"

TEMP_DIR=$(mktemp -d)
trap 'rm -rf "$TEMP_DIR"' EXIT
ICONSET_DIR="$TEMP_DIR/DevOpsHero.iconset"
mkdir -p "$ICONSET_DIR"

echo -e "\033[1;34m⚡ [Icon Pipeline]\033[0m Gerando as 10 resoluções do iconset..."
for spec in 16:icon_16x16 32:icon_16x16@2x 32:icon_32x32 64:icon_32x32@2x \
            128:icon_128x128 256:icon_128x128@2x 256:icon_256x256 512:icon_256x256@2x \
            512:icon_512x512 1024:icon_512x512@2x; do
    size="${spec%%:*}"
    name="${spec#*:}"
    sips -z "$size" "$size" "$MASTER_PNG" --out "$ICONSET_DIR/$name.png" >/dev/null
done

echo -e "\033[1;34m⚡ [Icon Pipeline]\033[0m Compilando assets/DevOpsHero.icns via iconutil..."
iconutil -c icns "$ICONSET_DIR" -o "$ICNS_OUTPUT"
echo -e "\033[1;32m✓\033[0m assets/DevOpsHero.icns gerado."

echo -e "\033[1;34m⚡ [Icon Pipeline]\033[0m Gerando assets/DevOpsHero.ico..."
"$PYTHON_EXEC" -c '
import sys
from PIL import Image
im = Image.open(sys.argv[1]).convert("RGBA")
im.save(sys.argv[2], format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
' "$MASTER_PNG" "$ICO_OUTPUT"
echo -e "\033[1;32m✓\033[0m assets/DevOpsHero.ico gerado."
echo -e "\033[1;32m🚀 [Icon Pipeline]\033[0m Ícones sincronizados em desktop, iOS e Android."
