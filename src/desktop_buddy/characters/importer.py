"""Security-hardened ZIP importer and media validator for custom character packs."""

from __future__ import annotations

import logging
import re
import shutil
import stat
import tempfile
import zipfile
from collections.abc import Callable
from pathlib import Path

from desktop_buddy.characters.asset_loader import inspect_media_file
from desktop_buddy.characters.manifest import load_character_manifest
from desktop_buddy.characters.models import (
    CharacterManifest,
    CharacterSummary,
    CharacterValidationError,
)
from desktop_buddy.characters.registry import (
    MANIFEST_FILENAMES,
    CharacterRegistry,
    manifest_to_summary,
)

logger = logging.getLogger("desktop_buddy.characters.importer")

MAX_ARCHIVE_BYTES: int = 15 * 1024 * 1024  # 15 MiB compressed archive cap
MAX_UNCOMPRESSED_BYTES: int = 32 * 1024 * 1024  # 32 MiB extracted payload cap
MAX_SINGLE_FILE_BYTES: int = 4 * 1024 * 1024  # 4 MiB single file cap
MAX_ARCHIVE_FILES: int = 320
MAX_COMPRESSION_RATIO: float = 100.0
_STREAM_CHUNK_BYTES: int = 64 * 1024

_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")
_ALLOWED_ASSET_SUFFIXES = frozenset({".png", ".gif"})


class CharacterImportError(CharacterValidationError):
    """Raised when a custom character ZIP archive fails security or format checks."""


class CharacterImportCanceled(CharacterImportError):
    """Raised cleanly when user cancels an in-progress character pack import."""


def _validate_archive_entry_name(raw_name: str, *, is_dir: bool) -> tuple[str, ...]:
    """Validate and split a raw ZIP member path, blocking traversal/drive/UNC escapes."""
    if not raw_name or "\x00" in raw_name:
        raise CharacterImportError("Archive contains an empty or NUL-byte filename.")
    if raw_name.startswith(("/", "\\")) or raw_name.startswith("//") or raw_name.startswith("\\\\"):
        raise CharacterImportError(f"Archive contains unsafe absolute or UNC path: '{raw_name}'.")
    if _WINDOWS_DRIVE_RE.match(raw_name) or ":" in raw_name:
        raise CharacterImportError(f"Archive contains unsafe drive path: '{raw_name}'.")

    normalized = raw_name.replace("\\", "/")
    if is_dir:
        normalized = normalized.rstrip("/")
        if not normalized:
            return ()

    parts = normalized.split("/")
    for part in parts:
        if part in {"", ".", ".."}:
            raise CharacterImportError(
                f"Archive contains unsafe relative or traversal path: '{raw_name}'."
            )
    return tuple(parts)


def _check_entry_security(info: zipfile.ZipInfo) -> tuple[tuple[str, ...], bool]:
    """Validate ZIP metadata bits, symlinks, file caps, and compression bombs cleanly."""
    is_dir = info.is_dir()
    if info.flag_bits & 0x1:
        raise CharacterImportError(
            f"Encrypted archive entries are not supported ('{info.filename}')."
        )

    unix_mode = (info.external_attr >> 16) & 0o170000
    if stat.S_ISLNK(unix_mode):
        raise CharacterImportError(f"Archive symlinks are forbidden ('{info.filename}').")
    if unix_mode != 0 and not (stat.S_ISREG(unix_mode) or stat.S_ISDIR(unix_mode)):
        raise CharacterImportError(
            f"Archive contains unsupported special filesystem entry ('{info.filename}')."
        )

    parts = _validate_archive_entry_name(info.filename, is_dir=is_dir)
    if not is_dir:
        if info.file_size < 0 or info.file_size > MAX_SINGLE_FILE_BYTES:
            raise CharacterImportError(
                f"Archive file '{info.filename}' exceeds single-file size limit ({MAX_SINGLE_FILE_BYTES // (1024 * 1024)} MiB)."
            )
        if info.file_size > 0 and info.compress_size <= 0:
            raise CharacterImportError(
                f"Archive entry '{info.filename}' has invalid compressed size."
            )
        if info.file_size > 64 * 1024 and info.compress_size > 0:
            ratio = info.file_size / float(info.compress_size)
            if ratio > MAX_COMPRESSION_RATIO:
                raise CharacterImportError(
                    f"Archive entry '{info.filename}' rejected due to suspicious compression ratio ({ratio:.1f}x)."
                )
    return parts, is_dir


def _extract_validated_entries(
    zf: zipfile.ZipFile,
    staging_root: Path,
    *,
    cancel_check: Callable[[], bool] | None,
) -> Path:
    """Validate member paths/limits and extract into isolated ``staging_root`` cleanly."""
    infos = zf.infolist()
    if not infos:
        raise CharacterImportError("Character archive is empty.")
    if len(infos) > MAX_ARCHIVE_FILES:
        raise CharacterImportError(
            f"Archive contains too many entries ({len(infos)} > {MAX_ARCHIVE_FILES})."
        )

    seen_lower: set[str] = set()
    total_declared = 0
    file_entries: list[tuple[zipfile.ZipInfo, tuple[str, ...]]] = []

    for info in infos:
        if cancel_check and cancel_check():
            raise CharacterImportCanceled("Character import was canceled.")
        parts, is_dir = _check_entry_security(info)
        if not parts:
            continue
        lower_key = "/".join(parts).lower()
        if lower_key in seen_lower:
            raise CharacterImportError(
                f"Archive contains duplicate or case-colliding path: '{info.filename}'."
            )
        seen_lower.add(lower_key)

        if not is_dir:
            total_declared += info.file_size
            if total_declared > MAX_UNCOMPRESSED_BYTES:
                raise CharacterImportError(
                    f"Archive uncompressed size exceeds limit ({MAX_UNCOMPRESSED_BYTES // (1024 * 1024)} MiB)."
                )
            file_entries.append((info, parts))

    if not file_entries:
        raise CharacterImportError("Character archive contains no files.")

    # Locate single manifest either at root or inside one top-level character directory.
    root_manifests = [parts for _, parts in file_entries if len(parts) == 1 and parts[0].lower() in MANIFEST_FILENAMES]
    nested_manifests = [parts for _, parts in file_entries if len(parts) == 2 and parts[1].lower() in MANIFEST_FILENAMES]

    strip_prefix: str | None = None
    if len(root_manifests) == 1 and not nested_manifests:
        manifest_rel = root_manifests[0]
    elif len(nested_manifests) == 1 and not root_manifests:
        strip_prefix = nested_manifests[0][0]
        manifest_rel = nested_manifests[0]
    else:
        raise CharacterImportError(
            "Character archive must contain exactly one character.json or buddy.json manifest."
        )

    pack_stage_dir = (staging_root / "staged_pack").resolve()
    pack_stage_dir.mkdir(parents=True, exist_ok=True)
    actual_total_written = 0

    for info, parts in file_entries:
        if cancel_check and cancel_check():
            raise CharacterImportCanceled("Character import was canceled.")
        if strip_prefix is not None:
            if parts[0] != strip_prefix or len(parts) < 2:
                raise CharacterImportError(
                    f"Unexpected file outside character pack folder: '{info.filename}'."
                )
            rel_parts = parts[1:]
        else:
            rel_parts = parts

        rel_path = Path(*rel_parts)
        is_manifest = rel_parts == (manifest_rel[-1],)
        suffix = rel_path.suffix.lower()
        if not is_manifest and suffix not in _ALLOWED_ASSET_SUFFIXES:
            raise CharacterImportError(
                f"Unsupported file type in character archive: '{'/'.join(rel_parts)}'."
            )

        dest_path = (pack_stage_dir / rel_path).resolve()
        if not dest_path.is_relative_to(pack_stage_dir):
            raise CharacterImportError(f"Unsafe target path resolved for '{info.filename}'.")
        dest_path.parent.mkdir(parents=True, exist_ok=True)

        written_for_file = 0
        with zf.open(info, "r") as src, dest_path.open("wb") as dst:
            while True:
                if cancel_check and cancel_check():
                    raise CharacterImportCanceled("Character import was canceled.")
                chunk = src.read(_STREAM_CHUNK_BYTES)
                if not chunk:
                    break
                written_for_file += len(chunk)
                actual_total_written += len(chunk)
                if written_for_file > info.file_size or written_for_file > MAX_SINGLE_FILE_BYTES:
                    raise CharacterImportError(
                        f"Archive member '{info.filename}' exceeded declared or maximum file size during extraction."
                    )
                if actual_total_written > MAX_UNCOMPRESSED_BYTES:
                    raise CharacterImportError(
                        "Archive exceeded maximum total extracted size during extraction."
                    )
                dst.write(chunk)

    return pack_stage_dir


def _validate_staged_media_and_assets(
    manifest: CharacterManifest,
    pack_stage_dir: Path,
    manifest_file: Path,
    *,
    cancel_check: Callable[[], bool] | None,
) -> None:
    """Validate every decoded media file signature, dimensions, and strict file cleanliness."""
    referenced: set[Path] = {manifest_file.resolve()}
    for anim in manifest.animations.values():
        for frame_path in anim.frame_paths:
            if cancel_check and cancel_check():
                raise CharacterImportCanceled("Character import was canceled.")
            resolved = frame_path.resolve()
            referenced.add(resolved)
            ok, reason, _meta = inspect_media_file(
                resolved,
                expected_width=manifest.canvas_width,
                expected_height=manifest.canvas_height,
            )
            if not ok:
                raise CharacterImportError(
                    f"Invalid animation image '{frame_path.name}' ({reason})."
                )

    if manifest.preview_path is not None:
        resolved_prev = manifest.preview_path.resolve()
        referenced.add(resolved_prev)
        ok, reason, _meta = inspect_media_file(resolved_prev)
        if not ok:
            raise CharacterImportError(f"Invalid preview image ({reason}).")

    actual_files = {p.resolve() for p in pack_stage_dir.rglob("*") if p.is_file()}
    unexpected = actual_files - referenced
    if unexpected:
        sample = sorted(str(p.relative_to(pack_stage_dir)) for p in unexpected)[0]
        raise CharacterImportError(
            f"Archive contains unexpected unreferenced file: '{sample}'."
        )


def import_character_zip(
    archive_path: Path | str,
    *,
    custom_dir: Path | str | None = None,
    app_data_dir: Path | str | None = None,
    builtin_dir: Path | str | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> CharacterSummary:
    """Validate and atomically install a custom character ZIP into per-user storage."""
    src_path = Path(archive_path)
    if not src_path.is_file():
        raise CharacterImportError("Selected character archive file does not exist.")
    try:
        archive_size = src_path.stat().st_size
    except OSError as exc:
        raise CharacterImportError(f"Unable to read character archive ({type(exc).__name__}).") from exc

    if archive_size == 0:
        raise CharacterImportError("Character archive is empty.")
    if archive_size > MAX_ARCHIVE_BYTES:
        raise CharacterImportError(
            f"Character archive exceeds {MAX_ARCHIVE_BYTES // (1024 * 1024)} MiB maximum size."
        )

    registry = CharacterRegistry(
        builtin_dir=builtin_dir,
        custom_dir=custom_dir,
        app_data_dir=app_data_dir,
    )
    registry.custom_dir.mkdir(parents=True, exist_ok=True)
    # Stage temp folder next to custom_dir so final move is same-filesystem atomic rename when possible.
    stage_parent = registry.custom_dir.parent

    with tempfile.TemporaryDirectory(prefix=".import_stage_", dir=str(stage_parent)) as stage_tmp:
        staging_root = Path(stage_tmp)
        try:
            with zipfile.ZipFile(src_path, "r") as zf:
                pack_stage_dir = _extract_validated_entries(zf, staging_root, cancel_check=cancel_check)
        except zipfile.BadZipFile as exc:
            raise CharacterImportError("Selected file is not a valid ZIP archive.") from exc
        except CharacterImportError:
            raise
        except OSError as exc:
            raise CharacterImportError(f"Failed reading ZIP archive ({type(exc).__name__}).") from exc

        manifest_file = next(
            (pack_stage_dir / name for name in MANIFEST_FILENAMES if (pack_stage_dir / name).is_file()),
            None,
        )
        if manifest_file is None:
            raise CharacterImportError("Missing character.json or buddy.json inside staged pack.")

        try:
            manifest = load_character_manifest(
                manifest_file,
                verify_files_exist=True,
                require_mandatory_states=True,
                is_builtin=False,
            )
        except CharacterValidationError as exc:
            raise CharacterImportError(str(exc)) from exc

        _validate_staged_media_and_assets(
            manifest,
            pack_stage_dir,
            manifest_file,
            cancel_check=cancel_check,
        )

        existing = registry.discover_manifests()
        if manifest.character_id in existing:
            raise CharacterImportError(
                f"Character ID '{manifest.character_id}' already exists. Remove the existing pack or choose a unique ID."
            )

        target_dir = (registry.custom_dir / manifest.character_id).resolve()
        if not target_dir.is_relative_to(registry.custom_dir.resolve()):
            raise CharacterImportError("Refused unsafe target installation path.")
        if target_dir.exists():
            raise CharacterImportError(
                f"Target folder for '{manifest.character_id}' already exists."
            )

        if cancel_check and cancel_check():
            raise CharacterImportCanceled("Character import was canceled.")

        installed_ok = False
        try:
            shutil.move(str(pack_stage_dir), str(target_dir))
            installed_ok = True
        except OSError as exc:
            if not installed_ok and target_dir.exists():
                shutil.rmtree(target_dir, ignore_errors=True)
            raise CharacterImportError(
                f"Failed installing character pack ({type(exc).__name__})."
            ) from exc

    reloaded = registry.load_manifest(manifest.character_id)
    if reloaded is None:
        shutil.rmtree(registry.custom_dir / manifest.character_id, ignore_errors=True)
        raise CharacterImportError("Installed character failed post-install verification.")

    logger.info("Imported custom character '%s' (%s).", reloaded.display_name, reloaded.character_id)
    return manifest_to_summary(reloaded)
