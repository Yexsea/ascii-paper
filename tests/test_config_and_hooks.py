"""Tests for configuration persistence, shell hook idempotency, and autostart."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from ascii_paper.config import AppConfig, load_config, save_config
from ascii_paper.shell_hook import (
    END_MARKER,
    START_MARKER,
    install_shell_hook,
    is_shell_hook_installed,
    remove_shell_hook,
)
from ascii_paper.wallpaper import is_autostart_enabled, set_autostart


class TestConfigAndHooks(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="ascii_paper_cfg_"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_config_roundtrip_and_clamping(self) -> None:
        cfg_path = self.tmp / "config.json"
        cfg = AppConfig(wallpaper_mode="live", wallpaper_fps=99, wallpaper_cols=10, startup_timeout=-5)
        save_config(cfg, cfg_path)

        loaded = load_config(cfg_path)
        self.assertEqual(loaded.wallpaper_mode, "live")
        self.assertEqual(loaded.wallpaper_fps, 30)
        self.assertEqual(loaded.wallpaper_cols, 40)
        self.assertEqual(loaded.startup_timeout, 0.0)

    def test_shell_hook_install_idempotent_and_remove(self) -> None:
        rc = self.tmp / ".zshrc"
        rc.write_text("# user prompt\nexport FOO=bar\n", encoding="utf-8")

        self.assertFalse(is_shell_hook_installed(rc))
        install_shell_hook(rc)
        self.assertTrue(is_shell_hook_installed(rc))

        # Installing twice must not duplicate block
        install_shell_hook(rc)
        content = rc.read_text(encoding="utf-8")
        self.assertEqual(content.count(START_MARKER), 1)
        self.assertEqual(content.count(END_MARKER), 1)
        self.assertIn("export FOO=bar", content)

        _, removed = remove_shell_hook(rc)
        self.assertTrue(removed)
        self.assertFalse(is_shell_hook_installed(rc))
        self.assertIn("export FOO=bar", rc.read_text(encoding="utf-8"))

    def test_autostart_toggle(self) -> None:
        self.assertFalse(is_autostart_enabled(self.tmp))
        desktop_file = set_autostart(True, self.tmp)
        self.assertTrue(is_autostart_enabled(self.tmp))
        text = desktop_file.read_text(encoding="utf-8")
        self.assertIn("wallpaper start --quiet", text)

        set_autostart(False, self.tmp)
        self.assertFalse(is_autostart_enabled(self.tmp))


if __name__ == "__main__":
    unittest.main()
