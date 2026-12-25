"""Reproducible Windows packaging build and distribution verification script."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import zipfile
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
REQUIRED_EXPANSION_CHARACTERS: tuple[str, ...] = (
    "snowman",
    "minecraft_steve",
    "shinobu",
    "mitsuri",
    "obanai",
    "giyu",
    "tanjiro",
    "nezuko",
    "yuki",
    "ginger",
    "peppermint",
    "lumi",
    "holly",
)
FORBIDDEN_FRAGMENTS: tuple[str, ...] = (
    "pytest",
    "settings.json",
    "desktop_buddy.log",
    "conversation_history.json",
    "relationship_state.json",
    "companion_memory.json",
    "tasks.json",
    "source_art",
    "redesign_prototypes",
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

    for exp_id in REQUIRED_EXPANSION_CHARACTERS:
        exp_manifest = asset_base / "assets" / "expansion" / exp_id / "character.json"
        if not exp_manifest.is_file():
            errors.append(f"Missing expansion character manifest for '{exp_id}': {exp_manifest}")
        rig_manifest = asset_base / "assets" / "redesign_rigs" / exp_id / "character.json"
        if not rig_manifest.is_file():
            errors.append(f"Missing 2.5D redesigned rig manifest for '{exp_id}': {rig_manifest}")

    cutie_preview = asset_base / "assets" / "characters" / "cutie_gadhi" / "preview.png"
    if not cutie_preview.is_file():
        errors.append(f"Missing cutie_gadhi preview.png: {cutie_preview}")

    ico_file = asset_base / "assets" / "icons" / "desktop_buddy.ico"
    if not ico_file.is_file():
        errors.append(f"Missing bundled app icon: {ico_file}")

    pe_entry = asset_base / "personality_engine" / "dist" / "src" / "bridge" / "stdioServer.js"
    if not pe_entry.is_file():
        errors.append(f"Missing bundled personality engine entrypoint: {pe_entry}")
    pe_pkg = asset_base / "personality_engine" / "package.json"
    if not pe_pkg.is_file():
        errors.append(f"Missing bundled personality engine package.json: {pe_pkg}")
    pe_profile = asset_base / "personality_engine" / "personalities" / "cutie_gadhi.json"
    if not pe_profile.is_file():
        errors.append(f"Missing bundled personality profile JSON: {pe_profile}")
    node_exe = asset_base / "runtime" / "node" / "node.exe"
    if not node_exe.is_file():
        errors.append(f"Missing bundled Node.js runtime: {node_exe}")

    qwindows = list(asset_base.rglob("qwindows.dll"))
    if not qwindows:
        errors.append("Missing required Qt platform plugin: qwindows.dll")

    img_plugins = {p.name.lower() for p in asset_base.rglob("q*.dll")}
    for required_plugin in ("qgif.dll", "qico.dll", "qjpeg.dll"):
        if required_plugin not in img_plugins:
            errors.append(f"Missing required Qt imageformat plugin: {required_plugin}")

    if "qtexttospeech_winrt.dll" not in img_plugins and "qtexttospeech_sapi.dll" not in img_plugins:
        errors.append("Missing offline Windows QtTextToSpeech plugin (winrt or sapi).")

    notices_file = asset_base / "THIRD_PARTY_NOTICES.md"
    if not notices_file.is_file():
        errors.append(f"Missing bundled license/IP notice file: {notices_file}")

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


def read_app_version() -> str:
    constants_path = REPO_ROOT / "src" / "desktop_buddy" / "core" / "constants.py"
    text = constants_path.read_text(encoding="utf-8")
    match = re.search(r'^APP_VERSION\s*:\s*str\s*=\s*"([^"]+)"', text, re.MULTILINE)
    return match.group(1) if match else "2.0.0"


def ensure_personality_engine_built(*, rebuild: bool = False) -> None:
    """Ensure TypeScript Personality Engine dist/src output exists cleanly before bundling."""
    pe_dir = REPO_ROOT / "personality_engine"
    entry = pe_dir / "dist" / "src" / "bridge" / "stdioServer.js"
    if entry.is_file() and not rebuild:
        return
    npm_cmd = shutil.which("npm") or shutil.which("npm.cmd")
    if npm_cmd is None:
        if entry.is_file():
            return
        raise SystemExit(f"Missing compiled personality engine ({entry}) and npm is unavailable.")
    print("[build] Building TypeScript Personality Engine...")
    proc = subprocess.run([npm_cmd, "run", "build"], cwd=str(pe_dir), check=False)
    if proc.returncode != 0 or not entry.is_file():
        raise SystemExit(proc.returncode or 2)


def build_portable_zip(onedir_root: Path, output_zip: Path) -> Path:
    """Package the verified onedir payload into a clean portable Windows ZIP archive."""
    if not onedir_root.is_dir():
        raise SystemExit(f"Portable ZIP requires onedir bundle first: {onedir_root}")
    output_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for file_path in sorted(onedir_root.rglob("*")):
            if not file_path.is_file():
                continue
            arcname = Path("Desktop Buddy") / file_path.relative_to(onedir_root)
            zf.write(file_path, arcname.as_posix())
    return output_zip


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
    parser.add_argument(
        "--build-portable",
        action="store_true",
        default=False,
        help="Package verified onedir payload into a portable Windows ZIP archive.",
    )
    parser.add_argument(
        "--rebuild-ts",
        action="store_true",
        default=False,
        help="Force rebuilding personality_engine TypeScript dist output before PyInstaller.",
    )
    args = parser.parse_args(argv)

    python_exe = Path(sys.executable)
    ensure_icons(python_exe)
    ensure_personality_engine_built(rebuild=args.rebuild_ts)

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

    if args.build_portable:
        onedir_root = args.dist_dir / "onedir" / "Desktop Buddy"
        version = read_app_version()
        portable_out = args.dist_dir / "portable" / f"DesktopBuddy-Portable-{version}-win64.zip"
        build_portable_zip(onedir_root, portable_out)
        print(f"[ok] Built portable ZIP: {portable_out} ({portable_out.stat().st_size / (1024 * 1024):.2f} MiB)")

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
