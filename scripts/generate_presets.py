#!/usr/bin/env python3
"""Generate original, copyright-free cyberpunk anime girl preset assets.

Produces both a static PNG and a smooth looping animated GIF (with blinking
eyes, gentle breathing/hair sway, neon glow pulse, and drifting sakura petals)
optimized for high-contrast Truecolor ASCII rendering.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 960, 540
NUM_FRAMES = 30
FPS = 12


def _lerp_color(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def _make_background(phase: float) -> Image.Image:
    """Deep midnight cyberpunk backdrop with subtle neon horizon glow."""
    y = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, W, dtype=np.float32)[None, :]

    # Deep dark base (#06070c -> #110b22)
    r = 6 + 18 * (y ** 1.8)
    g = 7 + 8 * (y ** 2.0)
    b = 12 + 34 * (y ** 1.5)

    # Dual neon aura behind character (cyan left, magenta right)
    pulse = 0.85 + 0.15 * math.sin(phase * 2 * math.pi)
    d_cyan = np.sqrt(((x - 0.38) * 1.4) ** 2 + (y - 0.44) ** 2)
    d_pink = np.sqrt(((x - 0.64) * 1.4) ** 2 + (y - 0.48) ** 2)

    glow_cyan = np.exp(-(d_cyan ** 2) / 0.085) * pulse
    glow_pink = np.exp(-(d_pink ** 2) / 0.095) * (1.7 - pulse)

    r = r + glow_pink * 115 + glow_cyan * 10
    g = g + glow_cyan * 110 + glow_pink * 15
    b = b + glow_cyan * 145 + glow_pink * 105

    arr = np.stack([r, g, b], axis=-1).clip(0, 255).astype(np.uint8)
    return Image.fromarray(arr, mode="RGB")


def _draw_neon_halo(img: Image.Image, cx: float, cy: float, phase: float) -> Image.Image:
    """Subtle glowing cyber ring behind head."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    rad = 155 + 4 * math.sin(phase * 2 * math.pi)
    bbox = (cx - rad, cy - rad, cx + rad, cy + rad)
    draw.ellipse(bbox, outline=(0, 235, 255, 190), width=4)
    rad2 = rad + 14
    draw.arc(
        (cx - rad2, cy - rad2, cx + rad2, cy + rad2),
        start=int((phase * 360) % 360),
        end=int((phase * 360 + 135) % 360),
        fill=(255, 70, 195, 220),
        width=5,
    )
    draw.arc(
        (cx - rad2, cy - rad2, cx + rad2, cy + rad2),
        start=int((phase * 360 + 185) % 360),
        end=int((phase * 360 + 300) % 360),
        fill=(0, 240, 255, 180),
        width=4,
    )
    glow = layer.filter(ImageFilter.GaussianBlur(radius=9))
    base = img.convert("RGBA")
    base = Image.alpha_composite(base, glow)
    base = Image.alpha_composite(base, layer)
    return base


def _draw_anime_girl(base: Image.Image, phase: float) -> Image.Image:
    """Draw stylized cyberpunk anime girl portrait with smooth shading and blink."""
    # Gentle breathing bob and hair sway
    bob = math.sin(phase * 2 * math.pi) * 3.5
    sway = math.sin(phase * 2 * math.pi + 0.6) * 7.0

    cx = W * 0.50
    cy = H * 0.45 + bob

    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    # --- Back Hair (flowing dark indigo with cyan/magenta rim highlights) ---
    back_hair = [
        (cx - 125, cy - 85),
        (cx - 150 - sway * 0.6, cy + 40),
        (cx - 172 - sway, cy + 175),
        (cx - 128 - sway * 0.8, cy + 250),
        (cx - 75 - sway * 0.4, cy + 210),
        (cx - 30, cy + 245),
        (cx + 35, cy + 245),
        (cx + 85 + sway * 0.4, cy + 215),
        (cx + 138 + sway * 0.8, cy + 255),
        (cx + 178 + sway, cy + 165),
        (cx + 150 + sway * 0.6, cy + 35),
        (cx + 125, cy - 85),
        (cx + 85, cy - 155),
        (cx, cy - 172),
        (cx - 85, cy - 155),
    ]
    d.polygon(back_hair, fill=(24, 22, 54, 255))

    # Rim lighting on hair edges
    d.line(
        [(cx - 125, cy - 85), (cx - 150 - sway * 0.6, cy + 40), (cx - 172 - sway, cy + 175)],
        fill=(0, 240, 255, 255),
        width=6,
    )
    d.line(
        [(cx + 125, cy - 85), (cx + 150 + sway * 0.6, cy + 35), (cx + 178 + sway, cy + 165)],
        fill=(255, 65, 195, 255),
        width=6,
    )

    # --- Futuristic Hoodie / Shoulders ---
    shoulders = [
        (cx - 155, H + 10),
        (cx - 125, cy + 165),
        (cx - 65, cy + 135),
        (cx + 65, cy + 135),
        (cx + 125, cy + 165),
        (cx + 155, H + 10),
    ]
    d.polygon(shoulders, fill=(32, 30, 58, 255))
    # Neon collar trim
    d.line([(cx - 75, cy + 140), (cx - 25, cy + 200), (cx, cy + 210), (cx + 25, cy + 200), (cx + 75, cy + 140)], fill=(0, 235, 255, 255), width=6)
    d.line([(cx - 122, cy + 166), (cx - 142, H)], fill=(0, 220, 255, 220), width=5)
    d.line([(cx + 122, cy + 166), (cx + 142, H)], fill=(255, 70, 195, 220), width=5)
    # Hoodie zipper glow
    d.line([(cx, cy + 210), (cx, H)], fill=(255, 85, 200, 230), width=4)

    # --- Neck ---
    d.polygon(
        [(cx - 26, cy + 95), (cx + 26, cy + 95), (cx + 32, cy + 158), (cx - 32, cy + 158)],
        fill=(238, 198, 190, 255),
    )
    # Neck shadow
    d.polygon(
        [(cx - 26, cy + 95), (cx + 26, cy + 95), (cx + 18, cy + 122), (cx, cy + 132), (cx - 18, cy + 122)],
        fill=(196, 146, 152, 255),
    )
    # Choker with neon gem
    d.rectangle((cx - 29, cy + 128, cx + 29, cy + 140), fill=(25, 22, 42, 255))
    d.ellipse((cx - 7, cy + 127, cx + 7, cy + 141), fill=(0, 245, 255, 255))

    # --- Face (classic pointed anime chin) ---
    face = [
        (cx - 88, cy - 62),
        (cx - 90, cy + 2),
        (cx - 78, cy + 48),
        (cx - 46, cy + 86),
        (cx, cy + 112),
        (cx + 46, cy + 86),
        (cx + 78, cy + 48),
        (cx + 90, cy + 2),
        (cx + 88, cy - 62),
        (cx + 62, cy - 110),
        (cx, cy - 122),
        (cx - 62, cy - 110),
    ]
    d.polygon(face, fill=(252, 222, 214, 255))

    # Soft anime cheek blush
    blush = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(blush)
    bd.ellipse((cx - 70, cy + 26, cx - 32, cy + 48), fill=(255, 115, 165, 110))
    bd.ellipse((cx + 32, cy + 26, cx + 70, cy + 48), fill=(255, 115, 165, 110))
    blush = blush.filter(ImageFilter.GaussianBlur(radius=9))
    layer = Image.alpha_composite(layer, blush)
    d = ImageDraw.Draw(layer)

    # --- Eyes (expressive luminous anime eyes with smooth blink around phase ~0.78) ---
    blink_dist = abs(phase - 0.78)
    if blink_dist < 0.045:
        openness = 0.08
    elif blink_dist < 0.085:
        openness = 0.08 + 0.92 * ((blink_dist - 0.045) / 0.04)
    else:
        openness = 1.0

    for side in (-1, 1):
        ex = cx + side * 42
        ey = cy + 6
        eh = max(3, int(24 * openness))

        if openness < 0.25:
            # Closed happy/calm curved eyelash
            d.arc((ex - 25, ey - 8, ex + 25, ey + 14), start=15, end=165, fill=(28, 22, 52, 255), width=5)
        else:
            # Sclera
            d.ellipse((ex - 24, ey - eh, ex + 24, ey + eh), fill=(252, 252, 255, 255))
            # Iris (vibrant cyan-magenta gradient feel)
            iris_h = max(3, int(20 * openness))
            iris_color = (0, 210, 255, 255) if side == -1 else (245, 70, 200, 255)
            d.ellipse((ex - 16, ey - iris_h, ex + 16, ey + iris_h), fill=iris_color)
            # Lower luminous crescent
            d.ellipse((ex - 12, ey - int(4 * openness), ex + 12, ey + int(16 * openness)), fill=(165, 250, 255, 220) if side == -1 else (255, 175, 235, 220))
            # Pupil
            d.ellipse((ex - 8, ey - int(9 * openness), ex + 8, ey + int(8 * openness)), fill=(20, 16, 46, 255))
            # Catchlights (anime sparkle)
            d.ellipse((ex - 11, ey - int(13 * openness), ex - 2, ey - int(4 * openness)), fill=(255, 255, 255, 255))
            d.ellipse((ex + 4, ey + int(4 * openness), ex + 9, ey + int(9 * openness)), fill=(255, 255, 255, 230))
            # Upper thick eyelash
            d.arc((ex - 27, ey - eh - 5, ex + 27, ey + eh + 2), start=195, end=345, fill=(24, 18, 48, 255), width=6)

        # Eyebrows
        d.line(
            [(ex - 22, ey - 32), (ex + 20, ey - 35 if side == -1 else ey - 31)],
            fill=(40, 32, 72, 255),
            width=4,
        )

    # Delicate anime nose & smile
    d.line([(cx - 2, cy + 36), (cx + 1, cy + 44)], fill=(208, 152, 152, 255), width=3)
    d.arc((cx - 16, cy + 56, cx + 16, cy + 74), start=15, end=165, fill=(195, 95, 125, 255), width=3)

    # --- Cyberpunk Headphones ---
    # Headband arc
    d.arc((cx - 128, cy - 178, cx + 128, cy + 60), start=190, end=350, fill=(38, 42, 72, 255), width=16)
    d.arc((cx - 126, cy - 176, cx + 126, cy + 58), start=200, end=340, fill=(0, 235, 255, 240), width=4)
    # Ear cups with glowing neon rings
    for side, col in ((-1, (0, 240, 255, 255)), (1, (255, 70, 200, 255))):
        hx = cx + side * 112
        hy = cy - 6
        d.rounded_rectangle((hx - 20, hy - 42, hx + 20, hy + 42), radius=14, fill=(32, 34, 62, 255), outline=col, width=5)
        d.ellipse((hx - 9, hy - 18, hx + 9, hy + 18), fill=col)

    # --- Front Bangs & Side Hair Locks ---
    bangs_fill = (32, 28, 70, 255)
    # Top hair crown
    d.pieslice((cx - 115, cy - 168, cx + 115, cy + 12), start=180, end=360, fill=bangs_fill)
    # Sweeping anime bangs triangles
    bang_spikes = [
        [(cx - 98, cy - 88), (cx - 108, cy + 28), (cx - 72, cy - 28)],
        [(cx - 76, cy - 95), (cx - 56, cy - 2), (cx - 32, cy - 58)],
        [(cx - 42, cy - 100), (cx - 12, cy + 6), (cx + 12, cy - 60)],
        [(cx + 2, cy - 102), (cx + 32, cy + 2), (cx + 52, cy - 62)],
        [(cx + 40, cy - 96), (cx + 76, cy - 6), (cx + 96, cy - 75)],
    ]
    for poly in bang_spikes:
        d.polygon(poly, fill=bangs_fill)

    # Side framing locks
    left_lock = [
        (cx - 102, cy - 62),
        (cx - 116 - sway * 0.4, cy + 88),
        (cx - 88 - sway * 0.3, cy + 165),
        (cx - 74 - sway * 0.2, cy + 82),
        (cx - 76, cy - 40),
    ]
    right_lock = [
        (cx + 102, cy - 62),
        (cx + 116 + sway * 0.4, cy + 88),
        (cx + 88 + sway * 0.3, cy + 165),
        (cx + 74 + sway * 0.2, cy + 82),
        (cx + 76, cy - 40),
    ]
    d.polygon(left_lock, fill=(36, 32, 78, 255))
    d.polygon(right_lock, fill=(36, 32, 78, 255))

    # Anime glossy hair highlight band (halo reflection)
    d.arc((cx - 84, cy - 128, cx + 84, cy - 52), start=205, end=335, fill=(135, 235, 255, 235), width=8)
    d.arc((cx - 70, cy - 116, cx + 70, cy - 48), start=215, end=325, fill=(255, 130, 225, 190), width=5)

    # Neon rim stroke on side locks
    d.line([(cx - 102, cy - 58), (cx - 116 - sway * 0.4, cy + 88), (cx - 88 - sway * 0.3, cy + 165)], fill=(0, 240, 255, 240), width=4)
    d.line([(cx + 102, cy - 58), (cx + 116 + sway * 0.4, cy + 88), (cx + 88 + sway * 0.3, cy + 165)], fill=(255, 75, 200, 240), width=4)

    return Image.alpha_composite(base, layer)


def _draw_petals_and_particles(base: Image.Image, phase: float) -> Image.Image:
    """Drifting glowing neon sakura petals & cyber sparks (seamless loop)."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    # Deterministic seeds for seamless wrap-around animation
    petals = [
        (0.10, 0.15, 1.0, 14, (255, 105, 205)),
        (0.22, 0.65, 1.0, 11, (0, 235, 255)),
        (0.78, 0.22, 1.0, 15, (255, 120, 215)),
        (0.86, 0.72, 1.0, 12, (0, 240, 255)),
        (0.16, 0.42, 2.0, 9, (255, 155, 225)),
        (0.84, 0.46, 2.0, 10, (125, 245, 255)),
        (0.30, 0.12, 1.0, 12, (255, 95, 195)),
        (0.71, 0.85, 1.0, 13, (0, 230, 255)),
        (0.06, 0.82, 1.0, 10, (255, 130, 215)),
        (0.92, 0.14, 1.0, 11, (90, 245, 255)),
    ]

    for x0, y0, speed, size, col in petals:
        px = ((x0 + phase * 0.18 * speed) % 1.0) * W
        py = ((y0 + phase * 0.35 * speed) % 1.0) * H
        angle = phase * 2 * math.pi * speed + x0 * 10
        dx = math.cos(angle) * size
        dy = math.sin(angle) * size
        poly = [
            (px - dx, py - dy),
            (px - dy * 0.5, py + dx * 0.5),
            (px + dx, py + dy),
            (px + dy * 0.5, py - dx * 0.5),
        ]
        d.polygon(poly, fill=(*col, 230))

    glow = layer.filter(ImageFilter.GaussianBlur(radius=4))
    out = Image.alpha_composite(base, glow)
    out = Image.alpha_composite(out, layer)
    return out.convert("RGB")


def generate_presets(out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    frames: list[Image.Image] = []
    for i in range(NUM_FRAMES):
        phase = i / float(NUM_FRAMES)
        bg = _make_background(phase)
        with_halo = _draw_neon_halo(bg, W * 0.50, H * 0.45, phase)
        with_char = _draw_anime_girl(with_halo, phase)
        frame = _draw_petals_and_particles(with_char, phase)
        frames.append(frame)

    png_path = out_dir / "cyber_anime_girl.png"
    gif_path = out_dir / "cyber_anime_girl.gif"

    frames[0].save(png_path, format="PNG")
    # Downscale GIF slightly for lightweight GitHub repo size while keeping crisp ASCII input
    gif_frames = [
        f.resize((480, 270), Image.Resampling.LANCZOS).convert("P", palette=Image.Palette.ADAPTIVE, colors=128)
        for f in frames
    ]
    gif_frames[0].save(
        gif_path,
        format="GIF",
        save_all=True,
        append_images=gif_frames[1:],
        duration=int(1000 / FPS),
        loop=0,
        optimize=True,
    )
    return png_path, gif_path


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    png, gif = generate_presets(root / "assets" / "presets")
    print(f"Generated: {png} ({png.stat().st_size} bytes)")
    print(f"Generated: {gif} ({gif.stat().st_size} bytes)")
