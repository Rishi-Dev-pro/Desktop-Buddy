# -*- mode: python ; coding: utf-8 -*-
"""Checked-in PyInstaller specification for Desktop Buddy standalone Windows builds.

Supports both ``onedir`` (default, fastest Windows sign-in and Inno Setup
packaging) and ``onefile`` verification modes via ``DESKTOP_BUDDY_BUILD_MODE``.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from PyInstaller.building.build_main import Analysis, COLLECT, EXE, PYZ

REPO_ROOT = Path(SPECPATH).resolve().parent
SRC_DIR = REPO_ROOT / "src"
BUILD_MODE = os.environ.get("DESKTOP_BUDDY_BUILD_MODE", "onedir").strip().lower()
if BUILD_MODE not in {"onedir", "onefile"}:
    raise ValueError(f"Unsupported DESKTOP_BUDDY_BUILD_MODE: {BUILD_MODE!r}")

APP_EXE_NAME = "Desktop Buddy"
ICON_PATH = REPO_ROOT / "assets" / "icons" / "desktop_buddy.ico"
VERSION_FILE = REPO_ROOT / "packaging" / "version_info.txt"

# Collect strictly runtime character packs (5 classic + 13 expansion + 13 2.5D rigs),
# app icons, standalone TypeScript Personality Engine runtime, and bundled Node.js binary.
# Excludes raw source_art, redesign_prototypes, tests, logs, temp files, and user AppData.
datas: list[tuple[str, str]] = []
for asset_subdir in ("characters", "expansion", "redesign_rigs"):
    root = REPO_ROOT / "assets" / asset_subdir
    if not root.is_dir():
        continue
    for pack_dir in sorted(root.iterdir()):
        if not pack_dir.is_dir():
            continue
        for file_path in sorted(pack_dir.rglob("*")):
            if not file_path.is_file():
                continue
            if file_path.suffix.lower() not in {".json", ".png", ".gif"}:
                continue
            rel_parent = file_path.relative_to(REPO_ROOT).parent
            datas.append((str(file_path), str(rel_parent)))

for icon_name in ("desktop_buddy.ico", "desktop_buddy.png"):
    candidate = REPO_ROOT / "assets" / "icons" / icon_name
    if candidate.is_file():
        datas.append((str(candidate), "assets/icons"))

for doc_name in ("THIRD_PARTY_NOTICES.md", "CHANGELOG.md", "README.md"):
    doc_path = REPO_ROOT / doc_name
    if doc_path.is_file():
        datas.append((str(doc_path), "."))

# Bundle compiled TypeScript Personality Engine runtime (zero external npm runtime deps)
pe_root = REPO_ROOT / "personality_engine"
pe_pkg = pe_root / "package.json"
if pe_pkg.is_file():
    datas.append((str(pe_pkg), "personality_engine"))

pe_personalities = pe_root / "personalities"
if pe_personalities.is_dir():
    for file_path in sorted(pe_personalities.glob("*.json")):
        if file_path.is_file():
            datas.append((str(file_path), "personality_engine/personalities"))

pe_dist_src = pe_root / "dist" / "src"
if pe_dist_src.is_dir():
    for file_path in sorted(pe_dist_src.rglob("*")):
        if not file_path.is_file():
            continue
        if file_path.suffix.lower() not in {".js", ".json"}:
            continue
        rel_parent = file_path.relative_to(REPO_ROOT).parent
        datas.append((str(file_path), str(rel_parent)))

# Bundle Node.js runtime so fresh Windows installations require zero manual Node install
bundle_node_flag = os.environ.get("DESKTOP_BUDDY_BUNDLE_NODE", "1").strip().lower()
if bundle_node_flag not in {"0", "false", "no"}:
    node_override = os.environ.get("DESKTOP_BUDDY_NODE_EXE", "").strip()
    node_candidate = Path(node_override) if node_override else (
        Path(shutil.which("node")) if shutil.which("node") else None
    )
    if node_candidate is not None and node_candidate.is_file():
        datas.append((str(node_candidate), "runtime/node"))
        node_license = node_candidate.parent / "LICENSE"
        if node_license.is_file():
            datas.append((str(node_license), "runtime/node"))
    elif os.environ.get("DESKTOP_BUDDY_REQUIRE_NODE", "0").strip() == "1":
        raise FileNotFoundError("Node.js binary not found for standalone bundle.")

# Trim heavy unused Qt/Python frameworks cleanly (WebEngine, PDF, QML/Quick, 3D, test frameworks)
# while preserving PySide6 QtCore, QtGui, QtWidgets, QtNetwork, QtTextToSpeech, and plugins.
excludes = [
    "pytest",
    "_pytest",
    "hypothesis",
    "tkinter",
    "unittest",
    "pydoc",
    "doctest",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtWebChannel",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.QtQuickControls2",
    "PySide6.QtMultimediaWidgets",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DAnimation",
    "PySide6.Qt3DExtras",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtGraphs",
    "PySide6.QtSpatialAudio",
    "PySide6.QtSensors",
    "PySide6.QtSerialPort",
    "PySide6.QtSerialBus",
    "PySide6.QtBluetooth",
    "PySide6.QtPositioning",
    "PySide6.QtLocation",
    "PySide6.QtNfc",
    "PySide6.QtWebSockets",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "PySide6.QtDesigner",
    "PySide6.QtHelp",
    "PySide6.QtUiTools",
    "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets",
    "PySide6.QtSvg",
    "PySide6.QtSvgWidgets",
]

a = Analysis(
    [str(SRC_DIR / "desktop_buddy" / "main.py")],
    pathex=[str(SRC_DIR)],
    binaries=[],
    datas=datas,
    hiddenimports=[
        "desktop_buddy.main",
        "desktop_buddy.core.application",
        "desktop_buddy.windows.startup",
        "desktop_buddy.windows.single_instance",
        "desktop_buddy.windows.notifications",
        "PySide6.QtNetwork",
        "PySide6.QtTextToSpeech",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

# Filter unneeded Qt binary/translation payloads collected indirectly while keeping
# qwindows, qpng, qgif, qico, qjpeg, and modern Windows styles intact.
_DROP_BINARY_FRAGMENTS = (
    "qt6webengine",
    "qt6pdf",
    "qt6quick",
    "qt6qml",
    "qt63d",
    "qt6charts",
    "qt6sql",
    "qt6test",
    "qt6designer",
    "qt6svg",
    "qtwebengineprocess",
    "qtexttospeech_mock",
)
_DROP_DATA_PREFIXES = (
    "pyside6\\translations",
    "pyside6/translations",
    "pyside6\\qml",
    "pyside6/qml",
    "pyside6\\resources",
    "pyside6/resources",
)


def _keep_binary(entry: tuple[str, str, str]) -> bool:
    name_low = entry[0].lower()
    return not any(frag in name_low for frag in _DROP_BINARY_FRAGMENTS)


def _keep_data(entry: tuple[str, str, str]) -> bool:
    name_low = entry[0].lower()
    if any(name_low.startswith(prefix) for prefix in _DROP_DATA_PREFIXES):
        return False
    return _keep_binary(entry)


a.binaries = [b for b in a.binaries if _keep_binary(b)]
a.datas = [d for d in a.datas if _keep_data(d)]

pyz = PYZ(a.pure)

if BUILD_MODE == "onefile":
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name=APP_EXE_NAME,
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        disable_windowed_traceback=False,
        icon=str(ICON_PATH) if ICON_PATH.is_file() else None,
        version=str(VERSION_FILE) if VERSION_FILE.is_file() else None,
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name=APP_EXE_NAME,
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        disable_windowed_traceback=False,
        icon=str(ICON_PATH) if ICON_PATH.is_file() else None,
        version=str(VERSION_FILE) if VERSION_FILE.is_file() else None,
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        name=APP_EXE_NAME,
    )
