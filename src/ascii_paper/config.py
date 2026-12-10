"""Configuration, paths, presets, and font discovery for ascii-paper."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

APP_NAME = "ascii-paper"

SUPPORTED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
SUPPORTED_VIDEO_EXTS = {".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v", ".gif"}
SUPPORTED_MEDIA_EXTS = SUPPORTED_IMAGE_EXTS | SUPPORTED_VIDEO_EXTS


def get_config_dir() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / APP_NAME


def get_cache_dir() -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    return base / APP_NAME


def get_config_path() -> Path:
    return get_config_dir() / "config.json"


def get_presets_dirs() -> list[Path]:
    """Return candidate directories containing bundled and user presets."""
    candidates: list[Path] = []
    # User custom presets
    candidates.append(get_config_dir() / "presets")
    # Source tree presets (editable / development checkout)
    pkg_root = Path(__file__).resolve().parents[2]
    candidates.append(pkg_root / "assets" / "presets")
    # Debian / system-wide installed presets
    candidates.append(Path("/usr/share/ascii-paper/presets"))
    candidates.append(Path("/usr/local/share/ascii-paper/presets"))

    seen: set[Path] = set()
    existing: list[Path] = []
    for path in candidates:
        resolved = path.resolve() if path.exists() else path
        if path.exists() and path.is_dir() and resolved not in seen:
            seen.add(resolved)
            existing.append(path)
    return existing


def list_presets() -> list[Path]:
    """List all available preset media files."""
    found: list[Path] = []
    seen_names: set[str] = set()
    for directory in get_presets_dirs():
        for entry in sorted(directory.iterdir()):
            if (
                entry.is_file()
                and entry.suffix.lower() in SUPPORTED_MEDIA_EXTS
                and entry.name not in seen_names
            ):
                seen_names.add(entry.name)
                found.append(entry)
    return found


def get_default_preset_path() -> str:
    """Return preferred bundled animated preset path if present."""
    presets = list_presets()
    # Prefer animated gif preset first
    for p in presets:
        if p.suffix.lower() == ".gif":
            return str(p)
    if presets:
        return str(presets[0])
    return ""


def find_monospace_font(configured: str = "auto") -> str | None:
    """Resolve a crisp monospace TTF/OTF font for PIL ASCII rendering."""
    if configured and configured != "auto":
        p = Path(configured).expanduser()
        if p.is_file():
            return str(p)

    preferred_patterns = [
        "JetBrainsMono Nerd Font Mono:style=Regular",
        "JetBrainsMono Nerd Font:style=Regular",
        "Iosevka Nerd Font:style=Regular",
        "DejaVu Sans Mono:style=Book",
        "Liberation Mono:style=Regular",
        "monospace",
    ]
    if shutil.which("fc-match"):
        for pattern in preferred_patterns:
            try:
                res = subprocess.run(
                    ["fc-match", "-f", "%{file}\n", pattern],
                    capture_output=True,
                    text=True,
                    timeout=3,
                    check=False,
                )
                font_file = res.stdout.strip().splitlines()[0] if res.stdout.strip() else ""
                if font_file and Path(font_file).is_file():
                    return font_file
            except Exception:
                continue

    fallback_paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
        "/usr/share/fonts/truetype/freefont/FreeMono.ttf",
    ]
    for path in fallback_paths:
        if Path(path).is_file():
            return path
    return None


def parse_hex_color(hex_str: str, fallback: tuple[int, int, int] = (11, 12, 16)) -> tuple[int, int, int]:
    """Parse '#RRGGBB' into an (R, G, B) integer tuple."""
    raw = (hex_str or "").strip().lstrip("#")
    if len(raw) == 6:
        try:
            return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)
        except ValueError:
            pass
    return fallback


@dataclass
class AppConfig:
    """Persistent user configuration for ascii-paper."""

    wallpaper_media: str = ""
    wallpaper_mode: str = "mpv"  # "mpv" (cached) or "live" (xwinwrap + terminal)
    wallpaper_fps: int = 15
    shimmer_fps: float = 15.0  # 0.0 = static chars, >0 = char refresh Hz
    wallpaper_cols: int = 320
    wallpaper_resolution: str = "auto"  # "auto" or "WxH", e.g. "1920x1080"
    wallpaper_mute: bool = True
    wallpaper_autostart: bool = False
    boot_intro: bool = True  # Ramp columns low -> high on wallpaper startup / boot
    intro_duration: float = 1.8  # Seconds for low -> high column ramp (0.5..6.0)
    bg_filter: str = "off"  # "off", "white", "auto"
    bg_threshold: int = 225  # 160..250 for "white" mode
    bg_color: str = "#0b0c10"  # "#0b0c10" or "#000000"
    encoder: str = "auto"  # "auto", "nvenc", "vaapi", "qsv", "cpu"
    startup_enabled: bool = False
    startup_media: str = ""
    startup_timeout: float = 0.0  # 0.0 = play until any keypress
    startup_fps: int = 15
    font_path: str = "auto"
    live_terminal: str = "auto"  # "auto", "alacritty", "kitty"

    def normalized(self) -> "AppConfig":
        default_preset = get_default_preset_path()
        if not self.wallpaper_media and default_preset:
            self.wallpaper_media = default_preset
        if not self.startup_media:
            self.startup_media = self.wallpaper_media or default_preset
        if self.wallpaper_mode not in ("mpv", "live"):
            self.wallpaper_mode = "mpv"
        if self.bg_filter not in ("off", "white", "auto"):
            self.bg_filter = "off"
        if self.encoder not in ("auto", "nvenc", "vaapi", "qsv", "cpu"):
            self.encoder = "auto"
        self.bg_threshold = max(160, min(250, int(self.bg_threshold)))
        r, g, b = parse_hex_color(self.bg_color)
        self.bg_color = f"#{r:02x}{g:02x}{b:02x}"
        self.wallpaper_fps = max(5, min(30, int(self.wallpaper_fps)))
        self.shimmer_fps = round(max(0.0, min(30.0, float(self.shimmer_fps))), 2)
        self.startup_fps = max(5, min(30, int(self.startup_fps)))
        self.wallpaper_cols = max(40, min(480, int(self.wallpaper_cols)))
        self.intro_duration = round(max(0.5, min(6.0, float(self.intro_duration))), 2)
        self.startup_timeout = max(0.0, float(self.startup_timeout))
        return self

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AppConfig":
        valid_fields = {f for f in cls.__dataclass_fields__}
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered).normalized()


def load_config(config_path: Path | None = None) -> AppConfig:
    path = config_path or get_config_path()
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return AppConfig.from_dict(data)
        except Exception:
            pass
    return AppConfig().normalized()


def save_config(config: AppConfig, config_path: Path | None = None) -> Path:
    path = config_path or get_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    config.normalized()
    path.write_text(
        json.dumps(config.to_dict(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return path
