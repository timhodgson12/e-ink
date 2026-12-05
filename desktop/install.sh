#!/bin/sh
# Installs the goalboard mirror for this user: the launcher (a copy, so the app
# menu entry does not depend on where this checkout lives), an icon and a
# .desktop entry. Re-run after changing goalboard_mirror.py. No root needed.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
bin="$HOME/.local/bin"
apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
icons="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"
mkdir -p "$bin" "$apps" "$icons"
install -m 755 "$here/goalboard_mirror.py" "$bin/goalboard-mirror"
install -m 644 "$here/goalboard-mirror.svg" "$icons/goalboard-mirror.svg"
sed "s|@BIN@|$bin/goalboard-mirror|" "$here/goalboard-mirror.desktop" > "$apps/goalboard-mirror.desktop"
chmod 644 "$apps/goalboard-mirror.desktop"
command -v update-desktop-database >/dev/null && update-desktop-database "$apps" || true
echo "installed:"
echo "  $bin/goalboard-mirror"
echo "  $apps/goalboard-mirror.desktop"
echo "  $icons/goalboard-mirror.svg"
