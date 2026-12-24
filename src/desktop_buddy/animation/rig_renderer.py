"""Stateless QPainter compositor for layered 2.5D character rigs and accessories."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QPointF, QRect, QSize, Qt
from PySide6.QtGui import QImage, QPainter, QPixmap, QTransform

from desktop_buddy.animation.rig_models import (
    AccessoryAttachmentSpec,
    CharacterRigDefinition,
    RigFramePose,
    RigPartSpec,
    RigPartTransform,
)


def compute_centered_aspect_rect(container_size: QSize, content_size: QSize) -> QRect:
    """Compute a centered target QRect preserving aspect ratio within ``container_size``."""
    if (
        container_size.width() <= 0
        or container_size.height() <= 0
        or content_size.width() <= 0
        or content_size.height() <= 0
    ):
        return QRect(0, 0, 0, 0)

    scaled_size = content_size.scaled(container_size, Qt.AspectRatioMode.KeepAspectRatio)
    x = (container_size.width() - scaled_size.width()) // 2
    y = (container_size.height() - scaled_size.height()) // 2
    return QRect(x, y, scaled_size.width(), scaled_size.height())


@dataclass(frozen=True)
class RigAssetBundle:
    """Decoded, character-scoped layer & attachment QPixmap bundle."""

    character_id: str
    rig: CharacterRigDefinition
    images_by_path: dict[Path, QPixmap]

    def resolve_part_pixmap(self, part: RigPartSpec, variant_name: str | None) -> QPixmap | None:
        """Resolve best valid QPixmap for ``part`` and requested variant cleanly."""
        if variant_name and part.variants:
            vpath = part.variants.get(variant_name)
            if vpath is not None:
                pm = self.images_by_path.get(vpath.resolve())
                if pm is not None and not pm.isNull():
                    return pm
            default_path = part.variants.get(part.default_variant)
            if default_path is not None:
                pm = self.images_by_path.get(default_path.resolve())
                if pm is not None and not pm.isNull():
                    return pm
        if part.image_path is not None:
            pm = self.images_by_path.get(part.image_path.resolve())
            if pm is not None and not pm.isNull():
                return pm
        if part.variants:
            for candidate in part.variants.values():
                pm = self.images_by_path.get(candidate.resolve())
                if pm is not None and not pm.isNull():
                    return pm
        return None

    def resolve_accessory_pixmap(self, accessory: AccessoryAttachmentSpec) -> QPixmap | None:
        """Resolve loaded QPixmap for an attached accessory if available."""
        if accessory.image_path is None:
            return None
        pm = self.images_by_path.get(accessory.image_path.resolve())
        return pm if pm is not None and not pm.isNull() else None


class RigRenderer:
    """Renders any ``CharacterRigDefinition`` + ``RigFramePose`` onto any Qt QPainter surface."""

    @staticmethod
    def _draw_offset_for_pixmap(
        pixmap: QPixmap,
        *,
        pivot: tuple[float, float],
        sprite_origin: str,
        sprite_pivot: tuple[float, float] | None,
    ) -> QPointF:
        if sprite_pivot is not None:
            return QPointF(-sprite_pivot[0], -sprite_pivot[1])
        if sprite_origin == "centered":
            return QPointF(-pixmap.width() * 0.5, -pixmap.height() * 0.5)
        return QPointF(-pivot[0], -pivot[1])

    @classmethod
    def render(
        cls,
        painter: QPainter,
        *,
        target_rect: QRect,
        bundle: RigAssetBundle,
        pose: RigFramePose,
        offset_xy: tuple[int, int] = (0, 0),
    ) -> int:
        """Paint all visible z-ordered rig parts and active accessories into ``target_rect``.

        Returns the number of layers actually drawn (useful for telemetry/tests).
        """
        if target_rect.width() <= 0 or target_rect.height() <= 0:
            return 0

        logical_w = max(1, bundle.rig.logical_width)
        logical_h = max(1, bundle.rig.logical_height)
        scale_x = target_rect.width() / float(logical_w)
        scale_y = target_rect.height() / float(logical_h)

        viewport_tf = QTransform()
        viewport_tf.translate(target_rect.left() + offset_xy[0], target_rect.top() + offset_xy[1])
        viewport_tf.scale(scale_x, scale_y)

        draw_items: list[tuple[int, int, str, QPixmap, QTransform, float, QPointF]] = []

        for part in bundle.rig.parts_by_z():
            if part.slot in pose.hidden_slots:
                continue
            has_anim_tf = part.part_id in pose.part_transforms
            if not part.visible and not has_anim_tf:
                continue
            anim_tf = pose.part_transforms.get(part.part_id, RigPartTransform())
            if not anim_tf.visible:
                continue
            opacity = max(0.0, min(1.0, part.opacity * anim_tf.opacity))
            if opacity <= 0.01:
                continue
            variant = pose.variant_overrides.get(part.part_id)
            pm = bundle.resolve_part_pixmap(part, variant)
            if pm is None or pm.isNull():
                continue
            world_tf = pose.world_transforms.get(part.part_id)
            if world_tf is None:
                continue
            draw_origin = cls._draw_offset_for_pixmap(
                pm,
                pivot=part.pivot,
                sprite_origin=part.sprite_origin,
                sprite_pivot=part.sprite_pivot,
            )
            draw_items.append((part.z, 0, part.part_id, pm, world_tf * viewport_tf, opacity, draw_origin))

        for acc in pose.active_accessories:
            if not acc.visible:
                continue
            anim_tf = pose.part_transforms.get(acc.attachment_id, RigPartTransform())
            if not anim_tf.visible:
                continue
            opacity = max(0.0, min(1.0, acc.opacity * anim_tf.opacity))
            if opacity <= 0.01:
                continue
            pm = bundle.resolve_accessory_pixmap(acc)
            if pm is None or pm.isNull():
                continue
            world_tf = pose.accessory_world_transforms.get(acc.attachment_id)
            if world_tf is None:
                continue
            draw_origin = cls._draw_offset_for_pixmap(
                pm,
                pivot=acc.pivot,
                sprite_origin=acc.sprite_origin,
                sprite_pivot=acc.sprite_pivot,
            )
            draw_items.append((acc.z, 1, acc.attachment_id, pm, world_tf * viewport_tf, opacity, draw_origin))

        draw_items.sort(key=lambda item: (item[0], item[1], item[2]))

        drawn_count = 0
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        base_tf = painter.worldTransform()
        base_opacity = painter.opacity()

        for _z, _kind, _lid, pm, item_tf, opacity, draw_origin in draw_items:
            painter.setWorldTransform(item_tf * base_tf, False)
            painter.setOpacity(base_opacity * opacity)
            painter.drawPixmap(draw_origin, pm)
            drawn_count += 1

        painter.restore()
        return drawn_count

    @classmethod
    def render_to_pixmap(
        cls,
        bundle: RigAssetBundle,
        pose: RigFramePose,
        *,
        size: QSize | None = None,
    ) -> QPixmap:
        """Render a single composite transparent QPixmap snapshot (for previews/avatars)."""
        out_size = size or QSize(bundle.rig.logical_width, bundle.rig.logical_height)
        image = QImage(out_size, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        cls.render(
            painter,
            target_rect=QRect(0, 0, out_size.width(), out_size.height()),
            bundle=bundle,
            pose=pose,
        )
        painter.end()
        return QPixmap.fromImage(image)
