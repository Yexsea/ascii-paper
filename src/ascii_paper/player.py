"""Truecolor ANSI terminal player with instant any-key exit for zsh startup."""

from __future__ import annotations

import os
import select
import shutil
import sys
import termios
import time
import tty
from pathlib import Path

import numpy as np

from .ascii_engine import frame_to_ansi
from .media import iter_frames


def _has_keypress(fd: int, wait_seconds: float) -> bool:
    """Wait up to wait_seconds for any readable byte on stdin without blocking."""
    timeout = max(0.0, wait_seconds)
    try:
        readable, _, _ = select.select([fd], [], [], timeout)
        if readable:
            # Drain buffered keypress bytes (including escape sequences like arrow keys)
            os.read(fd, 32)
            return True
    except (OSError, ValueError, InterruptedError):
        return False
    return False


def play_in_terminal(
    media_path: str | Path,
    fps: int = 15,
    loop: bool = True,
    timeout: float = 0.0,
    exit_on_any_key: bool = True,
    fullscreen: bool = False,
    bg_filter: str = "off",
    bg_threshold: int = 225,
    shimmer_fps: float = 15.0,
    intro_ramp: bool = False,
    intro_duration: float = 1.8,
) -> None:
    """Render and animate media as Truecolor shimmering ASCII inside the terminal."""
    path = Path(media_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Media file not found: {path}")

    is_tty_in = sys.stdin.isatty()
    is_tty_out = sys.stdout.isatty()
    old_termios = None
    stdin_fd = sys.stdin.fileno() if is_tty_in else -1

    if is_tty_in and exit_on_any_key:
        try:
            old_termios = termios.tcgetattr(stdin_fd)
            tty.setcbreak(stdin_fd)
        except termios.error:
            old_termios = None

    if is_tty_out:
        # Enter alternate screen buffer & hide cursor
        sys.stdout.write("\033[?1049h\033[?25l\033[2J\033[H")
        sys.stdout.flush()

    base_seed = int.from_bytes(os.urandom(4), "little")
    start_ts = time.monotonic()
    prev_size: tuple[int, int] | None = None

    try:
        for rgb_frame, frame_delay in iter_frames(path, target_fps=fps, max_width=320, loop=loop):
            now = time.monotonic()
            elapsed = now - start_ts
            if timeout > 0.0 and elapsed >= timeout:
                break

            tsize = shutil.get_terminal_size((100, 32))
            cols, rows = tsize.columns, tsize.lines
            render_rows = rows if fullscreen else max(10, rows - 1)

            if prev_size != (cols, rows):
                sys.stdout.write("\033[2J")
                prev_size = (cols, rows)

            step = int(elapsed * shimmer_fps) if shimmer_fps > 0.0 else 0
            frame_rng = np.random.default_rng(base_seed + step)

            eff_cols = cols
            eff_rows = render_rows
            if intro_ramp and intro_duration > 0.0 and elapsed < intro_duration:
                t = max(0.0, min(1.0, elapsed / intro_duration))
                eased = t * t * (3.0 - 2.0 * t)
                lo_cols = max(20, cols // 5)
                lo_rows = max(10, render_rows // 5)
                eff_cols = int(round(lo_cols * ((cols / float(lo_cols)) ** eased)))
                eff_rows = int(round(lo_rows * ((render_rows / float(lo_rows)) ** eased)))
                sys.stdout.write("\033[2J")

            ansi = frame_to_ansi(
                rgb_frame,
                eff_cols,
                eff_rows,
                rng=frame_rng,
                bg_filter=bg_filter,
                bg_threshold=bg_threshold,
            )
            out_buf = "\033[H" + ansi
            if not fullscreen and exit_on_any_key:
                hint = " ascii-paper · devam etmek icin herhangi bir tusa bas "
                hint_x = max(1, (cols - len(hint)) // 2 + 1)
                out_buf += f"\033[{rows};{hint_x}H\033[2;37m{hint}\033[0m"

            sys.stdout.write(out_buf)
            sys.stdout.flush()

            frame_elapsed = time.monotonic() - now
            wait = max(0.005, frame_delay - frame_elapsed)
            if timeout > 0.0:
                remaining = timeout - (time.monotonic() - start_ts)
                if remaining <= 0:
                    break
                wait = min(wait, remaining)

            if is_tty_in and exit_on_any_key:
                if _has_keypress(stdin_fd, wait):
                    break
            else:
                time.sleep(wait)
    except KeyboardInterrupt:
        pass
    finally:
        if old_termios is not None:
            try:
                termios.tcsetattr(stdin_fd, termios.TCSADRAIN, old_termios)
            except termios.error:
                pass
        if is_tty_out:
            # Show cursor and cleanly leave alternate screen buffer
            sys.stdout.write("\033[0m\033[?25h\033[?1049l")
            sys.stdout.flush()
