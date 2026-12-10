"""Interactive curses terminal UI (TUI) for ascii-paper."""

from __future__ import annotations

import curses
import os
from pathlib import Path
from typing import Callable

from . import __version__
from .config import (
    SUPPORTED_MEDIA_EXTS,
    AppConfig,
    list_presets,
    load_config,
    save_config,
)
from .doctor import run_diagnostics
from .player import play_in_terminal
from .renderer import clear_render_cache, detect_video_encoder
from .shell_hook import install_shell_hook, is_shell_hook_installed, remove_shell_hook
from .wallpaper import (
    get_wallpaper_status,
    is_autostart_enabled,
    set_autostart,
    set_static_wallpaper,
    start_wallpaper,
    stop_wallpaper,
)


def _safe_addstr(win: curses.window, y: int, x: int, text: str, attr: int = 0) -> None:
    h, w = win.getmaxyx()
    if y < 0 or y >= h or x >= w:
        return
    clipped = text[: max(0, w - x - 1)]
    if not clipped:
        return
    try:
        win.addstr(y, x, clipped, attr)
    except curses.error:
        pass


def _short_path(path_str: str, max_len: int = 48) -> str:
    if not path_str:
        return "(secilmedi)"
    home = str(Path.home())
    display = path_str.replace(home, "~", 1) if path_str.startswith(home) else path_str
    if len(display) <= max_len:
        return display
    return "..." + display[-(max_len - 3) :]


class AsciiPaperTUI:
    def __init__(self, stdscr: curses.window) -> None:
        self.stdscr = stdscr
        self.config: AppConfig = load_config()
        self.message: str = "Yon tuslari (Yukari/Asagi) + Enter ile sec, 'q' ile cik."
        self.message_is_error: bool = False
        self._init_colors()

    def _init_colors(self) -> None:
        curses.start_color()
        try:
            curses.use_default_colors()
            bg = -1
        except curses.error:
            bg = curses.COLOR_BLACK
        curses.init_pair(1, curses.COLOR_CYAN, bg)       # Accent / Header
        curses.init_pair(2, curses.COLOR_MAGENTA, bg)    # Secondary accent
        curses.init_pair(3, curses.COLOR_GREEN, bg)      # OK / Running
        curses.init_pair(4, curses.COLOR_YELLOW, bg)     # Warning / Highlight
        curses.init_pair(5, curses.COLOR_RED, bg)        # Error / Stopped
        curses.init_pair(6, curses.COLOR_BLACK, curses.COLOR_CYAN)  # Selected row

    def _set_msg(self, text: str, error: bool = False) -> None:
        self.message = text
        self.message_is_error = error

    def _prompt_input(self, title: str, initial: str = "") -> str | None:
        h, w = self.stdscr.getmaxyx()
        box_w = min(w - 4, 72)
        box_h = 7
        y0 = max(1, (h - box_h) // 2)
        x0 = max(2, (w - box_w) // 2)

        win = curses.newwin(box_h, box_w, y0, x0)
        win.keypad(True)
        buf = list(initial)
        curses.curs_set(1)
        try:
            while True:
                win.erase()
                win.border()
                _safe_addstr(win, 1, 2, title, curses.color_pair(1) | curses.A_BOLD)
                field_w = box_w - 6
                text_str = "".join(buf)
                visible = text_str[-field_w:] if len(text_str) > field_w else text_str
                _safe_addstr(win, 3, 2, "> " + visible, curses.A_BOLD)
                _safe_addstr(win, 5, 2, "Enter: Onayla | Esc: Iptal", curses.A_DIM)
                win.move(3, min(box_w - 2, 4 + len(visible)))
                win.refresh()

                ch = win.get_wch()
                if ch in ("\n", "\r", curses.KEY_ENTER):
                    return "".join(buf).strip()
                if ch == "\x1b":
                    return None
                if ch in ("\x7f", "\b", curses.KEY_BACKSPACE):
                    if buf:
                        buf.pop()
                elif isinstance(ch, str) and ch.isprintable():
                    buf.append(ch)
        finally:
            curses.curs_set(0)

    def _draw_progress(self, title: str, current: int, total: int) -> None:
        h, w = self.stdscr.getmaxyx()
        box_w = min(w - 6, 66)
        box_h = 7
        y0 = max(1, (h - box_h) // 2)
        x0 = max(2, (w - box_w) // 2)
        win = curses.newwin(box_h, box_w, y0, x0)
        win.erase()
        win.border()
        _safe_addstr(win, 1, 2, title, curses.color_pair(1) | curses.A_BOLD)
        pct = min(1.0, current / float(max(1, total)))
        bar_w = max(10, box_w - 14)
        filled = int(round(pct * bar_w))
        bar = "[" + "#" * filled + "-" * (bar_w - filled) + f"] {int(pct * 100):3d}%"
        _safe_addstr(win, 3, 2, bar, curses.color_pair(3) | curses.A_BOLD)
        _safe_addstr(win, 5, 2, f"Kare: {current} / {total}", curses.A_DIM)
        win.refresh()

    def _choose_media_modal(self, title: str, current_path: str) -> str | None:
        """Interactive file & preset picker supporting browsing or direct path input."""
        presets = list_presets()
        start_dir = Path(current_path).expanduser().parent if current_path and Path(current_path).expanduser().exists() else Path.home()
        if not start_dir.is_dir():
            start_dir = Path.home()

        cwd = start_dir.resolve()
        selected = 0
        scroll = 0
        showing_presets = False

        while True:
            entries: list[tuple[str, Path | None, str]] = []
            if showing_presets:
                entries.append(("[Dosya Gezginine Don]", None, "toggle"))
                for p in presets:
                    entries.append((f"★ {p.name}", p, "file"))
            else:
                entries.append(("[Dahili Anime Presetleri]", None, "toggle"))
                entries.append(("[Elle Dosya Yolu Gir]", None, "manual"))
                if cwd.parent != cwd:
                    entries.append(("../ (Ust Klasor)", cwd.parent, "dir"))
                try:
                    children = sorted(
                        cwd.iterdir(),
                        key=lambda p: (not p.is_dir(), p.name.lower()),
                    )
                except PermissionError:
                    children = []
                for child in children:
                    if child.name.startswith("."):
                        continue
                    if child.is_dir():
                        entries.append((f"📁 {child.name}/", child, "dir"))
                    elif child.suffix.lower() in SUPPORTED_MEDIA_EXTS:
                        entries.append((f"🎬 {child.name}", child, "file"))

            selected = max(0, min(selected, max(0, len(entries) - 1)))
            self.stdscr.erase()
            h, w = self.stdscr.getmaxyx()

            _safe_addstr(self.stdscr, 1, 2, f"ascii-paper :: {title}", curses.color_pair(1) | curses.A_BOLD)
            loc = "Dahili Presetler" if showing_presets else _short_path(str(cwd), w - 14)
            _safe_addstr(self.stdscr, 2, 2, f"Konum: {loc}", curses.color_pair(2))
            _safe_addstr(self.stdscr, 3, 2, "─" * max(10, w - 4), curses.A_DIM)

            list_top = 4
            list_height = max(5, h - 7)
            if selected < scroll:
                scroll = selected
            elif selected >= scroll + list_height:
                scroll = selected - list_height + 1

            for idx in range(scroll, min(len(entries), scroll + list_height)):
                label, _, _ = entries[idx]
                row_y = list_top + (idx - scroll)
                attr = curses.color_pair(6) | curses.A_BOLD if idx == selected else 0
                _safe_addstr(self.stdscr, row_y, 3, f" {label} ".ljust(min(w - 6, 76)), attr)

            _safe_addstr(
                self.stdscr,
                h - 2,
                2,
                "Enter: Sec/Ac | Backspace: Ust Klasor | p: Presetler | t: Yol Yaz | Esc/q: Iptal",
                curses.A_DIM,
            )
            self.stdscr.refresh()

            key = self.stdscr.getch()
            if key in (27, ord("q")):
                return None
            if key in (curses.KEY_UP, ord("k")):
                selected = (selected - 1) % max(1, len(entries))
            elif key in (curses.KEY_DOWN, ord("j")):
                selected = (selected + 1) % max(1, len(entries))
            elif key in (curses.KEY_BACKSPACE, 127, 8) and not showing_presets:
                if cwd.parent != cwd:
                    cwd = cwd.parent
                    selected = 0
                    scroll = 0
            elif key == ord("p"):
                showing_presets = not showing_presets
                selected = 0
                scroll = 0
            elif key == ord("t"):
                typed = self._prompt_input("Medya dosya yolunu gir (GIF/MP4/PNG...):", current_path)
                if typed:
                    p = Path(typed).expanduser()
                    if p.is_file() and p.suffix.lower() in SUPPORTED_MEDIA_EXTS:
                        return str(p.resolve())
                    self._set_msg(f"Gecerli medya bulunamadi: {typed}", error=True)
                    return None
            elif key in (10, 13, curses.KEY_ENTER):
                if not entries:
                    continue
                _, target, kind = entries[selected]
                if kind == "toggle":
                    showing_presets = not showing_presets
                    selected = 0
                    scroll = 0
                elif kind == "manual":
                    typed = self._prompt_input("Medya dosya yolunu gir (GIF/MP4/PNG...):", current_path)
                    if typed:
                        p = Path(typed).expanduser()
                        if p.is_file() and p.suffix.lower() in SUPPORTED_MEDIA_EXTS:
                            return str(p.resolve())
                        self._set_msg(f"Gecerli medya bulunamadi: {typed}", error=True)
                        return None
                elif kind == "dir" and target is not None:
                    cwd = target
                    selected = 0
                    scroll = 0
                elif kind == "file" and target is not None:
                    return str(target.resolve())

    def _run_in_suspended_terminal(self, fn: Callable[[], None]) -> None:
        curses.def_prog_mode()
        curses.endwin()
        try:
            fn()
        finally:
            curses.reset_prog_mode()
            self.stdscr.clear()
            self.stdscr.refresh()

    def _wallpaper_settings_menu(self) -> None:
        idx = 0
        bg_filter_labels = {
            "off": "Kapali (Tum kare ASCII)",
            "white": "Beyaz Arka Plani Gizle (Sadece karakter)",
            "auto": "Oto Arka Plan Rengini Sil (Sadece karakter)",
        }
        bg_filter_cycle = ("off", "white", "auto")
        encoder_cycle = ("auto", "nvenc", "vaapi", "qsv", "cpu")
        while True:
            enc_detected, _, _ = detect_video_encoder(preferred=self.config.encoder)
            shim_label = "Sabit (0 Hz — kipirdama yok)" if self.config.shimmer_fps <= 0 else f"{self.config.shimmer_fps:g} Hz (saniyede yenileme)"
            intro_label = f"ACIK ({self.config.intro_duration:g} sn, az -> cok sutun)" if self.config.boot_intro else "KAPALI"
            items = [
                f"Calisma Modu       : {self.config.wallpaper_mode}  (mpv = dusuk CPU | live = canli terminal)",
                f"Arka Plan Filtresi : {bg_filter_labels.get(self.config.bg_filter, self.config.bg_filter)}",
                f"Beyaz Esik Degeri  : {self.config.bg_threshold}  (160-250, 'white' modu icin)",
                f"Arka Plan Rengi    : {self.config.bg_color}  (#0b0c10 Gece / #000000 Tam Siyah)",
                f"Karakter Yenileme  : {shim_label}",
                f"Acilis Netlesme    : {intro_label}",
                f"Acilis Efekti Sure : {self.config.intro_duration:g} sn  (0.5 - 6.0 sn)",
                f"GPU / Kodlayici    : {self.config.encoder}  -> [{enc_detected}]",
                f"Video FPS          : {self.config.wallpaper_fps}",
                f"ASCII Sutun Sayisi : {self.config.wallpaper_cols}",
                f"Cozunurluk         : {self.config.wallpaper_resolution}",
                f"Ses Kapali (Mute)  : {'Evet' if self.config.wallpaper_mute else 'Hayir'}",
                "Statik Cinnamon Duvar Kagidi Olarak Ayarla (xwinwrap olmadan)",
                "← Ana Menuye Don",
            ]
            self.stdscr.erase()
            h, w = self.stdscr.getmaxyx()
            _safe_addstr(self.stdscr, 1, 2, "ascii-paper :: Duvar Kagidi Ayarlari", curses.color_pair(1) | curses.A_BOLD)
            _safe_addstr(self.stdscr, 2, 2, "─" * max(10, w - 4), curses.A_DIM)
            for i, text in enumerate(items):
                attr = curses.color_pair(6) | curses.A_BOLD if i == idx else 0
                _safe_addstr(self.stdscr, 4 + i, 3, f" {text} ".ljust(min(w - 6, 82)), attr)
            _safe_addstr(self.stdscr, h - 2, 2, "Enter: Degistir | Esc/q: Geri", curses.A_DIM)
            self.stdscr.refresh()

            key = self.stdscr.getch()
            if key in (27, ord("q")):
                return
            if key in (curses.KEY_UP, ord("k")):
                idx = (idx - 1) % len(items)
            elif key in (curses.KEY_DOWN, ord("j")):
                idx = (idx + 1) % len(items)
            elif key in (10, 13, curses.KEY_ENTER):
                if idx == 0:
                    self.config.wallpaper_mode = "live" if self.config.wallpaper_mode == "mpv" else "mpv"
                    save_config(self.config)
                elif idx == 1:
                    cur = bg_filter_cycle.index(self.config.bg_filter) if self.config.bg_filter in bg_filter_cycle else 0
                    self.config.bg_filter = bg_filter_cycle[(cur + 1) % len(bg_filter_cycle)]
                    save_config(self.config)
                elif idx == 2:
                    val = self._prompt_input("Beyaz arka plan esigi (160 - 250, onerilen 225):", str(self.config.bg_threshold))
                    if val and val.isdigit():
                        self.config.bg_threshold = int(val)
                        save_config(self.config)
                elif idx == 3:
                    self.config.bg_color = "#000000" if self.config.bg_color.lower() != "#000000" else "#0b0c10"
                    save_config(self.config)
                elif idx == 4:
                    val = self._prompt_input(
                        "Karakter yenileme hizi Hz (0 = sabit, 2-5 = sakin, 15 = hizli):",
                        f"{self.config.shimmer_fps:g}",
                    )
                    if val is not None:
                        try:
                            self.config.shimmer_fps = float(val.replace(",", "."))
                            save_config(self.config)
                        except ValueError:
                            self._set_msg("Gecersiz sayi girildi.", error=True)
                elif idx == 5:
                    self.config.boot_intro = not self.config.boot_intro
                    save_config(self.config)
                elif idx == 6:
                    val = self._prompt_input(
                        "Acilis az->cok sutun suresi (saniye, 0.5 - 6.0, onerilen 1.8):",
                        f"{self.config.intro_duration:g}",
                    )
                    if val is not None:
                        try:
                            self.config.intro_duration = float(val.replace(",", "."))
                            save_config(self.config)
                        except ValueError:
                            self._set_msg("Gecersiz sayi girildi.", error=True)
                elif idx == 7:
                    cur = encoder_cycle.index(self.config.encoder) if self.config.encoder in encoder_cycle else 0
                    self.config.encoder = encoder_cycle[(cur + 1) % len(encoder_cycle)]
                    save_config(self.config)
                elif idx == 8:
                    val = self._prompt_input("Wallpaper FPS (5 - 30):", str(self.config.wallpaper_fps))
                    if val and val.isdigit():
                        self.config.wallpaper_fps = int(val)
                        save_config(self.config)
                elif idx == 9:
                    val = self._prompt_input("ASCII Sutun Sayisi (40 - 480, varsayilan 320):", str(self.config.wallpaper_cols))
                    if val and val.isdigit():
                        self.config.wallpaper_cols = int(val)
                        save_config(self.config)
                elif idx == 10:
                    val = self._prompt_input("Cozunurluk ('auto' veya '1920x1080'):", self.config.wallpaper_resolution)
                    if val:
                        self.config.wallpaper_resolution = val
                        save_config(self.config)
                elif idx == 11:
                    self.config.wallpaper_mute = not self.config.wallpaper_mute
                    save_config(self.config)
                elif idx == 12:
                    try:
                        out = set_static_wallpaper(self.config)
                        self._set_msg(f"Statik ASCII duvar kagidi ayarlandi: {out.name}")
                    except Exception as exc:
                        self._set_msg(str(exc), error=True)
                    return
                elif idx == 13:
                    return

    def _startup_settings_menu(self) -> None:
        idx = 0
        while True:
            hook_on = is_shell_hook_installed()
            timeout_label = "Tusa basana kadar" if self.config.startup_timeout <= 0 else f"{self.config.startup_timeout:.1f} sn (veya tus)"
            items = [
                f"Terminal Acilis Animasyonu (~/.zshrc): {'ACIK' if (hook_on and self.config.startup_enabled) else 'KAPALI'}",
                f"Acilis Medyasi    : {_short_path(self.config.startup_media, 44)}",
                f"Sure / Cikma      : {timeout_label}",
                f"Acilis FPS        : {self.config.startup_fps}",
                "▶ Acilis Animasyonunu Simdi Onizle",
                "← Ana Menuye Don",
            ]
            self.stdscr.erase()
            h, w = self.stdscr.getmaxyx()
            _safe_addstr(self.stdscr, 1, 2, "ascii-paper :: Terminal Acilis Ayarlari (zsh)", curses.color_pair(1) | curses.A_BOLD)
            _safe_addstr(self.stdscr, 2, 2, "─" * max(10, w - 4), curses.A_DIM)
            for i, text in enumerate(items):
                attr = curses.color_pair(6) | curses.A_BOLD if i == idx else 0
                _safe_addstr(self.stdscr, 4 + i, 3, f" {text} ".ljust(min(w - 6, 78)), attr)
            _safe_addstr(self.stdscr, h - 2, 2, "Enter: Sec/Degistir | Esc/q: Geri", curses.A_DIM)
            self.stdscr.refresh()

            key = self.stdscr.getch()
            if key in (27, ord("q")):
                return
            if key in (curses.KEY_UP, ord("k")):
                idx = (idx - 1) % len(items)
            elif key in (curses.KEY_DOWN, ord("j")):
                idx = (idx + 1) % len(items)
            elif key in (10, 13, curses.KEY_ENTER):
                if idx == 0:
                    new_state = not (hook_on and self.config.startup_enabled)
                    self.config.startup_enabled = new_state
                    save_config(self.config)
                    if new_state:
                        rc = install_shell_hook()
                        self._set_msg(f"Acilis kancasi eklendi: {rc.name}")
                    else:
                        rc, _ = remove_shell_hook()
                        self._set_msg(f"Acilis kancasi kaldirildi: {rc.name}")
                elif idx == 1:
                    chosen = self._choose_media_modal("Terminal Acilis Medyasi Sec", self.config.startup_media)
                    if chosen:
                        self.config.startup_media = chosen
                        save_config(self.config)
                        self._set_msg(f"Acilis medyasi guncellendi: {Path(chosen).name}")
                elif idx == 2:
                    val = self._prompt_input(
                        "Sure (saniye, 0 = herhangi bir tusa basana kadar):",
                        str(self.config.startup_timeout),
                    )
                    if val is not None:
                        try:
                            self.config.startup_timeout = max(0.0, float(val))
                            save_config(self.config)
                        except ValueError:
                            self._set_msg("Gecersiz sayi girildi.", error=True)
                elif idx == 3:
                    val = self._prompt_input("Acilis FPS (5 - 30):", str(self.config.startup_fps))
                    if val and val.isdigit():
                        self.config.startup_fps = int(val)
                        save_config(self.config)
                elif idx == 4:
                    media = self.config.startup_media or self.config.wallpaper_media
                    if media and Path(media).is_file():
                        self._run_in_suspended_terminal(
                            lambda: play_in_terminal(
                                media,
                                fps=self.config.startup_fps,
                                loop=True,
                                timeout=self.config.startup_timeout,
                                exit_on_any_key=True,
                                bg_filter=self.config.bg_filter,
                                bg_threshold=self.config.bg_threshold,
                                shimmer_fps=self.config.shimmer_fps,
                            )
                        )
                    else:
                        self._set_msg("Onizlenecek medya bulunamadi.", error=True)
                elif idx == 5:
                    return

    def _show_doctor(self) -> None:
        checks = run_diagnostics()
        self.stdscr.erase()
        h, w = self.stdscr.getmaxyx()
        _safe_addstr(self.stdscr, 1, 2, "ascii-paper :: Sistem Kontrolu (Doctor)", curses.color_pair(1) | curses.A_BOLD)
        _safe_addstr(self.stdscr, 2, 2, "─" * max(10, w - 4), curses.A_DIM)
        for i, item in enumerate(checks):
            status_txt = "[ OK ]" if item.ok else ("[WARN]" if not item.required else "[MISS]")
            color = curses.color_pair(3) if item.ok else (curses.color_pair(4) if not item.required else curses.color_pair(5))
            _safe_addstr(self.stdscr, 4 + i, 3, status_txt, color | curses.A_BOLD)
            _safe_addstr(self.stdscr, 4 + i, 11, f"{item.name:<30} {item.detail}")
        _safe_addstr(self.stdscr, h - 2, 2, "Geri donmek icin herhangi bir tusa bas...", curses.A_DIM)
        self.stdscr.refresh()
        self.stdscr.getch()

    def run(self) -> None:
        curses.curs_set(0)
        self.stdscr.keypad(True)
        selected = 0

        while True:
            status = get_wallpaper_status()
            autostart_on = is_autostart_enabled()
            hook_on = is_shell_hook_installed() and self.config.startup_enabled

            menu_items = [
                "■ Duvar Kagidini Durdur" if status.running else "▶ Hareketli ASCII Duvar Kagidini Baslat",
                "🎬 Duvar Kagidi Medyasi Sec (GIF / Video / Resim / Preset)",
                "⚙ Duvar Kagidi Ayarlari (mpv / --live, FPS, Sutun, Statik)",
                "💻 Terminal Acilis Ayarlari (zsh animasyon + tusla cikis)",
                "👁 Secili Medyayi Terminalde Onizle",
                f"🚀 Oturum Acilisinda Otomatik Baslat: {'ACIK' if autostart_on else 'KAPALI'}",
                "🧹 Render Onbellegini Temizle (Cache)",
                "🩺 Sistem Kontrolu (Doctor)",
                "✖ Cikis",
            ]

            self.stdscr.erase()
            h, w = self.stdscr.getmaxyx()

            # Header
            _safe_addstr(
                self.stdscr,
                1,
                2,
                f"╔══ ascii-paper v{__version__} · Animated Truecolor ASCII Studio ══╗",
                curses.color_pair(1) | curses.A_BOLD,
            )

            # Live Status Panel
            wp_state = f"CALISIYOR ({status.mode}, PID {status.pid})" if status.running else "DURDURULDU"
            wp_color = curses.color_pair(3) if status.running else curses.color_pair(5)
            _safe_addstr(self.stdscr, 3, 3, "Duvar Kagidi : ", curses.A_BOLD)
            _safe_addstr(self.stdscr, 3, 18, wp_state, wp_color | curses.A_BOLD)

            _safe_addstr(self.stdscr, 4, 3, "Aktif Medya  : ", curses.A_BOLD)
            _safe_addstr(self.stdscr, 4, 18, _short_path(self.config.wallpaper_media, max(20, w - 22)), curses.color_pair(2))

            _safe_addstr(self.stdscr, 5, 3, "Ayarlar      : ", curses.A_BOLD)
            shim_txt = "Sabit" if self.config.shimmer_fps <= 0 else f"{self.config.shimmer_fps:g}Hz"
            _safe_addstr(
                self.stdscr,
                5,
                18,
                f"Mod={self.config.wallpaper_mode} | BG={self.config.bg_filter} | FPS={self.config.wallpaper_fps} | Char={shim_txt} | Sutun={self.config.wallpaper_cols} | zsh={'ACIK' if hook_on else 'KAPALI'}",
                curses.A_DIM,
            )
            _safe_addstr(self.stdscr, 6, 2, "─" * max(10, w - 4), curses.A_DIM)

            # Main Menu
            for i, label in enumerate(menu_items):
                attr = curses.color_pair(6) | curses.A_BOLD if i == selected else 0
                _safe_addstr(self.stdscr, 8 + i, 3, f" {label} ".ljust(min(w - 6, 74)), attr)

            # Footer / Status Message
            msg_y = min(h - 2, 8 + len(menu_items) + 1)
            msg_attr = curses.color_pair(5) | curses.A_BOLD if self.message_is_error else curses.color_pair(4)
            _safe_addstr(self.stdscr, msg_y, 3, self.message, msg_attr)
            self.stdscr.refresh()

            key = self.stdscr.getch()
            if key in (ord("q"), 27):
                return
            if key in (curses.KEY_UP, ord("k")):
                selected = (selected - 1) % len(menu_items)
            elif key in (curses.KEY_DOWN, ord("j")):
                selected = (selected + 1) % len(menu_items)
            elif key in (10, 13, curses.KEY_ENTER):
                if selected == 0:
                    if status.running:
                        stop_wallpaper()
                        self._set_msg("Duvar kagidi durduruldu.")
                    else:
                        try:
                            new_st = start_wallpaper(
                                self.config,
                                progress_cb=lambda cur, tot: self._draw_progress(
                                    "ASCII video onbellege render ediliyor...", cur, tot
                                ),
                            )
                            self._set_msg(f"Duvar kagidi baslatildi ({new_st.mode}, PID {new_st.pid})!")
                        except Exception as exc:
                            self._set_msg(f"Hata: {exc}", error=True)
                elif selected == 1:
                    chosen = self._choose_media_modal("Duvar Kagidi Medyasi Sec", self.config.wallpaper_media)
                    if chosen:
                        self.config.wallpaper_media = chosen
                        save_config(self.config)
                        self._set_msg(f"Medya secildi: {Path(chosen).name} (Baslatmak icin 1. secenege bas)")
                elif selected == 2:
                    self._wallpaper_settings_menu()
                elif selected == 3:
                    self._startup_settings_menu()
                elif selected == 4:
                    media = self.config.wallpaper_media
                    if media and Path(media).is_file():
                        self._run_in_suspended_terminal(
                            lambda: play_in_terminal(
                                media,
                                fps=self.config.wallpaper_fps,
                                loop=True,
                                timeout=0.0,
                                exit_on_any_key=True,
                                bg_filter=self.config.bg_filter,
                                bg_threshold=self.config.bg_threshold,
                                shimmer_fps=self.config.shimmer_fps,
                            )
                        )
                    else:
                        self._set_msg("Onizlenecek medya bulunamadi.", error=True)
                elif selected == 5:
                    new_auto = not autostart_on
                    set_autostart(new_auto)
                    self.config.wallpaper_autostart = new_auto
                    save_config(self.config)
                    self._set_msg(f"Otomatik baslatma {'acildi' if new_auto else 'kapatildi'}.")
                elif selected == 6:
                    cnt, freed = clear_render_cache()
                    mb = freed / (1024 * 1024)
                    self._set_msg(f"Onbellek temizlendi: {cnt} dosya ({mb:.1f} MB).")
                elif selected == 7:
                    self._show_doctor()
                elif selected == 8:
                    return


def launch_tui() -> None:
    """Entry point for launching the interactive curses UI."""
    os.environ.setdefault("ESCDELAY", "25")
    curses.wrapper(lambda stdscr: AsciiPaperTUI(stdscr).run())
