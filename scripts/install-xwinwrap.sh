#!/usr/bin/env bash
# Helper script to build and install xwinwrap on Linux Mint / Ubuntu / Debian
# Required for animated desktop wallpaper playback on X11.
set -euo pipefail

if command -v xwinwrap >/dev/null 2>&1; then
    echo "xwinwrap is already installed at: $(command -v xwinwrap)"
    exit 0
fi

echo "Installing build dependencies for xwinwrap..."
sudo apt-get update
sudo apt-get install -y git build-essential libx11-dev libxext-dev libxrender-dev

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

echo "Cloning and building xwinwrap..."
git clone --depth 1 https://github.com/mmhobi7/xwinwrap.git "$TMP_DIR/xwinwrap"
make -C "$TMP_DIR/xwinwrap"
sudo make -C "$TMP_DIR/xwinwrap" install

echo "xwinwrap installed successfully at: $(command -v xwinwrap)"
