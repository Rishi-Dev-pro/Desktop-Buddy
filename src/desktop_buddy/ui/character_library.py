"""Compact floating Character Library panel with live preview, switching, and secure ZIP import."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QCloseEvent, QKeyEvent, QMouseEvent, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from desktop_buddy.animation.animation_player import AnimationPlayer
from desktop_buddy.animation.animation_state import AnimationState
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.importer import CharacterImportError, import_character_zip
from desktop_buddy.characters.models import (
    CharacterManifest,
    CharacterSummary,
    CharacterValidationError,
)
from desktop_buddy.characters.registry import CharacterRegistry
from desktop_buddy.core.constants import DEFAULT_CHARACTER_ID
from desktop_buddy.ui.buddy_surface import BuddySurface
from desktop_buddy.ui.positioning import (
    ScreenBounds,
    calculate_anchored_popup_position,
    get_qt_screen_bounds,
)

_LIBRARY_QSS = """
QFrame#characterLibraryCard {
    background-color: #FFF9F2;
    border: 1.5px solid #E5D6C3;
    border-radius: 14px;
}
QLabel {
    color: #4A3728;
    font-family: 'Segoe UI', sans-serif;
}
QLabel#libraryTitle {
    font-size: 12px;
    font-weight: 700;
    color: #4A3728;
}
QLabel#detailName {
    font-size: 15px;
    font-weight: 700;
    color: #2D2118;
}
QLabel#mutedCaption {
    color: #7A6352;
    font-size: 11px;
}
QLabel#statusFeedbackError {
    color: #B91C1C;
    font-size: 11px;
    font-weight: 600;
}
QLabel#statusFeedbackOk {
    color: #047857;
    font-size: 11px;
    font-weight: 600;
}
QLabel#originBadge {
    background-color: #F3E8D8;
    color: #5C4433;
    border-radius: 8px;
    padding: 2px 7px;
    font-size: 10px;
    font-weight: 700;
}
QPushButton#libraryCloseBtn {
    background-color: transparent;
    color: #7A6352;
    border: none;
    border-radius: 8px;
    font-size: 13px;
    font-weight: 700;
    padding: 2px 6px;
}
QPushButton#libraryCloseBtn:hover {
    background-color: #F3E8D8;
    color: #4A3728;
}
QPushButton[role="charCard"] {
    background-color: #FFFFFF;
    color: #3D2B1F;
    border: 1.5px solid #E5D6C3;
    border-radius: 10px;
    padding: 0px;
    text-align: left;
}
QPushButton[role="charCard"]:hover {
    background-color: #FFF4E6;
    border-color: #D9A066;
}
QPushButton[role="charCard"]:checked {
    background-color: #EEF2FF;
    border-color: #4F46E5;
}
QLabel[role="cardTitle"] {
    color: #3D2B1F;
    font-size: 11px;
    font-weight: 700;
    background: transparent;
}
QPushButton[role="charCard"]:checked QLabel[role="cardTitle"] {
    color: #312E81;
}
QLabel[role="cardSub"] {
    color: #7A6352;
    font-size: 10px;
    background: transparent;
}
QPushButton[role="charCard"]:checked QLabel[role="cardSub"] {
    color: #4338CA;
}
QPushButton[role="panelBtn"] {
    background-color: #FFFFFF;
    color: #4A3728;
    border: 1px solid #E5D6C3;
    border-radius: 8px;
    padding: 5px 10px;
    font-size: 11px;
    font-weight: 600;
}
QPushButton[role="panelBtn"]:hover {
    background-color: #FFF4E6;
    border-color: #D9A066;
}
QPushButton[role="panelBtn"]:disabled {
    color: #B6A394;
    background-color: #F8F3ED;
}
QPushButton[role="dangerBtn"] {
    background-color: #FEF2F2;
    color: #B91C1C;
    border: 1px solid #FECACA;
    border-radius: 8px;
    padding: 5px 10px;
    font-size: 11px;
    font-weight: 600;
}
QPushButton[role="dangerBtn"]:hover {
    background-color: #FEE2E2;
}
QPushButton[role="dangerBtn"]:disabled {
    background-color: #F8F3ED;
    color: #B6A394;
    border-color: #E5D6C3;
}
QPushButton[role="primaryBtn"] {
    background-color: #4F46E5;
    color: #FFFFFF;
    border: 1px solid #4338CA;
    border-radius: 8px;
    padding: 5px 12px;
    font-size: 11px;
    font-weight: 700;
}
QPushButton[role="primaryBtn"]:hover {
    background-color: #4338CA;
}
QPushButton[role="primaryBtn"]:disabled {
    background-color: #C7D2FE;
    border-color: #A5B4FC;
    color: #4338CA;
}
QComboBox {
    background-color: #FFFFFF;
    color: #3D2B1F;
    border: 1px solid #DFCEBA;
    border-radius: 7px;
    padding: 3px 8px;
    min-height: 22px;
    font-size: 11px;
}
QComboBox:hover {
    border-color: #D9A066;
}
QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    color: #3D2B1F;
    selection-background-color: #EEF2FF;
    selection-color: #312E81;
    border: 1px solid #DFCEBA;
    outline: none;
}
QFrame#subCard {
    background-color: #FFFFFF;
    border: 1px solid #ECE0D1;
    border-radius: 10px;
}
QScrollArea, QWidget#libraryListContainer {
    border: none;
    background-color: transparent;
}
QScrollBar:vertical {
    background: transparent;
    width: 6px;
    margin: 2px 0px;
}
QScrollBar::handle:vertical {
    background: #D9C7B2;
    border-radius: 3px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: #C4A98B;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
}
"""


def _build_library_flags(*, always_on_top: bool = True) -> Qt.WindowType:
    flags = (
        Qt.WindowType.FramelessWindowHint
        | Qt.WindowType.Tool
        | Qt.WindowType.NoDropShadowWindowHint
    )
    if always_on_top:
        flags |= Qt.WindowType.WindowStaysOnTopHint
    return flags


class BuddyCharacterLibrary(QWidget):
    """Compact floating companion picker with isolated live animation preview & import."""

    character_selected = Signal(str)
    character_removed = Signal(str)
    library_closed = Signal()

    def __init__(
        self,
        registry: CharacterRegistry,
        *,
        active_character_id: str = DEFAULT_CHARACTER_ID,
        always_on_top: bool = True,
        screens_provider: Callable[[], Sequence[ScreenBounds]] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._registry = registry
        self._active_character_id = active_character_id
        self._selected_preview_id = active_character_id
        self._always_on_top = bool(always_on_top)
        self._screens_provider = screens_provider or get_qt_screen_bounds

        self._anchor_rect = QRect(0, 0, 128, 128)
        self._drag_offset = None
        self._manual_moved = False
        self._summaries: dict[str, CharacterSummary] = {}
        self._card_buttons: dict[str, QPushButton] = {}
        self._preview_manifest: CharacterManifest | None = None

        # Isolated preview-only player/loader so desktop BuddyWindow never flickers on preview.
        self._preview_loader = CharacterAssetLoader()
        self._preview_player = AnimationPlayer(parent=self)

        self.setObjectName("characterLibraryWindow")
        self.setWindowFlags(_build_library_flags(always_on_top=self._always_on_top))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedSize(486, 476)

        self._build_ui()
        self._preview_player.pixmap_changed.connect(self.preview_surface.set_frame)
        self.refresh_catalog()

    def _build_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)

        self._card = QFrame(self)
        self._card.setObjectName("characterLibraryCard")
        self._card.setStyleSheet(_LIBRARY_QSS)
        root_layout.addWidget(self._card)

        card_layout = QVBoxLayout(self._card)
        card_layout.setContentsMargins(10, 9, 10, 10)
        card_layout.setSpacing(8)

        # Draggable header bar
        self._header_bar = QWidget(self._card)
        header_layout = QHBoxLayout(self._header_bar)
        header_layout.setContentsMargins(2, 0, 0, 0)
        header_layout.setSpacing(6)

        self._title_label = QLabel("Companion Library", self._header_bar)
        self._title_label.setObjectName("libraryTitle")
        header_layout.addWidget(self._title_label, 1)

        self._close_btn = QPushButton("×", self._header_bar)
        self._close_btn.setObjectName("libraryCloseBtn")
        self._close_btn.setAccessibleName("Close character library")
        self._close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_btn.clicked.connect(self.dismiss)
        header_layout.addWidget(self._close_btn)
        card_layout.addWidget(self._header_bar)

        # Body: left scrollable cards + right live preview & actions
        body_row = QHBoxLayout()
        body_row.setSpacing(9)

        left_col = QVBoxLayout()
        left_col.setSpacing(6)

        self._list_scroll = QScrollArea(self._card)
        self._list_scroll.setWidgetResizable(True)
        self._list_scroll.setFixedWidth(214)
        self._list_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list_scroll.viewport().setStyleSheet("background-color: transparent;")
        self._list_container = QWidget(self._list_scroll)
        self._list_container.setObjectName("libraryListContainer")
        self._list_container.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._list_layout = QVBoxLayout(self._list_container)
        self._list_layout.setContentsMargins(0, 0, 5, 0)
        self._list_layout.setSpacing(6)
        self._list_layout.addStretch(1)
        self._list_scroll.setWidget(self._list_container)
        left_col.addWidget(self._list_scroll, 1)

        self.import_btn = QPushButton("Import Pack (.zip)...", self._card)
        self.import_btn.setObjectName("libraryImportBtn")
        self.import_btn.setProperty("role", "panelBtn")
        self.import_btn.setAccessibleName("Import custom character pack from ZIP file")
        self.import_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.import_btn.clicked.connect(self._on_browse_import_zip)
        left_col.addWidget(self.import_btn)
        body_row.addLayout(left_col)

        # Right preview column
        right_card = QFrame(self._card)
        right_card.setObjectName("subCard")
        rc_layout = QVBoxLayout(right_card)
        rc_layout.setContentsMargins(10, 9, 10, 9)
        rc_layout.setSpacing(6)

        preview_row = QHBoxLayout()
        preview_row.addStretch(1)
        self.preview_surface = BuddySurface(right_card)
        self.preview_surface.setObjectName("libraryPreviewSurface")
        self.preview_surface.setFixedSize(116, 116)
        preview_row.addWidget(self.preview_surface)
        preview_row.addStretch(1)
        rc_layout.addLayout(preview_row)

        state_row = QHBoxLayout()
        state_row.setSpacing(5)
        state_lbl = QLabel("Preview:", right_card)
        state_lbl.setObjectName("mutedCaption")
        self.preview_state_combo = QComboBox(right_card)
        self.preview_state_combo.setObjectName("libraryPreviewStateCombo")
        self.preview_state_combo.setAccessibleName("Preview animation state")
        self.preview_state_combo.currentIndexChanged.connect(self._on_preview_state_changed)
        state_row.addWidget(state_lbl)
        state_row.addWidget(self.preview_state_combo, 1)
        rc_layout.addLayout(state_row)

        title_badge_row = QHBoxLayout()
        self.detail_name_label = QLabel("Mochi", right_card)
        self.detail_name_label.setObjectName("detailName")
        self.origin_badge = QLabel("BUILT-IN", right_card)
        self.origin_badge.setObjectName("originBadge")
        title_badge_row.addWidget(self.detail_name_label, 1)
        title_badge_row.addWidget(self.origin_badge)
        rc_layout.addLayout(title_badge_row)

        self.meta_label = QLabel("", right_card)
        self.meta_label.setObjectName("mutedCaption")
        self.meta_label.setWordWrap(True)
        rc_layout.addWidget(self.meta_label)

        self.description_label = QLabel("", right_card)
        self.description_label.setWordWrap(True)
        rc_layout.addWidget(self.description_label)

        self.personality_label = QLabel("", right_card)
        self.personality_label.setObjectName("mutedCaption")
        self.personality_label.setWordWrap(True)
        rc_layout.addWidget(self.personality_label)

        rc_layout.addStretch(1)

        self.feedback_label = QLabel("", right_card)
        self.feedback_label.setObjectName("statusFeedbackError")
        self.feedback_label.setWordWrap(True)
        self.feedback_label.setVisible(False)
        rc_layout.addWidget(self.feedback_label)

        action_row = QHBoxLayout()
        action_row.setSpacing(6)
        self.remove_btn = QPushButton("Remove", right_card)
        self.remove_btn.setObjectName("libraryRemoveBtn")
        self.remove_btn.setProperty("role", "dangerBtn")
        self.remove_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.remove_btn.clicked.connect(self._on_remove_clicked)

        self.use_btn = QPushButton("Use Character", right_card)
        self.use_btn.setObjectName("libraryUseBtn")
        self.use_btn.setProperty("role", "primaryBtn")
        self.use_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.use_btn.clicked.connect(self._on_use_clicked)

        action_row.addWidget(self.remove_btn)
        action_row.addWidget(self.use_btn, 1)
        rc_layout.addLayout(action_row)

        body_row.addWidget(right_card, 1)
        card_layout.addLayout(body_row, 1)

    @property
    def active_character_id(self) -> str:
        """Return currently active desktop companion ID."""
        return self._active_character_id

    @property
    def selected_preview_id(self) -> str:
        """Return ID currently shown in the preview pane."""
        return self._selected_preview_id

    @property
    def preview_player(self) -> AnimationPlayer:
        """Expose isolated preview AnimationPlayer cleanly for verification & cleanup checks."""
        return self._preview_player

    def set_active_character_id(self, character_id: str) -> None:
        """Synchronize the active badge & Use button state after switching."""
        self._active_character_id = character_id
        self.refresh_catalog(select_id=self._selected_preview_id)

    def set_always_on_top(self, enabled: bool) -> None:
        """Synchronize floating window z-order with BuddyWindow."""
        desired = bool(enabled)
        if desired == self._always_on_top:
            return
        was_visible = self.isVisible()
        self._always_on_top = desired
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, desired)
        if was_visible:
            self.show()

    def open_for_anchor(self, anchor_rect: QRect) -> None:
        """Open library anchored near ``anchor_rect`` and start idle preview of active buddy."""
        self._anchor_rect = QRect(anchor_rect)
        self._manual_moved = False
        self.clear_feedback()
        self.refresh_catalog(select_id=self._active_character_id)
        self._position_near_anchor()
        self.show()
        self.raise_()
        self.activateWindow()

    def reanchor_to(self, anchor_rect: QRect) -> None:
        """Keep library anchored beside BuddyWindow while dragging unless moved manually."""
        self._anchor_rect = QRect(anchor_rect)
        if self.isVisible() and not self._manual_moved:
            self._position_near_anchor()

    def dismiss(self) -> None:
        """Hide panel and immediately stop preview timer & release preview cache."""
        self._stop_preview_and_clear_cache()
        self.hide()
        self.library_closed.emit()

    def shutdown(self) -> None:
        """Clean up preview animation timer and pixmap cache during application exit."""
        self._stop_preview_and_clear_cache()

    def _stop_preview_and_clear_cache(self) -> None:
        self._preview_player.cleanup()
        self.preview_surface.set_frame(None)
        self._preview_loader.clear_cache()
        self._preview_manifest = None

    def _position_near_anchor(self) -> None:
        screens = list(self._screens_provider())
        x, y, _ = calculate_anchored_popup_position(
            self._anchor_rect,
            self.size(),
            screens,
            prefer_above=True,
            gap=8,
            margin=8,
        )
        self.move(x, y)

    def refresh_catalog(self, *, select_id: str | None = None) -> None:
        """Reload available built-in and custom character cards cleanly."""
        summaries = self._registry.list_characters()
        self._summaries = {s.character_id: s for s in summaries}
        self._card_buttons.clear()

        stop_count = 1  # trailing stretch
        while self._list_layout.count() > stop_count:
            item = self._list_layout.takeAt(0)
            if item is not None:
                w = item.widget()
                if w is not None:
                    w.hide()
                    w.setParent(None)
                    w.deleteLater()

        for idx, summary in enumerate(summaries):
            btn = QPushButton(self._list_container)
            btn.setObjectName(f"libraryCard_{summary.character_id}")
            btn.setProperty("role", "charCard")
            btn.setCheckable(True)
            btn.setFixedWidth(200)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)

            kind_label = "Active" if summary.character_id == self._active_character_id else (
                "Built-in" if summary.is_builtin else "Custom"
            )
            btn.setAccessibleName(f"{summary.display_name}, {kind_label}")
            btn.setToolTip(f"{summary.display_name} ({kind_label})\n{summary.tagline}")

            card_inner = QHBoxLayout(btn)
            card_inner.setContentsMargins(9, 8, 9, 8)
            card_inner.setSpacing(8)

            thumb_label = QLabel(btn)
            thumb_label.setFixedSize(34, 34)
            thumb_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            thumb_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            thumb_label.setStyleSheet("background: transparent;")
            if summary.preview_path is not None:
                thumb = self._preview_loader.load_frame(summary.preview_path)
                if thumb is not None and not thumb.isNull():
                    thumb_label.setPixmap(
                        thumb.scaled(
                            34,
                            34,
                            Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation,
                        )
                    )
            card_inner.addWidget(thumb_label)

            text_col = QVBoxLayout()
            text_col.setContentsMargins(0, 0, 0, 0)
            text_col.setSpacing(2)

            title_lbl = QLabel(f"{summary.display_name} • {kind_label}", btn)
            title_lbl.setProperty("role", "cardTitle")
            title_lbl.setTextFormat(Qt.TextFormat.PlainText)
            title_lbl.setWordWrap(True)
            title_lbl.setFixedWidth(136)
            title_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

            sub_lbl = QLabel(summary.tagline, btn)
            sub_lbl.setProperty("role", "cardSub")
            sub_lbl.setTextFormat(Qt.TextFormat.PlainText)
            sub_lbl.setWordWrap(True)
            sub_lbl.setFixedWidth(136)
            sub_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

            text_col.addWidget(title_lbl)
            text_col.addWidget(sub_lbl)
            card_inner.addLayout(text_col, 1)

            title_h = max(title_lbl.sizeHint().height(), title_lbl.heightForWidth(136))
            sub_h = max(sub_lbl.sizeHint().height(), sub_lbl.heightForWidth(136))
            btn.setFixedHeight(max(52, 8 + title_h + 2 + sub_h + 8 + 4))

            btn.clicked.connect(
                lambda _checked=False, cid=summary.character_id: self.preview_character(cid)
            )
            self._card_buttons[summary.character_id] = btn
            self._list_layout.insertWidget(idx, btn)

        target_id = select_id if select_id in self._summaries else self._active_character_id
        if target_id not in self._summaries and summaries:
            target_id = summaries[0].character_id
        if target_id in self._summaries:
            self.preview_character(target_id)

    def preview_character(self, character_id: str) -> None:
        """Preview ``character_id`` in the preview pane without altering the active desktop buddy."""
        summary = self._summaries.get(character_id)
        if summary is None:
            return

        self._selected_preview_id = character_id
        for cid, btn in self._card_buttons.items():
            btn.setChecked(cid == character_id)

        manifest = self._registry.load_manifest(character_id)
        self._preview_manifest = manifest
        self._preview_player.stop()

        self.detail_name_label.setText(summary.display_name)
        self.origin_badge.setText("BUILT-IN" if summary.is_builtin else "CUSTOM")
        self.meta_label.setText(f"v{summary.asset_version} • by {summary.author}")
        self.description_label.setText(summary.description)
        self.personality_label.setText(f"Personality: {summary.personality_summary}")

        is_active = character_id == self._active_character_id
        self.use_btn.setEnabled(not is_active)
        self.use_btn.setText("Currently Active" if is_active else "Use Character")

        can_remove = (not summary.is_builtin) and (not is_active)
        self.remove_btn.setEnabled(can_remove)
        if summary.is_builtin:
            self.remove_btn.setToolTip("Built-in characters cannot be deleted.")
        elif is_active:
            self.remove_btn.setToolTip("Switch to another character before removing this buddy.")
        else:
            self.remove_btn.setToolTip(f"Remove imported character '{summary.display_name}'.")

        self.preview_state_combo.blockSignals(True)
        self.preview_state_combo.clear()
        if manifest is not None:
            for state in manifest.supported_states:
                self.preview_state_combo.addItem(state.capitalize(), state)
            idle_idx = self.preview_state_combo.findData(manifest.default_animation)
            if idle_idx >= 0:
                self.preview_state_combo.setCurrentIndex(idle_idx)
        self.preview_state_combo.blockSignals(False)

        self._start_preview_state(
            manifest.default_animation if manifest is not None else AnimationState.IDLE.value
        )

    def _on_preview_state_changed(self) -> None:
        state = str(self.preview_state_combo.currentData() or AnimationState.IDLE.value)
        self._start_preview_state(state)

    def _start_preview_state(self, state: str) -> None:
        if self._preview_manifest is None:
            self.preview_surface.set_frame(None)
            return
        clip = self._preview_loader.load_animation(self._preview_manifest, state)
        if clip is None and state != self._preview_manifest.default_animation:
            clip = self._preview_loader.load_animation(
                self._preview_manifest,
                self._preview_manifest.default_animation,
            )
        if clip is None:
            self._preview_player.stop()
            self.preview_surface.set_frame(None)
            return
        self._preview_player.play(clip)

    def _on_use_clicked(self) -> None:
        if self._selected_preview_id and self._selected_preview_id != self._active_character_id:
            self.character_selected.emit(self._selected_preview_id)

    def _on_browse_import_zip(self) -> None:
        file_path, _filter = QFileDialog.getOpenFileName(
            self,
            "Import Custom Character Pack",
            "",
            "Character Pack Archives (*.zip)",
        )
        if file_path:
            self.import_zip_path(file_path)

    def import_zip_path(self, archive_path: Path | str) -> CharacterSummary | None:
        """Validate & import a character ZIP archive cleanly with user-friendly inline feedback."""
        self.clear_feedback()
        try:
            summary = import_character_zip(
                archive_path,
                builtin_dir=self._registry.builtin_dir,
                custom_dir=self._registry.custom_dir,
            )
        except CharacterImportError as exc:
            self.show_feedback(str(exc), is_error=True)
            return None

        self.refresh_catalog(select_id=summary.character_id)
        self.show_feedback(
            f"Imported '{summary.display_name}'! Click Use Character to switch.",
            is_error=False,
        )
        return summary

    def _on_remove_clicked(self) -> None:
        self.remove_selected_custom_character()

    def remove_selected_custom_character(self) -> bool:
        """Safely remove the selected custom character after releasing preview resources."""
        target_id = self._selected_preview_id
        self.clear_feedback()
        # Release any cached pixmaps/player state BEFORE attempting deletion.
        self._stop_preview_and_clear_cache()
        try:
            self._registry.remove_custom_character(
                target_id,
                active_character_id=self._active_character_id,
            )
        except CharacterValidationError as exc:
            self.preview_character(target_id)
            self.show_feedback(str(exc), is_error=True)
            return False

        self.refresh_catalog(select_id=self._active_character_id)
        self.show_feedback("Removed custom character pack.", is_error=False)
        self.character_removed.emit(target_id)
        return True

    def show_feedback(self, message: str, *, is_error: bool = True) -> None:
        """Display clean non-technical validation/status feedback inside the library panel."""
        self.feedback_label.setObjectName("statusFeedbackError" if is_error else "statusFeedbackOk")
        self._card.setStyleSheet(_LIBRARY_QSS)
        self.feedback_label.setText(message)
        self.feedback_label.setVisible(True)

    def clear_feedback(self) -> None:
        """Hide feedback message cleanly."""
        self.feedback_label.clear()
        self.feedback_label.setVisible(False)

    # --- Window Events ---

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.dismiss()
            event.accept()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            if self._header_bar.geometry().contains(pos):
                self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            self._manual_moved = True
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = None
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._stop_preview_and_clear_cache()
        super().closeEvent(event)
