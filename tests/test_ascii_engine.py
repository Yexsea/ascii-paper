"""Unit tests for the shimmering Truecolor ASCII engine."""

from __future__ import annotations

import unittest

import numpy as np

from ascii_paper.ascii_engine import (
    DENSITY_BUCKETS,
    GlyphAtlas,
    compute_grid_size,
    frame_to_ansi,
    sample_char_indices,
)


class TestAsciiEngine(unittest.TestCase):
    def test_compute_grid_size_preserves_bounds(self) -> None:
        w, h = compute_grid_size(1920, 1080, max_cols=100, max_rows=40)
        self.assertGreaterEqual(w, 10)
        self.assertGreaterEqual(h, 10)
        self.assertLessEqual(w, 100)
        self.assertLessEqual(h, 40)

    def test_sample_char_indices_dark_maps_to_space(self) -> None:
        black = np.zeros((8, 12, 3), dtype=np.uint8)
        ids = sample_char_indices(black, rng=np.random.default_rng(42))
        self.assertTrue(np.all(ids == 0))

    def test_sample_char_indices_bright_maps_to_top_bucket(self) -> None:
        white = np.full((8, 12, 3), 255, dtype=np.uint8)
        ids = sample_char_indices(white, rng=np.random.default_rng(42))
        top_start = sum(len(b) for b in DENSITY_BUCKETS[:-1])
        total_chars = sum(len(b) for b in DENSITY_BUCKETS)
        self.assertTrue(np.all(ids >= top_start))
        self.assertTrue(np.all(ids < total_chars))

    def test_bg_filter_white_blanks_white_but_keeps_colored_character(self) -> None:
        frame = np.full((12, 16, 3), 250, dtype=np.uint8)
        frame[4:8, 6:10] = (0, 210, 255)  # Colored anime subject
        ids = sample_char_indices(frame, rng=np.random.default_rng(3), bg_filter="white", bg_threshold=225)
        self.assertEqual(int(ids[0, 0]), 0)
        self.assertGreater(int(ids[5, 7]), 0)

    def test_bg_filter_auto_blanks_solid_colored_border_background(self) -> None:
        frame = np.full((12, 16, 3), (40, 220, 60), dtype=np.uint8)  # Solid green backdrop
        frame[4:8, 6:10] = (240, 80, 190)  # Character in center
        ids = sample_char_indices(frame, rng=np.random.default_rng(3), bg_filter="auto")
        self.assertEqual(int(ids[0, 0]), 0)
        self.assertEqual(int(ids[11, 15]), 0)
        self.assertGreater(int(ids[5, 7]), 0)

    def test_frame_to_ansi_contains_truecolor_escape(self) -> None:
        frame = np.zeros((40, 80, 3), dtype=np.uint8)
        frame[:, :, 0] = 240
        frame[:, :, 1] = 80
        frame[:, :, 2] = 200
        ansi = frame_to_ansi(frame, term_cols=60, term_rows=20, rng=np.random.default_rng(1))
        self.assertIn("\033[38;2;240;80;200m", ansi)
        self.assertIn("\033[0m", ansi)

    def test_glyph_atlas_renders_exact_output_shape(self) -> None:
        atlas = GlyphAtlas.build(out_w=320, out_h=180, cols=40, font_path=None)
        frame = np.full((60, 100, 3), (0, 220, 255), dtype=np.uint8)
        rendered = atlas.render_frame(frame, rng=np.random.default_rng(7))
        self.assertEqual(rendered.shape, (180, 320, 3))
        self.assertEqual(rendered.dtype, np.uint8)
        # Ensure bright cyan glyphs actually appeared over dark background
        self.assertGreater(int(rendered[..., 2].max()), 150)


if __name__ == "__main__":
    unittest.main()
