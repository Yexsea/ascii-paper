"""Core shimmering Truecolor RGB density-bucket ASCII engine.

Faithfully preserves the user's signature randomized density-bucket style from
ASCII.py while accelerating both ANSI terminal rendering and high-resolution
bitmap font compositing via integer NumPy pipelines.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Signature shimmering density buckets (darkest -> brightest)
DENSITY_BUCKETS: tuple[tuple[str, ...], ...] = (
    (" ",),
    (".", ",", "`", "'"),
    ("-", "~", ":", ";", "_"),
    ("+", "=", "*", "!", "^", '"'),
    ("r", "c", "l", "z", "o", "s", "x"),
    ("?", "v", "u", "a", "k", "h", "d"),
    ("#", "&", "%", "$", "W", "M", "8", "@", "Q", "0"),
)

# Flatten buckets into contiguous glyph index ranges for O(1) NumPy selection
_ALL_CHARS: tuple[str, ...] = tuple(ch for bucket in DENSITY_BUCKETS for ch in bucket)
_BUCKET_OFFSETS: np.ndarray = np.array(
    [sum(len(b) for b in DENSITY_BUCKETS[:i]) for i in range(len(DENSITY_BUCKETS))],
    dtype=np.int32,
)
_BUCKET_LENGTHS: np.ndarray = np.array(
    [len(b) for b in DENSITY_BUCKETS],
    dtype=np.int32,
)

DEFAULT_BG_COLOR: tuple[int, int, int] = (11, 12, 16)


def compute_grid_size(
    src_width: int,
    src_height: int,
    max_cols: int,
    max_rows: int,
    char_aspect: float = 0.45,
) -> tuple[int, int]:
    """Calculate aspect-corrected ASCII (cols, rows) fitting inside bounds."""
    if src_width <= 0 or src_height <= 0:
        return max(10, max_cols), max(10, max_rows)

    aspect_ratio = src_height / float(src_width)
    avail_w = max(10, max_cols)
    avail_h = max(10, max_rows)

    aw = avail_w
    ah = int(aspect_ratio * aw * char_aspect)
    if ah > avail_h:
        ah = avail_h
        aw = int(ah / max(aspect_ratio * char_aspect, 1e-6))

    return max(10, min(aw, avail_w)), max(10, min(ah, avail_h))


def compute_bg_mask(
    rgb_grid: np.ndarray,
    bg_filter: str = "off",
    bg_threshold: int = 225,
    auto_tolerance: int = 42,
) -> np.ndarray | None:
    """Return boolean mask of background cells to blank out (character-only mode).

    Modes:
      - 'off'  : No suppression.
      - 'white': Suppresses bright, low-saturation white/near-white background pixels.
      - 'auto' : Samples frame borders to detect dominant background color and
                 suppresses matching pixels anywhere in the frame.
    """
    if bg_filter == "off":
        return None

    if bg_filter == "white":
        cmin = rgb_grid.min(axis=-1)
        cmax = rgb_grid.max(axis=-1)
        return (cmin >= bg_threshold) & ((cmax.astype(np.int16) - cmin.astype(np.int16)) <= 40)

    if bg_filter == "auto":
        h, w = rgb_grid.shape[:2]
        if h < 2 or w < 2:
            return None
        border = np.concatenate(
            [rgb_grid[0, :], rgb_grid[-1, :], rgb_grid[:, 0], rgb_grid[:, -1]],
            axis=0,
        )
        bg_rgb = np.median(border, axis=0).astype(np.int16)
        diff = np.abs(rgb_grid.astype(np.int16) - bg_rgb).max(axis=-1)
        return diff <= auto_tolerance

    return None


def sample_char_indices(
    rgb_grid: np.ndarray,
    rng: np.random.Generator | None = None,
    bg_filter: str = "off",
    bg_threshold: int = 225,
) -> np.ndarray:
    """Map an (H, W, 3) uint8 RGB grid to randomized shimmering glyph indices."""
    if rng is None:
        rng = np.random.default_rng()

    # Fast integer Rec.601 luminance: (77*R + 150*G + 29*B) >> 8  (sums to 256)
    r = rgb_grid[..., 0].astype(np.uint16)
    g = rgb_grid[..., 1].astype(np.uint16)
    b = rgb_grid[..., 2].astype(np.uint16)
    brightness = (77 * r + 150 * g + 29 * b) >> 8

    num_buckets = len(DENSITY_BUCKETS)
    bucket_idx = ((brightness * (num_buckets - 1)) // 255).astype(np.int32)
    np.clip(bucket_idx, 0, num_buckets - 1, out=bucket_idx)

    lengths = _BUCKET_LENGTHS[bucket_idx]
    offsets = _BUCKET_OFFSETS[bucket_idx]
    rand_floats = rng.random(size=bucket_idx.shape, dtype=np.float32)
    within_bucket = (rand_floats * lengths).astype(np.int32)
    char_ids = offsets + within_bucket

    mask = compute_bg_mask(rgb_grid, bg_filter=bg_filter, bg_threshold=bg_threshold)
    if mask is not None:
        char_ids[mask] = 0
    return char_ids


def resize_rgb_frame(rgb_frame: np.ndarray, cols: int, rows: int) -> np.ndarray:
    """Resize an (H, W, 3) uint8 RGB numpy frame to (rows, cols, 3)."""
    if rgb_frame.shape[1] == cols and rgb_frame.shape[0] == rows:
        return rgb_frame
    img = Image.fromarray(rgb_frame, mode="RGB")
    resized = img.resize((cols, rows), Image.Resampling.BILINEAR)
    return np.asarray(resized, dtype=np.uint8)


def frame_to_ansi(
    rgb_frame: np.ndarray,
    term_cols: int,
    term_rows: int,
    rng: np.random.Generator | None = None,
    char_aspect: float = 0.45,
    bg_filter: str = "off",
    bg_threshold: int = 225,
) -> str:
    """Convert an RGB frame to a centered Truecolor ANSI string."""
    src_h, src_w = rgb_frame.shape[:2]
    max_w = max(10, term_cols - 2)
    max_h = max(10, term_rows - 2)
    aw, ah = compute_grid_size(src_w, src_h, max_w, max_h, char_aspect=char_aspect)

    grid = resize_rgb_frame(rgb_frame, aw, ah)
    char_ids = sample_char_indices(
        grid, rng=rng, bg_filter=bg_filter, bg_threshold=bg_threshold
    )

    pad_y = max(0, (term_rows - ah) // 2)
    pad_x = max(0, (term_cols - aw) // 2)
    left_pad = " " * pad_x

    lines: list[str] = [""] * pad_y
    chars = _ALL_CHARS

    grid_list = grid.tolist()
    ids_list = char_ids.tolist()

    for row_rgb, row_ids in zip(grid_list, ids_list):
        parts: list[str] = [left_pad]
        last_color: tuple[int, int, int] | None = None
        for (r, g, b), cid in zip(row_rgb, row_ids):
            ch = chars[cid]
            if ch == " ":
                if last_color is not None:
                    parts.append("\033[0m ")
                    last_color = None
                else:
                    parts.append(" ")
            else:
                color = (r, g, b)
                if color != last_color:
                    parts.append(f"\033[38;2;{r};{g};{b}m{ch}")
                    last_color = color
                else:
                    parts.append(ch)
        if last_color is not None:
            parts.append("\033[0m")
        lines.append("".join(parts))

    return "\n".join(lines)


@dataclass
class GlyphAtlas:
    """Pre-rasterized monospace glyph atlas using fast integer NumPy compositing."""

    masks: np.ndarray          # float32 [0, 1], shape (num_chars, cell_h, cell_w)
    masks_u16: np.ndarray      # uint16 [0, 255], shape (num_chars, cell_h, cell_w, 1)
    bg_glyphs_u8: np.ndarray   # uint8 pre-blended bg contribution, shape (num_chars, cell_h, cell_w, 3)
    cell_w: int
    cell_h: int
    cols: int
    rows: int
    out_w: int
    out_h: int
    bg_color: tuple[int, int, int] = DEFAULT_BG_COLOR

    @classmethod
    def build(
        cls,
        out_w: int,
        out_h: int,
        cols: int,
        font_path: str | None = None,
        bg_color: tuple[int, int, int] = DEFAULT_BG_COLOR,
    ) -> "GlyphAtlas":
        cell_w = max(4, out_w // max(10, cols))
        cell_h = max(8, int(round(cell_w * 2.0)))
        actual_cols = max(10, out_w // cell_w)
        actual_rows = max(10, out_h // cell_h)

        font_size = max(8, int(round(cell_h * 0.92)))
        font: ImageFont.FreeTypeFont | ImageFont.ImageFont
        if font_path:
            try:
                font = ImageFont.truetype(font_path, font_size)
            except Exception:
                font = ImageFont.load_default()
        else:
            font = ImageFont.load_default()

        masks_u8 = np.zeros((len(_ALL_CHARS), cell_h, cell_w), dtype=np.uint8)
        for idx, ch in enumerate(_ALL_CHARS):
            if ch == " ":
                continue
            canvas = Image.new("L", (cell_w, cell_h), 0)
            draw = ImageDraw.Draw(canvas)
            bbox = draw.textbbox((0, 0), ch, font=font)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            tx = (cell_w - tw) // 2 - bbox[0]
            ty = (cell_h - th) // 2 - bbox[1]
            draw.text((tx, ty), ch, fill=255, font=font)
            masks_u8[idx] = np.asarray(canvas, dtype=np.uint8)

        masks_f32 = masks_u8.astype(np.float32) / 255.0
        masks_u16 = masks_u8.astype(np.uint16)[..., None]
        bg_arr = np.array(bg_color, dtype=np.uint16)
        bg_glyphs_u8 = (((255 - masks_u16) * bg_arr) >> 8).astype(np.uint8)

        return cls(
            masks=masks_f32,
            masks_u16=masks_u16,
            bg_glyphs_u8=bg_glyphs_u8,
            cell_w=cell_w,
            cell_h=cell_h,
            cols=actual_cols,
            rows=actual_rows,
            out_w=out_w,
            out_h=out_h,
            bg_color=bg_color,
        )

    def target_grid_for(self, src_w: int, src_h: int, fit_mode: str = "contain") -> tuple[int, int]:
        if fit_mode == "cover":
            return self.cols, self.rows
        char_aspect = self.cell_w / float(self.cell_h)
        return compute_grid_size(src_w, src_h, self.cols, self.rows, char_aspect=char_aspect)

    def render_frame(
        self,
        rgb_frame: np.ndarray,
        rng: np.random.Generator | None = None,
        fit_mode: str = "contain",
        already_sized: bool = False,
        bg_filter: str = "off",
        bg_threshold: int = 225,
    ) -> np.ndarray:
        """Render an RGB frame to a crisp (out_h, out_w, 3) uint8 ASCII bitmap."""
        if already_sized:
            grid = rgb_frame
            grid_h, grid_w = grid.shape[:2]
        else:
            src_h, src_w = rgb_frame.shape[:2]
            if fit_mode == "cover":
                src_ratio = src_w / float(max(1, src_h))
                dst_ratio = self.out_w / float(max(1, self.out_h))
                if src_ratio > dst_ratio:
                    crop_w = int(round(src_h * dst_ratio))
                    x0 = max(0, (src_w - crop_w) // 2)
                    cropped = rgb_frame[:, x0 : x0 + crop_w]
                else:
                    crop_h = int(round(src_w / dst_ratio))
                    y0 = max(0, (src_h - crop_h) // 2)
                    cropped = rgb_frame[y0 : y0 + crop_h, :]
                grid_w, grid_h = self.cols, self.rows
                grid = resize_rgb_frame(cropped, grid_w, grid_h)
            else:
                grid_w, grid_h = self.target_grid_for(src_w, src_h, fit_mode=fit_mode)
                grid = resize_rgb_frame(rgb_frame, grid_w, grid_h)

        char_ids = sample_char_indices(
            grid, rng=rng, bg_filter=bg_filter, bg_threshold=bg_threshold
        )
        alpha = self.masks_u16[char_ids]  # (grid_h, grid_w, cell_h, cell_w, 1) uint16
        fg = grid.astype(np.uint16)[:, :, None, None, :]

        # Fixed-point integer alpha composite (4x less bandwidth than float32)
        tile_u8 = ((fg * alpha) >> 8).astype(np.uint8)
        tile_u8 += self.bg_glyphs_u8[char_ids]

        rendered_h = grid_h * self.cell_h
        rendered_w = grid_w * self.cell_w
        tile = tile_u8.transpose(0, 2, 1, 3, 4).reshape(rendered_h, rendered_w, 3)

        if rendered_h == self.out_h and rendered_w == self.out_w:
            return np.ascontiguousarray(tile)

        canvas = np.empty((self.out_h, self.out_w, 3), dtype=np.uint8)
        canvas[:, :] = self.bg_color
        y_off = max(0, (self.out_h - rendered_h) // 2)
        x_off = max(0, (self.out_w - rendered_w) // 2)
        h_copy = min(rendered_h, self.out_h - y_off)
        w_copy = min(rendered_w, self.out_w - x_off)
        canvas[y_off : y_off + h_copy, x_off : x_off + w_copy] = tile[:h_copy, :w_copy]
        return canvas
