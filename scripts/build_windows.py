"""Reproducible Windows packaging build and distribution verification script."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SPEC_PATH = REPO_ROOT / "packaging" / "desktop_buddy.spec"
ISS_PATH = REPO_ROOT / "packaging" / "desktop_buddy.iss"
DEFAULT_DIST_DIR = REPO_ROOT / "dist"
DEFAULT_WORK_DIR = REPO_ROOT / "build" / "pyinstaller"

REQUIRED_CHARACTERS: tuple[str, ...] = (
    "boo",
    "bubbles",
    "byte",
    "cutie_gadhi",
    "default_buddy",
)
FORBIDDEN_FRAGMENTS: tuple[str, ...] = (
    "pytest",
    "settings.json",
    "desktop_buddy.log",
    "conversation_history.json",
    "tasks.json",
    "source_art",
    "\\tests\\",
    "/tests/",
    "\\.venv\\",
    "/.venv/",
)


ISCC_INSTALL_MAJOR_VERSIONS: tuple[str, ...] = ("6", "7")


def find_standalone_iscc() -> Path | None:
    """Locate standalone user/system Inno Setup ISCC.exe if installed.

    Probes ``PATH`` first, then the standard machine-wide and per-user install
    directories for Inno Setup 6 (existing behavior) and Inno Setup 7.
    """
    on_path = shutil.which("iscc")
    if on_path:
        return Path(on_path)
    install_roots = (
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")),
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")),
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs",
    )
    candidates = [
        root / f"Inno Setup {major}" / "ISCC.exe"
        for major in ISCC_INSTALL_MAJOR_VERSIONS
        for root in install_roots
    ]
    for candidate in candidates:
        if str(candidate) and candidate.is_file():
            return candidate
    return None


def _dir_size_bytes(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def verify_onedir_contents(onedir_root: Path) -> list[str]:
    """Validate bundled assets, Qt plugins, and absence of dev/test/user leakage."""
    errors: list[str] = []
    exe_path = onedir_root / "Desktop Buddy.exe"
    if not exe_path.is_file():
        errors.append(f"Missing executable: {exe_path}")

    internal_root = onedir_root / "_internal"
    asset_base = internal_root if internal_root.is_dir() else onedir_root

    for char_id in REQUIRED_CHARACTERS:
        char_manifest = asset_base / "assets" / "characters" / char_id / "character.json"
        if not char_manifest.is_file():
            errors.append(f"Missing character manifest for '{char_id}': {char_manifest}")

    cutie_preview = asset_base / "assets" / "characters" / "cutie_gadhi" / "preview.png"
    if not cutie_preview.is_file():
        errors.append(f"Missing cutie_gadhi preview.png: {cutie_preview}")

    ico_file = asset_base / "assets" / "icons" / "desktop_buddy.ico"
    if not ico_file.is_file():
        errors.append(f"Missing bundled app icon: {ico_file}")

    qwindows = list(asset_base.rglob("qwindows.dll"))
    if not qwindows:
        errors.append("Missing required Qt platform plugin: qwindows.dll")

    img_plugins = {p.name.lower() for p in asset_base.rglob("q*.dll")}
    for required_plugin in ("qgif.dll", "qico.dll", "qjpeg.dll"):
        if required_plugin not in img_plugins:
            errors.append(f"Missing required Qt imageformat plugin: {required_plugin}")

    for item in onedir_root.rglob("*"):
        low = str(item).lower()
        for forbidden in FORBIDDEN_FRAGMENTS:
            if forbidden in low:
                errors.append(f"Unexpected development/user artifact bundled: {item}")
                break

    return errors


def build_pyinstaller(
    *,
    python_exe: Path,
    mode: str,
    dist_dir: Path,
    work_dir: Path,
    clean: bool = True,
) -> Path:
    """Build standalone executable in ``onedir`` or ``onefile`` mode."""
    dist_target = dist_dir / mode
    work_target = work_dir / mode
    dist_target.mkdir(parents=True, exist_ok=True)
    work_target.mkdir(parents=True, exist_ok=True)

    env = dict(os.environ)
    env["DESKTOP_BUDDY_BUILD_MODE"] = mode
    cmd = [
        str(python_exe),
        "-m",
        "PyInstaller",
        "--noconfirm",
        f"--distpath={dist_target}",
        f"--workpath={work_target}",
    ]
    if clean:
        cmd.append("--clean")
    cmd.append(str(SPEC_PATH))

    print(f"[build] Running PyInstaller ({mode}): {' '.join(cmd)}")
    proc = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, check=False)
    if proc.returncode != 0:
        raise SystemExit(proc.returncode)

    if mode == "onedir":
        artifact = dist_target / "Desktop Buddy"
        errors = verify_onedir_contents(artifact)
        if errors:
            for err in errors:
                print(f"[error] {err}", file=sys.stderr)
            raise SystemExit(2)
        return artifact

    exe_artifact = dist_target / "Desktop Buddy.exe"
    if not exe_artifact.is_file():
        raise SystemExit(f"Missing built onefile exe: {exe_artifact}")
    return exe_artifact


def ensure_icons(python_exe: Path) -> None:
    """Ensure application icon files are generated before packaging."""
    script = REPO_ROOT / "scripts" / "generate_app_icon.py"
    env = dict(os.environ)
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    proc = subprocess.run([str(python_exe), str(script)], cwd=str(REPO_ROOT), env=env, check=False)
    if proc.returncode != 0:
        raise SystemExit(proc.returncode)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build standalone Desktop Buddy Windows packages.")
    parser.add_argument(
        "--mode",
        choices=("onedir", "onefile", "both"),
        default="onedir",
        help="PyInstaller bundle layout to build (default: onedir).",
    )
    parser.add_argument(
        "--dist-dir",
        type=Path,
        default=DEFAULT_DIST_DIR,
        help="Output dist directory (gitignored).",
    )
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=DEFAULT_WORK_DIR,
        help="Temporary PyInstaller build cache directory (gitignored).",
    )
    parser.add_argument(
        "--no-clean",
        action="store_true",
        default=False,
        help="Skip PyInstaller --clean flag.",
    )
    parser.add_argument(
        "--build-installer",
        action="store_true",
        default=False,
        help="Compile Inno Setup installer if standalone ISCC.exe is installed.",
    )
    args = parser.parse_args(argv)

    python_exe = Path(sys.executable)
    ensure_icons(python_exe)

    modes = ("onedir", "onefile") if args.mode == "both" else (args.mode,)
    built: list[tuple[str, Path, int]] = []
    for m in modes:
        artifact = build_pyinstaller(
            python_exe=python_exe,
            mode=m,
            dist_dir=args.dist_dir,
            work_dir=args.work_dir,
            clean=not args.no_clean,
        )
        size_bytes = _dir_size_bytes(artifact)
        built.append((m, artifact, size_bytes))
        print(f"[ok] Built {m}: {artifact} ({size_bytes / (1024 * 1024):.2f} MiB)")

    if args.build_installer:
        iscc = find_standalone_iscc()
        if iscc is None:
            print(
                "[info] Standalone Inno Setup (ISCC.exe) 6 or 7 is not installed on this system.\n"
                "       Install Inno Setup 6 or 7 (https://jrsoftware.org/isdl.php) and compile:\n"
                f'       "{ISS_PATH}"'
            )
            return 3
        onedir_root = args.dist_dir / "onedir" / "Desktop Buddy"
        if not onedir_root.is_dir():
            print("[error] Installer requires onedir build first (--mode onedir or both).", file=sys.stderr)
            return 2
        installer_out = args.dist_dir / "installer"
        installer_out.mkdir(parents=True, exist_ok=True)
        cmd = [
            str(iscc),
            f"/DSourceDir={onedir_root}",
            f"/DOutputDir={installer_out}",
            str(ISS_PATH),
        ]
        print(f"[build] Compiling Inno Setup installer: {' '.join(cmd)}")
        proc = subprocess.run(cmd, cwd=str(REPO_ROOT), check=False)
        if proc.returncode != 0:
            return proc.returncode

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
