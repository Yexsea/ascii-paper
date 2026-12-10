"""Unified media probing and frame decoding for images, GIFs, and videos."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import numpy as np
from PIL import Image, ImageSequence

from .ascii_engine import DEFAULT_BG_COLOR
from .config import SUPPORTED_IMAGE_EXTS, SUPPORTED_VIDEO_EXTS


@dataclass(frozen=True)
class MediaInfo:
    path: Path
    kind: str  # "image", "gif", "video"
    width: int
    height: int
    fps: float
    duration: float
    frame_count: int


def is_animated_image(path: Path) -> bool:
    ext = path.suffix.lower()
    if ext == ".gif":
        return True
    if ext == ".webp":
        try:
            with Image.open(path) as img:
                return bool(getattr(img, "is_animated", False))
        except Exception:
            return False
    return False


def _probe_video_ffprobe(path: Path) -> MediaInfo:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return MediaInfo(path=path, kind="video", width=640, height=360, fps=24.0, duration=0.0, frame_count=0)

    cmd = [
        ffprobe,
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height,r_frame_rate,avg_frame_rate,nb_frames,duration",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=10)
    if res.returncode != 0 or not res.stdout.strip():
        return MediaInfo(path=path, kind="video", width=640, height=360, fps=24.0, duration=0.0, frame_count=0)

    data = json.loads(res.stdout)
    streams = data.get("streams") or []
    stream = streams[0] if streams else {}
    fmt = data.get("format") or {}

    width = int(stream.get("width") or 640)
    height = int(stream.get("height") or 360)

    fps = 24.0
    rate_str = stream.get("avg_frame_rate") or stream.get("r_frame_rate") or "24/1"
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        try:
            if float(den) > 0 and float(num) > 0:
                fps = float(num) / float(den)
        except ValueError:
            pass
    else:
        try:
            fps = float(rate_str)
        except ValueError:
            pass

    duration = 0.0
    for candidate in (stream.get("duration"), fmt.get("duration")):
        if candidate is not None:
            try:
                duration = float(candidate)
                if duration > 0:
                    break
            except (TypeError, ValueError):
                pass

    frame_count = 0
    nb_frames = stream.get("nb_frames")
    if nb_frames is not None:
        try:
            frame_count = int(nb_frames)
        except (TypeError, ValueError):
            frame_count = 0
    if frame_count <= 0 and duration > 0 and fps > 0:
        frame_count = int(round(duration * fps))

    return MediaInfo(
        path=path,
        kind="video",
        width=width,
        height=height,
        fps=fps,
        duration=duration,
        frame_count=frame_count,
    )


def probe_media(media_path: str | Path) -> MediaInfo:
    """Inspect an image, GIF, or video file and return its metadata."""
    path = Path(media_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Media file not found: {path}")

    ext = path.suffix.lower()
    if is_animated_image(path):
        with Image.open(path) as img:
            w, h = img.size
            n_frames = int(getattr(img, "n_frames", 1))
            durations: list[float] = []
            for frame in ImageSequence.Iterator(img):
                ms = frame.info.get("duration", 80)
                durations.append(max(20, int(ms)) / 1000.0)
            total_dur = sum(durations) if durations else 1.0
            fps = (len(durations) / total_dur) if total_dur > 0 else 12.0
            return MediaInfo(
                path=path,
                kind="gif",
                width=w,
                height=h,
                fps=fps,
                duration=total_dur,
                frame_count=max(1, n_frames),
            )

    if ext in SUPPORTED_IMAGE_EXTS:
        with Image.open(path) as img:
            w, h = img.size
        return MediaInfo(
            path=path,
            kind="image",
            width=w,
            height=h,
            fps=15.0,
            duration=2.5,
            frame_count=1,
        )

    if ext in SUPPORTED_VIDEO_EXTS:
        return _probe_video_ffprobe(path)

    raise ValueError(f"Unsupported media extension: {ext}")


def _composite_rgba_to_rgb(
    img: Image.Image,
    bg_color: tuple[int, int, int] = DEFAULT_BG_COLOR,
) -> np.ndarray:
    rgba = img.convert("RGBA")
    bg = Image.new("RGBA", rgba.size, (*bg_color, 255))
    composed = Image.alpha_composite(bg, rgba).convert("RGB")
    return np.asarray(composed, dtype=np.uint8)


def iter_frames(
    media_path: str | Path,
    target_fps: int = 15,
    max_width: int = 480,
    exact_size: tuple[int, int] | None = None,
    static_seconds: float = 2.5,
    loop: bool = False,
) -> Iterator[tuple[np.ndarray, float]]:
    """Yield (rgb_uint8_array, frame_duration_sec) frames for any supported media.

    Videos are streamed frame-by-frame through ffmpeg (O(1) RAM regardless of
    video length) using GPU hardware-accelerated decoding when available.
    """
    info = probe_media(media_path)
    fps = max(1, int(target_fps))

    if info.kind == "image":
        with Image.open(info.path) as img:
            if exact_size is not None:
                img = img.resize(exact_size, Image.Resampling.BILINEAR)
            elif img.width > max_width:
                new_h = max(1, int(round(img.height * (max_width / img.width))))
                img = img.resize((max_width, new_h), Image.Resampling.LANCZOS)
            arr = _composite_rgba_to_rgb(img)
        delay = 1.0 / fps
        if loop:
            while True:
                yield arr, delay
        else:
            total = max(1, int(round(static_seconds * fps)))
            for _ in range(total):
                yield arr, delay
        return

    if info.kind == "gif":
        frames: list[tuple[np.ndarray, float]] = []
        with Image.open(info.path) as img:
            for frame in ImageSequence.Iterator(img):
                ms = frame.info.get("duration", int(1000 / fps))
                delay = max(20, int(ms)) / 1000.0
                converted = frame.convert("RGBA")
                if exact_size is not None:
                    converted = converted.resize(exact_size, Image.Resampling.BILINEAR)
                elif converted.width > max_width:
                    new_h = max(1, int(round(converted.height * (max_width / converted.width))))
                    converted = converted.resize((max_width, new_h), Image.Resampling.LANCZOS)
                frames.append((_composite_rgba_to_rgb(converted), delay))
        if not frames:
            return
        while True:
            for arr, delay in frames:
                yield arr, delay
            if not loop:
                break
        return

    # Video decoding via ffmpeg stdout pipe (raw rgb24, O(1) memory)
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required to decode video files.")

    if exact_size is not None:
        scale_w = max(10, int(exact_size[0]))
        scale_h = max(10, int(exact_size[1]))
    else:
        scale_w = min(info.width, max_width)
        scale_w = max(16, scale_w - (scale_w % 2))
        scale_h = max(16, int(round(info.height * (scale_w / max(1, info.width)))))
        scale_h = max(16, scale_h - (scale_h % 2))
    frame_bytes = scale_w * scale_h * 3
    delay = 1.0 / fps

    while True:
        cmd = [
            ffmpeg,
            "-loglevel",
            "error",
            "-hwaccel",
            "auto",
            "-i",
            str(info.path),
            "-vf",
            f"fps={fps},scale={scale_w}:{scale_h}:flags=fast_bilinear",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ]
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        try:
            assert proc.stdout is not None
            while True:
                chunk = proc.stdout.read(frame_bytes)
                if len(chunk) < frame_bytes:
                    break
                arr = np.frombuffer(chunk, dtype=np.uint8).reshape((scale_h, scale_w, 3)).copy()
                yield arr, delay
        finally:
            if proc.stdout:
                proc.stdout.close()
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
        if not loop:
            break
