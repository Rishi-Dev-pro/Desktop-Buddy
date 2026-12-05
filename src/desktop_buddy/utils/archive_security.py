"""Shared security primitives for inspecting and streaming untrusted ZIP archives."""

from __future__ import annotations

import re
import stat
import unicodedata
import zipfile
from collections.abc import Callable
from pathlib import Path

_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")
_WINDOWS_RESERVED_DEVICE_NAMES: frozenset[str] = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)
_WINDOWS_FORBIDDEN_PART_CHARS: frozenset[str] = frozenset('<>:"|?*')
_STREAM_CHUNK_BYTES = 64 * 1024


def validate_archive_file_bounds(
    archive_path: Path | str,
    *,
    max_archive_bytes: int,
    missing_message: str,
    empty_message: str,
    error_cls: type[Exception] = ValueError,
) -> tuple[Path, int]:
    """Ensure ``archive_path`` is a readable, non-empty regular file within ``max_archive_bytes``."""
    src_path = Path(archive_path)
    if not src_path.is_file():
        raise error_cls(missing_message)
    try:
        archive_size = src_path.stat().st_size
    except OSError as exc:
        raise error_cls(f"Unable to read archive ({type(exc).__name__}).") from exc

    if archive_size == 0:
        raise error_cls(empty_message)
    if archive_size > max_archive_bytes:
        raise error_cls(
            f"Archive exceeds {max_archive_bytes // (1024 * 1024)} MiB maximum size."
        )
    return src_path, archive_size


def validate_archive_entry_name(
    raw_name: str,
    *,
    is_dir: bool,
    error_cls: type[Exception] = ValueError,
) -> tuple[str, ...]:
    """Validate and split a ZIP member path, blocking traversal/drive/UNC/NUL escapes."""
    if not raw_name or "\x00" in raw_name:
        raise error_cls("Archive contains an empty or NUL-byte filename.")
    if raw_name.startswith(("/", "\\")) or raw_name.startswith("//") or raw_name.startswith("\\\\"):
        raise error_cls(f"Archive contains unsafe absolute or UNC path: '{raw_name}'.")
    if _WINDOWS_DRIVE_RE.match(raw_name) or ":" in raw_name:
        raise error_cls(f"Archive contains unsafe drive path: '{raw_name}'.")

    normalized = raw_name.replace("\\", "/")
    if is_dir:
        normalized = normalized.rstrip("/")
        if not normalized:
            return ()

    parts = normalized.split("/")
    for part in parts:
        if part in {"", ".", ".."}:
            raise error_cls(f"Archive contains unsafe relative or traversal path: '{raw_name}'.")
        if part.endswith((" ", ".")) or not part.strip():
            raise error_cls(
                f"Archive contains unsafe Windows trailing space/dot filename: '{raw_name}'."
            )
        if any(ord(ch) < 32 or ch in _WINDOWS_FORBIDDEN_PART_CHARS for ch in part):
            raise error_cls(
                f"Archive contains disallowed Windows filename characters: '{raw_name}'."
            )
        base_stem = part.split(".", 1)[0].rstrip(" ").upper()
        if base_stem in _WINDOWS_RESERVED_DEVICE_NAMES:
            raise error_cls(
                f"Archive contains reserved Windows DOS device name: '{raw_name}'."
            )
    return tuple(parts)


def check_archive_entry_security(
    info: zipfile.ZipInfo,
    *,
    max_single_file_bytes: int,
    max_compression_ratio: float,
    error_cls: type[Exception] = ValueError,
) -> tuple[tuple[str, ...], bool]:
    """Validate ZIP member encryption flags, symlinks, file caps, and compression bombs."""
    is_dir = info.is_dir()
    if info.flag_bits & 0x1:
        raise error_cls(f"Encrypted archive entries are not supported ('{info.filename}').")

    unix_mode = (info.external_attr >> 16) & 0o170000
    if stat.S_ISLNK(unix_mode):
        raise error_cls(f"Archive symlinks are forbidden ('{info.filename}').")
    if unix_mode != 0 and not (stat.S_ISREG(unix_mode) or stat.S_ISDIR(unix_mode)):
        raise error_cls(
            f"Archive contains unsupported special filesystem entry ('{info.filename}')."
        )

    parts = validate_archive_entry_name(info.filename, is_dir=is_dir, error_cls=error_cls)
    if not is_dir:
        if info.file_size < 0 or info.file_size > max_single_file_bytes:
            raise error_cls(
                f"Archive file '{info.filename}' exceeds single-file size limit "
                f"({max_single_file_bytes // (1024 * 1024)} MiB)."
            )
        if info.file_size > 0 and info.compress_size <= 0:
            raise error_cls(f"Archive entry '{info.filename}' has invalid compressed size.")
        if info.file_size > 64 * 1024 and info.compress_size > 0:
            ratio = info.file_size / float(info.compress_size)
            if ratio > max_compression_ratio:
                raise error_cls(
                    f"Archive entry '{info.filename}' rejected due to suspicious compression ratio ({ratio:.1f}x)."
                )
    return parts, is_dir


def collect_validated_archive_entries(
    zf: zipfile.ZipFile,
    *,
    max_files: int,
    max_uncompressed_bytes: int,
    max_single_file_bytes: int,
    max_compression_ratio: float,
    empty_error: str = "Archive contains no files.",
    error_cls: type[Exception] = ValueError,
    cancel_check: Callable[[], bool] | None = None,
    cancel_cls: type[Exception] | None = None,
) -> list[tuple[zipfile.ZipInfo, tuple[str, ...]]]:
    """Scan all ZIP members upfront for count, path safety, case collisions, and declared size."""
    infos = zf.infolist()
    if not infos:
        raise error_cls("Archive is empty.")
    if len(infos) > max_files:
        raise error_cls(f"Archive contains too many entries ({len(infos)} > {max_files}).")

    seen_entries: set[str] = set()
    seen_dirs: set[str] = set()
    seen_files: set[str] = set()
    total_declared = 0
    file_entries: list[tuple[zipfile.ZipInfo, tuple[str, ...]]] = []

    for info in infos:
        if cancel_check and cancel_check():
            raise (cancel_cls or error_cls)("Operation was canceled.")
        parts, is_dir = check_archive_entry_security(
            info,
            max_single_file_bytes=max_single_file_bytes,
            max_compression_ratio=max_compression_ratio,
            error_cls=error_cls,
        )
        if not parts:
            continue
        canon_parts = [unicodedata.normalize("NFC", part).casefold() for part in parts]
        lower_key = "/".join(canon_parts)
        if lower_key in seen_entries:
            raise error_cls(f"Archive contains duplicate or case-colliding path: '{info.filename}'.")
        ancestors = ["/".join(canon_parts[:idx]) for idx in range(1, len(canon_parts))]
        if (
            any(anc in seen_files for anc in ancestors)
            or (is_dir and lower_key in seen_files)
            or (not is_dir and lower_key in seen_dirs)
        ):
            raise error_cls(f"Archive contains file/directory path collision: '{info.filename}'.")
        seen_entries.add(lower_key)
        seen_dirs.update(ancestors)
        if is_dir:
            seen_dirs.add(lower_key)
        else:
            seen_files.add(lower_key)

        if not is_dir:
            total_declared += info.file_size
            if total_declared > max_uncompressed_bytes:
                raise error_cls(
                    f"Archive uncompressed size exceeds limit "
                    f"({max_uncompressed_bytes // (1024 * 1024)} MiB)."
                )
            file_entries.append((info, parts))

    if not file_entries:
        raise error_cls(empty_error)
    return file_entries


def stream_archive_entry(
    zf: zipfile.ZipFile,
    info: zipfile.ZipInfo,
    dest_path: Path,
    *,
    staging_root: Path,
    max_single_file_bytes: int,
    max_uncompressed_bytes: int,
    total_written: int,
    error_cls: type[Exception] = ValueError,
    cancel_check: Callable[[], bool] | None = None,
    cancel_cls: type[Exception] | None = None,
) -> int:
    """Stream one ZIP member safely into ``dest_path`` enforcing byte ceilings during read."""
    resolved_root = staging_root.resolve()
    resolved_dest = dest_path.resolve()
    if not resolved_dest.is_relative_to(resolved_root):
        raise error_cls(f"Unsafe target path resolved for '{info.filename}'.")
    resolved_dest.parent.mkdir(parents=True, exist_ok=True)

    written_for_file = 0
    new_total = total_written
    with zf.open(info, "r") as src, resolved_dest.open("wb") as dst:
        while True:
            if cancel_check and cancel_check():
                raise (cancel_cls or error_cls)("Operation was canceled.")
            chunk = src.read(_STREAM_CHUNK_BYTES)
            if not chunk:
                break
            written_for_file += len(chunk)
            new_total += len(chunk)
            if written_for_file > info.file_size or written_for_file > max_single_file_bytes:
                raise error_cls(
                    f"Archive member '{info.filename}' exceeded declared or maximum file size during extraction."
                )
            if new_total > max_uncompressed_bytes:
                raise error_cls("Archive exceeded maximum total extracted size during extraction.")
            dst.write(chunk)
    return new_total
