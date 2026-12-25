"""Polished Character Library panel with sectioned discovery, search, 2.5D preview, seasonal toggle & ZIP import."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from PySide6.QtCore import QCoreApplication, QEvent, QRect, Qt, Signal
from PySide6.QtGui import (
    QCloseEvent,
    QHideEvent,
    QImage,
    QKeyEvent,
    QMouseEvent,
    QPixmap,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from desktop_buddy.animation.animation_controller import AnimationController
from desktop_buddy.animation.animation_state import AnimationState
from desktop_buddy.characters.asset_loader import CharacterAssetLoader
from desktop_buddy.characters.catalog import normalize_character_id
from desktop_buddy.characters.importer import CharacterImportError, import_character_zip
from desktop_buddy.characters.models import (
    CharacterManifest,
    CharacterSummary,
    CharacterValidationError,
)
from desktop_buddy.characters.registry import LIBRARY_COLLECTIONS, CharacterRegistry
from desktop_buddy.core.constants import DEFAULT_CHARACTER_ID
from desktop_buddy.ui.buddy_surface import BuddySurface
from desktop_buddy.ui.positioning import (
    ScreenBounds,
    calculate_anchored_popup_position,
    get_qt_screen_bounds,
)
from desktop_buddy.ui.theme import (
    FONT_STACK,
    FrostHairlineDivider,
    SnowfallOverlay,
    WinterFrame,
    WinterPalette,
    winter_controls_qss,
    winter_scrollbar_qss,
)

_PREVIEW_STATES: tuple[tuple[str, str], ...] = (
    ("idle", "Idle"),
    ("happy", "Happy"),
    ("waving", "Waving"),
    ("thinking", "Thinking"),
    ("surprised", "Surprised"),
)

_LIBRARY_FILTER_PILLS: tuple[tuple[str, str], ...] = (
    ("all", "All"),
    ("original_companions", "Original Companions"),
    ("demon_slayer", "Demon Slayer"),
    ("christmas_original", "Christmas && Original"),
    ("custom", "Custom"),
)

_KNOWN_CATEGORIES: frozenset[str] = frozenset(
    {
        "all",
        "original_companions",
        "demon_slayer",
        "christmas_original",
        "classic",
        "anime",
        "original",
        "christmas",
        "custom",
    }
)

_P = WinterPalette
_LIBRARY_QSS = f"""
QFrame#characterLibraryCard {{
    background-color: {_P.DEEP_WINTER_BLUE};
    border: 1.5px solid {_P.BORDER_BRIGHT};
    border-radius: 18px;
}}
QLabel {{
    color: {_P.SNOW_WHITE};
    font-family: {FONT_STACK};
    background: transparent;
}}
QLabel#libraryTitle {{
    font-size: 15px;
    font-weight: 700;
    color: {_P.SNOW_WHITE};
}}
QLabel#libraryCountBadge {{
    background-color: {_P.FROST_SELECTED};
    color: {_P.ICY_CYAN};
    border: 1px solid {_P.BORDER_BRIGHT};
    border-radius: 9px;
    padding: 2px 9px;
    font-size: 10px;
    font-weight: 700;
}}
QLabel#sectionHeader {{
    color: {_P.WARM_GOLD};
    font-size: 10px;
    font-weight: 700;
    padding: 5px 3px 2px 3px;
    letter-spacing: 0.4px;
    background: transparent;
}}
QLabel#detailName {{
    font-size: 16px;
    font-weight: 700;
    color: {_P.SNOW_WHITE};
}}
QLabel#mutedCaption {{
    color: {_P.FROSTED_BLUE};
    font-size: 11px;
}}
QLabel#seasonalCaption {{
    color: {_P.ICY_CYAN};
    font-size: 11px;
    font-weight: 600;
}}
QLabel#emptySearchLabel {{
    color: {_P.MUTED_STARLIGHT};
    font-size: 12px;
    padding: 18px 8px;
}}
QLabel#statusFeedbackError {{
    color: {_P.ERR_FG};
    font-size: 11px;
    font-weight: 600;
}}
QLabel#statusFeedbackOk {{
    color: {_P.OK_FG};
    font-size: 11px;
    font-weight: 600;
}}
QLabel#originBadge {{
    background-color: {_P.FROST_CHIP};
    color: {_P.WARM_GOLD};
    border: 1px solid {_P.BORDER_GOLD};
    border-radius: 8px;
    padding: 2px 8px;
    font-size: 10px;
    font-weight: 700;
}}
QLineEdit#librarySearchInput {{
    background-color: {_P.FROST_INPUT};
    color: {_P.SNOW_WHITE};
    border: 1px solid {_P.BORDER_FROST};
    border-radius: 9px;
    padding: 5px 10px;
    font-size: 11px;
}}
QLineEdit#librarySearchInput:focus {{
    border-color: {_P.ICY_CYAN};
}}
QPushButton#libraryCloseBtn {{
    background-color: transparent;
    color: {_P.FROSTED_BLUE};
    border: none;
    border-radius: 8px;
    font-size: 14px;
    font-weight: 700;
    padding: 2px 7px;
}}
QPushButton#libraryCloseBtn:hover {{
    background-color: {_P.FROST_HOVER};
    color: {_P.SNOW_WHITE};
}}
QPushButton[role="filterPill"] {{
    background-color: {_P.MIDNIGHT_NAVY};
    color: {_P.FROSTED_BLUE};
    border: 1px solid {_P.BORDER_FROST};
    border-radius: 10px;
    padding: 4px 10px;
    font-size: 10px;
    font-weight: 600;
}}
QPushButton[role="filterPill"]:hover {{
    background-color: {_P.FROST_HOVER};
    border-color: {_P.BORDER_BRIGHT};
    color: {_P.SNOW_WHITE};
}}
QPushButton[role="filterPill"]:checked {{
    background-color: {_P.PRIMARY_BG};
    color: {_P.SNOW_WHITE};
    border-color: {_P.ICY_CYAN};
}}
QPushButton[role="poseChip"] {{
    background-color: {_P.MIDNIGHT_NAVY};
    color: {_P.FROSTED_BLUE};
    border: 1px solid {_P.BORDER_FROST};
    border-radius: 8px;
    padding: 3px 8px;
    font-size: 10px;
    font-weight: 600;
}}
QPushButton[role="poseChip"]:hover {{
    background-color: {_P.FROST_HOVER};
    border-color: {_P.BORDER_BRIGHT};
    color: {_P.SNOW_WHITE};
}}
QPushButton[role="poseChip"]:checked {{
    background-color: {_P.FROST_SELECTED};
    color: {_P.ICY_CYAN};
    border-color: {_P.ICY_CYAN};
}}
QPushButton[role="favBtn"] {{
    background: transparent;
    border: none;
    color: {_P.MUTED_STARLIGHT};
    font-size: 13px;
    font-weight: 700;
    padding: 0px;
}}
QPushButton[role="favBtn"]:checked {{
    color: {_P.WARM_GOLD};
}}
QPushButton[role="charCard"] {{
    background-color: {_P.FROST_ELEVATED};
    color: {_P.SNOW_WHITE};
    border: 1.5px solid {_P.BORDER_FROST};
    border-radius: 11px;
    padding: 0px;
    text-align: left;
}}
QPushButton[role="charCard"]:hover {{
    background-color: {_P.FROST_HOVER};
    border-color: {_P.BORDER_BRIGHT};
}}
QPushButton[role="charCard"]:checked {{
    background-color: {_P.FROST_SELECTED};
    border-color: {_P.ICY_CYAN};
}}
QLabel[role="cardTitle"] {{
    color: {_P.SNOW_WHITE};
    font-size: 11px;
    font-weight: 700;
    background: transparent;
}}
QPushButton[role="charCard"]:checked QLabel[role="cardTitle"] {{
    color: {_P.ICY_CYAN};
}}
QLabel[role="cardSub"] {{
    color: {_P.MUTED_STARLIGHT};
    font-size: 10px;
    background: transparent;
}}
QPushButton[role="charCard"]:checked QLabel[role="cardSub"] {{
    color: {_P.FROSTED_BLUE};
}}
QLabel[role="activeChip"] {{
    background-color: {_P.PINE_SURFACE};
    color: {_P.PINE_LIGHT};
    border: 1px solid {_P.MUTED_PINE};
    border-radius: 6px;
    padding: 1px 5px;
    font-size: 9px;
    font-weight: 700;
}}
QLabel[role="holidayChip"] {{
    background-color: {_P.CRIMSON_SURFACE};
    color: {_P.CRIMSON_LIGHT};
    border: 1px solid {_P.CHRISTMAS_CRIMSON};
    border-radius: 6px;
    padding: 1px 5px;
    font-size: 9px;
    font-weight: 700;
}}
QPushButton[role="panelBtn"] {{
    background-color: {_P.FROST_ELEVATED};
    color: {_P.SNOW_WHITE};
    border: 1px solid {_P.BORDER_FROST};
    border-radius: 8px;
    padding: 5px 10px;
    font-size: 11px;
    font-weight: 600;
}}
QPushButton[role="panelBtn"]:hover {{
    background-color: {_P.FROST_HOVER};
    border-color: {_P.ICY_CYAN};
}}
QPushButton[role="panelBtn"]:disabled {{
    color: {_P.MUTED_STARLIGHT};
    background-color: {_P.MIDNIGHT_NAVY};
}}
QPushButton[role="dangerBtn"] {{
    background-color: {_P.ERR_BG};
    color: {_P.ERR_FG};
    border: 1px solid {_P.ERR_BORDER};
    border-radius: 8px;
    padding: 5px 10px;
    font-size: 11px;
    font-weight: 600;
}}
QPushButton[role="dangerBtn"]:hover {{
    background-color: #4A2230;
}}
QPushButton[role="dangerBtn"]:disabled {{
    background-color: {_P.MIDNIGHT_NAVY};
    color: {_P.MUTED_STARLIGHT};
    border-color: {_P.BORDER_FROST};
}}
QPushButton[role="primaryBtn"] {{
    background-color: {_P.PRIMARY_BG};
    color: {_P.SNOW_WHITE};
    border: 1px solid {_P.PRIMARY_BORDER};
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 11px;
    font-weight: 700;
}}
QPushButton[role="primaryBtn"]:hover {{
    background-color: {_P.PRIMARY_HOVER};
}}
QPushButton[role="primaryBtn"]:disabled {{
    background-color: {_P.PRIMARY_DISABLED_BG};
    border-color: {_P.BORDER_FROST};
    color: {_P.PRIMARY_DISABLED_FG};
}}
QComboBox {{
    background-color: {_P.FROST_INPUT};
    color: {_P.SNOW_WHITE};
    border: 1px solid {_P.BORDER_FROST};
    border-radius: 7px;
    padding: 3px 8px;
    min-height: 22px;
    font-size: 11px;
}}
QComboBox:hover {{
    border-color: {_P.ICY_CYAN};
}}
QComboBox QAbstractItemView {{
    background-color: {_P.MIDNIGHT_NAVY};
    color: {_P.SNOW_WHITE};
    selection-background-color: {_P.FROST_SELECTED};
    selection-color: {_P.ICY_CYAN};
    border: 1px solid {_P.BORDER_BRIGHT};
    outline: none;
}}
QFrame#subCard {{
    background-color: {_P.FROST_ELEVATED};
    border: 1px solid {_P.BORDER_FROST};
    border-radius: 13px;
}}
QFrame#previewStage {{
    background-color: {_P.MIDNIGHT_NAVY};
    border: 1px solid {_P.BORDER_BRIGHT};
    border-radius: 16px;
}}
QScrollArea, QWidget#libraryListContainer {{
    border: none;
    background-color: transparent;
}}
QCheckBox#libraryPreviewSeasonalCb {{
    font-size: 11px;
    font-weight: 600;
}}
""" + winter_controls_qss(indicator_size=13, font_size=11) + winter_scrollbar_qss()


def _build_library_flags(*, always_on_top: bool = True) -> Qt.WindowType:
    flags = (
        Qt.WindowType.FramelessWindowHint
        | Qt.WindowType.Tool
        | Qt.WindowType.NoDropShadowWindowHint
    )
    if always_on_top:
        flags |= Qt.WindowType.WindowStaysOnTopHint
    return flags


class _PreviewPlaybackProxy:
    """Unified read-only timer/playing status across Schema v1 sprites and Phase 04 2.5D rigs."""

    def __init__(self, controller: AnimationController) -> None:
        self._controller = controller
        self._active = False

    def set_active(self, active: bool) -> None:
        self._active = bool(active)

    @property
    def timer_active(self) -> bool:
        """Return True while any internal preview frame or rig timer is ticking."""
        return bool(
            self._controller.player.timer_active
            or self._controller.rig_player.timer_active
        )

    @property
    def is_playing(self) -> bool:
        """Return True when the preview pane actively holds a started preview animation."""
        return bool(
            self._active
            and (
                self._controller.player.is_playing
                or self._controller.is_layered_rig_active()
            )
        )


class BuddyCharacterLibrary(QWidget):
    """Floating Character Library supporting built-in, expansion, and custom companions."""

    character_selected = Signal(str)
    character_removed = Signal(str)
    library_closed = Signal()
    seasonal_appearance_toggled = Signal(bool)
    favourites_changed = Signal(list)

    def __init__(
        self,
        registry: CharacterRegistry,
        *,
        active_character_id: str = DEFAULT_CHARACTER_ID,
        seasonal_enabled: bool = False,
        favourites: Sequence[str] = (),
        always_on_top: bool = True,
        screens_provider: Callable[[], Sequence[ScreenBounds]] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._registry = registry
        self._active_character_id = active_character_id
        self._selected_preview_id = active_character_id
        self._seasonal_enabled = bool(seasonal_enabled)
        self._always_on_top = bool(always_on_top)
        self._screens_provider = screens_provider or get_qt_screen_bounds

        self._search_query: str = ""
        self._category_filter: str = "all"
        self._favourites_only: bool = False
        self._favourites: list[str] = []
        self._apply_favourite_list(favourites, emit=False)

        self._anchor_rect = QRect(0, 0, 128, 128)
        self._drag_offset = None
        self._manual_moved = False
        self._summaries: dict[str, CharacterSummary] = {}
        self._all_summaries: dict[str, CharacterSummary] = {}
        self._card_buttons: dict[str, QPushButton] = {}
        self._card_pool: dict[str, dict[str, Any]] = {}
        self._section_headers: dict[str, QLabel] = {}
        self._empty_label: QLabel | None = None
        self._rendered_layout_key: tuple[Any, ...] | None = None
        self._feedback_is_error: bool | None = True
        self._category_buttons: dict[str, QPushButton] = {}
        self._pose_buttons: dict[str, QPushButton] = {}
        self._thumb_cache: dict[Path, QPixmap] = {}
        self._preview_manifest: CharacterManifest | None = None
        self._preview_visible: bool = False
        self._visual_effects_enabled: bool = True

        # Dedicated preview controller reusing existing AnimationController + Phase 04 RigRenderer.
        self._preview_loader = CharacterAssetLoader()
        self._preview_controller = AnimationController(None, asset_loader=self._preview_loader, parent=self)
        self._preview_proxy = _PreviewPlaybackProxy(self._preview_controller)

        self.setObjectName("characterLibraryWindow")
        self.setWindowFlags(_build_library_flags(always_on_top=self._always_on_top))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedSize(692, 564)

        self._build_ui()
        self._connect_preview_signals()
        self.refresh_catalog()

    def _connect_preview_signals(self) -> None:
        self._preview_controller.frame_ready.connect(self.preview_surface.set_frame)
        self._preview_controller.rig_bundle_changed.connect(self.preview_surface.set_rig_bundle)
        self._preview_controller.pose_ready.connect(self.preview_surface.set_rig_pose)
        self._preview_controller.seasonal_effect_changed.connect(
            self.preview_surface.set_seasonal_effect_config
        )

    def _build_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)

        self._card = WinterFrame(self, show_motif=False)
        self._card.setObjectName("characterLibraryCard")
        self._card.setStyleSheet(_LIBRARY_QSS)
        root_layout.addWidget(self._card)

        card_layout = QVBoxLayout(self._card)
        card_layout.setContentsMargins(12, 10, 12, 11)
        card_layout.setSpacing(7)

        # 1. Draggable header bar
        self._header_bar = QWidget(self._card)
        header_layout = QHBoxLayout(self._header_bar)
        header_layout.setContentsMargins(2, 0, 0, 0)
        header_layout.setSpacing(8)

        self._title_label = QLabel("Character Library", self._header_bar)
        self._title_label.setObjectName("libraryTitle")
        self.count_badge = QLabel("", self._header_bar)
        self.count_badge.setObjectName("libraryCountBadge")

        self._close_btn = QPushButton("×", self._header_bar)
        self._close_btn.setObjectName("libraryCloseBtn")
        self._close_btn.setAccessibleName("Close character library")
        self._close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_btn.clicked.connect(self.dismiss)

        header_layout.addWidget(self._title_label)
        header_layout.addWidget(self.count_badge)
        header_layout.addStretch(1)
        header_layout.addWidget(self._close_btn)
        card_layout.addWidget(self._header_bar)
        card_layout.addWidget(FrostHairlineDivider(self._card))

        # 2. Search & Category discovery bar
        filter_row = QHBoxLayout()
        filter_row.setSpacing(6)
        self.search_input = QLineEdit(self._card)
        self.search_input.setObjectName("librarySearchInput")
        self.search_input.setPlaceholderText("Search companions by name or style...")
        self.search_input.setAccessibleName("Search companions")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._on_search_changed)
        filter_row.addWidget(self.search_input, 1)

        self.favourites_filter_btn = QPushButton("★ Favourites", self._card)
        self.favourites_filter_btn.setObjectName("libraryFavouritesFilterBtn")
        self.favourites_filter_btn.setProperty("role", "filterPill")
        self.favourites_filter_btn.setCheckable(True)
        self.favourites_filter_btn.setAccessibleName("Filter by favourite companions")
        self.favourites_filter_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.favourites_filter_btn.toggled.connect(self._on_favourites_filter_toggled)
        filter_row.addWidget(self.favourites_filter_btn)
        card_layout.addLayout(filter_row)

        pills_row = QHBoxLayout()
        pills_row.setSpacing(5)
        for key, label in _LIBRARY_FILTER_PILLS:
            pill = QPushButton(label, self._card)
            pill.setObjectName(f"libraryFilter_{key}")
            pill.setProperty("role", "filterPill")
            pill.setCheckable(True)
            pill.setChecked(key == "all")
            pill.setCursor(Qt.CursorShape.PointingHandCursor)
            pill.clicked.connect(lambda _chk=False, cat=key: self.set_category_filter(cat))
            self._category_buttons[key] = pill
            pills_row.addWidget(pill)
        pills_row.addStretch(1)
        card_layout.addLayout(pills_row)

        # 3. Body: left sectioned cards + right detailed live preview
        body_row = QHBoxLayout()
        body_row.setSpacing(10)

        left_col = QVBoxLayout()
        left_col.setSpacing(6)

        self._list_scroll = QScrollArea(self._card)
        self._list_scroll.setWidgetResizable(True)
        self._list_scroll.setFixedWidth(312)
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

        # Right detail & interactive 2.5D preview card
        right_card = QFrame(self._card)
        right_card.setObjectName("subCard")
        rc_layout = QVBoxLayout(right_card)
        rc_layout.setContentsMargins(12, 10, 12, 10)
        rc_layout.setSpacing(6)

        preview_row = QHBoxLayout()
        preview_row.addStretch(1)
        preview_stage = WinterFrame(right_card, show_motif=True)
        preview_stage.setObjectName("previewStage")
        preview_stage.setFixedSize(142, 134)
        stage_layout = QVBoxLayout(preview_stage)
        stage_layout.setContentsMargins(8, 4, 8, 4)
        stage_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_surface = BuddySurface(preview_stage)
        self.preview_surface.setObjectName("libraryPreviewSurface")
        self.preview_surface.setFixedSize(124, 124)
        stage_layout.addWidget(self.preview_surface)
        self._preview_snow = SnowfallOverlay(preview_stage, animations_enabled=self._visual_effects_enabled)
        self._preview_snow.setGeometry(0, 0, 142, 134)
        preview_row.addWidget(preview_stage)
        preview_row.addStretch(1)
        rc_layout.addLayout(preview_row)

        # Animation preview chips (Idle, Happy, Waving, Thinking, Surprised)
        pose_row = QHBoxLayout()
        pose_row.setSpacing(4)
        for state_key, state_lbl in _PREVIEW_STATES:
            chip = QPushButton(state_lbl, right_card)
            chip.setObjectName(f"libraryPose_{state_key}")
            chip.setProperty("role", "poseChip")
            chip.setCheckable(True)
            chip.setChecked(state_key == "idle")
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.clicked.connect(lambda _c=False, st=state_key: self.set_preview_state(st))
            self._pose_buttons[state_key] = chip
            pose_row.addWidget(chip)
        rc_layout.addLayout(pose_row)

        # Full state selector preserved cleanly for custom/extended states
        state_row = QHBoxLayout()
        state_row.setSpacing(5)
        state_lbl = QLabel("Animation:", right_card)
        state_lbl.setObjectName("mutedCaption")
        self.preview_state_combo = QComboBox(right_card)
        self.preview_state_combo.setObjectName("libraryPreviewStateCombo")
        self.preview_state_combo.setAccessibleName("Preview animation state")
        self.preview_state_combo.currentIndexChanged.connect(self._on_preview_state_changed)
        state_row.addWidget(state_lbl)
        state_row.addWidget(self.preview_state_combo, 1)
        rc_layout.addLayout(state_row)

        # Scrollable info body prevents vertical squeeze / overlap over preview tiles
        info_scroll = QScrollArea(right_card)
        info_scroll.setFrameShape(QFrame.Shape.NoFrame)
        info_scroll.setWidgetResizable(True)
        info_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        info_scroll.viewport().setStyleSheet("background-color: transparent;")
        info_container = QWidget(info_scroll)
        info_container.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        info_layout = QVBoxLayout(info_container)
        info_layout.setContentsMargins(0, 2, 4, 2)
        info_layout.setSpacing(5)

        title_badge_row = QHBoxLayout()
        self.detail_name_label = QLabel("Mochi", info_container)
        self.detail_name_label.setObjectName("detailName")
        self.origin_badge = QLabel("ORIGINAL", info_container)
        self.origin_badge.setObjectName("originBadge")
        title_badge_row.addWidget(self.detail_name_label, 1)
        title_badge_row.addWidget(self.origin_badge)
        info_layout.addLayout(title_badge_row)

        self.meta_label = QLabel("", info_container)
        self.meta_label.setObjectName("mutedCaption")
        self.meta_label.setWordWrap(True)
        info_layout.addWidget(self.meta_label)

        self.description_label = QLabel("", info_container)
        self.description_label.setWordWrap(True)
        info_layout.addWidget(self.description_label)

        self.personality_label = QLabel("", info_container)
        self.personality_label.setObjectName("mutedCaption")
        self.personality_label.setWordWrap(True)
        info_layout.addWidget(self.personality_label)

        self.seasonal_info_label = QLabel("", info_container)
        self.seasonal_info_label.setObjectName("seasonalCaption")
        self.seasonal_info_label.setWordWrap(True)
        info_layout.addWidget(self.seasonal_info_label)
        info_layout.addStretch(1)
        info_scroll.setWidget(info_container)
        rc_layout.addWidget(info_scroll, 1)

        self.seasonal_checkbox = QCheckBox("Seasonal Appearance (Christmas mode)", right_card)
        self.seasonal_checkbox.setObjectName("librarySeasonalCheckbox")
        self.seasonal_checkbox.setAccessibleName("Toggle Seasonal Appearance Christmas mode")
        self.seasonal_checkbox.setChecked(self._seasonal_enabled)
        self.seasonal_checkbox.toggled.connect(self._on_seasonal_toggled)
        rc_layout.addWidget(self.seasonal_checkbox)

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
    def preview_player(self) -> _PreviewPlaybackProxy:
        """Expose unified preview playback state across sprites and 2.5D rigs."""
        return self._preview_proxy

    @property
    def favourite_characters(self) -> tuple[str, ...]:
        """Return ordered tuple of favourite character IDs."""
        return tuple(self._favourites)

    def _apply_favourite_list(self, raw_items: Sequence[str], *, emit: bool) -> bool:
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in raw_items:
            norm = normalize_character_id(raw)
            if norm and norm not in seen:
                seen.add(norm)
                cleaned.append(norm)
        if cleaned == self._favourites:
            return False
        self._favourites = cleaned
        if emit:
            self.favourites_changed.emit(list(self._favourites))
        return True

    def set_favourites(self, favourites: Sequence[str]) -> None:
        """Synchronize favourite character IDs from persisted settings cleanly."""
        if self._apply_favourite_list(favourites, emit=False):
            if self._favourites_only:
                self.refresh_catalog(select_id=self._selected_preview_id)
            else:
                self._sync_all_cards_dynamic_state()

    def toggle_favourite(self, character_id: str) -> bool:
        """Toggle ``character_id`` in favourites, persisting via signal and returning new state."""
        norm = normalize_character_id(character_id)
        if not norm:
            return False
        updated = list(self._favourites)
        if norm in updated:
            updated.remove(norm)
            now_fav = False
        else:
            updated.append(norm)
            now_fav = True
        self._apply_favourite_list(updated, emit=True)
        if self._favourites_only:
            self.refresh_catalog(select_id=self._selected_preview_id)
        else:
            self._sync_all_cards_dynamic_state()
        return now_fav

    def set_active_character_id(self, character_id: str) -> None:
        """Synchronize the active badge & Use button state in place without rebuilding the catalog."""
        self._active_character_id = character_id
        self._sync_all_cards_dynamic_state()
        summary = self._summaries.get(self._selected_preview_id) or self._all_summaries.get(
            self._selected_preview_id
        )
        if summary is not None:
            manifest = self._preview_manifest if (
                self._preview_manifest is not None
                and self._preview_manifest.character_id == summary.character_id
            ) else None
            self._sync_action_buttons(summary, manifest_available=(manifest is not None or self._registry.has_character(summary.character_id)))

    def set_seasonal_enabled(self, enabled: bool) -> None:
        """Synchronize seasonal appearance checkbox and live detail preview with settings."""
        desired = bool(enabled)
        self._seasonal_enabled = desired
        self.seasonal_checkbox.blockSignals(True)
        self.seasonal_checkbox.setChecked(desired)
        self.seasonal_checkbox.blockSignals(False)
        self._apply_preview_seasonal_state(smooth=False)

    def set_search_query(self, query: str) -> None:
        """Programmatically set search filter cleanly without crashes."""
        cleaned = str(query or "")
        if self.search_input.text() != cleaned:
            self.search_input.setText(cleaned)
        else:
            self._search_query = cleaned.strip().lower()
            self.refresh_catalog(select_id=self._selected_preview_id)

    def set_category_filter(self, category: str | None) -> None:
        """Filter companion cards by collection/category safely (invalid categories show empty)."""
        norm = str(category or "all").strip().lower() or "all"
        self._category_filter = norm
        for key, btn in self._category_buttons.items():
            btn.setChecked(key == norm)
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
        self._preview_visible = True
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
        """Hide panel and immediately stop preview timers & release preview cache."""
        self._preview_visible = False
        self._stop_preview_and_clear_cache()
        self.hide()
        self.library_closed.emit()

    def shutdown(self) -> None:
        """Clean up preview animation timer, pooled card widgets, and pixmap cache during exit."""
        self._preview_visible = False
        self._stop_preview_and_clear_cache()
        self._detach_list_layout_items()
        for cid in list(self._card_pool):
            self._dispose_card_entry(cid)
        for hdr in self._section_headers.values():
            hdr.hide()
            hdr.setParent(None)
            hdr.deleteLater()
        self._section_headers.clear()
        if self._empty_label is not None:
            self._empty_label.hide()
            self._empty_label.setParent(None)
            self._empty_label.deleteLater()
            self._empty_label = None
        self._rendered_layout_key = None
        self._card_buttons.clear()
        self._thumb_cache.clear()
        self._preview_controller.shutdown()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def _stop_preview_and_clear_cache(self) -> None:
        self._preview_proxy.set_active(False)
        self._preview_controller.pause()
        self._preview_controller.player.stop()
        self._preview_controller.rig_player.cleanup()
        self.preview_surface.set_frame(None)
        self.preview_surface.set_rig_bundle(None)
        self.preview_surface.clear_seasonal_effects()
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

    def _load_cached_thumbnail(self, preview_path: Path | None) -> QPixmap | None:
        if preview_path is None:
            return None
        resolved = preview_path.resolve()
        cached = self._thumb_cache.get(resolved)
        if cached is not None and not cached.isNull():
            return cached
        if not resolved.is_file():
            return None
        image = QImage(str(resolved))
        if image.isNull():
            return None
        scaled_img = image.scaled(
            36,
            36,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        scaled = QPixmap.fromImage(scaled_img)
        if scaled.isNull():
            return None
        self._thumb_cache[resolved] = scaled
        return scaled

    def _detach_list_layout_items(self) -> None:
        """Remove items from ``_list_layout`` without destroying pooled child widgets."""
        while self._list_layout.count() > 1:
            self._list_layout.takeAt(0)

    def _dispose_card_entry(self, character_id: str) -> None:
        entry = self._card_pool.pop(character_id, None)
        if entry is None:
            return
        btn: QPushButton = entry["btn"]
        fav_btn: QPushButton = entry["fav_btn"]
        for sig in (btn.clicked, fav_btn.clicked):
            try:
                sig.disconnect()
            except (RuntimeError, TypeError):
                pass
        btn.hide()
        btn.setParent(None)
        btn.deleteLater()

    def _clear_card_list_widgets(self) -> None:
        """Backwards-compatible teardown helper that disconnects and disposes all pooled cards cleanly."""
        self._detach_list_layout_items()
        for cid in list(self._card_pool):
            self._dispose_card_entry(cid)
        self._card_buttons.clear()
        self._rendered_layout_key = None
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    @staticmethod
    def _card_summary_key(summary: CharacterSummary) -> tuple[Any, ...]:
        return (
            summary.display_name,
            summary.tagline,
            summary.description,
            summary.collection_label,
            summary.has_seasonal_appearance,
            summary.preview_path,
            summary.is_builtin,
        )

    def _sync_card_entry_state(self, entry: dict[str, Any]) -> None:
        summary: CharacterSummary = entry["summary"]
        btn: QPushButton = entry["btn"]
        active_chip: QLabel = entry["active_chip"]
        fav_btn: QPushButton = entry["fav_btn"]

        is_active = summary.character_id == self._active_character_id
        is_fav = summary.character_id in self._favourites
        status_note = "Active" if is_active else summary.collection_label

        active_chip.setVisible(is_active)
        if fav_btn.isChecked() != is_fav:
            fav_btn.setChecked(is_fav)
        fav_glyph = "★" if is_fav else "☆"
        if fav_btn.text() != fav_glyph:
            fav_btn.setText(fav_glyph)
        btn.setChecked(summary.character_id == self._selected_preview_id)
        btn.setAccessibleName(f"{summary.display_name}, {status_note}")

    def _sync_all_cards_dynamic_state(self) -> None:
        for entry in self._card_pool.values():
            self._sync_card_entry_state(entry)

    def _sync_action_buttons(self, summary: CharacterSummary | None, *, manifest_available: bool) -> None:
        if summary is None:
            return
        is_active = summary.character_id == self._active_character_id
        self.use_btn.setEnabled(not is_active and manifest_available)
        self.use_btn.setText("Currently Active" if is_active else "Use Character")

        can_remove = (not summary.is_builtin) and (summary.collection_key == "custom") and (not is_active)
        self.remove_btn.setEnabled(can_remove)
        if summary.is_builtin or summary.collection_key != "custom":
            self.remove_btn.setToolTip("Built-in and collection companions cannot be deleted.")
        elif is_active:
            self.remove_btn.setToolTip("Switch to another character before removing this pack.")
        else:
            self.remove_btn.setToolTip(f"Remove imported character '{summary.display_name}'.")

    def _get_or_create_card(self, summary: CharacterSummary) -> QPushButton:
        sig_key = self._card_summary_key(summary)
        existing = self._card_pool.get(summary.character_id)
        if existing is not None:
            if existing["summary_key"] == sig_key:
                existing["summary"] = summary
                self._sync_card_entry_state(existing)
                return existing["btn"]
            self._dispose_card_entry(summary.character_id)

        btn = QPushButton(self._list_container)
        btn.setObjectName(f"libraryCard_{summary.character_id}")
        btn.setProperty("role", "charCard")
        btn.setCheckable(True)
        btn.setFixedWidth(292)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setToolTip(f"{summary.display_name} • {summary.collection_label}\n{summary.description}")

        card_inner = QHBoxLayout(btn)
        card_inner.setContentsMargins(8, 7, 8, 7)
        card_inner.setSpacing(8)

        thumb_label = QLabel(btn)
        thumb_label.setFixedSize(36, 36)
        thumb_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        thumb_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        thumb_label.setStyleSheet("background: transparent;")
        thumb_pm = self._load_cached_thumbnail(summary.preview_path)
        if thumb_pm is not None:
            thumb_label.setPixmap(thumb_pm)
        card_inner.addWidget(thumb_label)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(2)

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(4)

        title_lbl = QLabel(summary.display_name, btn)
        title_lbl.setProperty("role", "cardTitle")
        title_lbl.setTextFormat(Qt.TextFormat.PlainText)
        title_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        top_row.addWidget(title_lbl)

        active_chip = QLabel("Active", btn)
        active_chip.setProperty("role", "activeChip")
        active_chip.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        top_row.addWidget(active_chip)

        if summary.has_seasonal_appearance:
            holiday_chip = QLabel("Holiday", btn)
            holiday_chip.setProperty("role", "holidayChip")
            holiday_chip.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            top_row.addWidget(holiday_chip)
        top_row.addStretch(1)

        fav_btn = QPushButton("☆", btn)
        fav_btn.setObjectName(f"favouriteBtn_{summary.character_id}")
        fav_btn.setProperty("role", "favBtn")
        fav_btn.setCheckable(True)
        fav_btn.setFixedSize(18, 18)
        fav_btn.setAccessibleName(f"Toggle favourite for {summary.display_name}")
        fav_btn.clicked.connect(lambda _c=False, cid=summary.character_id: self.toggle_favourite(cid))
        top_row.addWidget(fav_btn)
        text_col.addLayout(top_row)

        sub_lbl = QLabel(summary.tagline, btn)
        sub_lbl.setProperty("role", "cardSub")
        sub_lbl.setTextFormat(Qt.TextFormat.PlainText)
        sub_lbl.setWordWrap(True)
        sub_lbl.setFixedWidth(220)
        sub_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        text_col.addWidget(sub_lbl)

        card_inner.addLayout(text_col, 1)

        sub_h = max(sub_lbl.sizeHint().height(), sub_lbl.heightForWidth(220))
        btn.setFixedHeight(max(56, 10 + 18 + sub_h + 10))
        btn.clicked.connect(lambda _c=False, cid=summary.character_id: self.preview_character(cid))

        entry = {
            "summary": summary,
            "summary_key": sig_key,
            "btn": btn,
            "active_chip": active_chip,
            "fav_btn": fav_btn,
        }
        self._sync_card_entry_state(entry)
        self._card_pool[summary.character_id] = entry
        return btn

    def refresh_catalog(self, *, select_id: str | None = None) -> None:
        """Reload available characters honoring category filters, search query, and favourites."""
        all_list = self._registry.list_characters()
        self._all_summaries = {s.character_id: s for s in all_list}
        custom_present = any(s.collection_key == "custom" for s in all_list)
        if "custom" in self._category_buttons:
            self._category_buttons["custom"].setVisible(custom_present)

        # Dispose cards whose character pack is no longer installed
        removed_ids = [cid for cid in self._card_pool if cid not in self._all_summaries]
        if removed_ids:
            self._detach_list_layout_items()
            self._rendered_layout_key = None
            for cid in removed_ids:
                self._dispose_card_entry(cid)
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

        if self._category_filter not in _KNOWN_CATEGORIES:
            filtered: tuple[CharacterSummary, ...] = ()
        else:
            filtered = self._registry.filter_summaries(
                all_list,
                self._search_query,
                category=self._category_filter,
                favourites=self._favourites,
                favourites_only=self._favourites_only,
            )

        self._summaries = {s.character_id: s for s in filtered}
        self._card_buttons.clear()

        total_count = len(all_list)
        shown_count = len(filtered)
        if shown_count == total_count:
            self.count_badge.setText(f"{total_count} companions")
        else:
            self.count_badge.setText(f"{shown_count} of {total_count}")

        if not filtered:
            empty_key = ("__empty__",)
            if self._rendered_layout_key != empty_key:
                self._detach_list_layout_items()
                for entry in self._card_pool.values():
                    entry["btn"].setVisible(False)
                for hdr in self._section_headers.values():
                    hdr.setVisible(False)
                if self._empty_label is None:
                    self._empty_label = QLabel(
                        "No companions match that search or filter.",
                        self._list_container,
                    )
                    self._empty_label.setObjectName("emptySearchLabel")
                    self._empty_label.setWordWrap(True)
                    self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                self._list_layout.insertWidget(0, self._empty_label)
                self._empty_label.setVisible(True)
                self._rendered_layout_key = empty_key
            return

        grouped: dict[str, list[CharacterSummary]] = {}
        for s in filtered:
            grouped.setdefault(s.collection_key, []).append(s)

        show_headers = self._category_filter == "all" and len(grouped) > 1
        ordered_specs: list[tuple[str, str, list[CharacterSummary]]] = []
        layout_sig_parts: list[Any] = []
        for col_key, col_label in LIBRARY_COLLECTIONS:
            group_items = grouped.get(col_key, [])
            if not group_items:
                continue
            ordered_specs.append((col_key, col_label, group_items))
            if show_headers:
                layout_sig_parts.append(("hdr", col_key, len(group_items)))
            for s in group_items:
                layout_sig_parts.append(("card", s.character_id, self._card_summary_key(s)))
        new_layout_key = tuple(layout_sig_parts)

        if self._rendered_layout_key == new_layout_key:
            for s in filtered:
                card_btn = self._get_or_create_card(s)
                self._card_buttons[s.character_id] = card_btn
        else:
            self._detach_list_layout_items()
            if self._empty_label is not None:
                self._empty_label.setVisible(False)
            visible_header_keys: set[str] = set()
            insert_pos = 0
            for col_key, col_label, group_items in ordered_specs:
                if show_headers:
                    visible_header_keys.add(col_key)
                    hdr = self._section_headers.get(col_key)
                    if hdr is None:
                        hdr = QLabel("", self._list_container)
                        hdr.setObjectName("sectionHeader")
                        self._section_headers[col_key] = hdr
                    hdr_text = f"{col_label} ({len(group_items)})"
                    if hdr.text() != hdr_text:
                        hdr.setText(hdr_text)
                    self._list_layout.insertWidget(insert_pos, hdr)
                    hdr.setVisible(True)
                    insert_pos += 1
                for summary in group_items:
                    card_btn = self._get_or_create_card(summary)
                    self._card_buttons[summary.character_id] = card_btn
                    self._list_layout.insertWidget(insert_pos, card_btn)
                    card_btn.setVisible(True)
                    insert_pos += 1

            for col_key, hdr in self._section_headers.items():
                if col_key not in visible_header_keys:
                    hdr.setVisible(False)
            for cid, entry in self._card_pool.items():
                if cid not in self._card_buttons:
                    entry["btn"].setVisible(False)
            self._rendered_layout_key = new_layout_key

        target_id = select_id if select_id in self._summaries else self._active_character_id
        if target_id not in self._summaries and filtered:
            target_id = filtered[0].character_id
        if target_id in self._summaries:
            self.preview_character(target_id)

    def preview_character(self, character_id: str) -> None:
        """Preview ``character_id`` in detail pane without altering active desktop companion."""
        summary = self._summaries.get(character_id) or self._all_summaries.get(character_id)
        if summary is None:
            return

        self._selected_preview_id = character_id
        for cid, btn in self._card_buttons.items():
            btn.setChecked(cid == character_id)

        manifest = self._registry.load_manifest(character_id)
        self._preview_manifest = manifest
        self._preview_proxy.set_active(False)

        self.detail_name_label.setText(summary.display_name)
        self.origin_badge.setText(summary.collection_label.upper())
        self.meta_label.setText(f"Category: {summary.collection_label} • v{summary.asset_version}")
        self.description_label.setText(summary.description)
        self.personality_label.setText(f"Behaviour: {summary.behaviour_summary or summary.personality_summary}")

        if summary.has_seasonal_appearance:
            self.seasonal_info_label.setText(f"Christmas appearance: {summary.seasonal_label}")
        else:
            self.seasonal_info_label.setText("Christmas appearance: Classic look")

        self._sync_action_buttons(summary, manifest_available=(manifest is not None))

        # Populate combo with requested core states + any additional manifest states cleanly.
        self.preview_state_combo.blockSignals(True)
        self.preview_state_combo.clear()
        added_states: set[str] = set()
        for state_key, state_lbl in _PREVIEW_STATES:
            self.preview_state_combo.addItem(state_lbl, state_key)
            added_states.add(state_key)
        if manifest is not None:
            for st in manifest.supported_states:
                if st not in added_states:
                    self.preview_state_combo.addItem(st.capitalize(), st)
                    added_states.add(st)
        default_state = manifest.default_animation if manifest is not None else AnimationState.IDLE.value
        idle_idx = self.preview_state_combo.findData(default_state)
        if idle_idx >= 0:
            self.preview_state_combo.setCurrentIndex(idle_idx)
        self.preview_state_combo.blockSignals(False)

        if manifest is None:
            self._stop_preview_and_clear_cache()
            self.show_feedback(
                f"Could not load artwork for '{summary.display_name}'. Please verify the pack files.",
                is_error=True,
            )
            return

        if not self._preview_controller.switch_character(manifest):
            self._stop_preview_and_clear_cache()
            self.show_feedback(
                f"Preview failed to load for '{summary.display_name}'. You can still pick another buddy.",
                is_error=True,
            )
            return

        self._preview_proxy.set_active(True)
        self._apply_preview_seasonal_state(smooth=False)
        self._sync_pose_chip_checks(default_state)
        self._start_preview_state(default_state)

    def _apply_preview_seasonal_state(self, *, smooth: bool) -> None:
        if self._preview_manifest is None:
            return
        self._preview_controller.configure_seasonal(
            enabled=self._seasonal_enabled,
            theme_id="christmas" if self._seasonal_enabled else "none",
            snowfall_enabled=False,
            reduced_seasonal_effects=False,
            smooth=smooth,
        )

    def set_preview_state(self, state: str) -> None:
        """Select a preview animation state (Idle, Happy, Waving, Thinking, Surprised)."""
        clean = str(state or AnimationState.IDLE.value).strip().lower()
        idx = self.preview_state_combo.findData(clean)
        if idx >= 0 and self.preview_state_combo.currentIndex() != idx:
            self.preview_state_combo.blockSignals(True)
            self.preview_state_combo.setCurrentIndex(idx)
            self.preview_state_combo.blockSignals(False)
        self._sync_pose_chip_checks(clean)
        self._start_preview_state(clean)

    def _sync_pose_chip_checks(self, state: str) -> None:
        for st_key, btn in self._pose_buttons.items():
            btn.setChecked(st_key == state)

    def _on_search_changed(self, text: str) -> None:
        self._search_query = str(text or "").strip().lower()
        self.refresh_catalog(select_id=self._selected_preview_id)

    def _on_favourites_filter_toggled(self, checked: bool) -> None:
        self._favourites_only = bool(checked)
        self.refresh_catalog(select_id=self._selected_preview_id)

    def _on_seasonal_toggled(self, checked: bool) -> None:
        self._seasonal_enabled = bool(checked)
        self._apply_preview_seasonal_state(smooth=True)
        self.seasonal_appearance_toggled.emit(self._seasonal_enabled)

    def _on_preview_state_changed(self) -> None:
        state = str(self.preview_state_combo.currentData() or AnimationState.IDLE.value)
        self._sync_pose_chip_checks(state)
        self._start_preview_state(state)

    def _start_preview_state(self, state: str) -> None:
        if self._preview_manifest is None:
            self.preview_surface.set_frame(None)
            self.preview_surface.set_rig_bundle(None)
            return
        if not self._preview_controller.request_state(state, force=True):
            fallback = self._preview_manifest.default_animation
            self._preview_controller.request_state(fallback, force=True)
        if not (self._preview_visible or self.isVisible()):
            # Keep initial frame visible without spinning background timers while library is hidden.
            self._preview_controller.pause()
            self._preview_proxy.set_active(False)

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
        if self._feedback_is_error is not is_error:
            self.feedback_label.setObjectName("statusFeedbackError" if is_error else "statusFeedbackOk")
            self._card.setStyleSheet(_LIBRARY_QSS)
            self._feedback_is_error = is_error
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

    def set_visual_effects_enabled(self, enabled: bool) -> None:
        """Enable or disable subtle snowfall particles on the library preview stage."""
        self._visual_effects_enabled = bool(enabled)
        self._preview_snow.set_animations_enabled(self._visual_effects_enabled and self.isVisible())

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        self._preview_snow.setGeometry(0, 0, 142, 134)
        self._preview_snow.set_animations_enabled(self._visual_effects_enabled)

    def hideEvent(self, event: QHideEvent) -> None:
        self._preview_visible = False
        self._preview_snow.set_animations_enabled(False)
        self._stop_preview_and_clear_cache()
        super().hideEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._preview_visible = False
        self._preview_snow.set_animations_enabled(False)
        self._stop_preview_and_clear_cache()
        super().closeEvent(event)
