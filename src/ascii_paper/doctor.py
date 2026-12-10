"""Environment and dependency diagnostics for ascii-paper."""

from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass

from .config import find_monospace_font, list_presets
from .renderer import detect_video_encoder


@dataclass(frozen=True)
class CheckItem:
    name: str
    ok: bool
    detail: str
    required: bool = True


def run_diagnostics() -> list[CheckItem]:
    checks: list[CheckItem] = []

    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    checks.append(CheckItem("Python >= 3.10", sys.version_info >= (3, 10), py_ver, required=True))

    for mod_name in ("PIL", "numpy", "curses"):
        try:
            mod = __import__(mod_name)
            ver = getattr(mod, "__version__", "ok")
            checks.append(CheckItem(f"Python {mod_name}", True, str(ver), required=True))
        except ImportError:
            checks.append(CheckItem(f"Python {mod_name}", False, "missing", required=True))

    for binary, req in (
        ("ffmpeg", True),
        ("ffprobe", True),
        ("mpv", True),
        ("xwinwrap", False),
        ("gsettings", False),
    ):
        found = shutil.which(binary)
        detail = found if found else ("not found (needed for live desktop wallpaper)" if binary == "xwinwrap" else "not found")
        checks.append(CheckItem(binary, bool(found), detail, required=req))

    term_found = [t for t in ("alacritty", "kitty") if shutil.which(t)]
    checks.append(
        CheckItem(
            "Live Terminal (alacritty/kitty)",
            bool(term_found),
            ", ".join(term_found) if term_found else "not found (optional, only for --live mode)",
            required=False,
        )
    )

    font = find_monospace_font("auto")
    checks.append(CheckItem("Monospace Font", bool(font), font or "fallback bitmap font", required=False))

    enc_label, _, _ = detect_video_encoder()
    checks.append(CheckItem("Video Encoder (Auto GPU)", True, enc_label, required=False))

    xdotool = shutil.which("xdotool")
    checks.append(
        CheckItem(
            "Desktop Icons Helper (xdotool)",
            bool(xdotool),
            xdotool or "not found (install xdotool to keep Cinnamon/XFCE icons above wallpaper)",
            required=False,
        )
    )

    session = os.environ.get("XDG_SESSION_TYPE", "unknown")
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "unknown")
    checks.append(
        CheckItem(
            "Desktop Session",
            session.lower() == "x11",
            f"{desktop} ({session})",
            required=False,
        )
    )

    presets = list_presets()
    checks.append(
        CheckItem(
            "Bundled Presets",
            bool(presets),
            f"{len(presets)} found" if presets else "none found",
            required=False,
        )
    )
    return checks
