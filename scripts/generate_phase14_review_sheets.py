"""Generate the 6 visual evidence sheets under screenshots/phase14/ for Living Idle QA."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter, QPen
from PySide6.QtWidgets import QApplication

from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.animation.living_idle import get_character_idle_profile
from desktop_buddy.animation.rig_renderer import RigRenderer
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.catalog import EXPANSION_CHARACTER_DEFINITIONS
from desktop_buddy.characters.registry import load_redesigned_character

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = REPO_ROOT / "screenshots" / "phase14"
ALL_13_IDS = tuple(spec.character_id for spec in EXPANSION_CHARACTER_DEFINITIONS)
DISPLAY = {spec.character_id: f"{spec.display_name} ({spec.character_id})" for spec in EXPANSION_CHARACTER_DEFINITIONS}


def _font() -> str:
    fid = QFontDatabase.addApplicationFont(r"C:\Windows\Fonts\segoeui.ttf")
    fams = QFontDatabase.applicationFontFamilies(fid)
    return fams[0] if fams else "SansSerif"


def _render_idle_action(
    loader: CharacterAssetLoader,
    cid: str,
    *,
    action_id: str | None = None,
    phase: float = 0.42,
    size: int = 210,
    christmas: bool = False,
) -> tuple[QImage, str]:
    manifest = load_redesigned_character(cid)
    assert manifest is not None
    bundle = loader.load_rig_bundle(manifest)
    assert bundle is not None
    ctrl = AnimationController(manifest, asset_loader=loader)
    ctrl.start()
    if christmas:
        ctrl.configure_seasonal(enabled=True, theme_id="christmas", snowfall_enabled=False, smooth=False)
    player = ctrl.rig_player
    player.advance_ms(240.0)
    chosen_id = "neutral"
    if action_id == "__clip_breath__":
        clip = player.profile.get_clip("idle")
        assert clip is not None
        player._clip_elapsed_ms = clip.duration_ms * phase
        player._emit_current_pose()
        chosen_id = f"breath@{phase:.2f}"
    elif action_id is not None:
        spec = player.trigger_idle_action(action_id)
        if spec is None:
            spec = player.trigger_idle_action()
        assert spec is not None
        player.advance_ms(spec.duration_ms * phase)
        chosen_id = spec.action_id
    else:
        player._clip_elapsed_ms = 0.0
        player._emit_current_pose()
    pose = ctrl.active_rig_pose()
    assert pose is not None
    img = RigRenderer.render_to_pixmap(bundle, pose, size=QSize(size, size)).toImage()
    ctrl.shutdown()
    return img, chosen_id


def _save_grid(title: str, items: list[tuple[str, str, QImage]], fname: str, *, cols: int = 4, thumb: int = 210) -> Path:
    rows = (len(items) + cols - 1) // cols
    cw, ch = thumb + 56, thumb + 62
    hdr = 44
    canvas = QImage(cw * cols, hdr + ch * rows, QImage.Format.Format_RGBA8888)
    canvas.fill(QColor(246, 245, 250))
    p = QPainter(canvas)
    f = _font()
    p.setFont(QFont(f, 13, QFont.Weight.Bold))
    p.setPen(QColor(38, 30, 56))
    p.drawText(QRectF(12, 8, canvas.width() - 24, 28), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title)
    for idx, (label, sub, img) in enumerate(items):
        r, c = divmod(idx, cols)
        x0, y0 = c * cw + 8, hdr + r * ch + 6
        bw, bh = cw - 16, ch - 12
        p.setPen(QPen(QColor(214, 210, 228), 1.4))
        p.setBrush(QColor(255, 255, 255))
        p.drawRoundedRect(QRectF(x0, y0, bw, bh), 8.0, 8.0)
        p.setFont(QFont(f, 9, QFont.Weight.Bold))
        p.setPen(QColor(46, 36, 66))
        p.drawText(QRectF(x0 + 8, y0 + 5, bw - 16, 18), Qt.AlignmentFlag.AlignCenter, label)
        p.drawImage(QRectF(x0 + (bw - thumb) / 2, y0 + 24, thumb, thumb), img)
        p.setFont(QFont(f, 8))
        p.setPen(QColor(96, 86, 116))
        p.drawText(QRectF(x0 + 6, y0 + bh - 26, bw - 12, 22), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, sub)
    p.end()
    out = OUT_DIR / fname
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(str(out))
    return out


def build_breathing_comparison(loader: CharacterAssetLoader) -> Path:
    f = _font()
    cw, ch, hdr = 330, 200, 44
    cols = 4
    rows = (len(ALL_13_IDS) + cols - 1) // cols
    canvas = QImage(cw * cols, hdr + ch * rows, QImage.Format.Format_RGBA8888)
    canvas.fill(QColor(246, 245, 250))
    p = QPainter(canvas)
    p.setFont(QFont(f, 13, QFont.Weight.Bold))
    p.setPen(QColor(38, 30, 56))
    p.drawText(QRectF(12, 8, canvas.width() - 24, 28), Qt.AlignmentFlag.AlignLeft, "Phase 14 — All 13 Companions: Neutral (0.00) vs. Inhale Peak (0.25)")
    for idx, cid in enumerate(ALL_13_IDS):
        r, c = divmod(idx, cols)
        x0, y0 = c * cw + 8, hdr + r * ch + 6
        bw, bh = cw - 16, ch - 12
        p.setPen(QPen(QColor(214, 210, 228), 1.4))
        p.setBrush(QColor(255, 255, 255))
        p.drawRoundedRect(QRectF(x0, y0, bw, bh), 8.0, 8.0)
        p.setFont(QFont(f, 9, QFont.Weight.Bold))
        p.setPen(QColor(46, 36, 66))
        prof = get_character_idle_profile(cid)
        assert prof is not None
        p.drawText(QRectF(x0 + 8, y0 + 5, bw - 16, 18), Qt.AlignmentFlag.AlignCenter, f"{DISPLAY[cid]} • amp {prof.breath_amplitude}")
        im0, _ = _render_idle_action(loader, cid, action_id=None, size=150)
        im1, _ = _render_idle_action(loader, cid, action_id="__clip_breath__", phase=0.25, size=150)
        p.drawImage(QRectF(x0 + 6, y0 + 24, 148, 148), im0)
        p.drawImage(QRectF(x0 + 160, y0 + 24, 148, 148), im1)
        p.setFont(QFont(f, 8))
        p.setPen(QColor(102, 92, 122))
        p.drawText(QRectF(x0 + 6, y0 + bh - 16, 148, 14), Qt.AlignmentFlag.AlignCenter, "Neutral (0.00)")
        p.drawText(QRectF(x0 + 160, y0 + bh - 16, 148, 14), Qt.AlignmentFlag.AlignCenter, "Inhale Peak (0.25)")
    p.end()
    out = OUT_DIR / "all_13_breathing_comparison.png"
    canvas.save(str(out))
    return out


def build_sequences(loader: CharacterAssetLoader) -> Path:
    f = _font()
    sample = ALL_13_IDS
    phases = (("Neutral", None, 0.0), ("Start", "first", 0.14), ("Peak A", "first", 0.36), ("Settle Out", "first", 0.72), ("Settled Return", "first", 1.05))
    nw, cw, rh, hdr = 180, 152, 160, 44
    canvas = QImage(nw + cw * len(phases), hdr + rh * len(sample), QImage.Format.Format_RGBA8888)
    canvas.fill(QColor(246, 245, 250))
    p = QPainter(canvas)
    p.setFont(QFont(f, 13, QFont.Weight.Bold))
    p.setPen(QColor(38, 30, 56))
    p.drawText(QRectF(12, 6, canvas.width() - 24, 20), Qt.AlignmentFlag.AlignLeft, "Phase 14 — Idle Micro-Action Sequence & Clean Return to Neutral")
    p.setFont(QFont(f, 9, QFont.Weight.Bold))
    for ci, (lbl, _, _) in enumerate(phases):
        p.drawText(QRectF(nw + ci * cw, 25, cw, 16), Qt.AlignmentFlag.AlignCenter, lbl)
    for ri, cid in enumerate(sample):
        y0 = hdr + ri * rh
        p.setPen(QPen(QColor(224, 220, 236), 1.0))
        p.setBrush(QColor(255, 255, 255) if ri % 2 == 0 else QColor(250, 248, 254))
        p.drawRect(QRectF(0, y0, canvas.width(), rh))
        prof = get_character_idle_profile(cid)
        assert prof is not None
        act_id = prof.micro_actions[0].action_id
        p.setFont(QFont(f, 9, QFont.Weight.Bold))
        p.setPen(QColor(46, 36, 66))
        p.drawText(QRectF(8, y0 + 10, nw - 14, rh - 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap, f"{DISPLAY[cid]}\n({act_id})")
        for ci, (_, mode, ph) in enumerate(phases):
            img, _ = _render_idle_action(loader, cid, action_id=(act_id if mode == "first" else None), phase=ph, size=144)
            p.drawImage(QRectF(nw + ci * cw + 4, y0 + 8, 144, 144), img)
    p.end()
    out = OUT_DIR / "idle_animation_sequences.png"
    canvas.save(str(out))
    return out


def build_transitions(loader: CharacterAssetLoader) -> Path:
    f = _font()
    sample = ("shinobu", "mitsuri", "obanai", "snowman", "yuki", "peppermint", "lumi", "holly")
    states = ("idle_action", "typing", "hugging", "petting", "sleeping", "return_idle", "xmas_idle")
    nw, cw, rh, hdr = 160, 152, 160, 44
    canvas = QImage(nw + cw * len(states), hdr + rh * len(sample), QImage.Format.Format_RGBA8888)
    canvas.fill(QColor(246, 245, 250))
    p = QPainter(canvas)
    p.setFont(QFont(f, 13, QFont.Weight.Bold))
    p.setPen(QColor(38, 30, 56))
    p.drawText(QRectF(12, 6, canvas.width() - 24, 20), Qt.AlignmentFlag.AlignLeft, "Phase 14 — Living Idle to Interaction, Sleeping & Christmas Transitions")
    p.setFont(QFont(f, 9, QFont.Weight.Bold))
    for ci, st in enumerate(states):
        p.drawText(QRectF(nw + ci * cw, 25, cw, 16), Qt.AlignmentFlag.AlignCenter, st)
    for ri, cid in enumerate(sample):
        y0 = hdr + ri * rh
        p.setPen(QPen(QColor(224, 220, 236), 1.0))
        p.setBrush(QColor(255, 255, 255) if ri % 2 == 0 else QColor(250, 248, 254))
        p.drawRect(QRectF(0, y0, canvas.width(), rh))
        p.setFont(QFont(f, 9, QFont.Weight.Bold))
        p.setPen(QColor(46, 36, 66))
        p.drawText(QRectF(8, y0 + 10, nw - 14, rh - 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap, DISPLAY[cid])

        m = load_redesigned_character(cid)
        bundle = loader.load_rig_bundle(m)
        ctrl = AnimationController(m, asset_loader=loader)
        ctrl.start()
        player = ctrl.rig_player
        player.advance_ms(240.0)
        for ci, st in enumerate(states):
            if st == "idle_action":
                act = player.trigger_idle_action()
                player.advance_ms(act.duration_ms * 0.35 if act else 300.0)
            elif st in {"typing", "hugging", "petting", "sleeping"}:
                ctrl.request_state(st, force=True)
                player.advance_ms(320.0)
            elif st == "return_idle":
                ctrl.request_state("idle", force=True)
                player.advance_ms(260.0)
            else:
                ctrl.configure_seasonal(enabled=True, theme_id="christmas", snowfall_enabled=False, smooth=False)
                act = player.trigger_idle_action()
                player.advance_ms(act.duration_ms * 0.35 if act else 300.0)
            img = RigRenderer.render_to_pixmap(bundle, ctrl.active_rig_pose(), size=QSize(144, 144)).toImage()
            p.drawImage(QRectF(nw + ci * cw + 4, y0 + 8, 144, 144), img)
        ctrl.shutdown()
    p.end()
    out = OUT_DIR / "idle_to_interaction_transitions.png"
    canvas.save(str(out))
    return out


def main() -> None:
    app = QApplication.instance() or QApplication(sys.argv)
    _ = app
    loader = CharacterAssetLoader()

    # 1. all_13_idle_profiles.png
    items_1 = []
    for cid in ALL_13_IDS:
        prof = get_character_idle_profile(cid)
        assert prof is not None
        img, act_name = _render_idle_action(loader, cid, action_id=prof.micro_actions[0].action_id, phase=0.35, size=200)
        items_1.append((DISPLAY[cid], f"{prof.archetype} | {act_name}", img))
    p1 = _save_grid("Phase 14 — All 13 Companions: Tailored Living Idle Profiles", items_1, "all_13_idle_profiles.png", cols=5, thumb=196)

    # 2. all_13_breathing_comparison.png
    p2 = build_breathing_comparison(loader)

    # 3. all_13_micro_actions.png (peak micro-action + subtle expression)
    items_3 = []
    for cid in ALL_13_IDS:
        prof = get_character_idle_profile(cid)
        assert prof is not None
        spec = prof.micro_actions[1] if len(prof.micro_actions) > 1 else prof.micro_actions[0]
        img, _ = _render_idle_action(loader, cid, action_id=spec.action_id, phase=0.40, size=200)
        items_3.append((DISPLAY[cid], f"{spec.action_id} ({spec.expression or 'calm'})", img))
    p3 = _save_grid("Phase 14 — All 13 Companions: Personality Micro-Actions", items_3, "all_13_micro_actions.png", cols=5, thumb=196)

    # 4. all_13_secondary_motion.png (secondary hair/wings/halo/tail/twig/Xmas motion)
    items_4 = []
    for cid in ALL_13_IDS:
        prof = get_character_idle_profile(cid)
        assert prof is not None
        img, act_name = _render_idle_action(loader, cid, action_id=prof.micro_actions[-1].action_id, phase=0.38, size=200, christmas=(cid in {"shinobu", "snowman", "holly", "lumi"}))
        items_4.append((DISPLAY[cid], f"secondary: {act_name}", img))
    p4 = _save_grid("Phase 14 — Secondary Motion & Christmas Attachment Synergy", items_4, "all_13_secondary_motion.png", cols=5, thumb=196)

    # 5. idle_animation_sequences.png & 6. idle_to_interaction_transitions.png
    p5 = build_sequences(loader)
    p6 = build_transitions(loader)

    for p in (p1, p2, p3, p4, p5, p6):
        print(f"Saved: {p}")


if __name__ == "__main__":
    main()
