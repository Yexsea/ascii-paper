"""Allow running ascii-paper via `python3 -m ascii_paper`."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
