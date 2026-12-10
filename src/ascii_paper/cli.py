"""Command-line interface for ascii-paper."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .config import AppConfig, list_presets, load_config, save_config
from .doctor import run_diagnostics
from .player import play_in_terminal
from .renderer import clear_render_cache
from .shell_hook import (
    default_shell_rc,
    install_shell_hook,
    is_shell_hook_installed,
    remove_shell_hook,
)
from .tui import launch_tui
from .wallpaper import (
    get_wallpaper_status,
    is_autostart_enabled,
    set_autostart,
    set_static_wallpaper,
    start_wallpaper,
    stop_wallpaper,
)


def _print_progress(current: int, total: int) -> None:
    pct = min(100, int(round((current / float(max(1, total))) * 100)))
    sys.stdout.write(f"\rRendering ASCII wallpaper... {pct:3d}% ({current}/{total})")
    sys.stdout.flush()
    if current >= total:
        sys.stdout.write("\n")


def _parse_bool(val: str) -> bool:
    low = val.strip().lower()
    if low in ("1", "true", "yes", "on", "evet"):
        return True
    if low in ("0", "false", "no", "off", "hayir"):
        return False
    raise ValueError(f"Invalid boolean value: {val}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ascii-paper",
        description="Animated Truecolor ASCII wallpaper & terminal startup studio for Linux Mint / X11.",
    )
    parser.add_argument("--version", action="version", version=f"ascii-paper {__version__}")

    sub = parser.add_subparsers(dest="command")

    # TUI
    sub.add_parser("tui", help="Launch the interactive terminal settings UI (default when no args)")

    # Wallpaper subcommands
    wp = sub.add_parser("wallpaper", help="Manage animated or static ASCII desktop wallpaper")
    wp_sub = wp.add_subparsers(dest="wp_action", required=True)

    wp_start = wp_sub.add_parser("start", help="Start animated ASCII wallpaper")
    wp_start.add_argument("media", nargs="?", help="Optional image/GIF/video path (uses config default if omitted)")
    wp_start.add_argument("--live", action="store_true", help="Use live embedded terminal mode instead of cached mpv")
    wp_start.add_argument("--mpv", action="store_true", help="Force cached mpv mode")
    wp_start.add_argument("--fps", type=int, help="Target FPS (5-30)")
    wp_start.add_argument("--shimmer-fps", type=float, help="Character refresh rate in Hz (0 = static, default 15.0)")
    wp_start.add_argument("--cols", type=int, help="ASCII column width (40-480, default 320)")
    wp_start.add_argument("--bg-filter", choices=["off", "white", "auto"], help="Background suppression mode (character-only)")
    wp_start.add_argument("--intro", action="store_true", help="Enable low->high column ramp intro animation")
    wp_start.add_argument("--no-intro", action="store_true", help="Skip low->high column ramp intro animation")
    wp_start.add_argument("--quiet", action="store_true", help="Suppress progress output")

    wp_sub.add_parser("stop", help="Stop running animated ASCII wallpaper")
    wp_sub.add_parser("status", help="Show current wallpaper status")

    wp_static = wp_sub.add_parser("static", help="Render & set a static high-res ASCII Cinnamon wallpaper")
    wp_static.add_argument("media", nargs="?", help="Optional image/GIF/video path")
    wp_static.add_argument("--cols", type=int, help="ASCII column width")
    wp_static.add_argument("--bg-filter", choices=["off", "white", "auto"], help="Background suppression mode")

    # Terminal player
    play_p = sub.add_parser("play", help="Play any image, GIF, or video as shimmering Truecolor ASCII in terminal")
    play_p.add_argument("media", nargs="?", help="Media path (uses configured media if omitted)")
    play_p.add_argument("--fps", type=int, help="Playback FPS")
    play_p.add_argument("--shimmer-fps", type=float, help="Character refresh rate in Hz (0 = static, default 15.0)")
    play_p.add_argument("--loop", action="store_true", help="Loop playback continuously")
    play_p.add_argument("--no-loop", action="store_true", help="Play once and exit")
    play_p.add_argument("--timeout", type=float, default=0.0, help="Auto-exit after N seconds (0 = wait for keypress)")
    play_p.add_argument("--bg-filter", choices=["off", "white", "auto"], help="Background suppression mode")
    play_p.add_argument("--bg-threshold", type=int, help="White background threshold (160-250)")
    play_p.add_argument("--intro", action="store_true", help="Ramp ASCII columns low->high at start")
    play_p.add_argument("--intro-duration", type=float, default=1.8, help="Duration in seconds for --intro ramp")
    play_p.add_argument("--fullscreen", action="store_true", help="Hide bottom hint bar (used by --live wallpaper mode)")

    # Shell startup entrypoint
    sub.add_parser("startup", help="Run configured terminal startup ASCII animation (called from ~/.zshrc)")

    # Shell hook management
    hook_p = sub.add_parser("hook", help="Manage ~/.zshrc / ~/.bashrc startup hook")
    hook_p.add_argument("action", choices=["install", "remove", "status"])
    hook_p.add_argument("--rc", help="Custom shell rc file path")

    # Login autostart management
    auto_p = sub.add_parser("autostart", help="Manage desktop login autostart (.desktop)")
    auto_p.add_argument("action", choices=["enable", "disable", "status"])

    # Config management
    cfg_p = sub.add_parser("config", help="Inspect or update saved configuration")
    cfg_sub = cfg_p.add_subparsers(dest="cfg_action", required=True)
    cfg_sub.add_parser("show", help="Print current configuration as JSON")
    cfg_set = cfg_sub.add_parser("set", help="Update a configuration key")
    cfg_set.add_argument("key", help="Configuration field name")
    cfg_set.add_argument("value", help="New value")

    # Presets, cache, doctor
    sub.add_parser("presets", help="List built-in and user ASCII presets")

    cache_p = sub.add_parser("cache", help="Manage rendered ASCII video cache")
    cache_p.add_argument("action", choices=["clear"])

    sub.add_parser("doctor", help="Check system dependencies (ffmpeg, mpv, xwinwrap, fonts, X11)")

    return parser


def _cmd_config_set(cfg: AppConfig, key: str, value: str) -> AppConfig:
    if key not in AppConfig.__dataclass_fields__:
        valid = ", ".join(sorted(AppConfig.__dataclass_fields__))
        raise ValueError(f"Unknown config key '{key}'. Valid keys: {valid}")

    current = getattr(cfg, key)
    if isinstance(current, bool):
        parsed = _parse_bool(value)
    elif isinstance(current, int):
        parsed = int(value)
    elif isinstance(current, float):
        parsed = float(value)
    else:
        parsed = str(Path(value).expanduser().resolve()) if key.endswith("_media") and Path(value).expanduser().exists() else value

    setattr(cfg, key, parsed)
    save_config(cfg)
    return cfg


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command is None or args.command == "tui":
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            parser.print_help()
            return 0
        launch_tui()
        return 0

    cfg = load_config()

    try:
        if args.command == "wallpaper":
            if args.wp_action == "start":
                live_override: bool | None = None
                if args.live:
                    live_override = True
                elif args.mpv:
                    live_override = False
                intro_override: bool | None = None
                if args.intro:
                    intro_override = True
                elif args.no_intro:
                    intro_override = False
                if args.media:
                    cfg.wallpaper_media = str(Path(args.media).expanduser().resolve())
                    save_config(cfg)
                st = start_wallpaper(
                    cfg,
                    media_override=args.media,
                    live_override=live_override,
                    fps_override=args.fps,
                    cols_override=args.cols,
                    bg_filter_override=args.bg_filter,
                    shimmer_fps_override=args.shimmer_fps,
                    intro_override=intro_override,
                    progress_cb=None if args.quiet else _print_progress,
                )
                if not args.quiet:
                    print(f"Wallpaper started [{st.mode}] (PID {st.pid}): {st.media}")
                return 0

            if args.wp_action == "stop":
                stopped = stop_wallpaper()
                print("Wallpaper stopped." if stopped else "No active ascii-paper wallpaper running.")
                return 0

            if args.wp_action == "status":
                st = get_wallpaper_status()
                if st.running:
                    print(f"RUNNING | mode={st.mode} | pid={st.pid} | media={st.media}")
                else:
                    print("STOPPED")
                return 0

            if args.wp_action == "static":
                out = set_static_wallpaper(
                    cfg,
                    media_override=args.media,
                    cols_override=args.cols,
                    bg_filter_override=args.bg_filter,
                )
                print(f"Static ASCII wallpaper applied: {out}")
                return 0

        if args.command == "play":
            media = args.media or cfg.wallpaper_media
            if not media:
                print("No media specified and no default preset found.", file=sys.stderr)
                return 1
            should_loop = not args.no_loop if (args.loop or not args.no_loop) else False
            play_in_terminal(
                media_path=media,
                fps=args.fps or cfg.startup_fps,
                loop=should_loop,
                timeout=args.timeout,
                exit_on_any_key=not args.fullscreen,
                fullscreen=args.fullscreen,
                bg_filter=args.bg_filter or cfg.bg_filter,
                bg_threshold=args.bg_threshold or cfg.bg_threshold,
                shimmer_fps=cfg.shimmer_fps if args.shimmer_fps is None else args.shimmer_fps,
                intro_ramp=args.intro,
                intro_duration=args.intro_duration,
            )
            return 0

        if args.command == "startup":
            if not cfg.startup_enabled:
                return 0
            media = cfg.startup_media or cfg.wallpaper_media
            if not media or not Path(media).is_file():
                return 0
            play_in_terminal(
                media_path=media,
                fps=cfg.startup_fps,
                loop=True,
                timeout=cfg.startup_timeout,
                exit_on_any_key=True,
                fullscreen=False,
                bg_filter=cfg.bg_filter,
                bg_threshold=cfg.bg_threshold,
                shimmer_fps=cfg.shimmer_fps,
            )
            return 0

        if args.command == "hook":
            rc = Path(args.rc).expanduser() if args.rc else default_shell_rc()
            if args.action == "install":
                target = install_shell_hook(rc)
                cfg.startup_enabled = True
                save_config(cfg)
                print(f"Installed startup hook in {target}")
            elif args.action == "remove":
                target, removed = remove_shell_hook(rc)
                cfg.startup_enabled = False
                save_config(cfg)
                print(f"Removed startup hook from {target}" if removed else f"No hook found in {target}")
            else:
                installed = is_shell_hook_installed(rc)
                print(f"{rc}: {'INSTALLED' if installed else 'NOT INSTALLED'} (config startup_enabled={cfg.startup_enabled})")
            return 0

        if args.command == "autostart":
            if args.action == "enable":
                path = set_autostart(True)
                cfg.wallpaper_autostart = True
                save_config(cfg)
                print(f"Autostart enabled: {path}")
            elif args.action == "disable":
                path = set_autostart(False)
                cfg.wallpaper_autostart = False
                save_config(cfg)
                print(f"Autostart disabled: {path}")
            else:
                print("ENABLED" if is_autostart_enabled() else "DISABLED")
            return 0

        if args.command == "config":
            if args.cfg_action == "show":
                print(json.dumps(cfg.to_dict(), indent=2, ensure_ascii=False))
                return 0
            if args.cfg_action == "set":
                updated = _cmd_config_set(cfg, args.key, args.value)
                print(f"Updated {args.key} = {getattr(updated, args.key)}")
                return 0

        if args.command == "presets":
            presets = list_presets()
            if not presets:
                print("No presets found.")
                return 0
            for p in presets:
                print(f"- {p.name}: {p}")
            return 0

        if args.command == "cache":
            count, freed = clear_render_cache()
            print(f"Cleared {count} cached file(s), freed {freed / (1024 * 1024):.2f} MB.")
            return 0

        if args.command == "doctor":
            checks = run_diagnostics()
            all_req_ok = True
            for item in checks:
                tag = "[ OK ]" if item.ok else ("[WARN]" if not item.required else "[MISS]")
                print(f"{tag} {item.name:<32} {item.detail}")
                if item.required and not item.ok:
                    all_req_ok = False
            return 0 if all_req_ok else 1

    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
