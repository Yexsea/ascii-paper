"""Safe, idempotent ~/.zshrc and ~/.bashrc startup hook manager."""

from __future__ import annotations

import os
import re
from pathlib import Path

START_MARKER = "# >>> ascii-paper >>>"
END_MARKER = "# <<< ascii-paper <<<"

HOOK_BLOCK = f"""{START_MARKER}
if [[ -t 0 && -t 1 && "${{TERM:-dumb}}" != "dumb" && -z "${{ASCII_PAPER_DISABLE:-}}" && -z "${{TMUX:-}}" ]]; then
  command -v ascii-paper >/dev/null 2>&1 && ascii-paper startup
fi
{END_MARKER}
"""

_BLOCK_RE = re.compile(
    rf"\n?{re.escape(START_MARKER)}.*?{re.escape(END_MARKER)}\n?",
    flags=re.DOTALL,
)


def default_shell_rc() -> Path:
    shell = os.environ.get("SHELL", "")
    if shell.endswith("bash"):
        return Path.home() / ".bashrc"
    return Path.home() / ".zshrc"


def is_shell_hook_installed(rc_path: Path | None = None) -> bool:
    target = rc_path or default_shell_rc()
    if not target.is_file():
        return False
    text = target.read_text(encoding="utf-8", errors="replace")
    return START_MARKER in text and END_MARKER in text


def install_shell_hook(rc_path: Path | None = None) -> Path:
    """Append or refresh the ascii-paper startup block in the user's shell rc."""
    target = rc_path or default_shell_rc()
    existing = target.read_text(encoding="utf-8", errors="replace") if target.is_file() else ""
    cleaned = _BLOCK_RE.sub("\n", existing).rstrip()
    updated = f"{cleaned}\n\n{HOOK_BLOCK}" if cleaned else HOOK_BLOCK
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(updated, encoding="utf-8")
    return target


def remove_shell_hook(rc_path: Path | None = None) -> tuple[Path, bool]:
    """Remove the ascii-paper startup block from the shell rc file."""
    target = rc_path or default_shell_rc()
    if not target.is_file():
        return target, False
    existing = target.read_text(encoding="utf-8", errors="replace")
    if START_MARKER not in existing:
        return target, False
    cleaned = _BLOCK_RE.sub("\n", existing).rstrip() + "\n"
    target.write_text(cleaned, encoding="utf-8")
    return target, True
