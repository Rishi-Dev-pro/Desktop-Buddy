"""Shared pytest fixtures for Desktop Buddy tests."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest

# Force offscreen Qt platform before any PySide6 widgets are instantiated.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from desktop_buddy.logging.logger import shutdown_logging


@pytest.fixture(autouse=True)
def cleanup_logging_handlers() -> Iterator[None]:
    """Ensure rotating file handlers are closed after each test on Windows."""
    yield
    shutdown_logging()
