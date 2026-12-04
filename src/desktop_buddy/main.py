"""Command-line and GUI entry point for Desktop Buddy."""

from __future__ import annotations

import sys
from collections.abc import Sequence

from desktop_buddy.core.application import run_application


def main(argv: Sequence[str] | None = None) -> int:
    """Launch Desktop Buddy and return the process exit code."""
    return run_application(argv=argv)


if __name__ == "__main__":
    raise SystemExit(main())
