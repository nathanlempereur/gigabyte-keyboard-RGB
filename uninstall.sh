#!/usr/bin/env bash
# Usage : bash uninstall.sh (supprime tout ce qui vient de l'application)
set -euo pipefail

APP="$HOME/.local/share/gigabyte-kbd-gui"
BIN="$HOME/.local/bin/gigabyte-kbd-gui"
DESKTOP="$HOME/.local/share/applications/gigabyte-kbd-gui.desktop"
AUTO="$HOME/.config/autostart/gigabyte-kbd-gui.desktop"
ICON="$HOME/.local/share/icons/hicolor/scalable/apps/gigabyte-kbd-gui.svg"
CONF="$HOME/.config/gigabyte-kbd-gui"
PATTERN='python3[0-9.]* .*(gigabyte-kbd-gui|gigabyte_kbd_gui\.py)'

log() { echo "[uninstall] $*"; }
die() { echo "[erreur] $*" >&2; exit 1; }

[[ $EUID -ne 0 ]] || die "À lancer sans sudo."

# SIGTERM : l'application restaure la couleur fixe avant de quitter
if pkill -u "$(id -u)" -f "$PATTERN" 2>/dev/null; then
  log "Application arrêtée."
  sleep 2
fi

rm -f "$BIN" "$DESKTOP" "$AUTO" "$ICON"
rm -rf "$APP" "$CONF"
[[ -n "${XDG_RUNTIME_DIR:-}" ]] && rm -f "$XDG_RUNTIME_DIR/gigabyte-kbd-gui.lock"
# Rafraîchit le menu d'applications de KDE
if command -v kbuildsycoca6 >/dev/null; then
  kbuildsycoca6 >/dev/null 2>&1 || true
fi
log "Application, lanceurs, démarrage automatique et réglages supprimés."
log "Le pilote gigabyte-kbd et ses fichiers ne sont pas touchés."
