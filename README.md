<div align="center">

# `ascii-paper`

**Animated Truecolor RGB ASCII desktop wallpapers, `zsh`/`bash` startup animations, and an interactive terminal studio for Linux (Cinnamon / XFCE / MATE / X11).**

[![CI](https://github.com/Yexsea/ascii-paper/actions/workflows/ci.yml/badge.svg)](https://github.com/Yexsea/ascii-paper/actions/workflows/ci.yml)
[![Release & APT Repo](https://github.com/Yexsea/ascii-paper/actions/workflows/release-apt.yml/badge.svg)](https://github.com/Yexsea/ascii-paper/actions/workflows/release-apt.yml)
[![Latest Release](https://img.shields.io/github/v/release/Yexsea/ascii-paper?color=00e5ff)](https://github.com/Yexsea/ascii-paper/releases)
[![APT Repo](https://img.shields.io/badge/APT-yexsea.github.io%2Fascii--paper-ff55c4)](https://yexsea.github.io/ascii-paper/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

<br />

<img src="assets/demo.gif" alt="ascii-paper animated ASCII desktop wallpaper demo" width="840" />

*Live animated ASCII wallpaper rendered with `ascii-paper` (shimmering Truecolor density-bucket engine + JetBrainsMono Nerd Font + GPU-accelerated MP4 cache).*  
*(HD 720p clip also available at [`assets/demo.mp4`](assets/demo.mp4))*

</div>

---

## Highlights

- **Ultra-Low-CPU Animated Desktop Wallpapers (`mpv` Cached Mode — Default):** Pre-renders any **GIF, MP4/WebM/MKV/MOV video, or PNG/JPG/WebP image** into a crisp monospace-font ASCII `.mp4` once and plays it seamlessly on the X11 desktop via `xwinwrap + mpv --hwdec=auto-safe`.
- **Live Embedded Terminal Mode (`--live`):** Zero pre-render wait — embeds a borderless `alacritty` or `kitty` terminal directly into your desktop running the real-time shimmering ASCII engine.
- **Boot / Startup Resolution Ramp (`--intro`):** When Linux boots or your wallpaper launches, ASCII density smoothly sharpens from chunky retro blocks (`~32 cols`) up to full ultra-sharp detail (`320 cols`) before seamlessly entering the infinite wallpaper loop.
- **Character-Only Background Filter (`--bg-filter white | auto`):** Strip white backdrops (`white`) or auto-detect and strip any solid border color (`auto`) so **only the character** renders in ASCII over a clean dark canvas (`#0b0c10` or `#000000`).
- **Universal Cross-Vendor GPU Auto-Detection:** Automatically probes and uses the fastest hardware video encoder available on your machine:
  - **NVIDIA** (`h264_nvenc`) → **AMD / Intel VAAPI** (`h264_vaapi` via `/dev/dri/renderD*`) → **Intel QuickSync** (`h264_qsv`) → **Multi-threaded CPU** (`libx264`).
- **Desktop Icon Friendly:** Automatically restores your desktop icon layer (`nemo-desktop` on Cinnamon, `xfdesktop` on XFCE, `caja` on MATE) above `xwinwrap` so icons remain visible and clickable, with zero `mpv` OSD/playback bars.
- **Animated Terminal Startup (`zsh` / `bash`):** Plays your chosen animated ASCII GIF/video whenever a new terminal opens and exits cleanly on **any keypress** (or optional timeout) straight to your shell prompt.
- **Interactive Terminal UI (`curses` TUI):** Full keyboard-driven dashboard with built-in file browser, preset picker, background filter toggle, GPU encoder selector, live render progress bar, terminal preview, login autostart toggle, and system `doctor`.
- **O(1) Streaming RAM & Zero `pip` Dependencies:** Long videos stream frame-by-frame with constant low RAM (~80–120 MB) and rely exclusively on standard Ubuntu/Mint/Debian `apt` packages (`python3`, `python3-pil`, `python3-numpy`, `ffmpeg`, `mpv`).
- **Built-in Original Anime Preset:** Ships with an original, copyright-free animated cyberpunk anime preset (`cyber_anime_girl.gif`) so it works out of the box immediately after install.

---

## Installation

### Option 1: Official APT Repository (Recommended — Automatic `apt upgrade` Updates)

Works on **Linux Mint, Ubuntu, Debian**, and derivatives:

```bash
curl -fsSL https://yexsea.github.io/ascii-paper/pubkey.gpg | sudo gpg --dearmor -o /usr/share/keyrings/ascii-paper.gpg
echo "deb [arch=all signed-by=/usr/share/keyrings/ascii-paper.gpg] https://yexsea.github.io/ascii-paper stable main" | sudo tee /etc/apt/sources.list.d/ascii-paper.list
sudo apt update
sudo apt install ascii-paper
```

Future releases are delivered automatically whenever you run `sudo apt update && sudo apt upgrade`.

### Option 2: Direct `.deb` Download (GitHub Releases)

```bash
wget https://github.com/Yexsea/ascii-paper/releases/latest/download/ascii-paper_1.4.1_all.deb
sudo apt install ./ascii-paper_1.4.1_all.deb
```

### Option 3: Run or Build from Source

```bash
git clone https://github.com/Yexsea/ascii-paper.git
cd ascii-paper

# Run directly from source
PYTHONPATH=src python3 -m ascii_paper

# Or build your own .deb package
./packaging/build_deb.sh
sudo apt install ./dist/ascii-paper_*_all.deb
```

### Animated Desktop Dependency: `xwinwrap`

Default Ubuntu/Mint repositories do not bundle `xwinwrap`. Check your system status anytime with:

```bash
ascii-paper doctor
```

If `xwinwrap` is missing, install it in one step with the included helper script (or use `ascii-paper wallpaper static` for a static Cinnamon ASCII wallpaper without `xwinwrap`):

```bash
./scripts/install-xwinwrap.sh
```

> **Tip:** Installing `xdotool` (`sudo apt install xdotool`) is recommended so desktop icons automatically stay above the animated wallpaper on Cinnamon / XFCE / MATE.

---

## Usage

### Interactive TUI (Recommended)

Launch the interactive terminal studio:

```bash
ascii-paper
```

Inside the TUI you can:
- Browse folders for any `.mp4`, `.mkv`, `.webm`, `.gif`, `.png`, `.jpg`, `.webp` — or press `p` for built-in presets / `t` to paste a path directly
- Start / stop the animated desktop wallpaper (`mpv` low-CPU cached mode or `live` terminal mode)
- Toggle **Character-Only Background Filter** (`off` / `white` / `auto`) and **Background Color** (`#0b0c10` / `#000000`)
- Choose GPU encoder (`auto`, `nvenc`, `vaapi`, `qsv`, `cpu`), FPS, column density, and resolution
- Toggle **Terminal Startup Animation** (`~/.zshrc` / `~/.bashrc`), configure timeout (`0` = exit on any key), and preview live inside the terminal
- Toggle desktop **Login Autostart** (`~/.config/autostart/ascii-paper.desktop`)
- Clear render cache and run `doctor` diagnostics

### CLI Commands

| Command | Description |
| :--- | :--- |
| `ascii-paper` | Open the interactive `curses` TUI |
| `ascii-paper wallpaper start [MEDIA]` | Start animated desktop wallpaper (default: low-CPU cached `mpv`) |
| `ascii-paper wallpaper start [MEDIA] --live` | Start in live embedded terminal mode (`xwinwrap + alacritty/kitty`) |
| `ascii-paper wallpaper start [MEDIA] --bg-filter white` | Character-only mode — suppress white background |
| `ascii-paper wallpaper start [MEDIA] --bg-filter auto` | Character-only mode — auto-detect & strip solid border background |
| `ascii-paper wallpaper start [MEDIA] --shimmer-fps 3` | Control ASCII character refresh rate (`0` = static, `1–30` Hz, default `15`) |
| `ascii-paper wallpaper start [MEDIA] --intro / --no-intro` | Toggle low→high column sharpening intro animation on boot/start |
| `ascii-paper wallpaper stop` | Stop the active animated wallpaper cleanly |
| `ascii-paper wallpaper status` | Show running state, mode, PID, and active media |
| `ascii-paper wallpaper static [MEDIA]` | Render & set a static high-res ASCII PNG on Cinnamon (no `xwinwrap`) |
| `ascii-paper play [MEDIA] [--bg-filter white\|auto]` | Play any image/GIF/video as shimmering Truecolor ASCII in terminal |
| `ascii-paper hook install \| remove \| status` | Manage the `~/.zshrc` / `~/.bashrc` startup animation hook |
| `ascii-paper autostart enable \| disable \| status` | Manage XDG login autostart |
| `ascii-paper config show` / `config set <key> <val>` | View or update `~/.config/ascii-paper/config.json` |
| `ascii-paper presets` | List bundled and user presets |
| `ascii-paper cache clear` | Clear cached pre-rendered ASCII `.mp4` / `.png` files |
| `ascii-paper doctor` | Inspect Python, `ffmpeg`, GPU encoder, `mpv`, `xwinwrap`, `xdotool`, fonts |

> **Tip:** To temporarily skip the shell startup animation for a single terminal session, run `ASCII_PAPER_DISABLE=1 zsh`.

---

## Development & Tests

```bash
# Run the full unit & integration test suite (zero ResourceWarnings)
PYTHONPATH=src python3 -W error::ResourceWarning -m unittest discover -s tests -v

# Regenerate the original bundled cyberpunk anime presets
python3 scripts/generate_presets.py

# Build a clean Debian .deb package locally
./packaging/build_deb.sh
```

### Automated Releases & APT Repository

This repo ships with [`.github/workflows/ci.yml`](.github/workflows/ci.yml) and [`.github/workflows/release-apt.yml`](.github/workflows/release-apt.yml). Pushing any version tag (`git tag vX.Y.Z && git push origin vX.Y.Z`) automatically:
1. Runs the test suite on Ubuntu 24.04
2. Builds `ascii-paper_X.Y.Z_all.deb` and publishes a GitHub Release
3. Generates a GPG-signed APT repository (`Packages.gz`, `Release`, `InRelease`, `pubkey.gpg`) and deploys it to GitHub Pages

---

## License

MIT License — see [LICENSE](LICENSE).  
All bundled preset artwork (`assets/presets/cyber_anime_girl.*`) is original and reproducible via [`scripts/generate_presets.py`](scripts/generate_presets.py).
