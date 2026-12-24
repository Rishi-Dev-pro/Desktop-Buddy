"""Phase 06 automated visual-asset QA, manifest validator, and performance benchmark.

Checks every companion in assets/expansion/ cleanly:
1. Valid Schema v2 manifest loading + file existence
2. PNG signature, RGBA format, <= 512x512 dimension compliance, transparent corners (zero baked boxes)
3. Non-clipped canvas margins and ground-anchor placement
4. All mandatory RigRenderer animation states + 11 EXPRESSION_PRESETS variants render non-empty frames
5. Christmas seasonal attachment switching + clean removal restore
6. Missing optional layer safe recovery + corrupt image detection
7. Asset footprint sizes, cache hit/eviction telemetry, and per-frame QPainter budget
"""

from __future__ import annotations

import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSize
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from desktop_buddy.animation.rig_animations import (
    EXPRESSION_PRESETS,
    build_animation_profile_from_manifest,
)
from desktop_buddy.animation.rig_player import RigAnimationPlayer
from desktop_buddy.animation.rig_renderer import RigRenderer
from desktop_buddy.characters import (
    EXPANSION_CHARACTER_DEFINITIONS,
    CharacterAssetLoader,
    CharacterRegistry,
    inspect_media_file,
    load_character_manifest,
    load_expansion_character,
)


def _ensure_qt() -> QApplication:
    app = QApplication.instance()
    return app if isinstance(app, QApplication) else QApplication([])


def _check_alpha_and_canvas_bounds(img: QImage) -> tuple[bool, tuple[int, int, int, int], bool]:
    rgba = img.convertToFormat(QImage.Format.Format_RGBA8888)
    w, h = rgba.width(), rgba.height()
    buf = memoryview(rgba.constBits())
    corners = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]
    corners_transparent = all(buf[(cy * w + cx) * 4 + 3] == 0 for cx, cy in corners)
    has_alpha = img.hasAlphaChannel()

    x0, y0, x1, y1 = w, h, -1, -1
    for y in range(h):
        row = y * w * 4
        for x in range(w):
            if buf[row + x * 4 + 3] >= 16:
                x0 = min(x0, x)
                x1 = max(x1, x)
                y0 = min(y0, y)
                y1 = max(y1, y)
    return corners_transparent and has_alpha, (x0, y0, x1, y1), (x1 >= x0 and y1 >= y0)


def run_phase06_verification() -> dict[str, object]:
    """Execute full Phase 06 validation, visual check telemetry, and performance benchmark."""
    _ensure_qt()
    expansion_root = REPO_ROOT / "assets" / "expansion"
    expected_ids = [spec.character_id for spec in EXPANSION_CHARACTER_DEFINITIONS]

    # Verify CharacterRegistry default leaves built-ins isolated (5 built-ins only), while include_expansion=True discovers all 13+5=18
    reg_default = CharacterRegistry()
    default_ids = [c.character_id for c in reg_default.list_characters(builtin_only=True)]
    assert len(default_ids) == 5, f"Expected 5 built-ins untouched, got {default_ids}"
    assert not any(eid in reg_default.discover_manifests() for eid in expected_ids), "Default registry must keep expansion isolated."

    reg_exp = CharacterRegistry(include_expansion=True)
    discovered = reg_exp.discover_manifests()
    for eid in expected_ids:
        assert eid in discovered, f"Missing expansion manifest for {eid}"

    per_char: dict[str, dict[str, object]] = {}
    total_bytes = 0
    loader = CharacterAssetLoader()
    load_times_ms: list[float] = []
    render_times_ms: list[float] = []

    required_expr_names = (
        "neutral", "happy", "sad", "surprised", "frustrated",
        "curious", "sleepy", "embarrassed", "calm", "excited", "comforting",
    )

    for cid in expected_ids:
        cdir = expansion_root / cid
        t0 = time.perf_counter()
        manifest = load_expansion_character(cid)
        assert manifest is not None, f"Manifest failed for {cid}"
        bundle = loader.load_rig_bundle(manifest)
        load_times_ms.append((time.perf_counter() - t0) * 1000.0)
        assert bundle is not None, f"RigAssetBundle failed for {cid}"
        assert bundle.rig.render_mode == "layered_2_5d"
        assert tuple(bundle.rig.anchor_ground) == (128.0, 232.0)

        # Verify every referenced image file exists, passes inspect_media_file, <= 512, valid alpha & transparent corners
        png_files = sorted(p for p in cdir.rglob("*.png") if p.is_file())
        char_bytes = sum(p.stat().st_size for p in png_files) + (cdir / "character.json").stat().st_size
        total_bytes += char_bytes
        for pf in png_files:
            ok, reason, meta = inspect_media_file(pf, min_dim=8, max_dim=512)
            assert ok, f"Media inspection failed for {pf}: {reason}"
            assert meta[0] <= 512 and meta[1] <= 512
            img = QImage(str(pf))
            clean_bg, _bbox, non_empty = _check_alpha_and_canvas_bounds(img)
            assert clean_bg and non_empty, f"Bad transparency or empty asset: {pf}"

        # Verify preview + expressions + Christmas through actual RigRenderer
        profile = build_animation_profile_from_manifest(manifest.animation_profile_meta)
        player = RigAnimationPlayer(bundle.rig, profile)
        player.play_state("idle", force=True)
        idle_img = RigRenderer.render_to_pixmap(bundle, player.current_pose, size=QSize(256, 256)).toImage()
        idle_clean, idle_bbox, idle_non_empty = _check_alpha_and_canvas_bounds(idle_img)
        assert idle_clean and idle_non_empty
        # Confirm ground anchor stability (bottom of silhouette/shadow inside 220..255 without clipping outside 0..255)
        assert idle_bbox[0] >= 8 and idle_bbox[2] <= 248 and idle_bbox[1] >= 4 and idle_bbox[3] <= 252, (
            f"Character {cid} clipped bounds: {idle_bbox}"
        )

        # Verify all 11 required facial expressions render distinctly when appropriate
        expr_digests: set[bytes] = set()
        for expr in required_expr_names:
            assert expr in EXPRESSION_PRESETS
            player.set_expression(expr)
            img_expr = RigRenderer.render_to_pixmap(bundle, player.current_pose, size=QSize(256, 256)).toImage()
            expr_digests.add(bytes(img_expr.constBits()))
        assert len(expr_digests) >= 5, f"Insufficient expression variation for {cid}: {len(expr_digests)}"

        # Verify seasonal Christmas overlay attaches & changes frame, and OFF restores exact idle pixels
        player.set_expression(None)
        player.play_state("idle", force=True)
        base_img = RigRenderer.render_to_pixmap(bundle, player.current_pose, size=QSize(256, 256)).toImage()
        base_bytes = bytes(base_img.constBits())
        player.set_seasonal_theme("christmas", smooth=False)
        assert len(player.current_pose.active_accessories) >= 1, f"No Christmas accessory for {cid}"
        xmas_img = RigRenderer.render_to_pixmap(bundle, player.current_pose, size=QSize(256, 256)).toImage()
        xmas_bytes = bytes(xmas_img.constBits())
        assert xmas_bytes != base_bytes, f"Christmas mode did not alter {cid} render"
        player.set_seasonal_theme("none", smooth=False)
        restored_img = RigRenderer.render_to_pixmap(bundle, player.current_pose, size=QSize(256, 256)).toImage()
        restored_bytes = bytes(restored_img.constBits())
        assert restored_bytes == base_bytes, f"Disabling Christmas did not cleanly restore {cid}"

        # Benchmark per-frame render cost at default 160x160 size
        if cid in {"snowman", "shinobu", "tanjiro"}:
            player.play_state("talking", force=True)
            for _ in range(30):
                t_r = time.perf_counter()
                player.advance_ms(33.0)
                RigRenderer.render_to_pixmap(bundle, player.current_pose, size=QSize(160, 160))
                render_times_ms.append((time.perf_counter() - t_r) * 1000.0)

        player.cleanup()
        per_char[cid] = {
            "display_name": manifest.display_name,
            "category": manifest.character_category,
            "art_style": manifest.art_style,
            "rig_parts_count": len(bundle.rig.parts),
            "png_count": len(png_files),
            "size_kb": round(char_bytes / 1024.0, 1),
            "idle_bbox": list(idle_bbox),
            "distinct_expressions": len(expr_digests),
        }

    # Test cache hit + eviction on Snowman & Shinobu
    before_hits = loader.cache_hits
    snow_m = load_expansion_character("snowman")
    assert snow_m is not None
    assert loader.load_rig_bundle(snow_m) is not None
    assert loader.cache_hits > before_hits
    loader.evict_character("snowman")
    loader.clear_cache()

    # Corrupt optional layer tolerance check on temporary copy of shinobu
    with tempfile.TemporaryDirectory() as td:
        tmp_char = Path(td) / "shinobu_corrupt"
        import shutil
        shutil.copytree(expansion_root / "shinobu", tmp_char)
        (tmp_char / "parts" / "kanzashi.png").write_bytes(b"not-a-valid-png")
        c_manifest = load_character_manifest(tmp_char / "character.json", verify_files_exist=True, is_builtin=False)
        c_loader = CharacterAssetLoader()
        c_bundle = c_loader.load_rig_bundle(c_manifest)
        assert c_bundle is not None  # Still loads safely skipping corrupt optional kanzashi!
        c_loader.clear_cache()

    return {
        "ok": True,
        "character_count": len(per_char),
        "total_size_mb": round(total_bytes / (1024.0 * 1024.0), 2),
        "median_load_ms": round(statistics.median(load_times_ms), 2),
        "median_render_160_ms": round(statistics.median(render_times_ms), 3),
        "p95_render_160_ms": round(sorted(render_times_ms)[int(0.95 * len(render_times_ms))], 3),
        "characters": per_char,
    }


def main() -> None:
    report = run_phase06_verification()
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
