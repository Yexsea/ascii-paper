# ascii-paper

**Animated Truecolor RGB ASCII desktop wallpapers, `zsh` startup animations, and an interactive terminal studio for Linux Mint (Cinnamon / X11).**

Built on a NumPy-accelerated shimmering `density_buckets` Truecolor engine inspired by `ASCII-Terminal`, `ascii-paper` turns any **GIF, MP4/WebM/MKV video, or PNG/JPG/WebP image** into:

1. **Animated Desktop Wallpaper (Low-CPU Cached `mpv` Mode — Default):** Pre-renders media into a crisp Truecolor ASCII `.mp4` using your system monospace font and **automatic cross-vendor GPU acceleration** (NVIDIA `h264_nvenc` → AMD/Intel `h264_vaapi` → Intel `h264_qsv` → multi-threaded CPU `libx264`), then plays it seamlessly on the X11 desktop via `xwinwrap + mpv` while keeping Cinnamon/XFCE/MATE desktop icons visible above the wallpaper.
2. **Character-Only Background Removal (`--bg-filter white|auto`):** Suppress white backgrounds or auto-detect & strip any solid border background color so only the character appears in ASCII on a clean dark canvas.
3. **Live Embedded Terminal Wallpaper (`--live`):** Embeds a borderless `alacritty` or `kitty` window directly into the desktop running the live Python ASCII engine.
4. **Static Cinnamon ASCII Wallpaper:** Renders a sharp 1080p ASCII PNG and applies it via `gsettings` (works even without `xwinwrap`).
5. **Animated Terminal Startup (`zsh` / `bash`):** Plays your chosen animated ASCII GIF/video whenever you open a new terminal and exits immediately on **any keypress** (or optional timeout) straight to your shell prompt.
6. **Interactive Terminal UI (`curses` TUI):** Full keyboard-driven dashboard with file browser, presets, background filter toggle, GPU encoder selector, FPS/column settings, render progress bar, live terminal preview, autostart toggle, and `doctor` diagnostics.
7. **Zero `pip` Runtime Dependencies — APT / `.deb` Ready:** Uses only standard Ubuntu/Mint `apt` packages (`python3`, `python3-pil`, `python3-numpy`, `ffmpeg`, `mpv`) and ships with an original copyright-free animated cyberpunk anime preset (`cyber_anime_girl.gif`).

---

## Installation

### Option 1: Install via APT Repository (Recommended — Auto-Updates!)

Once the GitHub Pages APT repository is published:

```bash
curl -fsSL https://yexsea.github.io/ascii-paper/pubkey.gpg | sudo gpg --dearmor -o /usr/share/keyrings/ascii-paper.gpg
echo "deb [arch=all signed-by=/usr/share/keyrings/ascii-paper.gpg] https://yexsea.github.io/ascii-paper stable main" | sudo tee /etc/apt/sources.list.d/ascii-paper.list
sudo apt update
sudo apt install ascii-paper
```

### Option 2: Install `.deb` Package Directly

Download the latest `.deb` from GitHub Releases (or build locally with `./packaging/build_deb.sh`):

```bash
sudo apt install ./dist/ascii-paper_*_all.deb
```

### Option 3: Run Directly from Source

```bash
PYTHONPATH=src python3 -m ascii_paper
```

### Optional Dependency for Animated Desktop Wallpapers (`xwinwrap`)

Ubuntu/Mint repositories do not bundle `xwinwrap` by default. Check your environment with:

```bash
ascii-paper doctor
```

If `xwinwrap` is missing on a fresh Linux Mint install, build it cleanly with the included helper:

```bash
./scripts/install-xwinwrap.sh
```

---

## Usage

### Interactive TUI (Recommended)

Simply launch `ascii-paper` in your terminal:

```bash
ascii-paper
```

From the TUI you can:
- Browse your disk or pick bundled anime presets (`Enter` / `p` / `t` for direct path entry)
- Start / stop the animated desktop wallpaper (`mpv` cached or `--live` terminal mode)
- Configure FPS, ASCII column density, resolution, and mute
- Enable/disable `~/.zshrc` animated startup and pick a separate startup GIF/video
- Preview media live inside your terminal
- Toggle desktop login autostart (`~/.config/autostart/ascii-paper.desktop`)

### CLI Commands

```bash
# Start animated desktop wallpaper (default: low-CPU cached mpv mode)
ascii-paper wallpaper start ~/Videolar/anime.gif
ascii-paper wallpaper start ~/Videolar/anime.mp4 --fps 20 --cols 180

# Character-only mode (hide white background or auto-strip any solid background color)
ascii-paper wallpaper start ~/Videolar/anime.gif --bg-filter white
ascii-paper wallpaper start ~/Videolar/anime.gif --bg-filter auto

# Start in live embedded terminal mode (xwinwrap + alacritty/kitty)
ascii-paper wallpaper start ~/Videolar/anime.gif --live

# Stop or check status
ascii-paper wallpaper status
ascii-paper wallpaper stop

# Set a static high-res ASCII PNG wallpaper on Cinnamon (no xwinwrap needed)
ascii-paper wallpaper static ~/Resimler/anime.png

# Play any image, GIF, or video right inside your terminal (press any key to exit)
ascii-paper play ~/Videolar/anime.gif

# Enable/disable animated terminal startup in ~/.zshrc
ascii-paper hook install
ascii-paper hook status
ascii-paper hook remove

# Enable/disable desktop login autostart
ascii-paper autostart enable
ascii-paper autostart disable

# Inspect config, bundled presets, cache, and dependencies
ascii-paper config show
ascii-paper config set startup_timeout 0
ascii-paper presets
ascii-paper cache clear
ascii-paper doctor
```

> **Tip:** To temporarily skip the startup animation for a single shell session, run `ASCII_PAPER_DISABLE=1 zsh`.

---

## Publishing Releases & Your APT Repository (Automated via GitHub Actions)

This repository includes `.github/workflows/release-apt.yml` to automatically run tests, build the `.deb`, create a GitHub Release, and publish a GPG-signed APT repository on GitHub Pages every time you push a version tag (`v*`):

1. **One-time GPG & Pages setup:**
   - Run `./scripts/setup-apt-gpg.sh` locally to create a dedicated APT signing key.
   - Add the generated base64 key in GitHub: **Settings → Secrets and variables → Actions → `GPG_PRIVATE_KEY`**.
   - In GitHub: **Settings → Pages → Build and deployment → Source → `GitHub Actions`**.
2. **Release any new version:**
   ```bash
   git tag v1.2.1
   git push origin v1.2.1
   ```
   Within ~1 minute, your `.deb` appears in **GitHub Releases** and your live signed APT repo is updated at `https://yexsea.github.io/ascii-paper`!

---

## Running Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

---

## License

MIT License — see [LICENSE](LICENSE). All bundled preset assets (`assets/presets/cyber_anime_girl.*`) are original and reproducible via `scripts/generate_presets.py`.
