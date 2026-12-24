"""Shared atomic file write helpers with flush, os.fsync, and temp-file cleanup."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path


def atomic_write_bytes(dest: Path, payload: bytes) -> None:
    """Write ``payload`` to ``dest`` atomically via a same-directory temp file and fsync."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{dest.name}.",
        suffix=".tmp",
        dir=str(dest.parent),
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, dest)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def atomic_write_text(dest: Path, text: str, *, encoding: str = "utf-8") -> None:
    """Encode ``text`` as UTF-8 bytes and persist via :func:`atomic_write_bytes`."""
    atomic_write_bytes(dest, text.encode(encoding))
