#!/usr/bin/env bash
# Usage : bash install.sh (menu interactif)
set -euo pipefail

SRC="$(cd "$(dirname "$0")" && pwd)"
APP="$HOME/.local/share/gigabyte-kbd-gui"
BIN="$HOME/.local/bin/gigabyte-kbd-gui"
DESKTOP="$HOME/.local/share/applications/gigabyte-kbd-gui.desktop"
AUTO="$HOME/.config/autostart/gigabyte-kbd-gui.desktop"
ICON="$HOME/.local/share/icons/hicolor/scalable/apps/gigabyte-kbd-gui.svg"

log() { echo "[install] $*"; }
die() { echo "[erreur] $*" >&2; exit 1; }

echo "=== Clavier Gigabyte : installation ==="
echo "1) Installer"
echo "2) Installer avec démarrage automatique"
[[ -f "$AUTO" ]] && echo "3) Désactiver le démarrage automatique"
echo "0) Quitter"
read -rp "Ton choix : " choix

case "$choix" in
  1|2) ;;
  3) [[ -f "$AUTO" ]] || die "Choix invalide : 3"
     rm -f "$AUTO"; log "Démarrage automatique désactivé."; exit 0 ;;
  0) exit 0 ;;
  *) die "Choix invalide : $choix" ;;
esac

[[ $EUID -ne 0 ]] || die "À lancer sans sudo."
command -v python3 >/dev/null || die "python3 absent : sudo apt install python3"
python3 -c "import PyQt6.QtWidgets" 2>/dev/null \
  || die "PyQt6 absent : sudo apt install python3-pyqt6"
[[ -x /usr/local/bin/gigabyte-kbd ]] || die "/usr/local/bin/gigabyte-kbd introuvable."

mkdir -p "$APP" "$(dirname "$BIN")" "$(dirname "$DESKTOP")" "$(dirname "$ICON")"
install -m 755 "$SRC/gigabyte_kbd_gui.py" "$APP/"
install -m 644 "$SRC/lamparray.py" "$APP/"
install -m 644 "$SRC/icon.svg" "$ICON"
ln -sfn "$APP/gigabyte_kbd_gui.py" "$BIN"

desktop_entry() {
  cat <<ENTRY
[Desktop Entry]
Type=Application
Name=Clavier Gigabyte
Comment=Rétroéclairage du clavier
Exec="$BIN"$1
Icon=gigabyte-kbd-gui
Categories=Utility;Settings;
Terminal=false
ENTRY
}

desktop_entry "" > "$DESKTOP"
log "Application installée : $BIN"
if [[ "$choix" == 2 ]]; then
  mkdir -p "$(dirname "$AUTO")"
  desktop_entry " --tray" > "$AUTO"
  log "Démarrage automatique activé."
fi
