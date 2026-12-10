"""Integration tests for media probing, frame iteration, and MP4/PNG rendering."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from ascii_paper.media import iter_frames, probe_media
from ascii_paper.renderer import (
    clear_render_cache,
    compute_cache_key,
    compute_intro_column_steps,
    compute_shimmer_seed,
    render_ascii_intro_video,
    render_ascii_png,
    render_ascii_video,
)


class TestMediaAndRenderer(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="ascii_paper_test_"))
        self.gif_path = self.tmp / "sample.gif"
        self.png_path = self.tmp / "sample.png"

        frames = [
            Image.new("RGB", (120, 68), (20 + i * 35, 180, 240 - i * 25))
            for i in range(4)
        ]
        frames[0].save(self.png_path, format="PNG")
        frames[0].save(
            self.gif_path,
            format="GIF",
            save_all=True,
            append_images=frames[1:],
            duration=80,
            loop=0,
        )

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_probe_image_and_gif(self) -> None:
        img_info = probe_media(self.png_path)
        self.assertEqual(img_info.kind, "image")
        self.assertEqual((img_info.width, img_info.height), (120, 68))

        gif_info = probe_media(self.gif_path)
        self.assertEqual(gif_info.kind, "gif")
        self.assertEqual(gif_info.frame_count, 4)

    def test_iter_frames_gif(self) -> None:
        frames = list(iter_frames(self.gif_path, target_fps=12, loop=False))
        self.assertEqual(len(frames), 4)
        self.assertEqual(frames[0][0].shape[2], 3)

    def test_cache_key_is_deterministic(self) -> None:
        k1 = compute_cache_key(self.gif_path, 640, 360, 80, 12, None, shimmer_fps=4.0)
        k2 = compute_cache_key(self.gif_path, 640, 360, 80, 12, None, shimmer_fps=4.0)
        k3 = compute_cache_key(self.gif_path, 640, 360, 100, 12, None, shimmer_fps=4.0)
        k4 = compute_cache_key(self.gif_path, 640, 360, 80, 12, None, shimmer_fps=0.0)
        self.assertEqual(k1, k2)
        self.assertNotEqual(k1, k3)
        self.assertNotEqual(k1, k4)

    def test_shimmer_seed_rate_control(self) -> None:
        # Static mode (0 Hz) keeps identical seed on every frame
        self.assertEqual(compute_shimmer_seed(100, 0, 15.0, 0.0), 100)
        self.assertEqual(compute_shimmer_seed(100, 42, 15.0, 0.0), 100)
        # At 15 video fps and 3 Hz shimmer, seed advances every 5 frames
        self.assertEqual(compute_shimmer_seed(100, 0, 15.0, 3.0), 100)
        self.assertEqual(compute_shimmer_seed(100, 4, 15.0, 3.0), 100)
        self.assertEqual(compute_shimmer_seed(100, 5, 15.0, 3.0), 101)
        self.assertEqual(compute_shimmer_seed(100, 10, 15.0, 3.0), 102)

    def test_intro_column_steps_and_render(self) -> None:
        steps = compute_intro_column_steps(target_cols=320, num_frames=24, start_cols=32, max_levels=8)
        self.assertEqual(len(steps), 24)
        self.assertEqual(steps[0], 32)
        self.assertEqual(steps[-1], 320)
        # Non-decreasing progression
        self.assertTrue(all(steps[i] <= steps[i + 1] for i in range(len(steps) - 1)))

        if shutil.which("ffmpeg"):
            cache_dir = self.tmp / "intro_cache"
            intro_mp4 = render_ascii_intro_video(
                self.gif_path,
                width=320,
                height=180,
                target_cols=80,
                fps=12,
                duration=0.8,
                cache_dir=cache_dir,
            )
            self.assertTrue(intro_mp4.is_file())
            self.assertGreater(intro_mp4.stat().st_size, 500)
            info = probe_media(intro_mp4)
            self.assertEqual(info.kind, "video")
            self.assertEqual((info.width, info.height), (320, 180))

    def test_render_ascii_png_and_mp4(self) -> None:
        cache_dir = self.tmp / "cache"
        png_out = render_ascii_png(self.png_path, cache_dir / "out.png", width=320, height=180, cols=40)
        self.assertTrue(png_out.is_file())
        with Image.open(png_out) as im:
            self.assertEqual(im.size, (320, 180))

        if shutil.which("ffmpeg"):
            progress_hits: list[tuple[int, int]] = []
            mp4_out = render_ascii_video(
                self.gif_path,
                width=320,
                height=180,
                cols=40,
                fps=12,
                cache_dir=cache_dir,
                progress_cb=lambda c, t: progress_hits.append((c, t)),
            )
            self.assertTrue(mp4_out.is_file())
            self.assertGreater(mp4_out.stat().st_size, 500)
            self.assertEqual(len(progress_hits), 4)

            # Verify ffmpeg output is a valid video via ffprobe
            vid_info = probe_media(mp4_out)
            self.assertEqual(vid_info.kind, "video")
            self.assertEqual((vid_info.width, vid_info.height), (320, 180))

            # Second call should hit cache immediately without re-rendering
            progress_hits.clear()
            mp4_cached = render_ascii_video(
                self.gif_path,
                width=320,
                height=180,
                cols=40,
                fps=12,
                cache_dir=cache_dir,
                progress_cb=lambda c, t: progress_hits.append((c, t)),
            )
            self.assertEqual(mp4_out, mp4_cached)
            self.assertEqual(progress_hits, [])

            removed, freed = clear_render_cache(cache_dir)
            self.assertGreaterEqual(removed, 2)
            self.assertGreater(freed, 0)


if __name__ == "__main__":
    unittest.main()
