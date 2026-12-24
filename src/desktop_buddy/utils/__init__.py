"""Shared utility helpers for Desktop Buddy."""

from desktop_buddy.utils.archive_security import (
    check_archive_entry_security,
    collect_validated_archive_entries,
    stream_archive_entry,
    validate_archive_entry_name,
    validate_archive_file_bounds,
)
from desktop_buddy.utils.atomic_io import (
    atomic_write_bytes,
    atomic_write_text,
)
from desktop_buddy.utils.paths import (
    get_app_data_dir,
    get_config_file_path,
    get_log_file_path,
    get_logs_dir,
)

__all__ = [
    "atomic_write_bytes",
    "atomic_write_text",
    "check_archive_entry_security",
    "collect_validated_archive_entries",
    "get_app_data_dir",
    "get_config_file_path",
    "get_log_file_path",
    "get_logs_dir",
    "stream_archive_entry",
    "validate_archive_entry_name",
    "validate_archive_file_bounds",
]
