#!/usr/bin/env python
"""Launch the standalone frozen Desktop Buddy EXE with isolated env and verify all runtime checks."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FROZEN_EXE = REPO_ROOT / "dist" / "onedir" / "Desktop Buddy" / "Desktop Buddy.exe"


def _sanitized_env(local_appdata_dir: Path, *, strip_node_and_venv: bool) -> dict[str, str]:
    env = dict(os.environ)
    env["LOCALAPPDATA"] = str(local_appdata_dir)
    env["APPDATA"] = str(local_appdata_dir)
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    if strip_node_and_venv:
        env.pop("VIRTUAL_ENV", None)
        sys_root = env.get("SystemRoot", r"C:\Windows")
        env["PATH"] = f"{sys_root}\\System32;{sys_root}"
    return env


def run_frozen_smoke_test(
    exe_path: Path,
    *,
    strip_node_from_path: bool = True,
    timeout_seconds: float = 45.0,
) -> dict[str, object]:
    """Execute ``Desktop Buddy.exe --smoke-test`` from outside the repo tree and verify results."""
    if not exe_path.is_file():
        raise FileNotFoundError(f"Frozen executable not found: {exe_path}")

    with tempfile.TemporaryDirectory(prefix="dbuddy_frozen_smoke_") as temp_root_str:
        temp_root = Path(temp_root_str)
        fake_localappdata = temp_root / "LocalAppData"
        fake_localappdata.mkdir(parents=True, exist_ok=True)
        isolated_data_dir = fake_localappdata / "DesktopBuddy"
        report_path = temp_root / "smoke_report.json"

        env = _sanitized_env(fake_localappdata, strip_node_and_venv=strip_node_from_path)
        cmd = [
            str(exe_path),
            "--smoke-test",
            "--app-data-dir",
            str(isolated_data_dir),
            "--smoke-report",
            str(report_path),
        ]
        # Launch using the executable's own directory (never the developer repo checkout).
        proc = subprocess.run(
            cmd,
            cwd=str(exe_path.parent),
            env=env,
            timeout=timeout_seconds,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"Frozen executable smoke test failed (exit={proc.returncode}): "
                f"stderr={proc.stderr!r} stdout={proc.stdout!r}"
            )
        if not report_path.is_file():
            raise RuntimeError(f"Frozen smoke test did not emit report file: {report_path}")

        report = json.loads(report_path.read_text(encoding="utf-8"))
        if not report.get("ok"):
            raise RuntimeError(f"Frozen smoke checks reported failure: {report}")
        if not report.get("frozen"):
            raise RuntimeError(f"Executable did not report frozen=True: {report}")
        if int(report.get("character_count", 0)) < 18:
            raise RuntimeError(f"Expected >= 18 characters, got {report.get('character_count')}")
        if report.get("online_intelligence_enabled") is not False:
            raise RuntimeError("Online intelligence lock was not False in frozen build!")
        if not (isolated_data_dir / "settings.json").is_file():
            raise RuntimeError("Writable settings.json was not persisted into isolated AppData!")
        if not (isolated_data_dir / "logs" / "desktop_buddy.log").is_file():
            raise RuntimeError("Log file was not written into isolated AppData!")

        # Ensure installation directory stays read-only clean (no user state leaked alongside EXE)
        if (exe_path.parent / "settings.json").exists():
            raise RuntimeError("Executable wrote settings.json into installation directory!")

        # Brief grace wait so child Node sidecar handles finish closing cleanly on Windows
        time.sleep(0.2)
        return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run standalone frozen Desktop Buddy smoke test.")
    parser.add_argument("--exe", type=Path, default=DEFAULT_FROZEN_EXE)
    parser.add_argument("--strip-node-from-path", action="store_true", default=True)
    parser.add_argument("--platform", default=None, help="Optional QT_QPA_PLATFORM override.")
    args = parser.parse_args(argv)
    if args.platform:
        os.environ["QT_QPA_PLATFORM"] = args.platform
    report = run_frozen_smoke_test(args.exe, strip_node_from_path=args.strip_node_from_path)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
