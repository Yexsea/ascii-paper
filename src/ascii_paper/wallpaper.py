"""Desktop live/static wallpaper management for Linux Mint (Cinnamon / X11)."""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import AppConfig, get_cache_dir
from .media import probe_media
from .renderer import (
    ProgressCallback,
    parse_resolution,
    render_ascii_intro_video,
    render_ascii_png,
    render_ascii_video,
)

PID_FILE_NAME = "wallpaper.pid"
STATE_FILE_NAME = "wallpaper_state.json"
AUTOSTART_FILE_NAME = "ascii-paper.desktop"


@dataclass
class WallpaperStatus:
    running: bool
    pid: int | None = None
    mode: str | None = None
    media: str | None = None
    rendered_file: str | None = None


def _pid_file(cache_dir: Path | None = None) -> Path:
    return (cache_dir or get_cache_dir()) / PID_FILE_NAME


def _state_file(cache_dir: Path | None = None) -> Path:
    return (cache_dir or get_cache_dir()) / STATE_FILE_NAME


def _autostart_file(config_home: Path | None = None) -> Path:
    base = config_home or Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "autostart" / AUTOSTART_FILE_NAME


def detect_screen_resolution(fallback: str = "1920x1080") -> tuple[int, int]:
    """Detect primary display resolution via xrandr on X11."""
    xrandr = shutil.which("xrandr")
    if xrandr and os.environ.get("DISPLAY"):
        try:
            res = subprocess.run(
                [xrandr, "--current"],
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
            if res.returncode == 0:
                for line in res.stdout.splitlines():
                    if "*" in line:
                        match = re.search(r"(\d{3,5})x(\d{3,5})", line)
                        if match:
                            w, h = int(match.group(1)), int(match.group(2))
                            return w - (w % 2), h - (h % 2)
        except Exception:
            pass
    return parse_resolution(fallback)


def resolve_resolution(configured: str) -> tuple[int, int]:
    if not configured or configured == "auto":
        return detect_screen_resolution()
    return parse_resolution(configured)


def _is_pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def get_wallpaper_status(cache_dir: Path | None = None) -> WallpaperStatus:
    pid_path = _pid_file(cache_dir)
    state_path = _state_file(cache_dir)

    if not pid_path.is_file():
        return WallpaperStatus(running=False)

    try:
        pid = int(pid_path.read_text(encoding="utf-8").strip())
    except (ValueError, OSError):
        return WallpaperStatus(running=False)

    if not _is_pid_alive(pid):
        pid_path.unlink(missing_ok=True)
        return WallpaperStatus(running=False)

    state: dict[str, Any] = {}
    if state_path.is_file():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except Exception:
            state = {}

    return WallpaperStatus(
        running=True,
        pid=pid,
        mode=state.get("mode"),
        media=state.get("media"),
        rendered_file=state.get("rendered_file"),
    )


def stop_wallpaper(cache_dir: Path | None = None) -> bool:
    """Stop any running ascii-paper xwinwrap wallpaper process group."""
    pid_path = _pid_file(cache_dir)
    state_path = _state_file(cache_dir)
    stopped = False

    if pid_path.is_file():
        try:
            pid = int(pid_path.read_text(encoding="utf-8").strip())
            if _is_pid_alive(pid):
                try:
                    os.killpg(pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                except PermissionError:
                    os.kill(pid, signal.SIGTERM)

                deadline = time.monotonic() + 1.5
                while time.monotonic() < deadline and _is_pid_alive(pid):
                    time.sleep(0.05)

                if _is_pid_alive(pid):
                    try:
                        os.killpg(pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                stopped = True
        except (ValueError, OSError):
            pass
        finally:
            pid_path.unlink(missing_ok=True)

    state_path.unlink(missing_ok=True)
    return stopped


def _find_live_terminal(preferred: str = "auto") -> tuple[str, str] | None:
    """Locate a lightweight X11 terminal suitable for xwinwrap --live embedding."""
    order = ["alacritty", "kitty"]
    if preferred in order:
        order = [preferred] + [t for t in order if t != preferred]
    for name in order:
        path = shutil.which(name)
        if path:
            return name, path
    return None


def _build_play_command(
    media: Path,
    fps: int,
    bg_filter: str = "off",
    bg_threshold: int = 225,
    shimmer_fps: float = 15.0,
    boot_intro: bool = False,
    intro_duration: float = 1.8,
) -> list[str]:
    cli_bin = shutil.which("ascii-paper")
    base = [cli_bin] if cli_bin else [sys.executable, "-m", "ascii_paper"]
    cmd = [
        *base,
        "play",
        "--loop",
        "--fullscreen",
        "--fps",
        str(fps),
        "--shimmer-fps",
        str(shimmer_fps),
        "--bg-filter",
        bg_filter,
        "--bg-threshold",
        str(bg_threshold),
    ]
    if boot_intro:
        cmd.extend(["--intro", "--intro-duration", str(intro_duration)])
    cmd.append(str(media))
    return cmd


def _find_desktop_icon_window() -> str | None:
    """Locate the real mapped desktop icon window (hex XID) for Cinnamon/XFCE/MATE."""
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    if "cinnamon" in desktop:
        targets = ("nemo-desktop",)
    elif "xfce" in desktop:
        targets = ("xfdesktop",)
    elif "mate" in desktop:
        targets = ("caja",)
    else:
        targets = ("nemo-desktop", "xfdesktop", "caja")

    # Prefer wmctrl -lx because it lists only real managed windows (skips 1x1 hidden helpers)
    wmctrl = shutil.which("wmctrl")
    if wmctrl:
        try:
            res = subprocess.run([wmctrl, "-lx"], capture_output=True, text=True, timeout=2, check=False)
            if res.returncode == 0:
                for line in res.stdout.splitlines():
                    parts = line.split(None, 3)
                    if len(parts) >= 3:
                        wid, wm_class = parts[0], parts[2].lower()
                        if any(t in wm_class for t in targets):
                            return wid
        except Exception:
            pass

    xdotool = shutil.which("xdotool")
    if xdotool:
        for cls_name in targets:
            try:
                res = subprocess.run(
                    [xdotool, "search", "--onlyvisible", "--class", cls_name],
                    capture_output=True,
                    text=True,
                    timeout=2,
                    check=False,
                )
                if res.returncode == 0:
                    wids = [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]
                    if wids:
                        return wids[0]
            except Exception:
                pass
    return None


def _restore_desktop_icons(xwinwrap_pid: int) -> None:
    """Keep desktop icons visible above xwinwrap on Cinnamon / XFCE / MATE.

    Cinnamon's Muffin compositor stacks newly mapped _NET_WM_WINDOW_TYPE_DESKTOP
    windows (xwinwrap) above nemo-desktop and ignores raw XLowerWindow.
    Sending an EWMH activation to the real desktop window (via wmctrl/xdotool)
    restacks nemo-desktop immediately above xwinwrap, after which we restore
    focus back to the user's previously active window.
    """
    _ = xwinwrap_pid
    if not os.environ.get("DISPLAY"):
        return

    wmctrl = shutil.which("wmctrl")
    xdotool = shutil.which("xdotool")
    if not wmctrl and not xdotool:
        return

    desktop_wid = _find_desktop_icon_window()
    if not desktop_wid:
        return

    prev_active: str | None = None
    if xdotool:
        try:
            res = subprocess.run(
                [xdotool, "getactivewindow"],
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
            )
            if res.returncode == 0 and res.stdout.strip():
                prev_active = res.stdout.strip()
        except Exception:
            pass

    try:
        if wmctrl:
            subprocess.run([wmctrl, "-i", "-a", desktop_wid], capture_output=True, timeout=2, check=False)
        elif xdotool:
            subprocess.run([xdotool, "windowactivate", desktop_wid], capture_output=True, timeout=2, check=False)
    except Exception:
        return

    if prev_active and xdotool:
        time.sleep(0.12)
        try:
            subprocess.run([xdotool, "windowactivate", prev_active], capture_output=True, timeout=2, check=False)
        except Exception:
            pass


def start_wallpaper(
    config: AppConfig,
    media_override: str | None = None,
    live_override: bool | None = None,
    fps_override: int | None = None,
    cols_override: int | None = None,
    bg_filter_override: str | None = None,
    shimmer_fps_override: float | None = None,
    intro_override: bool | None = None,
    progress_cb: ProgressCallback | None = None,
    cache_dir: Path | None = None,
) -> WallpaperStatus:
    """Start the animated ASCII desktop wallpaper via xwinwrap."""
    media_str = media_override or config.wallpaper_media
    if not media_str:
        raise ValueError("No wallpaper media configured. Select an image, GIF, or video first.")
    media_path = Path(media_str).expanduser().resolve()
    if not media_path.is_file():
        raise FileNotFoundError(f"Wallpaper media not found: {media_path}")

    xwinwrap = shutil.which("xwinwrap")
    if not xwinwrap:
        raise RuntimeError(
            "xwinwrap is not installed. Run 'scripts/install-xwinwrap.sh' or use "
            "'ascii-paper wallpaper static' for a static Cinnamon wallpaper."
        )

    use_live = (config.wallpaper_mode == "live") if live_override is None else live_override
    fps = fps_override or config.wallpaper_fps
    cols = cols_override or config.wallpaper_cols
    bg_filter = bg_filter_override or config.bg_filter
    shimmer_fps = config.shimmer_fps if shimmer_fps_override is None else shimmer_fps_override
    use_intro = config.boot_intro if intro_override is None else intro_override
    bg_color = config.bg_color
    out_cache = cache_dir or get_cache_dir()
    out_cache.mkdir(parents=True, exist_ok=True)

    rendered_file: str | None = None
    if use_live:
        term = _find_live_terminal(config.live_terminal)
        if not term:
            raise RuntimeError("Live mode requires 'alacritty' or 'kitty' installed.")
        term_name, term_bin = term
        play_cmd = _build_play_command(
            media_path,
            fps=fps,
            bg_filter=bg_filter,
            bg_threshold=config.bg_threshold,
            shimmer_fps=shimmer_fps,
            boot_intro=use_intro,
            intro_duration=config.intro_duration,
        )

        if term_name == "alacritty":
            inner_cmd = [
                term_bin,
                "--embed",
                "WID",
                "-o",
                'window.decorations="None"',
                "-o",
                "window.padding.x=0",
                "-o",
                "window.padding.y=0",
                "-o",
                "font.size=7.0",
                "-o",
                f'colors.primary.background="{bg_color}"',
                "-e",
                *play_cmd,
            ]
        else:
            inner_cmd = [
                term_bin,
                "--override",
                "font_size=7.0",
                "--override",
                "window_padding_width=0",
                "--override",
                f"background={bg_color}",
                *play_cmd,
            ]
        mode_name = "live"
    else:
        mpv = shutil.which("mpv")
        if not mpv:
            raise RuntimeError("mpv is required for cached animated wallpaper mode.")
        w, h = resolve_resolution(config.wallpaper_resolution)
        mp4_path = render_ascii_video(
            media_path=media_path,
            width=w,
            height=h,
            cols=cols,
            fps=fps,
            font_path=config.font_path,
            cache_dir=out_cache,
            bg_filter=bg_filter,
            bg_threshold=config.bg_threshold,
            bg_color=bg_color,
            encoder=config.encoder,
            shimmer_fps=shimmer_fps,
            progress_cb=progress_cb,
        )
        rendered_file = str(mp4_path)
        intro_mp4: Path | None = None
        if use_intro and cols > 48:
            intro_mp4 = render_ascii_intro_video(
                media_path=media_path,
                width=w,
                height=h,
                target_cols=cols,
                fps=fps,
                duration=config.intro_duration,
                font_path=config.font_path,
                cache_dir=out_cache,
                bg_filter=bg_filter,
                bg_threshold=config.bg_threshold,
                bg_color=bg_color,
                encoder=config.encoder,
                shimmer_fps=shimmer_fps,
            )

        inner_cmd = [
            mpv,
            "-wid",
            "WID",
            "--no-config",
            "--load-scripts=no",
            "--osc=no",
            "--osd-level=0",
            "--no-osd-bar",
            "--no-border",
            "--no-terminal",
            "--no-input-default-bindings",
            "--input-vo-keyboard=no",
            "--input-cursor=no",
            "--cursor-autohide=always",
            "--hwdec=auto-safe",
            "--msg-level=all=error",
            "--panscan=1.0",
            f"--background={bg_color}",
        ]
        if config.wallpaper_mute:
            inner_cmd.append("--no-audio")

        if intro_mp4 is not None:
            # Play intro low->high ramp once, then continue seamlessly from intro_end
            # without jumping back to 0:00, and loop full-res wallpaper forever.
            main_dur = probe_media(mp4_path).duration
            intro_dur = probe_media(intro_mp4).duration or config.intro_duration
            inner_cmd.append("--prefetch-playlist=yes")
            inner_cmd.extend(["--{", "--loop-file=no", str(intro_mp4), "--}"])
            if main_dur > intro_dur + 0.35:
                inner_cmd.extend(
                    [
                        "--{",
                        f"--start={intro_dur:.3f}",
                        "--hr-seek=yes",
                        "--loop-file=no",
                        str(mp4_path),
                        "--}",
                    ]
                )
            inner_cmd.extend(["--{", "--start=0", "--loop-file=inf", str(mp4_path), "--}"])
        else:
            inner_cmd.extend(["--loop=inf", str(mp4_path)])
        mode_name = "mpv"

    stop_wallpaper(cache_dir=out_cache)

    cmd = [
        xwinwrap,
        "-fs",
        "-fdt",
        "-ni",
        "-b",
        "-nf",
        "-un",
        "-s",
        "-st",
        "-sp",
        "-o",
        "1.0",
        "--",
        *inner_cmd,
    ]

    log_file = out_cache / "wallpaper.log"
    with log_file.open("wb") as log_out:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=log_out,
            stderr=log_out,
            start_new_session=True,
        )

    # Briefly verify xwinwrap & child player did not exit immediately on startup
    time.sleep(0.35)
    if proc.poll() is not None:
        err_detail = ""
        if log_file.is_file():
            err_detail = log_file.read_text(encoding="utf-8", errors="replace").strip()
        raise RuntimeError(
            f"Wallpaper process exited immediately (code {proc.returncode})"
            + (f": {err_detail}" if err_detail else "")
        )

    # Restore desktop icon layer above xwinwrap (twice to catch late-mapping mpv/alacritty)
    _restore_desktop_icons(proc.pid)
    time.sleep(0.55)
    _restore_desktop_icons(proc.pid)

    _pid_file(out_cache).write_text(f"{proc.pid}\n", encoding="utf-8")
    _state_file(out_cache).write_text(
        json.dumps(
            {
                "pid": proc.pid,
                "mode": mode_name,
                "media": str(media_path),
                "rendered_file": rendered_file,
                "started_at": time.time(),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    return WallpaperStatus(
        running=True,
        pid=proc.pid,
        mode=mode_name,
        media=str(media_path),
        rendered_file=rendered_file,
    )


def set_static_wallpaper(
    config: AppConfig,
    media_override: str | None = None,
    cols_override: int | None = None,
    bg_filter_override: str | None = None,
    cache_dir: Path | None = None,
) -> Path:
    """Render a crisp ASCII PNG and set it as the Cinnamon desktop background."""
    media_str = media_override or config.wallpaper_media
    if not media_str:
        raise ValueError("No media selected for static ASCII wallpaper.")
    media_path = Path(media_str).expanduser().resolve()
    if not media_path.is_file():
        raise FileNotFoundError(f"Media file not found: {media_path}")

    out_cache = cache_dir or get_cache_dir()
    w, h = resolve_resolution(config.wallpaper_resolution)
    png_out = out_cache / "static_ascii_wallpaper.png"
    render_ascii_png(
        media_path=media_path,
        output_path=png_out,
        width=w,
        height=h,
        cols=cols_override or config.wallpaper_cols,
        font_path=config.font_path,
        bg_filter=bg_filter_override or config.bg_filter,
        bg_threshold=config.bg_threshold,
        bg_color=config.bg_color,
    )

    stop_wallpaper(cache_dir=out_cache)

    gsettings = shutil.which("gsettings")
    if gsettings:
        uri = f"file://{png_out}"
        subprocess.run(
            [gsettings, "set", "org.cinnamon.desktop.background", "picture-uri", uri],
            check=False,
            capture_output=True,
        )
        subprocess.run(
            [gsettings, "set", "org.cinnamon.desktop.background", "picture-options", "zoom"],
            check=False,
            capture_output=True,
        )
    return png_out


def is_autostart_enabled(config_home: Path | None = None) -> bool:
    return _autostart_file(config_home).is_file()


def set_autostart(enabled: bool, config_home: Path | None = None) -> Path:
    """Install or remove the XDG autostart desktop entry for login launch."""
    desktop_path = _autostart_file(config_home)
    if not enabled:
        desktop_path.unlink(missing_ok=True)
        return desktop_path

    desktop_path.parent.mkdir(parents=True, exist_ok=True)
    exec_bin = shutil.which("ascii-paper") or f"{sys.executable} -m ascii_paper"
    content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=ascii-paper\n"
        "Comment=Animated Truecolor ASCII Desktop Wallpaper\n"
        f"Exec={exec_bin} wallpaper start --quiet\n"
        "Terminal=false\n"
        "X-GNOME-Autostart-enabled=true\n"
        "X-GNOME-Autostart-Delay=3\n"
    )
    desktop_path.write_text(content, encoding="utf-8")
    return desktop_path
