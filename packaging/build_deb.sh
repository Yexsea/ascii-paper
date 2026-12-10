#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PKG_NAME="ascii-paper"
VERSION="$(python3 -c "import re, pathlib; m=re.search(r'__version__\s*=\s*\"([^\"]+)\"', pathlib.Path('$ROOT_DIR/src/ascii_paper/__init__.py').read_text()); print(m.group(1))")"
ARCH="all"
STAGE_DIR="$ROOT_DIR/packaging/build/${PKG_NAME}_${VERSION}_${ARCH}"
DIST_DIR="$ROOT_DIR/dist"
DEB_OUT="$DIST_DIR/${PKG_NAME}_${VERSION}_${ARCH}.deb"

rm -rf "$STAGE_DIR"
mkdir -p \
  "$STAGE_DIR/DEBIAN" \
  "$STAGE_DIR/usr/bin" \
  "$STAGE_DIR/usr/lib/$PKG_NAME" \
  "$STAGE_DIR/usr/share/$PKG_NAME/presets" \
  "$STAGE_DIR/usr/share/doc/$PKG_NAME" \
  "$DIST_DIR"

# Copy Python package (excluding __pycache__)
cp -r "$ROOT_DIR/src/ascii_paper" "$STAGE_DIR/usr/lib/$PKG_NAME/"
find "$STAGE_DIR/usr/lib/$PKG_NAME" -name "__pycache__" -type d -exec rm -rf {} +

# Copy bundled original presets
cp -r "$ROOT_DIR/assets/presets/"* "$STAGE_DIR/usr/share/$PKG_NAME/presets/"

# Copy copyright & README
cp "$ROOT_DIR/LICENSE" "$STAGE_DIR/usr/share/doc/$PKG_NAME/copyright"
cp "$ROOT_DIR/README.md" "$STAGE_DIR/usr/share/doc/$PKG_NAME/README.md"

# Create /usr/bin/ascii-paper launcher
cat <<'EOF' > "$STAGE_DIR/usr/bin/ascii-paper"
#!/usr/bin/env python3
import sys
sys.path.insert(0, "/usr/lib/ascii-paper")
from ascii_paper.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
EOF
chmod 755 "$STAGE_DIR/usr/bin/ascii-paper"

# Installed size in KB
INSTALLED_SIZE="$(du -sk "$STAGE_DIR/usr" | awk '{print $1}')"

cat <<EOF > "$STAGE_DIR/DEBIAN/control"
Package: ${PKG_NAME}
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH}
Installed-Size: ${INSTALLED_SIZE}
Depends: python3 (>= 3.10), python3-pil, python3-numpy, ffmpeg, mpv
Recommends: wmctrl, xdotool, alacritty | kitty
Maintainer: Yexsea <yexsea@users.noreply.github.com>
Homepage: https://github.com/Yexsea/ascii-paper
Description: Animated Truecolor ASCII wallpaper & terminal startup studio
 ascii-paper turns GIFs, videos, and images into shimmering Truecolor RGB
 ASCII desktop wallpapers (via xwinwrap + mpv or live embedded terminal) and
 interactive zsh/bash terminal startup animations on Linux Mint / X11.
 Includes an interactive curses TUI and built-in cyberpunk anime presets.
EOF

cat <<'EOF' > "$STAGE_DIR/DEBIAN/postinst"
#!/bin/sh
set -e
if [ "$1" = "configure" ]; then
    echo ""
    echo "ascii-paper installed! Run 'ascii-paper' to open the interactive TUI,"
    echo "or run 'ascii-paper doctor' to check your environment (including xwinwrap)."
    echo ""
fi
exit 0
EOF
chmod 755 "$STAGE_DIR/DEBIAN/postinst"

cat <<'EOF' > "$STAGE_DIR/DEBIAN/prerm"
#!/bin/sh
set -e
# Best-effort stop if user removes package
if command -v ascii-paper >/dev/null 2>&1; then
    ascii-paper wallpaper stop >/dev/null 2>&1 || true
fi
exit 0
EOF
chmod 755 "$STAGE_DIR/DEBIAN/prerm"
find "$STAGE_DIR" -type d -exec chmod 0755 {} +
find "$STAGE_DIR/usr/lib" "$STAGE_DIR/usr/share" -type f -exec chmod 0644 {} +
chmod 0644 "$STAGE_DIR/DEBIAN/control"

dpkg-deb --build --root-owner-group "$STAGE_DIR" "$DEB_OUT"
echo "Built Debian package: $DEB_OUT"
