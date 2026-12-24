"""Generate Phase 06.1 multi-frame RigRenderer motion strips and measure RSS/latency."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import json
import os
import statistics
import sys
import time
from pathlib import Path
from typing import Any

from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication


class _ProcessMemoryCounters(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.wintypes.DWORD),
        ("PageFaultCount", ctypes.wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def _get_working_set_mb() -> float:
    """Measure current Windows process Working Set (RSS) in megabytes using stdlib ctypes."""
    counters = _ProcessMemoryCounters()
    counters.cb = ctypes.sizeof(_ProcessMemoryCounters)
    kernel32 = ctypes.windll.kernel32
    kernel32.GetCurrentProcess.restype = ctypes.wintypes.HANDLE
    proc = kernel32.GetCurrentProcess()
    k32_fn = getattr(kernel32, "K32GetProcessMemoryInfo", None) or ctypes.windll.psapi.GetProcessMemoryInfo
    k32_fn.argtypes = [ctypes.wintypes.HANDLE, ctypes.POINTER(_ProcessMemoryCounters), ctypes.wintypes.DWORD]
    k32_fn.restype = ctypes.wintypes.BOOL
    if k32_fn(proc, ctypes.byref(counters), counters.cb):
        return counters.WorkingSetSize / (1024 * 1024)
    return 0.0

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from desktop_buddy.animation.rig_animations import build_animation_profile_from_manifest
from desktop_buddy.animation.rig_player import RigAnimationPlayer
from desktop_buddy.animation.rig_renderer import RigRenderer
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.catalog import EXPANSION_CHARACTER_DEFINITIONS
from desktop_buddy.characters.manifest import load_character_manifest

MOTION_FRAME_SPECS: dict[str, list[tuple[str, float, str | None, str | None]]] = {
    "mitsuri": [
        ("waving", 160.0, "happy", None),
        ("waving", 380.0, "happy", None),
        ("waving", 620.0, "playful", None),
        ("surprised", 280.0, "surprised", None),
        ("curious", 340.0, "curious", None),
        ("happy", 340.0, "happy", "christmas"),
    ],
    "nezuko": [
        ("waving", 150.0, "happy", None),
        ("waving", 350.0, "happy", None),
        ("waving", 580.0, "excited", None),
        ("waving", 780.0, "happy", None),
        ("surprised", 300.0, "surprised", None),
        ("waving", 380.0, "happy", "christmas"),
    ],
    "yuki": [
        ("idle", 0.0, "calm", None),
        ("sad", 400.0, "sad", None),
        ("sad", 750.0, "sad", None),
        ("waving", 220.0, "happy", None),
        ("waving", 520.0, "happy", None),
        ("happy", 340.0, "happy", "christmas"),
    ],
    "minecraft_steve": [
        ("idle", 0.0, "neutral", None),
        ("waving", 180.0, "happy", None),
        ("waving", 380.0, "happy", None),
        ("waving", 600.0, "excited", None),
        ("surprised", 300.0, "surprised", None),
        ("happy", 320.0, "happy", "christmas"),
    ],
    "obanai": [
        ("idle", 0.0, "calm", None),
        ("curious", 280.0, "curious", None),
        ("surprised", 300.0, "surprised", None),
        ("waving", 380.0, "happy", None),
        ("sad", 700.0, "sad", None),
        ("curious", 280.0, "calm", "christmas"),
    ],
    "lumi": [
        ("idle", 0.0, "calm", None),
        ("happy", 260.0, "happy", None),
        ("happy", 480.0, "excited", None),
        ("surprised", 300.0, "surprised", None),
        ("waving", 380.0, "happy", None),
        ("happy", 320.0, "happy", "christmas"),
    ],
    "peppermint": [
        ("idle", 0.0, "calm", None),
        ("happy", 260.0, "happy", None),
        ("happy", 480.0, "excited", None),
        ("surprised", 300.0, "surprised", None),
        ("waving", 380.0, "happy", None),
        ("happy", 320.0, "happy", "christmas"),
    ],
    "holly": [
        ("idle", 0.0, "calm", None),
        ("happy", 320.0, "happy", None),
        ("surprised", 300.0, "surprised", None),
        ("waving", 260.0, "happy", None),
        ("waving", 520.0, "excited", None),
        ("happy", 320.0, "happy", "christmas"),
    ],
    "ginger": [
        ("idle", 0.0, "calm", None),
        ("happy", 280.0, "happy", None),
        ("surprised", 300.0, "surprised", None),
        ("waving", 380.0, "happy", None),
        ("sad", 720.0, "sad", None),
        ("happy", 320.0, "happy", "christmas"),
    ],
}


def _render_motion_strip(char_dir: Path, specs: list[tuple[str, float, str | None, str | None]], out_path: Path) -> None:
    manifest = load_character_manifest(char_dir / "character.json", verify_files_exist=True, is_builtin=False)
    loader = CharacterAssetLoader()
    bundle = loader.load_rig_bundle(manifest)
    assert bundle is not None
    profile = build_animation_profile_from_manifest(manifest.animation_profile_meta)
    player = RigAnimationPlayer(bundle.rig, profile)
    panels: list[QImage] = []
    for state, advance, expr, theme in specs:
        player.set_seasonal_theme(theme or "none", smooth=False)
        player.play_state(state, force=True, expression_override=expr)
        if advance > 0:
            player.advance_ms(advance)
        assert player.current_pose is not None
        panels.append(RigRenderer.render_to_pixmap(bundle, player.current_pose, size=QSize(256, 256)).toImage())

    strip = QImage(256 * len(panels), 256, QImage.Format.Format_ARGB32_Premultiplied)
    strip.fill(QColor(30, 41, 59, 255))
    painter = QPainter(strip)
    for idx, panel in enumerate(panels):
        painter.drawImage(idx * 256, 0, panel)
    painter.end()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    strip.save(str(out_path), "PNG")
    player.cleanup()
    loader.clear_cache()


def run_motion_and_memory_verification() -> dict[str, Any]:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    _app = QApplication.instance() or QApplication([])

    expansion_root = REPO_ROOT / "assets" / "expansion"
    motion_root = REPO_ROOT / "screenshots" / "phase06_1_motion_strips"
    for cid, frame_specs in MOTION_FRAME_SPECS.items():
        _render_motion_strip(expansion_root / cid, frame_specs, motion_root / f"{cid}_motion.png")

    rss_start_mb = _get_working_set_mb()
    loader = CharacterAssetLoader()
    char_metrics: dict[str, Any] = {}
    render_times_ms: list[float] = []
    load_times_ms: list[float] = []

    for spec in EXPANSION_CHARACTER_DEFINITIONS:
        cid = spec.character_id
        cdir = expansion_root / cid
        pngs = [p for p in cdir.rglob("*.png") if p.is_file()]
        disk_kb = sum(p.stat().st_size for p in pngs) / 1024.0
        t0 = time.perf_counter()
        manifest = load_character_manifest(cdir / "character.json", verify_files_exist=True, is_builtin=False)
        bundle = loader.load_rig_bundle(manifest)
        load_ms = (time.perf_counter() - t0) * 1000.0
        assert bundle is not None
        load_times_ms.append(load_ms)

        profile = build_animation_profile_from_manifest(manifest.animation_profile_meta)
        player = RigAnimationPlayer(bundle.rig, profile)
        player.play_state("waving", force=True, expression_override="happy")
        player.advance_ms(320.0)
        assert player.current_pose is not None
        t1 = time.perf_counter()
        RigRenderer.render_to_pixmap(bundle, player.current_pose, size=QSize(160, 160))
        render_ms = (time.perf_counter() - t1) * 1000.0
        render_times_ms.append(render_ms)
        player.cleanup()

        char_metrics[cid] = {
            "art_style": manifest.art_style,
            "author": manifest.author,
            "png_count": len(pngs),
            "disk_kb": round(disk_kb, 1),
            "load_ms": round(load_ms, 2),
            "render_160_ms": round(render_ms, 3),
        }

    rss_after_all13_mb = _get_working_set_mb()
    loader.clear_cache()
    rss_after_clear_mb = _get_working_set_mb()

    return {
        "ok": True,
        "motion_strips_generated": sorted(f"{cid}_motion.png" for cid in MOTION_FRAME_SPECS),
        "total_pngs": sum(v["png_count"] for v in char_metrics.values()),
        "total_mb": round(sum(v["disk_kb"] for v in char_metrics.values()) / 1024.0, 2),
        "median_load_ms": round(statistics.median(load_times_ms), 2),
        "median_render_160_ms": round(statistics.median(render_times_ms), 3),
        "max_render_160_ms": round(max(render_times_ms), 3),
        "rss_start_mb": round(rss_start_mb, 2),
        "rss_after_all13_switches_mb": round(rss_after_all13_mb, 2),
        "rss_after_cache_clear_mb": round(rss_after_clear_mb, 2),
        "rss_delta_mb": round(rss_after_all13_mb - rss_start_mb, 2),
        "rss_retained_after_clear_mb": round(rss_after_clear_mb - rss_start_mb, 2),
        "characters": char_metrics,
    }


def main() -> None:
    report = run_motion_and_memory_verification()
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
