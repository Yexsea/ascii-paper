"""Universal GPU-accelerated, multi-threaded, bounded-RAM ASCII MP4 & PNG renderer."""

from __future__ import annotations

import glob
import hashlib
import os
import shutil
import subprocess
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image

from .ascii_engine import DEFAULT_BG_COLOR, GlyphAtlas
from .config import find_monospace_font, get_cache_dir, parse_hex_color
from .media import iter_frames, probe_media

ProgressCallback = Callable[[int, int], None]


def parse_resolution(res_str: str) -> tuple[int, int]:
    """Parse 'WxH' resolution string; defaults to 1920x1080 on invalid input."""
    if res_str and "x" in res_str.lower():
        parts = res_str.lower().split("x", 1)
        try:
            w = max(320, int(parts[0].strip()))
            h = max(240, int(parts[1].strip()))
            return w - (w % 2), h - (h % 2)
        except ValueError:
            pass
    return 1920, 1080


def _probe_encoder_cmd(ffmpeg: str, pre_args: tuple[str, ...], post_args: tuple[str, ...]) -> bool:
    """Test-encode 1 tiny synthetic frame to confirm hardware encoder works on this host."""
    cmd = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        *pre_args,
        "-f",
        "lavfi",
        "-i",
        "color=c=black:s=256x144:d=0.05:r=15",
        *post_args,
        "-f",
        "null",
        "-",
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, timeout=5, check=False)
        return res.returncode == 0
    except Exception:
        return False


def _encoder_candidates(preferred: str = "auto") -> list[tuple[str, str, tuple[str, ...], tuple[str, ...]]]:
    """Return ordered (id, human_label, pre_input_args, post_input_args) candidates."""
    nvenc = (
        "nvenc",
        "h264_nvenc (NVIDIA GPU)",
        (),
        (
            "-c:v",
            "h264_nvenc",
            "-preset",
            "p4",
            "-rc",
            "vbr",
            "-cq",
            "22",
            "-b:v",
            "0",
            "-pix_fmt",
            "yuv420p",
        ),
    )

    vaapi_list: list[tuple[str, str, tuple[str, ...], tuple[str, ...]]] = []
    for dev in sorted(glob.glob("/dev/dri/renderD*")):
        vaapi_list.append(
            (
                "vaapi",
                f"h264_vaapi (AMD/Intel GPU {Path(dev).name})",
                ("-vaapi_device", dev),
                (
                    "-vf",
                    "format=nv12,hwupload",
                    "-c:v",
                    "h264_vaapi",
                    "-qp",
                    "22",
                ),
            )
        )

    qsv = (
        "qsv",
        "h264_qsv (Intel QuickSync GPU)",
        (),
        (
            "-c:v",
            "h264_qsv",
            "-global_quality",
            "22",
            "-pix_fmt",
            "nv12",
        ),
    )

    cpu = (
        "cpu",
        "libx264 (CPU multi-threaded)",
        (),
        (
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            "21",
            "-preset",
            "veryfast",
        ),
    )

    all_cands = [nvenc, *vaapi_list, qsv, cpu]
    if preferred and preferred != "auto":
        prioritized = [c for c in all_cands if c[0] == preferred]
        rest = [c for c in all_cands if c[0] != preferred]
        return prioritized + rest
    return all_cands


@lru_cache(maxsize=8)
def detect_video_encoder(
    ffmpeg_bin: str | None = None,
    preferred: str = "auto",
) -> tuple[str, tuple[str, ...], tuple[str, ...]]:
    """Auto-detect the best working GPU/CPU H.264 encoder for the current Linux host.

    Universally probes:
      1. NVIDIA NVENC (h264_nvenc)
      2. AMD / Intel VAAPI (h264_vaapi across /dev/dri/renderD*)
      3. Intel QuickSync (h264_qsv)
      4. Multi-threaded CPU fallback (libx264)
    """
    ffmpeg = ffmpeg_bin or shutil.which("ffmpeg")
    cpu_fallback = (
        "libx264 (CPU multi-threaded)",
        (),
        ("-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "21", "-preset", "veryfast"),
    )
    if not ffmpeg:
        return cpu_fallback

    for cand_id, label, pre_args, post_args in _encoder_candidates(preferred):
        if cand_id == "cpu":
            return label, pre_args, post_args
        if _probe_encoder_cmd(ffmpeg, pre_args, post_args):
            return label, pre_args, post_args

    return cpu_fallback


def compute_cache_key(
    media_path: str | Path,
    width: int,
    height: int,
    cols: int,
    fps: int,
    font_path: str | None,
    fit_mode: str = "contain",
    bg_filter: str = "off",
    bg_threshold: int = 225,
    bg_color: str = "#0b0c10",
    shimmer_fps: float = 15.0,
) -> str:
    p = Path(media_path).expanduser().resolve()
    stat = p.stat()
    payload = (
        f"v4|{p}|{stat.st_size}|{stat.st_mtime_ns}|"
        f"{width}x{height}|cols={cols}|fps={fps}|shim={shimmer_fps:.2f}|"
        f"font={font_path or ''}|fit={fit_mode}|bgf={bg_filter}|bgt={bg_threshold}|bgc={bg_color}"
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:20]


def compute_shimmer_seed(base_seed: int, frame_idx: int, out_fps: float, shimmer_fps: float) -> int:
    """Compute per-frame RNG seed honoring the configured character refresh rate (Hz)."""
    if shimmer_fps <= 0.0:
        return base_seed
    step = int((frame_idx / float(max(1.0, out_fps))) * shimmer_fps)
    return base_seed + step


def compute_intro_column_steps(
    target_cols: int,
    num_frames: int,
    start_cols: int = 32,
    max_levels: int = 10,
) -> list[int]:
    """Generate a smooth exponential low->high ASCII column schedule for boot intro.

    Quantizes to at most `max_levels` distinct column widths so atlas building
    stays fast while delivering a crisp sci-fi de-pixelation ramp.
    """
    n = max(2, int(num_frames))
    lo = max(20, min(int(start_cols), int(target_cols)))
    hi = max(lo, int(target_cols))
    if lo == hi:
        return [hi] * n

    levels = max(2, min(int(max_levels), n))
    palette = [
        int(round(lo * ((hi / float(lo)) ** (k / float(levels - 1)))))
        for k in range(levels)
    ]
    palette[0] = lo
    palette[-1] = hi

    schedule: list[int] = []
    for i in range(n):
        t = i / float(n - 1)
        # Mild ease-in-out curve for snappy boot lock-on feel
        eased = t * t * (3.0 - 2.0 * t)
        idx = min(levels - 1, int(round(eased * (levels - 1))))
        schedule.append(palette[idx])
    return schedule


def render_ascii_intro_video(
    media_path: str | Path,
    width: int = 1920,
    height: int = 1080,
    target_cols: int = 320,
    fps: int = 15,
    duration: float = 1.8,
    font_path: str | None = None,
    cache_dir: Path | None = None,
    fit_mode: str = "contain",
    bg_filter: str = "off",
    bg_threshold: int = 225,
    bg_color: str = "#0b0c10",
    encoder: str = "auto",
    shimmer_fps: float = 15.0,
    force: bool = False,
) -> Path:
    """Render a short cached intro MP4 ramping ASCII columns from low -> target_cols."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required to render ASCII intro videos.")

    width = width - (width % 2)
    height = height - (height % 2)
    resolved_font = find_monospace_font(font_path or "auto")
    out_dir = cache_dir or get_cache_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    bg_rgb = parse_hex_color(bg_color, DEFAULT_BG_COLOR)
    dur = max(0.5, min(6.0, float(duration)))

    key = compute_cache_key(
        media_path,
        width,
        height,
        target_cols,
        fps,
        resolved_font,
        fit_mode=f"{fit_mode}|intro={dur:.2f}",
        bg_filter=bg_filter,
        bg_threshold=bg_threshold,
        bg_color=bg_color,
        shimmer_fps=shimmer_fps,
    )
    final_path = out_dir / f"{key}_intro.mp4"
    if final_path.is_file() and final_path.stat().st_size > 0 and not force:
        return final_path

    info = probe_media(media_path)
    if info.kind == "gif":
        out_fps = max(5, min(30, int(round(info.fps))))
    else:
        out_fps = max(5, min(30, int(fps)))
    num_frames = max(6, int(round(dur * out_fps)))
    start_cols = max(24, min(40, target_cols // 6))
    col_schedule = compute_intro_column_steps(target_cols, num_frames, start_cols=start_cols, max_levels=10)

    # Pre-build one lightweight GlyphAtlas per unique column level (<= 10)
    atlases: dict[int, GlyphAtlas] = {}
    for c in sorted(set(col_schedule)):
        atlases[c] = GlyphAtlas.build(
            out_w=width,
            out_h=height,
            cols=c,
            font_path=resolved_font,
            bg_color=bg_rgb,
        )

    _, pre_enc_args, post_enc_args = detect_video_encoder(ffmpeg, preferred=encoder)
    tmp_path = out_dir / f".{key}_intro.tmp.mp4"
    cmd = [
        ffmpeg,
        "-y",
        "-loglevel",
        "error",
        *pre_enc_args,
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{width}x{height}",
        "-r",
        str(out_fps),
        "-i",
        "-",
        *post_enc_args,
        "-movflags",
        "+faststart",
        str(tmp_path),
    ]

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    base_seed = int.from_bytes(os.urandom(4), "little")
    rendered_count = 0

    try:
        assert proc.stdin is not None
        frame_iter = iter_frames(
            info.path,
            target_fps=out_fps,
            max_width=max(320, target_cols * 2),
            static_seconds=dur,
            loop=True,
        )
        for frame_idx, step_cols in enumerate(col_schedule):
            rgb_frame, _ = next(frame_iter)
            seed = compute_shimmer_seed(base_seed, frame_idx, out_fps, shimmer_fps)
            rng = np.random.default_rng(seed)
            bitmap = atlases[step_cols].render_frame(
                rgb_frame,
                rng=rng,
                fit_mode=fit_mode,
                already_sized=False,
                bg_filter=bg_filter,
                bg_threshold=bg_threshold,
            )
            proc.stdin.write(bitmap.tobytes())
            rendered_count += 1

        proc.stdin.close()
        stderr_out = ""
        if proc.stderr:
            stderr_out = proc.stderr.read().decode("utf-8", errors="replace")
            proc.stderr.close()
        ret = proc.wait()
        if ret != 0 or rendered_count == 0:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise RuntimeError(f"ffmpeg intro render failed (code={ret}): {stderr_out.strip()}")

        tmp_path.replace(final_path)
        return final_path
    except Exception:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
        if proc.stderr and not proc.stderr.closed:
            proc.stderr.close()
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def render_ascii_video(
    media_path: str | Path,
    width: int = 1920,
    height: int = 1080,
    cols: int = 320,
    fps: int = 15,
    font_path: str | None = None,
    cache_dir: Path | None = None,
    fit_mode: str = "contain",
    bg_filter: str = "off",
    bg_threshold: int = 225,
    bg_color: str = "#0b0c10",
    encoder: str = "auto",
    shimmer_fps: float = 15.0,
    progress_cb: ProgressCallback | None = None,
    force: bool = False,
) -> Path:
    """Render any image, GIF, or video into a cached H.264 ASCII MP4 file.

    Uses bounded multi-threaded NumPy frame compositing (strictly O(1) RAM)
    piped directly into auto-detected GPU ffmpeg encoding (NVENC / VAAPI / QSV / CPU).
    """
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required to render ASCII wallpaper videos.")

    width = width - (width % 2)
    height = height - (height % 2)
    resolved_font = find_monospace_font(font_path or "auto")
    out_dir = cache_dir or get_cache_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    bg_rgb = parse_hex_color(bg_color, DEFAULT_BG_COLOR)

    key = compute_cache_key(
        media_path,
        width,
        height,
        cols,
        fps,
        resolved_font,
        fit_mode=fit_mode,
        bg_filter=bg_filter,
        bg_threshold=bg_threshold,
        bg_color=bg_color,
        shimmer_fps=shimmer_fps,
    )
    final_path = out_dir / f"{key}.mp4"
    if final_path.is_file() and final_path.stat().st_size > 0 and not force:
        return final_path

    info = probe_media(media_path)
    if info.kind == "image":
        estimated_total = max(1, int(round(2.5 * fps)))
        out_fps = fps
    elif info.kind == "gif":
        estimated_total = max(1, info.frame_count)
        out_fps = max(5, min(30, int(round(info.fps))))
    else:
        estimated_total = max(1, int(round(info.duration * fps))) if info.duration > 0 else max(1, info.frame_count)
        out_fps = fps

    atlas = GlyphAtlas.build(
        out_w=width,
        out_h=height,
        cols=cols,
        font_path=resolved_font,
        bg_color=bg_rgb,
    )
    target_grid = atlas.target_grid_for(info.width, info.height, fit_mode=fit_mode)
    use_exact = fit_mode == "contain"

    _, pre_enc_args, post_enc_args = detect_video_encoder(ffmpeg, preferred=encoder)
    tmp_path = out_dir / f".{key}.tmp.mp4"
    cmd = [
        ffmpeg,
        "-y",
        "-loglevel",
        "error",
        *pre_enc_args,
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{width}x{height}",
        "-r",
        str(out_fps),
        "-i",
        "-",
        *post_enc_args,
        "-movflags",
        "+faststart",
        str(tmp_path),
    ]

    workers = max(2, min(10, (os.cpu_count() or 4)))
    max_in_flight = workers * 2

    def _render_one(frame_arr: np.ndarray, seed: int) -> bytes:
        rng = np.random.default_rng(seed)
        bitmap = atlas.render_frame(
            frame_arr,
            rng=rng,
            fit_mode=fit_mode,
            already_sized=use_exact,
            bg_filter=bg_filter,
            bg_threshold=bg_threshold,
        )
        return bitmap.tobytes()

    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    rendered_count = 0
    base_seed = int.from_bytes(os.urandom(4), "little")

    try:
        assert proc.stdin is not None
        pending: deque[Future[bytes]] = deque()
        frame_idx = 0

        with ThreadPoolExecutor(max_workers=workers) as pool:
            for rgb_frame, _delay in iter_frames(
                info.path,
                target_fps=out_fps,
                max_width=max(320, cols * 2),
                exact_size=target_grid if use_exact else None,
                static_seconds=2.5,
                loop=False,
            ):
                frame_seed = compute_shimmer_seed(base_seed, frame_idx, out_fps, shimmer_fps)
                fut = pool.submit(_render_one, rgb_frame, frame_seed)
                pending.append(fut)
                frame_idx += 1

                if len(pending) >= max_in_flight:
                    raw_bytes = pending.popleft().result()
                    proc.stdin.write(raw_bytes)
                    rendered_count += 1
                    if progress_cb:
                        progress_cb(rendered_count, max(rendered_count, estimated_total))

            while pending:
                raw_bytes = pending.popleft().result()
                proc.stdin.write(raw_bytes)
                rendered_count += 1
                if progress_cb:
                    progress_cb(rendered_count, max(rendered_count, estimated_total))

        proc.stdin.close()
        stderr_out = ""
        if proc.stderr:
            stderr_out = proc.stderr.read().decode("utf-8", errors="replace")
            proc.stderr.close()
        ret = proc.wait()
        if ret != 0 or rendered_count == 0:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise RuntimeError(f"ffmpeg render failed (code={ret}, frames={rendered_count}): {stderr_out.strip()}")

        tmp_path.replace(final_path)
        return final_path
    except Exception:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
        if proc.stderr and not proc.stderr.closed:
            proc.stderr.close()
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def render_ascii_png(
    media_path: str | Path,
    output_path: str | Path,
    width: int = 1920,
    height: int = 1080,
    cols: int = 320,
    font_path: str | None = None,
    fit_mode: str = "contain",
    bg_filter: str = "off",
    bg_threshold: int = 225,
    bg_color: str = "#0b0c10",
) -> Path:
    """Render the first frame of any media into a static high-res ASCII PNG."""
    resolved_font = find_monospace_font(font_path or "auto")
    bg_rgb = parse_hex_color(bg_color, DEFAULT_BG_COLOR)
    atlas = GlyphAtlas.build(
        out_w=width,
        out_h=height,
        cols=cols,
        font_path=resolved_font,
        bg_color=bg_rgb,
    )
    rng = np.random.default_rng()
    frame_iter = iter_frames(media_path, target_fps=15, max_width=max(320, cols * 2), loop=False)
    first_frame, _ = next(frame_iter)
    bitmap = atlas.render_frame(
        first_frame,
        rng=rng,
        fit_mode=fit_mode,
        bg_filter=bg_filter,
        bg_threshold=bg_threshold,
    )

    out = Path(output_path).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(bitmap, mode="RGB").save(out, format="PNG")
    return out


def clear_render_cache(cache_dir: Path | None = None) -> tuple[int, int]:
    """Delete cached rendered MP4/PNG files; returns (files_removed, bytes_freed)."""
    directory = cache_dir or get_cache_dir()
    if not directory.is_dir():
        return 0, 0
    count = 0
    total_bytes = 0
    for item in directory.iterdir():
        if item.is_file() and item.suffix.lower() in {".mp4", ".png"}:
            try:
                total_bytes += item.stat().st_size
                item.unlink()
                count += 1
            except OSError:
                pass
    return count, total_bytes
