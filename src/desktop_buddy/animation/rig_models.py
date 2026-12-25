"""Data-driven 2.5D character rig schema, parent-child hierarchy, and transform solver."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PySide6.QtGui import QTransform

DEFAULT_RIG_CANVAS_WIDTH: int = 256
DEFAULT_RIG_CANVAS_HEIGHT: int = 256
DEFAULT_RIG_ANCHOR_GROUND: tuple[float, float] = (128.0, 232.0)

# Semantic fallback pivots in 256x256 logical space when manifests omit explicit pivot coordinates.
DEFAULT_SLOT_PIVOTS: dict[str, tuple[float, float]] = {
    "ground_shadow": (128.0, 232.0),
    "shadow": (128.0, 232.0),
    "back_effects": (128.0, 168.0),
    "back_accessories": (128.0, 152.0),
    "back_hair": (128.0, 118.0),
    "tail": (128.0, 184.0),
    "wings": (128.0, 156.0),
    "leg_left": (112.0, 198.0),
    "leg_right": (144.0, 198.0),
    "body": (128.0, 182.0),
    "torso": (128.0, 182.0),
    "arm_left": (96.0, 156.0),
    "arm_right": (160.0, 156.0),
    "neck": (128.0, 136.0),
    "head": (128.0, 126.0),
    "face": (128.0, 108.0),
    "eyes": (128.0, 104.0),
    "eyebrows": (128.0, 92.0),
    "mouth": (128.0, 120.0),
    "cheeks": (128.0, 112.0),
    "hair_front": (128.0, 88.0),
    "head_decoration": (128.0, 74.0),
    "head_accessory": (128.0, 70.0),
    "front_accessory": (128.0, 148.0),
}


def _finite_float(raw: Any, default: float, *, minimum: float = -1024.0, maximum: float = 1024.0) -> float:
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return default
    val = float(raw)
    if not math.isfinite(val):
        return default
    return max(minimum, min(maximum, val))


def _parse_vec2(raw: Any, default: tuple[float, float], *, minimum: float = -1024.0, maximum: float = 1024.0) -> tuple[float, float]:
    if isinstance(raw, (list, tuple)) and len(raw) == 2:
        return (
            _finite_float(raw[0], default[0], minimum=minimum, maximum=maximum),
            _finite_float(raw[1], default[1], minimum=minimum, maximum=maximum),
        )
    return default


def _parse_scale(raw: Any, default: tuple[float, float] = (1.0, 1.0)) -> tuple[float, float]:
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        val = _finite_float(raw, 1.0, minimum=0.05, maximum=4.0)
        return (val, val)
    return _parse_vec2(raw, default, minimum=0.05, maximum=4.0)


def infer_part_slot(part_id: str, explicit_slot: str = "") -> str:
    """Resolve canonical semantic slot identifier for a rig part."""
    if explicit_slot.strip():
        return explicit_slot.strip().lower()
    pid = part_id.strip().lower()
    if pid in DEFAULT_SLOT_PIVOTS:
        return pid
    aliases = {
        "legs_feet": "leg_left",
        "base_body": "body",
        "back_cloak": "back_accessories",
        "back_hair_cloak": "back_hair",
        "haori_back": "back_accessories",
        "kanzashi": "head_decoration",
        "scarf": "front_accessory",
        "carrot_nose": "face",
    }
    if pid in aliases:
        return aliases[pid]
    if "shadow" in pid:
        return "shadow"
    if "eye" in pid and "brow" not in pid:
        return "eyes"
    if "brow" in pid:
        return "eyebrows"
    if "mouth" in pid:
        return "mouth"
    if "cheek" in pid or "blush" in pid:
        return "cheeks"
    if "arm_l" in pid or "left_arm" in pid:
        return "arm_left"
    if "arm_r" in pid or "right_arm" in pid:
        return "arm_right"
    if "leg_l" in pid or "left_leg" in pid:
        return "leg_left"
    if "leg_r" in pid or "right_leg" in pid:
        return "leg_right"
    if "head" in pid:
        return "head"
    if "body" in pid:
        return "body"
    return pid


@dataclass(frozen=True)
class RigPartTransform:
    """Interpolatable local animation channels relative to a part's rest pose."""

    tx: float = 0.0
    ty: float = 0.0
    rot: float = 0.0
    sx: float = 1.0
    sy: float = 1.0
    opacity: float = 1.0
    visible: bool = True

    def is_identity(self) -> bool:
        """Return True if all numeric channels equal rest identity."""
        return (
            abs(self.tx) < 1e-4
            and abs(self.ty) < 1e-4
            and abs(self.rot) < 1e-4
            and abs(self.sx - 1.0) < 1e-4
            and abs(self.sy - 1.0) < 1e-4
            and abs(self.opacity - 1.0) < 1e-4
            and self.visible
        )


def interpolate_transform(
    start: RigPartTransform,
    end: RigPartTransform,
    alpha: float,
) -> RigPartTransform:
    """Linearly blend two RigPartTransform values with clamped alpha in [0, 1]."""
    t = max(0.0, min(1.0, float(alpha)))
    inv = 1.0 - t
    return RigPartTransform(
        tx=start.tx * inv + end.tx * t,
        ty=start.ty * inv + end.ty * t,
        rot=start.rot * inv + end.rot * t,
        sx=start.sx * inv + end.sx * t,
        sy=start.sy * inv + end.sy * t,
        opacity=max(0.0, min(1.0, start.opacity * inv + end.opacity * t)),
        visible=end.visible if t >= 0.5 else start.visible,
    )


def add_transforms(base: RigPartTransform, delta: RigPartTransform) -> RigPartTransform:
    """Combine base pose and non-conflicting secondary offset cleanly without mutation."""
    return RigPartTransform(
        tx=base.tx + delta.tx,
        ty=base.ty + delta.ty,
        rot=base.rot + delta.rot,
        sx=base.sx * delta.sx,
        sy=base.sy * delta.sy,
        opacity=max(0.0, min(1.0, base.opacity * delta.opacity)),
        visible=base.visible and delta.visible,
    )


@dataclass(frozen=True)
class RigPartSpec:
    """Static validated layer configuration for a single articulated character part."""

    part_id: str
    slot: str
    parent: str = "root"
    z: int = 50
    pivot: tuple[float, float] = (128.0, 128.0)
    offset: tuple[float, float] = (0.0, 0.0)
    rotation: float = 0.0
    scale: tuple[float, float] = (1.0, 1.0)
    opacity: float = 1.0
    visible: bool = True
    image_path: Path | None = None
    variants: dict[str, Path] = field(default_factory=dict)
    default_variant: str = "neutral"
    sprite_origin: str = "canvas"  # "canvas" (256x256 authored) or "centered"
    sprite_pivot: tuple[float, float] | None = None
    swing_lag: float = 0.0


@dataclass(frozen=True)
class AccessoryAttachmentSpec:
    """Attachment configuration for removable permanent or seasonal accessories."""

    attachment_id: str
    parent: str = "head"
    z: int = 120
    pivot: tuple[float, float] = (128.0, 70.0)
    offset: tuple[float, float] = (0.0, 0.0)
    rotation: float = 0.0
    scale: tuple[float, float] = (1.0, 1.0)
    opacity: float = 1.0
    visible: bool = True
    image_path: Path | None = None
    swing_lag: float = 0.25
    replaces_slots: tuple[str, ...] = ()
    sprite_origin: str = "canvas"
    sprite_pivot: tuple[float, float] | None = None


@dataclass(frozen=True)
class SeasonalThemeSpec:
    """Optional non-destructive seasonal outfit/accessory bundle for a character."""

    theme_id: str
    display_label: str
    attachments: dict[str, AccessoryAttachmentSpec] = field(default_factory=dict)
    particle_preset: str = ""


@dataclass(frozen=True)
class CharacterRigDefinition:
    """Validated data-driven 2.5D rig layout and parent-child order."""

    character_id: str
    render_mode: str = "layered_2_5d"
    logical_width: int = DEFAULT_RIG_CANVAS_WIDTH
    logical_height: int = DEFAULT_RIG_CANVAS_HEIGHT
    anchor_ground: tuple[float, float] = DEFAULT_RIG_ANCHOR_GROUND
    parts: dict[str, RigPartSpec] = field(default_factory=dict)
    part_order: tuple[str, ...] = ()
    seasonal_themes: dict[str, SeasonalThemeSpec] = field(default_factory=dict)
    _sorted_parts: tuple[RigPartSpec, ...] = field(default=(), init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        ordered = tuple(sorted(self.parts.values(), key=lambda p: (p.z, p.part_id)))
        object.__setattr__(self, "_sorted_parts", ordered)

    def get_part(self, part_id: str) -> RigPartSpec | None:
        """Return a part spec by ID if present."""
        return self.parts.get(part_id)

    def parts_by_z(self) -> tuple[RigPartSpec, ...]:
        """Return parts sorted stably by increasing z-order (precomputed once at load)."""
        if len(self._sorted_parts) == len(self.parts):
            return self._sorted_parts
        return tuple(sorted(self.parts.values(), key=lambda p: (p.z, p.part_id)))


@dataclass(frozen=True)
class RigFramePose:
    """Evaluated single-frame 2.5D rig pose ready for QPainter rendering."""

    state_name: str
    expression_name: str
    part_transforms: dict[str, RigPartTransform]
    world_transforms: dict[str, QTransform]
    variant_overrides: dict[str, str]
    hidden_slots: frozenset[str] = frozenset()
    active_accessories: tuple[AccessoryAttachmentSpec, ...] = ()
    accessory_world_transforms: dict[str, QTransform] = field(default_factory=dict)
    particle_preset: str = ""
    frame_tick: int = 0


def resolve_topological_part_order(parts: Mapping[str, RigPartSpec]) -> tuple[str, dict[str, str]]:
    """Order parts parent-before-child while safely breaking any parent cycles back to 'root'."""
    valid_parents = {"ground", "root", *parts.keys()}
    effective_parents: dict[str, str] = {}
    for pid, spec in parts.items():
        if spec.slot in {"shadow", "ground_shadow"} and spec.parent in {"", "root", "ground"}:
            effective_parents[pid] = "ground"
        elif spec.parent in valid_parents and spec.parent != pid:
            effective_parents[pid] = spec.parent
        else:
            effective_parents[pid] = "root"

    ordered: list[str] = []
    state: dict[str, int] = {}  # 0/missing=unvisited, 1=visiting, 2=done

    def _visit(node: str) -> None:
        node_state = state.get(node, 0)
        if node_state == 2:
            return
        if node_state == 1:
            return
        state[node] = 1
        parent_id = effective_parents.get(node, "root")
        if parent_id in parts:
            if state.get(parent_id, 0) == 1:
                # Break cycle safely by reparenting child edge onto root.
                effective_parents[node] = "root"
            else:
                _visit(parent_id)
        state[node] = 2
        ordered.append(node)

    for pid in parts:
        _visit(pid)

    return tuple(ordered), effective_parents


def parse_rig_definition_from_manifest(
    character_id: str,
    *,
    rig_meta: Mapping[str, Any] | None,
    seasonal_appearance_meta: Mapping[str, Any] | None = None,
    canvas_width: int = DEFAULT_RIG_CANVAS_WIDTH,
    canvas_height: int = DEFAULT_RIG_CANVAS_HEIGHT,
) -> CharacterRigDefinition | None:
    """Build a normalized, cycle-free ``CharacterRigDefinition`` from validated manifest metadata."""
    if not isinstance(rig_meta, Mapping):
        return None
    render_mode = str(rig_meta.get("render_mode", "layered_2_5d")).strip().lower()
    if render_mode != "layered_2_5d":
        return None

    logical_w = max(64, min(512, int(rig_meta.get("logical_width") or canvas_width or DEFAULT_RIG_CANVAS_WIDTH)))
    logical_h = max(64, min(512, int(rig_meta.get("logical_height") or canvas_height or DEFAULT_RIG_CANVAS_HEIGHT)))
    default_anchor = (logical_w * 0.5, logical_h * (232.0 / 256.0))
    anchor_ground = _parse_vec2(rig_meta.get("anchor_ground"), default_anchor, minimum=0.0, maximum=512.0)

    raw_parts = rig_meta.get("parts")
    if not isinstance(raw_parts, Mapping) or not raw_parts:
        return None

    parsed_parts: dict[str, RigPartSpec] = {}
    for raw_pid, raw_cfg in raw_parts.items():
        if not isinstance(raw_pid, str) or not raw_pid.strip() or not isinstance(raw_cfg, Mapping):
            continue
        pid = raw_pid.strip()
        slot = infer_part_slot(pid, str(raw_cfg.get("slot") or ""))
        default_pivot = DEFAULT_SLOT_PIVOTS.get(slot, (logical_w * 0.5, logical_h * 0.5))
        pivot = _parse_vec2(raw_cfg.get("pivot"), default_pivot, minimum=-512.0, maximum=1024.0)
        offset = _parse_vec2(raw_cfg.get("offset"), (0.0, 0.0), minimum=-512.0, maximum=512.0)
        rotation = _finite_float(raw_cfg.get("rotation"), 0.0, minimum=-360.0, maximum=360.0)
        scale = _parse_scale(raw_cfg.get("scale"), (1.0, 1.0))
        opacity = _finite_float(raw_cfg.get("opacity"), 1.0, minimum=0.0, maximum=1.0)
        visible = bool(raw_cfg.get("visible", True))
        default_parent = "ground" if slot in {"shadow", "ground_shadow"} else "root"
        parent = str(raw_cfg.get("parent") or default_parent).strip() or default_parent
        z_val = int(raw_cfg.get("z", 50)) if isinstance(raw_cfg.get("z"), int) else 50
        z_val = max(0, min(1000, z_val))

        img_raw = raw_cfg.get("image")
        image_path = Path(str(img_raw)) if img_raw else None
        raw_variants = raw_cfg.get("variants")
        variants: dict[str, Path] = {}
        if isinstance(raw_variants, Mapping):
            for vkey, vpath in raw_variants.items():
                if isinstance(vkey, str) and vkey.strip() and vpath:
                    variants[vkey.strip().lower()] = Path(str(vpath))
        default_variant = str(raw_cfg.get("default_variant") or "neutral").strip().lower() or "neutral"
        if variants and default_variant not in variants:
            default_variant = next(iter(variants))

        sprite_origin = str(raw_cfg.get("sprite_origin") or "canvas").strip().lower()
        if sprite_origin not in {"canvas", "centered"}:
            sprite_origin = "canvas"
        raw_sp = raw_cfg.get("sprite_pivot")
        sprite_pivot = _parse_vec2(raw_sp, (0.0, 0.0)) if raw_sp is not None else None
        swing_lag = _finite_float(raw_cfg.get("swing_lag"), 0.0, minimum=0.0, maximum=1.0)

        parsed_parts[pid] = RigPartSpec(
            part_id=pid,
            slot=slot,
            parent=parent,
            z=z_val,
            pivot=pivot,
            offset=offset,
            rotation=rotation,
            scale=scale,
            opacity=opacity,
            visible=visible,
            image_path=image_path,
            variants=variants,
            default_variant=default_variant,
            sprite_origin=sprite_origin,
            sprite_pivot=sprite_pivot,
            swing_lag=swing_lag,
        )

    part_order, resolved_parents = resolve_topological_part_order(parsed_parts)
    normalized_parts = {
        pid: RigPartSpec(
            part_id=spec.part_id,
            slot=spec.slot,
            parent=resolved_parents[pid],
            z=spec.z,
            pivot=spec.pivot,
            offset=spec.offset,
            rotation=spec.rotation,
            scale=spec.scale,
            opacity=spec.opacity,
            visible=spec.visible,
            image_path=spec.image_path,
            variants=spec.variants,
            default_variant=spec.default_variant,
            sprite_origin=spec.sprite_origin,
            sprite_pivot=spec.sprite_pivot,
            swing_lag=spec.swing_lag,
        )
        for pid, spec in parsed_parts.items()
    }

    seasonal_themes: dict[str, SeasonalThemeSpec] = {}
    if isinstance(seasonal_appearance_meta, Mapping):
        for theme_key, theme_raw in seasonal_appearance_meta.items():
            if not isinstance(theme_key, str) or not theme_key.strip() or not isinstance(theme_raw, Mapping):
                continue
            t_id = theme_key.strip().lower()
            atts: dict[str, AccessoryAttachmentSpec] = {}
            raw_atts = theme_raw.get("attachments", {})
            if isinstance(raw_atts, Mapping):
                for att_key, att_cfg in raw_atts.items():
                    if not isinstance(att_key, str) or not att_key.strip() or not isinstance(att_cfg, Mapping):
                        continue
                    a_id = att_key.strip()
                    img = att_cfg.get("image")
                    parent = str(att_cfg.get("parent") or "head").strip() or "head"
                    if parent not in normalized_parts and parent not in {"ground", "root"}:
                        parent = "head" if "head" in normalized_parts else "root"
                    parent_pivot = (
                        normalized_parts[parent].pivot
                        if parent in normalized_parts
                        else DEFAULT_SLOT_PIVOTS.get("head_accessory", (128.0, 70.0))
                    )
                    default_att_pivot = (
                        (parent_pivot[0], max(16.0, parent_pivot[1] - 46.0))
                        if parent in normalized_parts
                        else DEFAULT_SLOT_PIVOTS["head_accessory"]
                    )
                    pivot = _parse_vec2(att_cfg.get("pivot"), default_att_pivot, minimum=-512.0, maximum=1024.0)
                    offset = _parse_vec2(att_cfg.get("offset"), (0.0, 0.0), minimum=-512.0, maximum=512.0)
                    rot = _finite_float(att_cfg.get("rotation"), 0.0, minimum=-360.0, maximum=360.0)
                    scale = _parse_scale(att_cfg.get("scale"), (1.0, 1.0))
                    z_val = int(att_cfg.get("z", 120)) if isinstance(att_cfg.get("z"), int) else 120
                    z_val = max(0, min(1000, z_val))
                    swing_lag = _finite_float(att_cfg.get("swing_lag"), 0.25, minimum=0.0, maximum=1.0)
                    replaces_raw = att_cfg.get("replaces_slots") or ()
                    replaces_slots = (
                        tuple(str(s).strip().lower() for s in replaces_raw if isinstance(s, str) and s.strip())
                        if isinstance(replaces_raw, (list, tuple))
                        else ()
                    )
                    sprite_origin = str(att_cfg.get("sprite_origin") or "canvas").strip().lower()
                    if sprite_origin not in {"canvas", "centered"}:
                        sprite_origin = "canvas"
                    raw_sp = att_cfg.get("sprite_pivot")
                    sprite_pivot = _parse_vec2(raw_sp, (0.0, 0.0)) if raw_sp is not None else None
                    atts[a_id] = AccessoryAttachmentSpec(
                        attachment_id=a_id,
                        parent=parent,
                        z=z_val,
                        pivot=pivot,
                        offset=offset,
                        rotation=rot,
                        scale=scale,
                        opacity=_finite_float(att_cfg.get("opacity"), 1.0, minimum=0.0, maximum=1.0),
                        visible=bool(att_cfg.get("visible", True)),
                        image_path=Path(str(img)) if img else None,
                        swing_lag=swing_lag,
                        replaces_slots=replaces_slots,
                        sprite_origin=sprite_origin,
                        sprite_pivot=sprite_pivot,
                    )
            seasonal_themes[t_id] = SeasonalThemeSpec(
                theme_id=t_id,
                display_label=str(theme_raw.get("display_label") or t_id.title()),
                attachments=atts,
                particle_preset=str(theme_raw.get("particle_preset") or "").strip().lower(),
            )

    return CharacterRigDefinition(
        character_id=character_id,
        render_mode=render_mode,
        logical_width=logical_w,
        logical_height=logical_h,
        anchor_ground=anchor_ground,
        parts=normalized_parts,
        part_order=part_order,
        seasonal_themes=seasonal_themes,
    )


def compute_world_transforms(
    rig: CharacterRigDefinition,
    part_transforms: Mapping[str, RigPartTransform],
    *,
    accessories: Iterable[AccessoryAttachmentSpec] = (),
) -> tuple[dict[str, QTransform], dict[str, QTransform]]:
    """Compute exact fresh parent-child ``QTransform`` hierarchy per frame (zero drift).

    Each returned ``QTransform`` maps a part's local origin `(0, 0)` (at that part's pivot)
    into the rig's logical canvas `(logical_width x logical_height)`.
    """
    ground_tf = QTransform()
    root_anim = part_transforms.get("root", RigPartTransform())
    anchor_x, anchor_y = rig.anchor_ground
    root_tf = QTransform()
    root_tf.translate(anchor_x + root_anim.tx, anchor_y + root_anim.ty)
    if abs(root_anim.rot) > 1e-5:
        root_tf.rotate(root_anim.rot)
    if abs(root_anim.sx - 1.0) > 1e-5 or abs(root_anim.sy - 1.0) > 1e-5:
        root_tf.scale(root_anim.sx, root_anim.sy)

    world: dict[str, QTransform] = {}
    parent_rotations: dict[str, float] = {"ground": 0.0, "root": root_anim.rot}

    for pid in rig.part_order:
        spec = rig.parts[pid]
        anim = part_transforms.get(pid, RigPartTransform())
        parent_id = spec.parent
        if parent_id == "ground":
            parent_tf = ground_tf
            parent_pivot = (0.0, 0.0)
            parent_rot = 0.0
        elif parent_id == "root" or parent_id not in world:
            parent_tf = root_tf
            parent_pivot = rig.anchor_ground
            parent_rot = root_anim.rot
        else:
            parent_tf = world[parent_id]
            parent_pivot = rig.parts[parent_id].pivot
            parent_rot = parent_rotations.get(parent_id, 0.0)

        local_tf = QTransform()
        dx = (spec.pivot[0] - parent_pivot[0]) + spec.offset[0] + anim.tx
        dy = (spec.pivot[1] - parent_pivot[1]) + spec.offset[1] + anim.ty
        local_tf.translate(dx, dy)

        lag_rot = -parent_rot * spec.swing_lag * 0.35 if spec.swing_lag > 0.0 else 0.0
        total_rot = spec.rotation + anim.rot + lag_rot
        if abs(total_rot) > 1e-5:
            local_tf.rotate(total_rot)

        sx = spec.scale[0] * anim.sx
        sy = spec.scale[1] * anim.sy
        if abs(sx - 1.0) > 1e-5 or abs(sy - 1.0) > 1e-5:
            local_tf.scale(sx, sy)

        world[pid] = local_tf * parent_tf
        parent_rotations[pid] = parent_rot + total_rot

    acc_world: dict[str, QTransform] = {}
    for acc in accessories:
        parent_id = acc.parent
        if parent_id == "ground":
            parent_tf = ground_tf
            parent_pivot = (0.0, 0.0)
            parent_rot = 0.0
        elif parent_id == "root" or parent_id not in world:
            parent_tf = root_tf
            parent_pivot = rig.anchor_ground
            parent_rot = root_anim.rot
        else:
            parent_tf = world[parent_id]
            parent_pivot = rig.parts[parent_id].pivot
            parent_rot = parent_rotations.get(parent_id, 0.0)

        anim = part_transforms.get(acc.attachment_id, RigPartTransform())
        local_tf = QTransform()
        dx = (acc.pivot[0] - parent_pivot[0]) + acc.offset[0] + anim.tx
        dy = (acc.pivot[1] - parent_pivot[1]) + acc.offset[1] + anim.ty
        local_tf.translate(dx, dy)

        lag_rot = -parent_rot * acc.swing_lag * 0.35 if acc.swing_lag > 0.0 else 0.0
        total_rot = acc.rotation + anim.rot + lag_rot
        if abs(total_rot) > 1e-5:
            local_tf.rotate(total_rot)

        sx = acc.scale[0] * anim.sx
        sy = acc.scale[1] * anim.sy
        if abs(sx - 1.0) > 1e-5 or abs(sy - 1.0) > 1e-5:
            local_tf.scale(sx, sy)

        acc_world[acc.attachment_id] = local_tf * parent_tf

    return world, acc_world
