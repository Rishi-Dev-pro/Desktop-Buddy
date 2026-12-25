"""Unified Companion Settings, Privacy Control Center, and Data Management UI."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QCoreApplication, QEvent, Qt, QUrl, Signal
from PySide6.QtGui import QCloseEvent, QDesktopServices, QKeyEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from desktop_buddy.config.backup import AppDataOverview, BackupError, BackupPreview
from desktop_buddy.config.data_reset import DataResetError
from desktop_buddy.config.preferences import (
    MAX_ANIMATION_SPEED,
    MAX_BUDDY_OPACITY,
    MAX_BUDDY_SIZE_SCALE,
    MIN_ANIMATION_SPEED,
    MIN_BUDDY_OPACITY,
    MIN_BUDDY_SIZE_SCALE,
    USER_NAME_MAX_LENGTH,
    sanitize_single_line,
)
from desktop_buddy.core.constants import (
    APP_EDITION,
    APP_NAME,
    APP_VERSION,
    BUDDY_NAME_MAX_LENGTH,
    DEFAULT_BUDDY_DISPLAY_NAME,
    DEFAULT_GROQ_MODEL,
    DEFAULT_PERSONALITY_PROFILE,
    ONLINE_INTELLIGENCE_ENABLED,
    SETTINGS_SCHEMA_VERSION,
    SUPPORTED_GROQ_MODELS,
    get_platform_info,
)
from desktop_buddy.personality import (
    format_personality_preview_sample,
    get_ts_personality_metadata,
    list_ts_personality_metadata,
    resolve_personality_routing,
)
from desktop_buddy.ui.theme import (
    FONT_STACK,
    WinterPalette,
    winter_controls_qss,
    winter_global_qss,
    winter_scrollbar_qss,
)
from desktop_buddy.utilities.models import DEFAULT_FOCUS_PRESETS, normalize_hhmm
from desktop_buddy.voice.profiles import get_character_voice_profile

if TYPE_CHECKING:
    from desktop_buddy.core.application import ApplicationContext

SETTINGS_SECTIONS: tuple[tuple[str, str, str], ...] = (
    ("general", "General", "Your name, buddy identity, and startup preferences."),
    ("appearance", "Appearance", "Buddy size, animation speed, opacity, and effects."),
    ("interaction", "Interaction", "Responsiveness, check-in pace, and affection style."),
    ("voice", "Voice & Speech", "Offline character voices, pitch, speaking rate, and auto-speak."),
    ("activity", "Activity & Focus", "Desktop activity awareness, breaks, and focus defaults."),
    ("notifications", "Notifications", "Do Not Disturb, quiet hours, and bubble toggles."),
    ("privacy", "Privacy & Data", "Privacy commitments, local storage, backups, and reset."),
    ("about", "About", "Version info, runtime details, and phase notes."),
)

DEVELOPER_NAME = "Rishi Kumar Shaw"
DEVELOPER_ROLE = "Creator & Developer of Desktop Buddy"
DEVELOPER_EMAIL = "rishishaw23022006@gmail.com"
DEVELOPER_LINKEDIN_URL = "https://www.linkedin.com/in/rishi-shaw-389800389/"
DEVELOPER_INSTAGRAM_URL = "https://www.instagram.com/stf.rishi_/"

# (row label, link text, target URL). Email is displayed verbatim so the
# address can be read or copied without opening a mail client.
DEVELOPER_CONTACTS: tuple[tuple[str, str, str], ...] = (
    ("Email", DEVELOPER_EMAIL, f"mailto:{DEVELOPER_EMAIL}"),
    ("LinkedIn", "in/rishi-shaw-389800389", DEVELOPER_LINKEDIN_URL),
    ("Instagram", "@stf.rishi_", DEVELOPER_INSTAGRAM_URL),
)

_P = WinterPalette

_SETTINGS_QSS = f"""
QWidget#settingsWindowRoot {{
    background-color: {_P.MIDNIGHT_NAVY};
    color: {_P.SNOW_WHITE};
    font-family: {FONT_STACK};
}}
QListWidget#settingsSidebar {{
    background-color: {_P.DEEP_WINTER_BLUE};
    border: 1px solid {_P.BORDER_FROST};
    border-radius: 12px;
    padding: 6px;
    outline: none;
    font-size: 12px;
    font-weight: 600;
}}
QListWidget#settingsSidebar::item {{
    color: {_P.FROSTED_BLUE};
    padding: 9px 10px;
    border-radius: 8px;
    margin: 2px 0px;
}}
QListWidget#settingsSidebar::item:hover {{
    background-color: {_P.FROST_HOVER};
    color: {_P.SNOW_WHITE};
}}
QListWidget#settingsSidebar::item:selected {{
    background-color: {_P.PRIMARY_BG};
    color: {_P.SNOW_WHITE};
    border: 1px solid {_P.ICY_CYAN};
}}
QFrame[role="sectionCard"] {{
    background-color: {_P.DEEP_WINTER_BLUE};
    border: 1px solid {_P.BORDER_FROST};
    border-radius: 12px;
}}
QLabel {{
    color: {_P.SNOW_WHITE};
    background: transparent;
    font-size: 12px;
}}
QLabel#pageTitle {{
    font-size: 16px;
    font-weight: 700;
    color: {_P.WARM_GOLD};
}}
QLabel#pageSubtitle, QLabel#mutedHint {{
    font-size: 11px;
    color: {_P.FROSTED_BLUE};
}}
QLabel#sectionHeading {{
    font-size: 12px;
    font-weight: 700;
    color: {_P.ICY_CYAN};
}}
QLabel#developerName {{
    font-size: 15px;
    font-weight: 700;
    color: {_P.SNOW_WHITE};
}}
QLabel#statusSavedPill {{
    background-color: {_P.OK_BG};
    color: {_P.OK_FG};
    border: 1px solid {_P.OK_BORDER};
    border-radius: 9px;
    padding: 3px 9px;
    font-size: 11px;
    font-weight: 600;
}}
QLabel#statusWarningPill {{
    background-color: {_P.ERR_BG};
    color: {_P.ERR_FG};
    border: 1px solid {_P.ERR_BORDER};
    border-radius: 9px;
    padding: 3px 9px;
    font-size: 11px;
    font-weight: 600;
}}
QLineEdit, QSpinBox, QComboBox {{
    background-color: {_P.FROST_INPUT};
    color: {_P.SNOW_WHITE};
    border: 1px solid {_P.BORDER_FROST};
    border-radius: 7px;
    padding: 3px 7px;
    min-height: 22px;
    font-size: 12px;
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{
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
QSlider::groove:horizontal {{
    height: 5px;
    background: {_P.FROST_ELEVATED};
    border: 1px solid {_P.BORDER_FROST};
    border-radius: 3px;
}}
QSlider::sub-page:horizontal {{
    background: {_P.ICY_CYAN};
    border-radius: 3px;
}}
QSlider::handle:horizontal {{
    width: 14px;
    height: 14px;
    margin: -5px 0px;
    border-radius: 7px;
    background: {_P.SNOW_WHITE};
    border: 2px solid {_P.ICY_CYAN};
}}
QPushButton[role="secondaryBtn"] {{
    background-color: {_P.FROST_ELEVATED};
    color: {_P.SNOW_WHITE};
    border: 1px solid {_P.BORDER_FROST};
    border-radius: 8px;
    padding: 5px 11px;
    font-size: 11px;
    font-weight: 600;
}}
QPushButton[role="secondaryBtn"]:hover {{
    background-color: {_P.FROST_HOVER};
    border-color: {_P.BORDER_ICE};
}}
QPushButton[role="primaryBtn"] {{
    background-color: {_P.PRIMARY_BG};
    color: {_P.SNOW_WHITE};
    border: 1px solid {_P.PRIMARY_BORDER};
    border-radius: 8px;
    padding: 5px 12px;
    font-size: 11px;
    font-weight: 700;
}}
QPushButton[role="primaryBtn"]:hover {{
    background-color: {_P.PRIMARY_HOVER};
    border-color: {_P.ICY_CYAN};
}}
QPushButton[role="dangerBtn"] {{
    background-color: {_P.ERR_BG};
    color: {_P.ERR_FG};
    border: 1px solid {_P.ERR_BORDER};
    border-radius: 8px;
    padding: 5px 11px;
    font-size: 11px;
    font-weight: 600;
}}
QPushButton[role="dangerBtn"]:hover {{
    background-color: {_P.CRIMSON_SURFACE};
}}
QScrollArea, QWidget#scrollContent {{
    border: none;
    background-color: transparent;
}}
""" + winter_controls_qss(indicator_size=14, font_size=12) + winter_scrollbar_qss() + winter_global_qss()


def _default_open_folder(path: Path) -> bool:
    return bool(QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))))


def _default_confirm(parent: QWidget, title: str, message: str, *, dangerous: bool = False) -> bool:
    icon = QMessageBox.Icon.Warning if dangerous else QMessageBox.Icon.Question
    box = QMessageBox(icon, title, message, QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, parent)
    box.setDefaultButton(QMessageBox.StandardButton.No if dangerous else QMessageBox.StandardButton.Yes)
    return box.exec() == QMessageBox.StandardButton.Yes


def _format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


class BuddySettingsWindow(QWidget):
    """Comprehensive, approachable Settings, Privacy & Data window for Desktop Buddy."""

    open_library_requested = Signal()

    def __init__(
        self,
        context: ApplicationContext,
        *,
        open_folder_fn: Callable[[Path], bool] | None = None,
        confirm_fn: Callable[[QWidget, str, str, bool], bool] | None = None,
        save_file_fn: Callable[[QWidget, str, str, str], str] | None = None,
        open_file_fn: Callable[[QWidget, str, str], str] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._context = context
        self._open_folder_fn = open_folder_fn or _default_open_folder
        self._confirm_fn = confirm_fn or (lambda p, t, m, d: _default_confirm(p, t, m, dangerous=d))
        self._save_file_fn = save_file_fn or (
            lambda p, t, d, f: QFileDialog.getSaveFileName(p, t, d, f)[0]
        )
        self._open_file_fn = open_file_fn or (
            lambda p, t, f: QFileDialog.getOpenFileName(p, t, "", f)[0]
        )
        self._syncing: bool = False
        self._section_keys: list[str] = [k for k, _t, _s in SETTINGS_SECTIONS]
        self._empty_memory_label: QLabel | None = None

        self.setObjectName("settingsWindowRoot")
        self.setWindowTitle(f"{APP_NAME} — Settings")
        self.setWindowFlags(Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setStyleSheet(_SETTINGS_QSS)
        self.resize(800, 580)
        self.setMinimumSize(720, 500)

        self._build_ui()
        self.sync_from_settings(self._context.settings)

    def _build_ui(self) -> None:
        outer = QHBoxLayout(self)
        outer.setContentsMargins(14, 14, 14, 14)
        outer.setSpacing(12)

        # Left navigation sidebar
        self.sidebar = QListWidget(self)
        self.sidebar.setObjectName("settingsSidebar")
        self.sidebar.setFixedWidth(204)
        self.sidebar.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.sidebar.setAccessibleName("Settings categories")
        for key, label, _sub in SETTINGS_SECTIONS:
            item = QListWidgetItem(label, self.sidebar)
            item.setData(Qt.ItemDataRole.UserRole, key)
        self.sidebar.currentRowChanged.connect(self._on_section_row_changed)
        outer.addWidget(self.sidebar)

        # Right content shell
        right_col = QVBoxLayout()
        right_col.setContentsMargins(0, 0, 0, 0)
        right_col.setSpacing(10)

        header_row = QHBoxLayout()
        header_row.setSpacing(8)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        self.page_title_label = QLabel("General", self)
        self.page_title_label.setObjectName("pageTitle")
        self.page_subtitle_label = QLabel("", self)
        self.page_subtitle_label.setObjectName("pageSubtitle")
        self.page_subtitle_label.setWordWrap(True)
        title_box.addWidget(self.page_title_label)
        title_box.addWidget(self.page_subtitle_label)
        header_row.addLayout(title_box, 1)

        self.status_pill = QLabel("Saved locally", self)
        self.status_pill.setObjectName("statusSavedPill")
        header_row.addWidget(self.status_pill, 0, Qt.AlignmentFlag.AlignTop)

        self.reset_section_btn = QPushButton("Reset Section", self)
        self.reset_section_btn.setObjectName("resetSectionBtn")
        self.reset_section_btn.setProperty("role", "secondaryBtn")
        self.reset_section_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_section_btn.clicked.connect(self._on_reset_current_section)
        header_row.addWidget(self.reset_section_btn, 0, Qt.AlignmentFlag.AlignTop)

        right_col.addLayout(header_row)

        self.pages_stack = QStackedWidget(self)
        self.pages_stack.addWidget(self._wrap_scroll("general", self._build_general_page()))
        self.pages_stack.addWidget(self._wrap_scroll("appearance", self._build_appearance_page()))
        self.pages_stack.addWidget(self._wrap_scroll("interaction", self._build_interaction_page()))
        self.pages_stack.addWidget(self._wrap_scroll("voice", self._build_voice_page()))
        self.pages_stack.addWidget(self._wrap_scroll("activity", self._build_activity_page()))
        self.pages_stack.addWidget(self._wrap_scroll("notifications", self._build_notifications_page()))
        self.pages_stack.addWidget(self._wrap_scroll("privacy", self._build_privacy_page()))
        self.pages_stack.addWidget(self._wrap_scroll("about", self._build_about_page()))
        right_col.addWidget(self.pages_stack, 1)

        footer_row = QHBoxLayout()
        footer_note = QLabel("Changes apply automatically and are stored locally — no cloud sync.", self)
        footer_note.setObjectName("mutedHint")
        footer_row.addWidget(footer_note, 1)
        self.close_btn = QPushButton("Done", self)
        self.close_btn.setObjectName("settingsDoneBtn")
        self.close_btn.setProperty("role", "primaryBtn")
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.close)
        footer_row.addWidget(self.close_btn)
        right_col.addLayout(footer_row)

        outer.addLayout(right_col, 1)
        self.sidebar.setCurrentRow(0)

    def _wrap_scroll(self, key: str, content_widget: QWidget) -> QScrollArea:
        scroll = QScrollArea(self.pages_stack)
        scroll.setObjectName(f"scroll_{key}")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content_widget.setObjectName("scrollContent")
        scroll.setWidget(content_widget)
        return scroll

    @staticmethod
    def _make_card(title: str, parent: QWidget) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame(parent)
        card.setProperty("role", "sectionCard")
        v = QVBoxLayout(card)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(8)
        heading = QLabel(title, card)
        heading.setObjectName("sectionHeading")
        v.addWidget(heading)
        return card, v

    # ------------------------------------------------------------------ Pages
    def _build_general_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 8, 6)
        layout.setSpacing(10)

        id_card, id_box = self._make_card("Companion Identity", page)
        form = QFormLayout()
        form.setSpacing(8)

        user_row = QHBoxLayout()
        self.user_name_edit = QLineEdit(id_card)
        self.user_name_edit.setObjectName("settingsUserNameEdit")
        self.user_name_edit.setPlaceholderText("Your name or nickname (optional)")
        self.user_name_edit.setMaxLength(USER_NAME_MAX_LENGTH * 2)
        self.user_name_edit.returnPressed.connect(self._apply_general_names)
        user_apply_btn = QPushButton("Apply", id_card)
        user_apply_btn.setObjectName("applyGeneralNamesBtn")
        user_apply_btn.setProperty("role", "secondaryBtn")
        user_apply_btn.clicked.connect(self._apply_general_names)
        user_row.addWidget(self.user_name_edit, 1)
        user_row.addWidget(user_apply_btn)
        form.addRow("Your name:", user_row)

        self.buddy_name_edit = QLineEdit(id_card)
        self.buddy_name_edit.setObjectName("settingsBuddyNameEdit")
        self.buddy_name_edit.setMaxLength(BUDDY_NAME_MAX_LENGTH * 2)
        self.buddy_name_edit.returnPressed.connect(self._apply_general_names)
        form.addRow("Buddy nickname:", self.buddy_name_edit)

        self.general_name_error = QLabel("", id_card)
        self.general_name_error.setStyleSheet(f"color: {_P.ERR_FG}; font-size: 11px;")
        self.general_name_error.setWordWrap(True)
        self.general_name_error.setVisible(False)
        id_box.addLayout(form)
        id_box.addWidget(self.general_name_error)

        char_row = QHBoxLayout()
        self.general_char_label = QLabel("Active companion: Mochi (default_buddy)", id_card)
        self.general_char_label.setWordWrap(True)
        choose_btn = QPushButton("Choose Buddy...", id_card)
        choose_btn.setObjectName("settingsChooseBuddyBtn")
        choose_btn.setProperty("role", "secondaryBtn")
        choose_btn.clicked.connect(self._on_open_library_clicked)
        char_row.addWidget(self.general_char_label, 1)
        char_row.addWidget(choose_btn)
        id_box.addLayout(char_row)
        layout.addWidget(id_card)

        win_card, win_box = self._make_card("Startup and Window Behavior", page)
        self.always_on_top_cb = QCheckBox("Keep buddy above other windows", win_card)
        self.always_on_top_cb.setObjectName("settingsAlwaysOnTopCb")
        self.always_on_top_cb.toggled.connect(lambda v: self._emit_update({"always_on_top": bool(v)}))
        win_box.addWidget(self.always_on_top_cb)

        self.startup_greeting_cb = QCheckBox("Show welcome greeting when Desktop Buddy opens", win_card)
        self.startup_greeting_cb.setObjectName("settingsStartupGreetingCb")
        self.startup_greeting_cb.toggled.connect(
            lambda v: self._emit_update({"startup_greeting_enabled": bool(v)})
        )
        win_box.addWidget(self.startup_greeting_cb)

        self.close_to_tray_cb = QCheckBox("Minimize to System Tray when closing buddy", win_card)
        self.close_to_tray_cb.setObjectName("settingsCloseToTrayCb")
        self.close_to_tray_cb.toggled.connect(
            lambda v: self._emit_update({"close_to_tray_on_close": bool(v)})
        )
        win_box.addWidget(self.close_to_tray_cb)

        self.start_with_windows_cb = QCheckBox("Start Desktop Buddy automatically at Windows sign-in", win_card)
        self.start_with_windows_cb.setObjectName("settingsStartWithWindowsCb")
        self.start_with_windows_cb.toggled.connect(self._on_start_with_windows_toggled)
        win_box.addWidget(self.start_with_windows_cb)

        self.startup_status_label = QLabel("", win_card)
        self.startup_status_label.setObjectName("mutedHint")
        self.startup_status_label.setWordWrap(True)
        win_box.addWidget(self.startup_status_label)

        close_note = QLabel(
            "When hidden to the System Tray, timers, alarms, and focus sessions stay active while idle animations pause. "
            "Use 'Exit Desktop Buddy' in the tray menu (or close buddy with tray-minimize off) for a full shutdown.",
            win_card,
        )
        close_note.setObjectName("mutedHint")
        close_note.setWordWrap(True)
        win_box.addWidget(close_note)
        layout.addWidget(win_card)

        app_card, app_box = self._make_card("Application", page)
        quit_note = QLabel(
            "Quit Desktop Buddy closes the companion and stops background services such as timers, alarms, "
            "focus sessions, and the system tray icon. Your settings and data remain saved.",
            app_card,
        )
        quit_note.setObjectName("mutedHint")
        quit_note.setWordWrap(True)
        app_box.addWidget(quit_note)

        quit_row = QHBoxLayout()
        quit_row.addStretch(1)
        self.quit_desktop_buddy_btn = QPushButton("Quit Desktop Buddy", app_card)
        self.quit_desktop_buddy_btn.setObjectName("settingsQuitDesktopBuddyBtn")
        self.quit_desktop_buddy_btn.setProperty("role", "secondaryBtn")
        self.quit_desktop_buddy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.quit_desktop_buddy_btn.clicked.connect(self._quit_application)
        self.quit_app_btn = self.quit_desktop_buddy_btn
        self.quit_btn = self.quit_desktop_buddy_btn
        quit_row.addWidget(self.quit_desktop_buddy_btn)
        app_box.addLayout(quit_row)
        layout.addWidget(app_card)

        layout.addStretch(1)
        return page

    def _build_appearance_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 8, 6)
        layout.setSpacing(10)

        card, box = self._make_card("Visual Presentation", page)
        char_row = QHBoxLayout()
        self.appearance_char_label = QLabel("Companion: Mochi", card)
        switch_btn = QPushButton("Switch Buddy...", card)
        switch_btn.setObjectName("appearanceSwitchBuddyBtn")
        switch_btn.setProperty("role", "secondaryBtn")
        switch_btn.clicked.connect(self._on_open_library_clicked)
        char_row.addWidget(self.appearance_char_label, 1)
        char_row.addWidget(switch_btn)
        box.addLayout(char_row)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)

        # Size slider 75..150 -> 0.75..1.50
        self.size_slider = QSlider(Qt.Orientation.Horizontal, card)
        self.size_slider.setObjectName("settingsSizeSlider")
        self.size_slider.setRange(int(MIN_BUDDY_SIZE_SCALE * 100), int(MAX_BUDDY_SIZE_SCALE * 100))
        self.size_value_label = QLabel("100%", card)
        self.size_slider.valueChanged.connect(self._on_size_slider_changed)
        grid.addWidget(QLabel("Buddy size:", card), 0, 0)
        grid.addWidget(self.size_slider, 0, 1)
        grid.addWidget(self.size_value_label, 0, 2)

        # Animation speed slider 50..150 -> 0.50..1.50
        self.speed_slider = QSlider(Qt.Orientation.Horizontal, card)
        self.speed_slider.setObjectName("settingsSpeedSlider")
        self.speed_slider.setRange(int(MIN_ANIMATION_SPEED * 100), int(MAX_ANIMATION_SPEED * 100))
        self.speed_value_label = QLabel("1.00x", card)
        self.speed_slider.valueChanged.connect(self._on_speed_slider_changed)
        grid.addWidget(QLabel("Animation speed:", card), 1, 0)
        grid.addWidget(self.speed_slider, 1, 1)
        grid.addWidget(self.speed_value_label, 1, 2)

        # Window opacity 60..100 -> 0.60..1.00
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal, card)
        self.opacity_slider.setObjectName("settingsOpacitySlider")
        self.opacity_slider.setRange(int(MIN_BUDDY_OPACITY * 100), int(MAX_BUDDY_OPACITY * 100))
        self.opacity_value_label = QLabel("100%", card)
        self.opacity_slider.valueChanged.connect(self._on_opacity_slider_changed)
        grid.addWidget(QLabel("Window opacity:", card), 2, 0)
        grid.addWidget(self.opacity_slider, 2, 1)
        grid.addWidget(self.opacity_value_label, 2, 2)

        box.addLayout(grid)

        self.speech_bubbles_cb = QCheckBox("Show companion speech bubbles", card)
        self.speech_bubbles_cb.setObjectName("settingsSpeechBubblesCb")
        self.speech_bubbles_cb.toggled.connect(
            lambda v: self._emit_update({"speech_bubbles_enabled": bool(v)})
        )
        box.addWidget(self.speech_bubbles_cb)

        self.reduced_effects_cb = QCheckBox("Reduced visual effects (disable fade transitions)", card)
        self.reduced_effects_cb.setObjectName("settingsReducedEffectsCb")
        self.reduced_effects_cb.toggled.connect(
            lambda v: self._emit_update({"reduced_visual_effects": bool(v)})
        )
        box.addWidget(self.reduced_effects_cb)

        note = QLabel(
            "Sizing preserves each companion's native sprite aspect ratio cleanly. Click your buddy on desktop anytime to open the action menu.",
            card,
        )
        note.setObjectName("mutedHint")
        note.setWordWrap(True)
        box.addWidget(note)
        layout.addWidget(card)

        # Compact optional Seasonal Appearance card (OFF by default)
        seasonal_card, seasonal_box = self._make_card("Seasonal Appearance (Optional)", page)
        self.christmas_mode_cb = QCheckBox(
            "Enable Christmas mode (optional festive outfits & holiday accents)",
            seasonal_card,
        )
        self.christmas_mode_cb.setObjectName("settingsChristmasModeCb")
        self.christmas_mode_cb.toggled.connect(self._on_christmas_mode_toggled)
        seasonal_box.addWidget(self.christmas_mode_cb)

        self.seasonal_snowfall_cb = QCheckBox(
            "Enable gentle Christmas snowfall around your companion",
            seasonal_card,
        )
        self.seasonal_snowfall_cb.setObjectName("settingsSeasonalSnowfallCb")
        self.seasonal_snowfall_cb.toggled.connect(
            lambda v: self._emit_update({"seasonal_snowfall_enabled": bool(v)})
        )
        seasonal_box.addWidget(self.seasonal_snowfall_cb)

        self.reduced_seasonal_cb = QCheckBox(
            "Reduced seasonal effects (keep festive outfit, pause snow particles)",
            seasonal_card,
        )
        self.reduced_seasonal_cb.setObjectName("settingsReducedSeasonalCb")
        self.reduced_seasonal_cb.toggled.connect(
            lambda v: self._emit_update({"reduced_seasonal_effects": bool(v)})
        )
        seasonal_box.addWidget(self.reduced_seasonal_cb)

        self.seasonal_status_note = QLabel(
            "Optional festive appearance — OFF by default. Disabling restores your companion's original look.",
            seasonal_card,
        )
        self.seasonal_status_note.setObjectName("mutedHint")
        self.seasonal_status_note.setWordWrap(True)
        seasonal_box.addWidget(self.seasonal_status_note)
        layout.addWidget(seasonal_card)

        layout.addStretch(1)
        return page

    def _build_interaction_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 8, 6)
        layout.setSpacing(10)

        prof_card, prof_box = self._make_card("Conversation Personality", page)
        char_row = QHBoxLayout()
        self.interaction_visual_char_label = QLabel("Visual character: Mochi (default_buddy)", prof_card)
        self.interaction_visual_char_label.setObjectName("mutedCaption")
        self.interaction_choose_char_btn = QPushButton("Choose Character...", prof_card)
        self.interaction_choose_char_btn.setObjectName("settingsInteractionChooseCharBtn")
        self.interaction_choose_char_btn.clicked.connect(self._on_open_library_clicked)
        char_row.addWidget(self.interaction_visual_char_label, 1)
        char_row.addWidget(self.interaction_choose_char_btn)
        prof_box.addLayout(char_row)

        prof_form = QFormLayout()
        prof_form.setSpacing(8)
        self.personality_profile_combo = QComboBox(prof_card)
        self.personality_profile_combo.setObjectName("settingsPersonalityProfileCombo")
        self.personality_profile_combo.addItem("Auto (Character Default)", DEFAULT_PERSONALITY_PROFILE)
        for meta in list_ts_personality_metadata():
            self.personality_profile_combo.addItem(meta.label, meta.profile_id)
        self.personality_profile_combo.currentIndexChanged.connect(self._on_personality_profile_changed)
        prof_form.addRow("Personality profile:", self.personality_profile_combo)
        prof_box.addLayout(prof_form)

        self.personality_summary_label = QLabel("", prof_card)
        self.personality_summary_label.setObjectName("mutedHint")
        self.personality_summary_label.setWordWrap(True)
        prof_box.addWidget(self.personality_summary_label)

        self.personality_sample_label = QLabel("", prof_card)
        self.personality_sample_label.setObjectName("mutedCaption")
        self.personality_sample_label.setWordWrap(True)
        prof_box.addWidget(self.personality_sample_label)
        layout.addWidget(prof_card)

        card, box = self._make_card("Personality and Responsiveness", page)
        form = QFormLayout()
        form.setSpacing(8)

        self.interaction_pref_combo = QComboBox(card)
        self.interaction_pref_combo.setObjectName("settingsInteractionPrefCombo")
        self.interaction_pref_combo.addItem("Quiet — minimal interruptions", "quiet")
        self.interaction_pref_combo.addItem("Balanced — warm and gentle", "balanced")
        self.interaction_pref_combo.addItem("Very Interactive — lively check-ins", "very_interactive")
        self.interaction_pref_combo.currentIndexChanged.connect(self._on_interaction_pref_changed)
        form.addRow("Interaction style:", self.interaction_pref_combo)

        pace_row = QHBoxLayout()
        self.cooldown_slider = QSlider(Qt.Orientation.Horizontal, card)
        self.cooldown_slider.setObjectName("settingsCooldownSlider")
        self.cooldown_slider.setRange(50, 200)
        self.cooldown_label = QLabel("Balanced (1.00x)", card)
        self.cooldown_slider.valueChanged.connect(self._on_cooldown_slider_changed)
        pace_row.addWidget(self.cooldown_slider, 1)
        pace_row.addWidget(self.cooldown_label)
        form.addRow("Check-in pacing:", pace_row)
        box.addLayout(form)

        self.proactive_cb = QCheckBox("Allow occasional buddy-initiated check-ins", card)
        self.proactive_cb.setObjectName("settingsProactiveCb")
        self.proactive_cb.toggled.connect(
            lambda v: self._emit_update({"proactive_interactions_enabled": bool(v)})
        )
        box.addWidget(self.proactive_cb)

        self.interactive_reactions_cb = QCheckBox(
            "React to clicks, petting, hugging, and playful interactions",
            card,
        )
        self.interactive_reactions_cb.setObjectName("settingsInteractiveReactionsCb")
        self.interactive_reactions_cb.toggled.connect(
            lambda v: self._emit_update({"interactive_reactions_enabled": bool(v)})
        )
        box.addWidget(self.interactive_reactions_cb)

        self.spontaneous_dialogue_cb = QCheckBox(
            "Allow occasional spontaneous companion remarks during idle pauses",
            card,
        )
        self.spontaneous_dialogue_cb.setObjectName("settingsSpontaneousDialogueCb")
        self.spontaneous_dialogue_cb.toggled.connect(
            lambda v: self._emit_update({"spontaneous_dialogue_enabled": bool(v)})
        )
        box.addWidget(self.spontaneous_dialogue_cb)

        self.motion_detection_cb = QCheckBox(
            "Detect desktop drag motion for gentle movement awareness",
            card,
        )
        self.motion_detection_cb.setObjectName("settingsMotionDetectionCb")
        self.motion_detection_cb.toggled.connect(
            lambda v: self._emit_update({"motion_detection_enabled": bool(v)})
        )
        box.addWidget(self.motion_detection_cb)

        self.affection_bubbles_cb = QCheckBox("Show speech text when petting, hugging, or playing", card)
        self.affection_bubbles_cb.setObjectName("settingsAffectionBubblesCb")
        self.affection_bubbles_cb.toggled.connect(
            lambda v: self._emit_update({"affection_bubbles_enabled": bool(v)})
        )
        box.addWidget(self.affection_bubbles_cb)

        self.suppress_focus_proactive_cb = QCheckBox(
            "Suppress proactive buddy check-ins during active Focus sessions",
            card,
        )
        self.suppress_focus_proactive_cb.setObjectName("settingsSuppressFocusProactiveCb")
        self.suppress_focus_proactive_cb.toggled.connect(
            lambda v: self._emit_update({"suppress_proactive_during_focus": bool(v)})
        )
        box.addWidget(self.suppress_focus_proactive_cb)

        self.dynamic_moods_cb = QCheckBox(
            "Enable dynamic companion mood transitions (calm, curious, sleepy)",
            card,
        )
        self.dynamic_moods_cb.setObjectName("settingsDynamicMoodsCb")
        self.dynamic_moods_cb.toggled.connect(
            lambda v: self._emit_update({"dynamic_moods_enabled": bool(v)})
        )
        box.addWidget(self.dynamic_moods_cb)

        self.unanswered_reactions_cb = QCheckBox(
            "Enable gentle emotional reactions when prompts go unanswered",
            card,
        )
        self.unanswered_reactions_cb.setObjectName("settingsUnansweredCb")
        self.unanswered_reactions_cb.toggled.connect(
            lambda v: self._emit_update({"unanswered_reactions_enabled": bool(v)})
        )
        box.addWidget(self.unanswered_reactions_cb)

        mood_form = QFormLayout()
        mood_form.setSpacing(6)
        self.mood_sensitivity_combo = QComboBox(card)
        self.mood_sensitivity_combo.setObjectName("settingsMoodSensitivityCombo")
        self.mood_sensitivity_combo.addItem("Gentle (slower shifts)", "low")
        self.mood_sensitivity_combo.addItem("Balanced (normal)", "normal")
        self.mood_sensitivity_combo.addItem("Expressive (quicker shifts)", "high")
        self.mood_sensitivity_combo.currentIndexChanged.connect(
            lambda _i: self._emit_update({"mood_sensitivity": str(self.mood_sensitivity_combo.currentData() or "normal")})
        )
        mood_form.addRow("Emotional sensitivity:", self.mood_sensitivity_combo)

        self.attention_freq_combo = QComboBox(card)
        self.attention_freq_combo.setObjectName("settingsAttentionFreqCombo")
        self.attention_freq_combo.addItem("Gentle (less frequent remarks)", "low")
        self.attention_freq_combo.addItem("Balanced (natural pacing)", "balanced")
        self.attention_freq_combo.addItem("Attentive (livelier check-ins)", "high")
        self.attention_freq_combo.currentIndexChanged.connect(
            lambda _i: self._emit_update(
                {"attention_initiative_frequency": str(self.attention_freq_combo.currentData() or "balanced")}
            )
        )
        mood_form.addRow("Spontaneous initiative:", self.attention_freq_combo)

        self.motion_sensitivity_combo = QComboBox(card)
        self.motion_sensitivity_combo.setObjectName("settingsMotionSensitivityCombo")
        self.motion_sensitivity_combo.addItem("Low (gentler thresholds)", "low")
        self.motion_sensitivity_combo.addItem("Normal (balanced)", "normal")
        self.motion_sensitivity_combo.addItem("High (livelier reactions)", "high")
        self.motion_sensitivity_combo.currentIndexChanged.connect(
            lambda _i: self._emit_update(
                {"motion_sensitivity": str(self.motion_sensitivity_combo.currentData() or "normal")}
            )
        )
        mood_form.addRow("Motion sensitivity:", self.motion_sensitivity_combo)

        self.default_busy_combo = QComboBox(card)
        self.default_busy_combo.setObjectName("settingsDefaultBusyCombo")
        for mins in (5, 10, 15, 30, 60):
            self.default_busy_combo.addItem(f"{mins} minutes", mins)
        self.default_busy_combo.currentIndexChanged.connect(
            lambda _i: self._emit_update({"default_busy_minutes": int(self.default_busy_combo.currentData() or 15)})
        )
        mood_form.addRow("Default busy duration:", self.default_busy_combo)
        box.addLayout(mood_form)

        hint = QLabel(
            "Character personalities (Mochi, Byte, Bubbles, Boo, cutie gadhi, and custom buddies) always honor your Quiet, Busy, Do Not Disturb, and privacy boundaries.",
            card,
        )
        hint.setObjectName("mutedHint")
        hint.setWordWrap(True)
        box.addWidget(hint)
        layout.addWidget(card)
        layout.addStretch(1)
        return page

    def _build_voice_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 8, 6)
        layout.setSpacing(10)

        status_card, status_box = self._make_card("Offline Voice Status", page)
        self.voice_status_label = QLabel(
            "Checking offline Windows speech engine...",
            status_card,
        )
        self.voice_status_label.setObjectName("settingsVoiceStatusLabel")
        self.voice_status_label.setWordWrap(True)
        status_box.addWidget(self.voice_status_label)
        status_hint = QLabel(
            "Speech runs locally using offline Windows voices — zero internet calls, API keys, or cloud synthesis.",
            status_card,
        )
        status_hint.setObjectName("mutedHint")
        status_hint.setWordWrap(True)
        status_box.addWidget(status_hint)
        layout.addWidget(status_card)

        ctrl_card, ctrl_box = self._make_card("Speech Behaviour & Volume", page)
        self.voice_enabled_cb = QCheckBox("Enable companion offline voice speech", ctrl_card)
        self.voice_enabled_cb.setObjectName("settingsVoiceEnabledCb")
        self.voice_enabled_cb.toggled.connect(lambda v: self._emit_update({"voice_enabled": bool(v)}))
        ctrl_box.addWidget(self.voice_enabled_cb)

        self.voice_auto_speak_cb = QCheckBox(
            "Automatically speak chat replies (OFF by default; paused during Quiet or Busy mode)",
            ctrl_card,
        )
        self.voice_auto_speak_cb.setObjectName("settingsVoiceAutoSpeakCb")
        self.voice_auto_speak_cb.toggled.connect(self._on_voice_auto_speak_toggled)
        ctrl_box.addWidget(self.voice_auto_speak_cb)

        vol_form = QFormLayout()
        vol_form.setSpacing(6)
        self.voice_speech_mode_combo = QComboBox(ctrl_card)
        self.voice_speech_mode_combo.setObjectName("settingsVoiceSpeechModeCombo")
        self.voice_speech_mode_combo.addItem("Off — manual Speak buttons only", "off")
        self.voice_speech_mode_combo.addItem("Only replies to my messages", "replies_only")
        self.voice_speech_mode_combo.addItem("All companion messages (replies, pokes & greetings)", "all")
        self.voice_speech_mode_combo.currentIndexChanged.connect(self._on_voice_speech_mode_changed)
        vol_form.addRow("Automatic speech:", self.voice_speech_mode_combo)

        vol_row = QHBoxLayout()
        self.voice_volume_slider = QSlider(Qt.Orientation.Horizontal, ctrl_card)
        self.voice_volume_slider.setObjectName("settingsVoiceVolumeSlider")
        self.voice_volume_slider.setRange(0, 100)
        self.voice_volume_label = QLabel("85%", ctrl_card)
        self.voice_volume_slider.valueChanged.connect(self._on_voice_volume_changed)
        vol_row.addWidget(self.voice_volume_slider, 1)
        vol_row.addWidget(self.voice_volume_label)
        vol_form.addRow("Speech volume:", vol_row)
        ctrl_box.addLayout(vol_form)
        layout.addWidget(ctrl_card)

        char_card, char_box = self._make_card("Per-Character Voice Profile", page)
        char_form = QFormLayout()
        char_form.setSpacing(8)

        self.voice_char_combo = QComboBox(char_card)
        self.voice_char_combo.setObjectName("settingsVoiceCharacterCombo")
        self._populate_voice_character_combo()
        self.voice_char_combo.currentIndexChanged.connect(self._on_voice_character_selected)
        char_form.addRow("Companion:", self.voice_char_combo)

        self.voice_system_combo = QComboBox(char_card)
        self.voice_system_combo.setObjectName("settingsVoiceSystemCombo")
        self._populate_voice_system_combo()
        self.voice_system_combo.currentIndexChanged.connect(self._on_voice_override_changed)
        char_form.addRow("System voice:", self.voice_system_combo)

        pitch_row = QHBoxLayout()
        self.voice_pitch_slider = QSlider(Qt.Orientation.Horizontal, char_card)
        self.voice_pitch_slider.setObjectName("settingsVoicePitchSlider")
        self.voice_pitch_slider.setRange(-50, 50)
        self.voice_pitch_label = QLabel("+0.00", char_card)
        self.voice_pitch_slider.valueChanged.connect(self._on_voice_override_changed)
        pitch_row.addWidget(self.voice_pitch_slider, 1)
        pitch_row.addWidget(self.voice_pitch_label)
        char_form.addRow("Pitch offset:", pitch_row)

        rate_row = QHBoxLayout()
        self.voice_rate_slider = QSlider(Qt.Orientation.Horizontal, char_card)
        self.voice_rate_slider.setObjectName("settingsVoiceRateSlider")
        self.voice_rate_slider.setRange(-50, 50)
        self.voice_rate_label = QLabel("+0.00", char_card)
        self.voice_rate_slider.valueChanged.connect(self._on_voice_override_changed)
        rate_row.addWidget(self.voice_rate_slider, 1)
        rate_row.addWidget(self.voice_rate_label)
        char_form.addRow("Speaking rate:", rate_row)
        char_box.addLayout(char_form)

        self.voice_style_label = QLabel("", char_card)
        self.voice_style_label.setObjectName("mutedHint")
        self.voice_style_label.setWordWrap(True)
        char_box.addWidget(self.voice_style_label)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        self.voice_preview_btn = QPushButton("Preview Voice", char_card)
        self.voice_preview_btn.setObjectName("settingsVoicePreviewBtn")
        self.voice_preview_btn.setProperty("role", "primaryBtn")
        self.voice_preview_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.voice_preview_btn.clicked.connect(self._on_voice_preview_clicked)

        self.voice_stop_btn = QPushButton("Stop", char_card)
        self.voice_stop_btn.setObjectName("settingsVoiceStopBtn")
        self.voice_stop_btn.setProperty("role", "secondaryBtn")
        self.voice_stop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.voice_stop_btn.clicked.connect(self._on_voice_stop_clicked)

        self.voice_reset_char_btn = QPushButton("Reset Character Voice", char_card)
        self.voice_reset_char_btn.setObjectName("settingsVoiceResetCharBtn")
        self.voice_reset_char_btn.setProperty("role", "secondaryBtn")
        self.voice_reset_char_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.voice_reset_char_btn.clicked.connect(self._on_voice_reset_char_clicked)

        btn_row.addWidget(self.voice_preview_btn)
        btn_row.addWidget(self.voice_stop_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(self.voice_reset_char_btn)
        char_box.addLayout(btn_row)
        layout.addWidget(char_card)

        layout.addStretch(1)
        return page

    def _build_activity_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 8, 6)
        layout.setSpacing(10)

        act_card, act_box = self._make_card("Desktop Activity Synchronization", page)
        self.activity_enabled_cb = QCheckBox(
            "Enable desktop activity awareness (sleep, wake, and typing cadence)",
            act_card,
        )
        self.activity_enabled_cb.setObjectName("settingsActivityEnabledCb")
        self.activity_enabled_cb.toggled.connect(self._on_activity_toggled)
        act_box.addWidget(self.activity_enabled_cb)

        act_form = QFormLayout()
        act_form.setSpacing(6)
        self.short_idle_spin = QSpinBox(act_card)
        self.short_idle_spin.setObjectName("settingsShortIdleSpin")
        self.short_idle_spin.setRange(5, 3600)
        self.short_idle_spin.setSuffix(" s")
        self.short_idle_spin.valueChanged.connect(self._on_activity_thresholds_changed)
        act_form.addRow("Short pause threshold:", self.short_idle_spin)

        self.extended_idle_spin = QSpinBox(act_card)
        self.extended_idle_spin.setObjectName("settingsExtendedIdleSpin")
        self.extended_idle_spin.setRange(10, 14400)
        self.extended_idle_spin.setSuffix(" s")
        self.extended_idle_spin.valueChanged.connect(self._on_activity_thresholds_changed)
        act_form.addRow("Sleep animation threshold:", self.extended_idle_spin)
        act_box.addLayout(act_form)

        self.idle_sleep_cb = QCheckBox("Allow buddy to fall asleep during extended inactivity", act_card)
        self.idle_sleep_cb.setObjectName("settingsIdleSleepCb")
        self.idle_sleep_cb.toggled.connect(
            lambda v: self._emit_update({"idle_sleep_enabled": bool(v)})
        )
        act_box.addWidget(self.idle_sleep_cb)

        self.typing_reaction_cb = QCheckBox("Animate buddy typing mirror during active keyboard bursts", act_card)
        self.typing_reaction_cb.setObjectName("settingsTypingReactionCb")
        self.typing_reaction_cb.toggled.connect(
            lambda v: self._emit_update({"typing_reaction_enabled": bool(v)})
        )
        act_box.addWidget(self.typing_reaction_cb)

        act_note = QLabel(
            "Turning activity awareness off immediately stops both Windows idle-time polling and the keyboard-header Raw Input listener.",
            act_card,
        )
        act_note.setObjectName("mutedHint")
        act_note.setWordWrap(True)
        act_box.addWidget(act_note)
        layout.addWidget(act_card)

        focus_card, focus_box = self._make_card("Focus Sessions and Break Reminders", page)
        f_form = QFormLayout()
        f_form.setSpacing(6)

        self.focus_preset_combo = QComboBox(focus_card)
        self.focus_preset_combo.setObjectName("settingsFocusPresetCombo")
        for pid, preset in DEFAULT_FOCUS_PRESETS.items():
            self.focus_preset_combo.addItem(preset.display_name, pid)
        self.focus_preset_combo.currentIndexChanged.connect(self._on_focus_defaults_changed)
        f_form.addRow("Default Focus preset:", self.focus_preset_combo)

        custom_row = QHBoxLayout()
        self.custom_focus_spin = QSpinBox(focus_card)
        self.custom_focus_spin.setRange(1, 240)
        self.custom_focus_spin.setSuffix(" m work")
        self.custom_focus_spin.valueChanged.connect(self._on_focus_defaults_changed)
        self.custom_break_spin = QSpinBox(focus_card)
        self.custom_break_spin.setRange(1, 120)
        self.custom_break_spin.setSuffix(" m break")
        self.custom_break_spin.valueChanged.connect(self._on_focus_defaults_changed)
        custom_row.addWidget(self.custom_focus_spin)
        custom_row.addWidget(self.custom_break_spin)
        f_form.addRow("Custom lengths:", custom_row)

        self.break_interval_spin = QSpinBox(focus_card)
        self.break_interval_spin.setRange(5, 240)
        self.break_interval_spin.setSuffix(" min")
        self.break_interval_spin.valueChanged.connect(self._on_break_settings_changed)
        f_form.addRow("Break reminder interval:", self.break_interval_spin)

        self.break_duration_spin = QSpinBox(focus_card)
        self.break_duration_spin.setRange(1, 60)
        self.break_duration_spin.setSuffix(" min")
        self.break_duration_spin.valueChanged.connect(self._on_break_settings_changed)
        f_form.addRow("Break duration:", self.break_duration_spin)
        focus_box.addLayout(f_form)

        self.focus_auto_continue_cb = QCheckBox(
            "Automatically start next Focus cycle after break completes",
            focus_card,
        )
        self.focus_auto_continue_cb.setObjectName("settingsFocusAutoContinueCb")
        self.focus_auto_continue_cb.toggled.connect(
            lambda v: self._emit_update({"focus_auto_continue_cycles": bool(v)})
        )
        focus_box.addWidget(self.focus_auto_continue_cb)

        self.break_allow_during_focus_cb = QCheckBox(
            "Allow break reminders while a Focus session is active",
            focus_card,
        )
        self.break_allow_during_focus_cb.toggled.connect(
            lambda v: self._emit_update({"break_reminder_allow_during_focus": bool(v)})
        )
        focus_box.addWidget(self.break_allow_during_focus_cb)

        focus_note = QLabel(
            "Updating default Focus or break intervals applies to future sessions and never resets an active running timer.",
            focus_card,
        )
        focus_note.setObjectName("mutedHint")
        focus_note.setWordWrap(True)
        focus_box.addWidget(focus_note)
        layout.addWidget(focus_card)
        layout.addStretch(1)
        return page

    def _build_notifications_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 8, 6)
        layout.setSpacing(10)

        dnd_card, dnd_box = self._make_card("Do Not Disturb and Quiet Hours", page)
        self.dnd_cb = QCheckBox("Enable Do Not Disturb (suppress non-essential speech bubbles)", dnd_card)
        self.dnd_cb.setObjectName("settingsDndCb")
        self.dnd_cb.toggled.connect(lambda v: self._emit_update({"utility_dnd_enabled": bool(v)}))
        dnd_box.addWidget(self.dnd_cb)

        self.quiet_hours_cb = QCheckBox("Enable scheduled Quiet Hours (local computer clock)", dnd_card)
        self.quiet_hours_cb.setObjectName("settingsQuietHoursCb")
        self.quiet_hours_cb.toggled.connect(self._on_quiet_hours_changed)
        dnd_box.addWidget(self.quiet_hours_cb)

        qh_row = QHBoxLayout()
        self.qh_start_edit = QLineEdit(dnd_card)
        self.qh_start_edit.setObjectName("settingsQhStartEdit")
        self.qh_start_edit.setMaximumWidth(76)
        self.qh_start_edit.setPlaceholderText("22:00")
        self.qh_end_edit = QLineEdit(dnd_card)
        self.qh_end_edit.setObjectName("settingsQhEndEdit")
        self.qh_end_edit.setMaximumWidth(76)
        self.qh_end_edit.setPlaceholderText("07:00")
        qh_apply = QPushButton("Apply Times", dnd_card)
        qh_apply.setObjectName("settingsApplyQhBtn")
        qh_apply.setProperty("role", "secondaryBtn")
        qh_apply.clicked.connect(self._on_quiet_hours_changed)
        qh_row.addWidget(QLabel("From:", dnd_card))
        qh_row.addWidget(self.qh_start_edit)
        qh_row.addWidget(QLabel("To:", dnd_card))
        qh_row.addWidget(self.qh_end_edit)
        qh_row.addWidget(qh_apply)
        qh_row.addStretch(1)
        dnd_box.addLayout(qh_row)

        self.qh_error_label = QLabel("", dnd_card)
        self.qh_error_label.setStyleSheet(f"color: {_P.ERR_FG}; font-size: 11px;")
        self.qh_error_label.setVisible(False)
        dnd_box.addWidget(self.qh_error_label)
        layout.addWidget(dnd_card)

        toggles_card, t_box = self._make_card("Notification Categories", page)
        self.notif_greeting_cb = QCheckBox("Startup greeting bubbles", toggles_card)
        self.notif_greeting_cb.toggled.connect(lambda v: self._emit_update({"startup_greeting_enabled": bool(v)}))
        t_box.addWidget(self.notif_greeting_cb)

        self.notif_return_cb = QCheckBox("Welcome-back greeting after extended breaks", toggles_card)
        self.notif_return_cb.toggled.connect(
            lambda v: self._emit_update({"activity_return_greeting_enabled": bool(v)})
        )
        t_box.addWidget(self.notif_return_cb)

        self.notif_proactive_cb = QCheckBox("Occasional buddy-initiated check-ins", toggles_card)
        self.notif_proactive_cb.toggled.connect(
            lambda v: self._emit_update({"proactive_interactions_enabled": bool(v)})
        )
        t_box.addWidget(self.notif_proactive_cb)

        self.notif_breaks_cb = QCheckBox("Break reminder bubbles", toggles_card)
        self.notif_breaks_cb.toggled.connect(lambda v: self._emit_update({"break_reminder_enabled": bool(v)}))
        t_box.addWidget(self.notif_breaks_cb)

        self.notif_timer_cb = QCheckBox("Timer and alarm completion bubbles", toggles_card)
        self.notif_timer_cb.setObjectName("settingsNotifTimerCb")
        self.notif_timer_cb.toggled.connect(
            lambda v: self._emit_update({"utility_timer_notifications_enabled": bool(v)})
        )
        t_box.addWidget(self.notif_timer_cb)

        self.notif_focus_cb = QCheckBox("Focus session transition bubbles", toggles_card)
        self.notif_focus_cb.toggled.connect(
            lambda v: self._emit_update({"utility_focus_notifications_enabled": bool(v)})
        )
        t_box.addWidget(self.notif_focus_cb)

        self.notif_windows_cb = QCheckBox(
            "Show Windows System Tray notifications for completed timers, alarms, and focus breaks",
            toggles_card,
        )
        self.notif_windows_cb.setObjectName("settingsNotifWindowsCb")
        self.notif_windows_cb.toggled.connect(
            lambda v: self._emit_update({"windows_notifications_enabled": bool(v)})
        )
        t_box.addWidget(self.notif_windows_cb)

        self.notif_sound_cb = QCheckBox(
            "Play gentle chime sound when timers or alarms finish",
            toggles_card,
        )
        self.notif_sound_cb.setObjectName("settingsNotifSoundCb")
        self.notif_sound_cb.toggled.connect(
            lambda v: self._emit_update({"utility_sound_enabled": bool(v)})
        )
        t_box.addWidget(self.notif_sound_cb)

        t_note = QLabel(
            "Desktop alerts and chimes automatically respect Do Not Disturb, Quiet Hours, and Busy Mode.",
            toggles_card,
        )
        t_note.setObjectName("mutedHint")
        t_note.setWordWrap(True)
        t_box.addWidget(t_note)

        self.notif_capability_label = QLabel("", toggles_card)
        self.notif_capability_label.setObjectName("mutedHint")
        self.notif_capability_label.setWordWrap(True)
        t_box.addWidget(self.notif_capability_label)
        layout.addWidget(toggles_card)
        layout.addStretch(1)
        return page

    def _build_privacy_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 8, 6)
        layout.setSpacing(10)

        # Privacy promises (strictly audited against actual implementation)
        promise_card, p_box = self._make_card("Your Privacy Promises", page)
        promises = QLabel(
            "• Activity awareness reads Windows system idle duration (GetLastInputInfo) and keyboard-only Raw Input headers (RIM_TYPEKEYBOARD event timing) solely to detect typing bursts and breaks.\n"
            "• Desktop Buddy NEVER captures key codes, scan codes, typed characters, screenshots, clipboard data, browser history, mouse coordinates, or window titles.\n"
            "• Turning activity awareness off immediately stops both Windows idle polling and Raw Input keyboard monitoring; all data stays offline inside your Windows user folder.",
            promise_card,
        )
        promises.setWordWrap(True)
        p_box.addWidget(promises)
        layout.addWidget(promise_card)

        # Privacy controls & Conversation History
        priv_card, pv_box = self._make_card("Privacy and History Controls", page)
        self.privacy_activity_cb = QCheckBox(
            "Enable desktop activity awareness (idle duration & keyboard-header timing)",
            priv_card,
        )
        self.privacy_activity_cb.setObjectName("privacyActivityCb")
        self.privacy_activity_cb.toggled.connect(self._on_activity_toggled)
        pv_box.addWidget(self.privacy_activity_cb)

        self.privacy_proactive_cb = QCheckBox("Allow proactive companion check-ins", priv_card)
        self.privacy_proactive_cb.toggled.connect(
            lambda v: self._emit_update({"proactive_interactions_enabled": bool(v)})
        )
        pv_box.addWidget(self.privacy_proactive_cb)

        self.privacy_quiet_cb = QCheckBox("Privacy-friendly Quiet Mode (minimal bubbles and silence on wake)", priv_card)
        self.privacy_quiet_cb.setObjectName("privacyQuietModeCb")
        self.privacy_quiet_cb.toggled.connect(self._on_privacy_quiet_toggled)
        pv_box.addWidget(self.privacy_quiet_cb)

        self.history_enabled_cb = QCheckBox("Store short local companion conversation memory", priv_card)
        self.history_enabled_cb.setObjectName("privacyHistoryEnabledCb")
        self.history_enabled_cb.toggled.connect(
            lambda v: self._emit_update({"conversation_history_enabled": bool(v)})
        )
        pv_box.addWidget(self.history_enabled_cb)

        hist_row = QHBoxLayout()
        self.retention_spin = QSpinBox(priv_card)
        self.retention_spin.setObjectName("privacyRetentionSpin")
        self.retention_spin.setRange(1, 90)
        self.retention_spin.setSuffix(" days")
        self.retention_spin.valueChanged.connect(
            lambda v: self._emit_update({"conversation_history_retention_days": int(v)})
        )
        self.clear_history_btn = QPushButton("Clear Conversation History...", priv_card)
        self.clear_history_btn.setObjectName("privacyClearHistoryBtn")
        self.clear_history_btn.setProperty("role", "dangerBtn")
        self.clear_history_btn.clicked.connect(self._on_clear_history_clicked)
        hist_row.addWidget(QLabel("Retention limit (max 30 turns):", priv_card))
        hist_row.addWidget(self.retention_spin)
        hist_row.addStretch(1)
        hist_row.addWidget(self.clear_history_btn)
        pv_box.addLayout(hist_row)

        mem_hdr = QHBoxLayout()
        self.companion_memory_summary_label = QLabel("Stored Companion Memory (0 active fact(s)):", priv_card)
        self.companion_memory_summary_label.setObjectName("privacyCompanionMemorySummaryLabel")
        self.clear_companion_memory_btn = QPushButton("Clear Companion Memory...", priv_card)
        self.clear_companion_memory_btn.setObjectName("privacyClearCompanionMemoryBtn")
        self.clear_companion_memory_btn.setProperty("role", "dangerBtn")
        self.clear_companion_memory_btn.clicked.connect(self._on_clear_companion_memory_clicked)
        mem_hdr.addWidget(self.companion_memory_summary_label, 1)
        mem_hdr.addWidget(self.clear_companion_memory_btn)
        pv_box.addLayout(mem_hdr)

        self.companion_memory_list_container = QWidget(priv_card)
        self.companion_memory_list_container.setObjectName("privacyCompanionMemoryList")
        self._companion_memory_list_layout = QVBoxLayout(self.companion_memory_list_container)
        self._companion_memory_list_layout.setContentsMargins(0, 2, 0, 2)
        self._companion_memory_list_layout.setSpacing(4)
        pv_box.addWidget(self.companion_memory_list_container)
        layout.addWidget(priv_card)

        # Opt-in Online Intelligence (Groq API) — hidden when global offline lock is active
        self.online_mode_combo: QComboBox | None = None
        self.groq_model_combo: QComboBox | None = None
        self.online_consent_cb: QCheckBox | None = None
        self.online_send_history_cb: QCheckBox | None = None
        self.groq_key_edit: QLineEdit | None = None
        self.save_groq_key_btn: QPushButton | None = None
        self.remove_groq_key_btn: QPushButton | None = None
        self.groq_key_status_label: QLabel | None = None
        if ONLINE_INTELLIGENCE_ENABLED:
            online_card, on_box = self._make_card("Online Conversation Mode (Optional Groq AI)", page)
            on_form = QFormLayout()
            on_form.setSpacing(6)
            self.online_mode_combo = QComboBox(online_card)
            self.online_mode_combo.setObjectName("privacyOnlineModeCombo")
            self.online_mode_combo.addItem("Offline Mode (Local Default — Zero network)", "offline")
            self.online_mode_combo.addItem("Online Mode (Groq AI with local safety fallback)", "online")
            self.online_mode_combo.currentIndexChanged.connect(self._on_online_mode_changed)
            on_form.addRow("Conversation mode:", self.online_mode_combo)

            self.groq_model_combo = QComboBox(online_card)
            self.groq_model_combo.setObjectName("privacyGroqModelCombo")
            for model_id in SUPPORTED_GROQ_MODELS:
                self.groq_model_combo.addItem(model_id, model_id)
            self.groq_model_combo.currentIndexChanged.connect(self._on_online_model_changed)
            on_form.addRow("Groq model:", self.groq_model_combo)
            on_box.addLayout(on_form)

            self.online_consent_cb = QCheckBox(
                "I consent to sending sanitized chat text & active companion persona to Groq when Online Mode is selected",
                online_card,
            )
            self.online_consent_cb.setObjectName("privacyOnlineConsentCb")
            self.online_consent_cb.toggled.connect(
                lambda v: self._emit_update({"online_consent_granted": bool(v)})
            )
            on_box.addWidget(self.online_consent_cb)

            self.online_send_history_cb = QCheckBox(
                "Include bounded recent turns (max 6 sanitized messages) for continuity",
                online_card,
            )
            self.online_send_history_cb.setObjectName("privacyOnlineSendHistoryCb")
            self.online_send_history_cb.toggled.connect(
                lambda v: self._emit_update({"online_send_history": bool(v)})
            )
            on_box.addWidget(self.online_send_history_cb)

            key_row = QHBoxLayout()
            self.groq_key_edit = QLineEdit(online_card)
            self.groq_key_edit.setObjectName("privacyGroqApiKeyEdit")
            self.groq_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
            self.groq_key_edit.setPlaceholderText("Paste Groq API key (saved in Windows Credential Manager)...")
            self.save_groq_key_btn = QPushButton("Save Key", online_card)
            self.save_groq_key_btn.setObjectName("privacySaveGroqKeyBtn")
            self.save_groq_key_btn.setProperty("role", "secondaryBtn")
            self.save_groq_key_btn.clicked.connect(self._on_save_groq_key_clicked)
            self.remove_groq_key_btn = QPushButton("Remove Key", online_card)
            self.remove_groq_key_btn.setObjectName("privacyRemoveGroqKeyBtn")
            self.remove_groq_key_btn.setProperty("role", "dangerBtn")
            self.remove_groq_key_btn.clicked.connect(self._on_remove_groq_key_clicked)
            key_row.addWidget(self.groq_key_edit, 1)
            key_row.addWidget(self.save_groq_key_btn)
            key_row.addWidget(self.remove_groq_key_btn)
            on_box.addLayout(key_row)

            self.groq_key_status_label = QLabel("", online_card)
            self.groq_key_status_label.setObjectName("privacyGroqKeyStatusLabel")
            self.groq_key_status_label.setWordWrap(True)
            on_box.addWidget(self.groq_key_status_label)

            on_note = QLabel(
                "API keys stay encrypted in Windows Credential Manager (or GROQ_API_KEY env fallback) and never enter settings.json, backups, or logs. Local SafetyGuard validates every reply.",
                online_card,
            )
            on_note.setObjectName("mutedHint")
            on_note.setWordWrap(True)
            on_box.addWidget(on_note)
            layout.addWidget(online_card)

        # Data Location & Overview
        data_card, d_box = self._make_card("Local Data Location and Overview", page)
        loc_row = QHBoxLayout()
        self.data_dir_label = QLineEdit(str(self._context.app_data_dir), data_card)
        self.data_dir_label.setObjectName("privacyDataDirEdit")
        self.data_dir_label.setReadOnly(True)
        self.open_folder_btn = QPushButton("Open Data Folder", data_card)
        self.open_folder_btn.setObjectName("privacyOpenFolderBtn")
        self.open_folder_btn.setProperty("role", "secondaryBtn")
        self.open_folder_btn.clicked.connect(self._on_open_folder_clicked)
        self.refresh_overview_btn = QPushButton("Refresh", data_card)
        self.refresh_overview_btn.setProperty("role", "secondaryBtn")
        self.refresh_overview_btn.clicked.connect(self.refresh_data_overview)
        loc_row.addWidget(self.data_dir_label, 1)
        loc_row.addWidget(self.open_folder_btn)
        loc_row.addWidget(self.refresh_overview_btn)
        d_box.addLayout(loc_row)

        self.overview_label = QLabel("", data_card)
        self.overview_label.setObjectName("privacyOverviewLabel")
        self.overview_label.setWordWrap(True)
        d_box.addWidget(self.overview_label)
        layout.addWidget(data_card)

        # Backup & Restore
        bk_card, bk_box = self._make_card("Backup and Restore", page)
        bk_desc = QLabel(
            "Backups package settings, tasks, custom characters, and enabled conversation history into a verified .zip archive (excluding diagnostic logs and temp files).",
            bk_card,
        )
        bk_desc.setObjectName("mutedHint")
        bk_desc.setWordWrap(True)
        bk_box.addWidget(bk_desc)

        bk_btns = QHBoxLayout()
        self.create_backup_btn = QPushButton("Create Backup...", bk_card)
        self.create_backup_btn.setObjectName("privacyCreateBackupBtn")
        self.create_backup_btn.setProperty("role", "primaryBtn")
        self.create_backup_btn.clicked.connect(self._on_create_backup_clicked)
        self.restore_backup_btn = QPushButton("Restore from Backup...", bk_card)
        self.restore_backup_btn.setObjectName("privacyRestoreBackupBtn")
        self.restore_backup_btn.setProperty("role", "secondaryBtn")
        self.restore_backup_btn.clicked.connect(self._on_restore_backup_clicked)
        bk_btns.addWidget(self.create_backup_btn)
        bk_btns.addWidget(self.restore_backup_btn)
        bk_btns.addStretch(1)
        bk_box.addLayout(bk_btns)

        self.backup_feedback_label = QLabel("", bk_card)
        self.backup_feedback_label.setObjectName("privacyBackupFeedback")
        self.backup_feedback_label.setWordWrap(True)
        self.backup_feedback_label.setVisible(False)
        bk_box.addWidget(self.backup_feedback_label)
        layout.addWidget(bk_card)

        # Safe Reset & Deletion
        reset_card, r_box = self._make_card("Safe Reset and Data Deletion", page)
        r_desc = QLabel(
            "Every delete or reset asks for confirmation first and never touches built-in characters (Mochi, Byte, Bubbles, Boo) or files outside Desktop Buddy.",
            reset_card,
        )
        r_desc.setObjectName("mutedHint")
        r_desc.setWordWrap(True)
        r_box.addWidget(r_desc)

        r_grid = QGridLayout()
        r_grid.setSpacing(6)
        self.clear_tasks_btn = QPushButton("Clear Tasks...", reset_card)
        self.clear_tasks_btn.setObjectName("privacyClearTasksBtn")
        self.clear_tasks_btn.setProperty("role", "dangerBtn")
        self.clear_tasks_btn.clicked.connect(self._on_clear_tasks_clicked)

        self.remove_custom_chars_btn = QPushButton("Remove Custom Characters...", reset_card)
        self.remove_custom_chars_btn.setObjectName("privacyRemoveCharsBtn")
        self.remove_custom_chars_btn.setProperty("role", "dangerBtn")
        self.remove_custom_chars_btn.clicked.connect(self._on_remove_custom_chars_clicked)

        self.reset_settings_btn = QPushButton("Reset All Settings...", reset_card)
        self.reset_settings_btn.setObjectName("privacyResetSettingsBtn")
        self.reset_settings_btn.setProperty("role", "dangerBtn")
        self.reset_settings_btn.clicked.connect(self._on_reset_all_settings_clicked)

        self.reset_all_data_btn = QPushButton("Reset All Personal Data...", reset_card)
        self.reset_all_data_btn.setObjectName("privacyResetAllDataBtn")
        self.reset_all_data_btn.setProperty("role", "dangerBtn")
        self.reset_all_data_btn.clicked.connect(self._on_reset_all_data_clicked)

        r_grid.addWidget(self.clear_tasks_btn, 0, 0)
        r_grid.addWidget(self.remove_custom_chars_btn, 0, 1)
        r_grid.addWidget(self.reset_settings_btn, 1, 0)
        r_grid.addWidget(self.reset_all_data_btn, 1, 1)
        r_box.addLayout(r_grid)
        layout.addWidget(reset_card)
        layout.addStretch(1)
        return page

    def _build_about_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 8, 6)
        layout.setSpacing(10)

        card, box = self._make_card(f"About {APP_NAME}", page)
        pinfo = get_platform_info()
        runtime_label = "Packaged Windows Application" if pinfo.get("frozen") else "Python Source Runtime"
        self.about_summary_label = QLabel(
            f"{APP_NAME} v{APP_VERSION} — {APP_EDITION}\n"
            f"Runtime: {runtime_label}\n"
            f"Settings Schema: v{SETTINGS_SCHEMA_VERSION}\n"
            f"Platform: {pinfo['system']} ({pinfo['current_platform']}), Python {pinfo['python_version']}\n"
            f"Local Data Directory: {self._context.app_data_dir}\n\n"
            "Desktop Buddy is a standalone, privacy-first offline Windows companion.\n"
            "Personal settings, tasks, chat history, custom packs, and backups live inside your local Windows user data directory cleanly outside the application folder.",
            card,
        )
        self.about_summary_label.setWordWrap(True)
        box.addWidget(self.about_summary_label)
        layout.addWidget(card)

        dev_card, dev_box = self._make_card("Developer", page)
        self.developer_name_label = QLabel(DEVELOPER_NAME, dev_card)
        self.developer_name_label.setObjectName("developerName")
        dev_box.addWidget(self.developer_name_label)

        self.developer_role_label = QLabel(DEVELOPER_ROLE, dev_card)
        self.developer_role_label.setObjectName("mutedHint")
        self.developer_role_label.setWordWrap(True)
        dev_box.addWidget(self.developer_role_label)

        self.developer_links: dict[str, str] = {}
        self.developer_link_buttons: dict[str, QPushButton] = {}
        dev_form = QFormLayout()
        dev_form.setSpacing(6)
        for label, text, url in DEVELOPER_CONTACTS:
            link_btn = QPushButton(text, dev_card)
            link_btn.setObjectName(f"developerLink{label}")
            link_btn.setProperty("role", "secondaryBtn")
            link_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            link_btn.setToolTip(url)
            link_btn.setAccessibleName(f"{label}: {text}")
            link_btn.clicked.connect(
                lambda _checked=False, target=url: self.open_external_link(target)
            )
            dev_form.addRow(f"{label}:", link_btn)
            self.developer_links[label] = url
            self.developer_link_buttons[label] = link_btn
        dev_box.addLayout(dev_form)

        dev_note = QLabel(
            "Questions, ideas, or a bug to report? Use any link above — it opens in your own mail client or browser.",
            dev_card,
        )
        dev_note.setObjectName("mutedHint")
        dev_note.setWordWrap(True)
        dev_box.addWidget(dev_note)
        layout.addWidget(dev_card)
        layout.addStretch(1)
        return page

    def open_external_link(self, url: str) -> bool:
        """Open a developer contact link with the operating system's handler."""
        try:
            opened = bool(QDesktopServices.openUrl(QUrl(url)))
        except (OSError, RuntimeError, TypeError, ValueError):  # pragma: no cover - defensive around shell hand-off
            opened = False
        if not opened:
            self._set_status_message("Could not open link", error=True)
        return opened

    # ------------------------------------------------------------------ Navigation & Sync
    def open_tab(self, tab_key: str = "general") -> None:
        """Select ``tab_key`` cleanly, refresh live values, and raise window."""
        self.select_tab(tab_key)
        self.sync_from_settings(self._context.settings)
        if tab_key == "voice":
            self._syncing = True
            try:
                self._sync_voice_controls_from_settings(self._context.settings, select_active_character=True)
            finally:
                self._syncing = False
        self.refresh_data_overview()
        self.show()
        self.raise_()
        self.activateWindow()

    def select_tab(self, tab_key: str) -> None:
        """Select a sidebar section by key cleanly."""
        if tab_key in self._section_keys:
            self.sidebar.setCurrentRow(self._section_keys.index(tab_key))

    def _on_section_row_changed(self, row: int) -> None:
        if not (0 <= row < len(SETTINGS_SECTIONS)):
            return
        key, title, subtitle = SETTINGS_SECTIONS[row]
        self.pages_stack.setCurrentIndex(row)
        self.page_title_label.setText(title)
        self.page_subtitle_label.setText(subtitle)
        self.reset_section_btn.setVisible(key != "about")
        if key == "privacy":
            self.refresh_data_overview()

    def sync_from_settings(self, settings: Mapping[str, Any]) -> None:
        """Populate every control cleanly without triggering outbound updates."""
        self._syncing = True
        try:
            self.user_name_edit.setText(str(settings.get("user_name", "")))
            self.buddy_name_edit.setText(str(settings.get("character_display_name", DEFAULT_BUDDY_DISPLAY_NAME)))
            char_id = str(settings.get("character_id", "default_buddy"))
            disp = str(settings.get("character_display_name", DEFAULT_BUDDY_DISPLAY_NAME))
            self.general_char_label.setText(f"Active companion: {disp} ({char_id})")
            self.appearance_char_label.setText(f"Companion: {disp} ({char_id})")
            self.interaction_visual_char_label.setText(f"Visual character: {disp} ({char_id})")

            pp_val = str(settings.get("personality_profile", DEFAULT_PERSONALITY_PROFILE))
            pp_idx = max(self.personality_profile_combo.findData(pp_val), 0)
            self.personality_profile_combo.setCurrentIndex(pp_idx)
            self._refresh_personality_preview(
                character_id=char_id,
                personality_profile=str(self.personality_profile_combo.currentData() or DEFAULT_PERSONALITY_PROFILE),
                user_name=str(settings.get("user_name", "")),
            )
            self.always_on_top_cb.setChecked(bool(settings.get("always_on_top", True)))
            self.startup_greeting_cb.setChecked(bool(settings.get("startup_greeting_enabled", True)))
            self.close_to_tray_cb.setChecked(bool(settings.get("close_to_tray_on_close", False)))
            self.start_with_windows_cb.setChecked(bool(settings.get("start_with_windows", False)))

            size_pct = round(float(settings.get("buddy_size_scale", 1.0) or 1.0) * 100)
            self.size_slider.setValue(max(self.size_slider.minimum(), min(self.size_slider.maximum(), size_pct)))
            self.size_value_label.setText(f"{size_pct}%")

            speed_pct = round(float(settings.get("animation_speed", 1.0) or 1.0) * 100)
            self.speed_slider.setValue(max(self.speed_slider.minimum(), min(self.speed_slider.maximum(), speed_pct)))
            self.speed_value_label.setText(f"{speed_pct / 100:.2f}x")

            op_pct = round(float(settings.get("buddy_opacity", 1.0) or 1.0) * 100)
            self.opacity_slider.setValue(max(self.opacity_slider.minimum(), min(self.opacity_slider.maximum(), op_pct)))
            self.opacity_value_label.setText(f"{op_pct}%")

            self.speech_bubbles_cb.setChecked(bool(settings.get("speech_bubbles_enabled", True)))
            self.reduced_effects_cb.setChecked(bool(settings.get("reduced_visual_effects", False)))
            xmas_on = bool(settings.get("seasonal_appearance_enabled", False))
            self.christmas_mode_cb.setChecked(xmas_on)
            self.seasonal_snowfall_cb.setChecked(bool(settings.get("seasonal_snowfall_enabled", False)))
            self.reduced_seasonal_cb.setChecked(bool(settings.get("reduced_seasonal_effects", False)))
            self.seasonal_snowfall_cb.setEnabled(xmas_on)
            self.reduced_seasonal_cb.setEnabled(xmas_on)

            pref = str(settings.get("interaction_preference", "balanced"))
            pref_idx = self.interaction_pref_combo.findData(pref)
            if pref_idx >= 0:
                self.interaction_pref_combo.setCurrentIndex(pref_idx)
            cd_pct = round(float(settings.get("interaction_cooldown_scale", 1.0) or 1.0) * 100)
            self.cooldown_slider.setValue(max(50, min(200, cd_pct)))
            self._update_cooldown_text(cd_pct)

            proactive = bool(settings.get("proactive_interactions_enabled", True))
            self.proactive_cb.setChecked(proactive)
            self.interactive_reactions_cb.setChecked(bool(settings.get("interactive_reactions_enabled", True)))
            self.spontaneous_dialogue_cb.setChecked(bool(settings.get("spontaneous_dialogue_enabled", True)))
            self.motion_detection_cb.setChecked(bool(settings.get("motion_detection_enabled", True)))
            self.affection_bubbles_cb.setChecked(bool(settings.get("affection_bubbles_enabled", True)))
            self.suppress_focus_proactive_cb.setChecked(bool(settings.get("suppress_proactive_during_focus", True)))
            self.dynamic_moods_cb.setChecked(bool(settings.get("dynamic_moods_enabled", True)))
            self.unanswered_reactions_cb.setChecked(bool(settings.get("unanswered_reactions_enabled", True)))

            self._sync_voice_controls_from_settings(settings, select_active_character=False)

            sens = str(settings.get("mood_sensitivity", "normal"))
            sidx = self.mood_sensitivity_combo.findData(sens)
            if sidx >= 0:
                self.mood_sensitivity_combo.setCurrentIndex(sidx)

            afreq = str(settings.get("attention_initiative_frequency", "balanced"))
            aidx = self.attention_freq_combo.findData(afreq)
            if aidx >= 0:
                self.attention_freq_combo.setCurrentIndex(aidx)

            msens = str(settings.get("motion_sensitivity", "normal"))
            msidx = self.motion_sensitivity_combo.findData(msens)
            if msidx >= 0:
                self.motion_sensitivity_combo.setCurrentIndex(msidx)

            dbusy = int(settings.get("default_busy_minutes", 15))
            dbidx = self.default_busy_combo.findData(dbusy)
            if dbidx >= 0:
                self.default_busy_combo.setCurrentIndex(dbidx)

            act_on = bool(settings.get("activity_awareness_enabled", True))
            self.activity_enabled_cb.setChecked(act_on)
            self.short_idle_spin.setValue(round(float(settings.get("inactivity_threshold_seconds", 90.0))))
            self.extended_idle_spin.setValue(round(float(settings.get("extended_inactivity_threshold_seconds", 300.0))))
            self.idle_sleep_cb.setChecked(bool(settings.get("idle_sleep_enabled", True)))
            self.typing_reaction_cb.setChecked(bool(settings.get("typing_reaction_enabled", True)))

            fpreset = str(settings.get("utility_default_focus_preset", "classic"))
            fidx = self.focus_preset_combo.findData(fpreset)
            if fidx >= 0:
                self.focus_preset_combo.setCurrentIndex(fidx)
            self.custom_focus_spin.setValue(int(settings.get("utility_custom_focus_minutes", 25)))
            self.custom_break_spin.setValue(int(settings.get("utility_custom_break_minutes", 5)))
            self.break_interval_spin.setValue(int(settings.get("break_reminder_interval_minutes", 50)))
            self.break_duration_spin.setValue(int(settings.get("break_reminder_duration_minutes", 5)))
            self.focus_auto_continue_cb.setChecked(bool(settings.get("focus_auto_continue_cycles", False)))
            self.break_allow_during_focus_cb.setChecked(bool(settings.get("break_reminder_allow_during_focus", False)))

            self.dnd_cb.setChecked(bool(settings.get("utility_dnd_enabled", False)))
            self.quiet_hours_cb.setChecked(bool(settings.get("utility_quiet_hours_enabled", False)))
            self.qh_start_edit.setText(str(settings.get("utility_quiet_hours_start", "22:00")))
            self.qh_end_edit.setText(str(settings.get("utility_quiet_hours_end", "07:00")))
            self.notif_greeting_cb.setChecked(bool(settings.get("startup_greeting_enabled", True)))
            self.notif_return_cb.setChecked(bool(settings.get("activity_return_greeting_enabled", True)))
            self.notif_proactive_cb.setChecked(proactive)
            self.notif_breaks_cb.setChecked(bool(settings.get("break_reminder_enabled", True)))
            self.notif_timer_cb.setChecked(bool(settings.get("utility_timer_notifications_enabled", True)))
            self.notif_focus_cb.setChecked(bool(settings.get("utility_focus_notifications_enabled", True)))
            self.notif_windows_cb.setChecked(bool(settings.get("windows_notifications_enabled", True)))
            self.notif_sound_cb.setChecked(bool(settings.get("utility_sound_enabled", False)))

            self._refresh_startup_status_ui()
            if self._context.notification_manager is not None:
                self.notif_capability_label.setText(self._context.notification_manager.capability_note())

            self.privacy_activity_cb.setChecked(act_on)
            self.privacy_proactive_cb.setChecked(proactive)
            self.privacy_quiet_cb.setChecked(pref == "quiet")
            self.history_enabled_cb.setChecked(bool(settings.get("conversation_history_enabled", True)))
            self.retention_spin.setValue(int(settings.get("conversation_history_retention_days", 14)))

            if self.online_mode_combo is not None:
                cmode = str(settings.get("conversation_mode", "offline"))
                cm_idx = self.online_mode_combo.findData(cmode)
                if cm_idx >= 0:
                    self.online_mode_combo.setCurrentIndex(cm_idx)
            if self.groq_model_combo is not None:
                gmodel = str(settings.get("groq_model", DEFAULT_GROQ_MODEL))
                gm_idx = self.groq_model_combo.findData(gmodel)
                if gm_idx >= 0:
                    self.groq_model_combo.setCurrentIndex(gm_idx)
            if self.online_consent_cb is not None:
                self.online_consent_cb.setChecked(bool(settings.get("online_consent_granted", False)))
            if self.online_send_history_cb is not None:
                self.online_send_history_cb.setChecked(bool(settings.get("online_send_history", True)))
            self._refresh_groq_credential_status_ui()
        finally:
            self._syncing = False

    def refresh_data_overview(self) -> AppDataOverview:
        """Refresh the non-mutating summary of local Desktop Buddy data."""
        overview = self._context.inspect_data_overview()
        lines = []
        for cat in overview.categories:
            editable_tag = "User-editable" if cat.user_editable else "App-managed"
            state_txt = f"{cat.item_count} item(s), {_format_size(cat.size_bytes)}" if cat.exists else "None yet"
            lines.append(f"• {cat.title} ({editable_tag}): {state_txt}")
        lines.append(f"Total local storage: {_format_size(overview.total_bytes)}")
        self.overview_label.setText("\n".join(lines))
        self._refresh_companion_memory_ui()
        return overview

    def _refresh_companion_memory_ui(self) -> None:
        removed_dynamic = False
        while self._companion_memory_list_layout.count():
            child = self._companion_memory_list_layout.takeAt(0)
            if child is None:
                continue
            widget = child.widget()
            if widget is None:
                continue
            if widget is self._empty_memory_label:
                widget.setVisible(False)
                continue
            for btn in widget.findChildren(QPushButton):
                try:
                    btn.clicked.disconnect()
                except (RuntimeError, TypeError):
                    pass
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()
            removed_dynamic = True
        if removed_dynamic:
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

        items = self._context.list_companion_memory_items(include_superseded=False)
        self.companion_memory_summary_label.setText(
            f"Stored Companion Memory ({len(items)} active item(s); zero raw transcripts):"
        )
        self.clear_companion_memory_btn.setEnabled(len(items) > 0)
        if not items:
            if self._empty_memory_label is None:
                self._empty_memory_label = QLabel(
                    "No durable companion facts saved yet.",
                    self.companion_memory_list_container,
                )
                self._empty_memory_label.setObjectName("mutedHint")
            self._companion_memory_list_layout.addWidget(self._empty_memory_label)
            self._empty_memory_label.setVisible(True)
            return

        for item in items[:16]:
            row_widget = QWidget(self.companion_memory_list_container)
            row_layout = QHBoxLayout(row_widget)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(6)
            tag = "tentative" if item.epistemic_status == "tentative" else "confirmed"
            lbl = QLabel(f"• {item.subject}: {item.value} ({tag})", row_widget)
            lbl.setWordWrap(True)
            forget_btn = QPushButton("Forget", row_widget)
            forget_btn.setProperty("role", "secondaryBtn")
            forget_btn.setObjectName(f"forgetMemBtn_{item.item_id}")
            forget_btn.clicked.connect(
                lambda _checked=False, target_id=item.item_id: self._on_delete_companion_memory_item(target_id)
            )
            row_layout.addWidget(lbl, 1)
            row_layout.addWidget(forget_btn, 0)
            self._companion_memory_list_layout.addWidget(row_widget)

    # ------------------------------------------------------------------ Helpers & Slots
    def _refresh_personality_preview(
        self,
        *,
        character_id: str,
        personality_profile: str,
        user_name: str,
    ) -> None:
        manifest = self._context.animation_controller.manifest
        routing = resolve_personality_routing(
            character_id,
            configured_personality_profile=personality_profile,
            manifest=manifest,
        )
        if routing.resolved_ts_profile_id is not None:
            meta = get_ts_personality_metadata(routing.resolved_ts_profile_id)
            bridge = self._context.interaction_controller.node_bridge if self._context.interaction_controller else None
            engine_note = (
                "TypeScript Personality Engine"
                if (bridge is not None and bridge.is_available)
                else "Python Offline Fallback (Node unavailable)"
            )
            desc = meta.summary if meta is not None else routing.python_profile.tone_summary
            title = meta.label if meta is not None else routing.resolved_ts_profile_id
            prefix = "Auto → " if routing.configured_setting == DEFAULT_PERSONALITY_PROFILE else ""
            self.personality_summary_label.setText(f"{prefix}{title} • {engine_note}\n{desc}")
        else:
            self.personality_summary_label.setText(
                f"Auto → {routing.python_profile.default_display_name} • Built-in Python Engine\n"
                f"{routing.python_profile.tone_summary}"
            )
        sample = format_personality_preview_sample(
            personality_profile,
            character_id=character_id,
            manifest=manifest,
            user_name=user_name,
        )
        self.personality_sample_label.setText(f'Sample preview: "{sample}"')

    def _on_personality_profile_changed(self) -> None:
        selected = str(self.personality_profile_combo.currentData() or DEFAULT_PERSONALITY_PROFILE)
        char_id = str(self._context.settings.get("character_id", "default_buddy"))
        user_name = str(self._context.settings.get("user_name", ""))
        self._refresh_personality_preview(
            character_id=char_id,
            personality_profile=selected,
            user_name=user_name,
        )
        self._emit_update({"personality_profile": selected})

    def _set_status_message(self, text: str, *, error: bool = False) -> None:
        self.status_pill.setText(text)
        self.status_pill.setObjectName("statusWarningPill" if error else "statusSavedPill")
        self.status_pill.style().unpolish(self.status_pill)
        self.status_pill.style().polish(self.status_pill)

    def _emit_update(self, updates: Mapping[str, Any]) -> None:
        if self._syncing:
            return
        self._context.apply_settings_updates(updates, persist=True)
        self._set_status_message("Saved locally")

    def _on_start_with_windows_toggled(self, checked: bool) -> None:
        if self._syncing:
            return
        self._context.apply_settings_updates({"start_with_windows": bool(checked)}, persist=True)
        res = self._context.last_startup_result
        self._refresh_startup_status_ui(last_error=res.error_message if (res is not None and not res.success) else "")
        if res is not None and not res.success and res.error_message:
            self._set_status_message("Startup update failed", error=True)
        else:
            self._set_status_message("Saved locally")

    def _refresh_startup_status_ui(self, *, last_error: str = "") -> None:
        status = self._context.inspect_windows_startup_status()
        if last_error:
            self.startup_status_label.setText(f"Could not update Windows startup: {last_error}")
            self.startup_status_label.setObjectName("errorLabel")
        else:
            self.startup_status_label.setText(status.summary_text())
            self.startup_status_label.setObjectName("errorLabel" if status.has_mismatch or status.error_message else "mutedHint")
        self.startup_status_label.style().unpolish(self.startup_status_label)
        self.startup_status_label.style().polish(self.startup_status_label)

    def _on_open_library_clicked(self) -> None:
        self.open_library_requested.emit()
        self._context.open_character_library()

    def _quit_application(self) -> None:
        self._context.exit_application()

    def _apply_general_names(self) -> None:
        if self._syncing:
            return
        raw_user = sanitize_single_line(self.user_name_edit.text())
        raw_buddy = sanitize_single_line(self.buddy_name_edit.text())
        if len(raw_user) > USER_NAME_MAX_LENGTH:
            self.general_name_error.setText(
                f"Please keep your name to {USER_NAME_MAX_LENGTH} characters or fewer."
            )
            self.general_name_error.setVisible(True)
            self._set_status_message("Check input", error=True)
            return
        if not raw_buddy:
            self.general_name_error.setText("Buddy nickname cannot be empty.")
            self.general_name_error.setVisible(True)
            self._set_status_message("Check input", error=True)
            return
        if len(raw_buddy) > BUDDY_NAME_MAX_LENGTH:
            self.general_name_error.setText(
                f"Please keep buddy nickname to {BUDDY_NAME_MAX_LENGTH} characters or fewer."
            )
            self.general_name_error.setVisible(True)
            self._set_status_message("Check input", error=True)
            return
        self.general_name_error.setVisible(False)
        self._emit_update({"user_name": raw_user, "character_display_name": raw_buddy})

    def _on_voice_volume_changed(self, value: int) -> None:
        if self._syncing:
            return
        self.voice_volume_label.setText(f"{value}%")
        self._emit_update({"voice_volume": round(value / 100.0, 2)})

    def _on_voice_auto_speak_toggled(self, checked: bool) -> None:
        if self._syncing:
            return
        current_mode = str(self.voice_speech_mode_combo.currentData() or "off")
        if checked:
            target_mode = current_mode if current_mode in {"replies_only", "all"} else "replies_only"
        else:
            target_mode = "off"
        self._syncing = True
        try:
            idx = self.voice_speech_mode_combo.findData(target_mode)
            if idx >= 0:
                self.voice_speech_mode_combo.setCurrentIndex(idx)
        finally:
            self._syncing = False
        self._emit_update(
            {
                "voice_auto_speak_replies": bool(checked),
                "voice_speech_mode": target_mode,
            }
        )

    def _on_voice_speech_mode_changed(self) -> None:
        if self._syncing:
            return
        mode = str(self.voice_speech_mode_combo.currentData() or "off").strip().lower()
        if mode not in {"off", "replies_only", "all"}:
            mode = "off"
        self._syncing = True
        try:
            self.voice_auto_speak_cb.setChecked(mode != "off")
        finally:
            self._syncing = False
        self._emit_update(
            {
                "voice_speech_mode": mode,
                "voice_auto_speak_replies": mode != "off",
            }
        )

    def _populate_voice_character_combo(self) -> None:
        self.voice_char_combo.clear()
        reg = self._context.character_registry
        if reg is not None:
            for summary in reg.list_characters():
                self.voice_char_combo.addItem(summary.display_name, summary.character_id)
        if self.voice_char_combo.count() == 0:
            self.voice_char_combo.addItem(DEFAULT_BUDDY_DISPLAY_NAME, "default_buddy")

    def _populate_voice_system_combo(self) -> None:
        self.voice_system_combo.clear()
        self.voice_system_combo.addItem("Auto (Character Default)", None)
        vm = getattr(self._context, "voice_manager", None)
        if vm is not None:
            for info in vm.available_voices():
                label = f"{info.name} ({info.locale}, {info.gender})" if info.locale else info.name
                self.voice_system_combo.addItem(label, info.name)

    def _sync_voice_character_fields(self, character_id: str, settings: Mapping[str, Any]) -> None:
        prof = get_character_voice_profile(character_id)
        overrides = settings.get("voice_character_overrides")
        entry = overrides.get(character_id, {}) if isinstance(overrides, Mapping) else {}
        if not isinstance(entry, Mapping):
            entry = {}

        vname = entry.get("voice_name")
        v_idx = self.voice_system_combo.findData(vname if isinstance(vname, str) and vname.strip() else None)
        self.voice_system_combo.setCurrentIndex(max(0, v_idx))

        pitch_val = float(entry.get("pitch", prof.default_pitch))
        rate_val = float(entry.get("rate", prof.default_rate))
        pitch_pct = max(-50, min(50, round(pitch_val * 100)))
        rate_pct = max(-50, min(50, round(rate_val * 100)))
        self.voice_pitch_slider.setValue(pitch_pct)
        self.voice_rate_slider.setValue(rate_pct)
        self.voice_pitch_label.setText(f"{pitch_pct / 100:+.2f}")
        self.voice_rate_label.setText(f"{rate_pct / 100:+.2f}")
        self.voice_style_label.setText(
            f"Character style: {prof.style_label} (preferred {prof.preferred_gender} voice)"
        )

    def _sync_voice_controls_from_settings(
        self,
        settings: Mapping[str, Any],
        *,
        select_active_character: bool = False,
    ) -> None:
        vm = getattr(self._context, "voice_manager", None)
        available = bool(vm is not None and vm.is_available)
        if vm is not None:
            self.voice_status_label.setText(vm.availability_summary())
            color = _P.OK_FG if available else _P.MUTED_STARLIGHT
            self.voice_status_label.setStyleSheet(f"color: {color}; font-size: 12px; font-weight: 600;")
        else:
            self.voice_status_label.setText("Offline speech manager unavailable — Text chat continues normally.")
            self.voice_status_label.setStyleSheet(f"color: {_P.MUTED_STARLIGHT}; font-size: 12px;")

        v_on = bool(settings.get("voice_enabled", True))
        self.voice_enabled_cb.setChecked(v_on)
        raw_mode = str(settings.get("voice_speech_mode", "off") or "off").strip().lower()
        auto_replies = bool(settings.get("voice_auto_speak_replies", False))
        if raw_mode not in {"off", "replies_only", "all"}:
            raw_mode = "replies_only" if auto_replies else "off"
        elif raw_mode == "off" and auto_replies:
            raw_mode = "replies_only"
        self.voice_auto_speak_cb.setChecked(raw_mode != "off")
        self.voice_auto_speak_cb.setEnabled(v_on and available)
        mode_idx = self.voice_speech_mode_combo.findData(raw_mode)
        self.voice_speech_mode_combo.setCurrentIndex(max(0, mode_idx))
        self.voice_speech_mode_combo.setEnabled(v_on and available)

        vol_pct = max(0, min(100, round(float(settings.get("voice_volume", 0.85)) * 100)))
        self.voice_volume_slider.setValue(vol_pct)
        self.voice_volume_label.setText(f"{vol_pct}%")

        manifest = self._context.animation_controller.manifest
        active_cid = (
            manifest.character_id
            if manifest is not None
            else str(settings.get("character_id", "default_buddy"))
        )
        if select_active_character or self.voice_char_combo.currentIndex() < 0:
            idx = self.voice_char_combo.findData(active_cid)
            if idx >= 0:
                self.voice_char_combo.setCurrentIndex(idx)

        target_cid = str(self.voice_char_combo.currentData() or active_cid)
        self._sync_voice_character_fields(target_cid, settings)
        self.voice_preview_btn.setEnabled(v_on and available)
        self.voice_stop_btn.setEnabled(available)

    def _on_voice_character_selected(self) -> None:
        if self._syncing:
            return
        cid = str(self.voice_char_combo.currentData() or "default_buddy")
        self._syncing = True
        try:
            self._sync_voice_character_fields(cid, self._context.settings)
        finally:
            self._syncing = False

    def _on_voice_override_changed(self) -> None:
        if self._syncing:
            return
        cid = str(self.voice_char_combo.currentData() or "default_buddy")
        pitch_val = round(self.voice_pitch_slider.value() / 100.0, 2)
        rate_val = round(self.voice_rate_slider.value() / 100.0, 2)
        self.voice_pitch_label.setText(f"{pitch_val:+.2f}")
        self.voice_rate_label.setText(f"{rate_val:+.2f}")
        vname = self.voice_system_combo.currentData()
        existing = self._context.settings.get("voice_character_overrides")
        updated: dict[str, dict[str, Any]] = (
            {str(k): dict(v) for k, v in existing.items() if isinstance(v, Mapping)}
            if isinstance(existing, Mapping)
            else {}
        )
        updated[cid] = {
            "voice_name": str(vname).strip() if isinstance(vname, str) and vname.strip() else None,
            "pitch": pitch_val,
            "rate": rate_val,
        }
        self._emit_update({"voice_character_overrides": updated})

    def _on_voice_preview_clicked(self) -> None:
        vm = getattr(self._context, "voice_manager", None)
        if vm is None:
            return
        cid = str(self.voice_char_combo.currentData() or "default_buddy")
        vname = self.voice_system_combo.currentData()
        ok = vm.preview_character_voice(
            cid,
            voice_name=str(vname) if isinstance(vname, str) and vname.strip() else None,
            pitch=round(self.voice_pitch_slider.value() / 100.0, 2),
            rate=round(self.voice_rate_slider.value() / 100.0, 2),
        )
        if not ok:
            self._set_status_message("Voice preview unavailable", error=True)

    def _on_voice_stop_clicked(self) -> None:
        vm = getattr(self._context, "voice_manager", None)
        if vm is not None:
            vm.stop_and_clear()

    def _on_voice_reset_char_clicked(self) -> None:
        cid = str(self.voice_char_combo.currentData() or "default_buddy")
        existing = self._context.settings.get("voice_character_overrides")
        updated: dict[str, dict[str, Any]] = (
            {str(k): dict(v) for k, v in existing.items() if isinstance(v, Mapping) and str(k) != cid}
            if isinstance(existing, Mapping)
            else {}
        )
        self._emit_update({"voice_character_overrides": updated})
        self._syncing = True
        try:
            self._sync_voice_character_fields(cid, self._context.settings)
        finally:
            self._syncing = False
        self._set_status_message("Reset character voice")

    def _on_size_slider_changed(self, value: int) -> None:
        if self._syncing:
            return
        self.size_value_label.setText(f"{value}%")
        self._emit_update({"buddy_size_scale": value / 100.0})

    def _on_speed_slider_changed(self, value: int) -> None:
        if self._syncing:
            return
        self.speed_value_label.setText(f"{value / 100:.2f}x")
        self._emit_update({"animation_speed": value / 100.0})

    def _on_opacity_slider_changed(self, value: int) -> None:
        if self._syncing:
            return
        self.opacity_value_label.setText(f"{value}%")
        self._emit_update({"buddy_opacity": value / 100.0})

    def _on_christmas_mode_toggled(self, checked: bool) -> None:
        enabled = bool(checked)
        self.seasonal_snowfall_cb.setEnabled(enabled)
        self.reduced_seasonal_cb.setEnabled(enabled)
        if self._syncing:
            return
        self._emit_update(
            {
                "seasonal_appearance_enabled": enabled,
                "active_seasonal_theme": "christmas" if enabled else "none",
            }
        )

    def _on_interaction_pref_changed(self) -> None:
        if self._syncing:
            return
        pref = self.interaction_pref_combo.currentData()
        if isinstance(pref, str):
            self._emit_update({"interaction_preference": pref})

    def _update_cooldown_text(self, cd_pct: int) -> None:
        scale = cd_pct / 100.0
        tag = "Lively" if scale < 0.85 else ("Calm" if scale > 1.25 else "Balanced")
        self.cooldown_label.setText(f"{tag} ({scale:.2f}x)")

    def _on_cooldown_slider_changed(self, value: int) -> None:
        if self._syncing:
            return
        self._update_cooldown_text(value)
        self._emit_update({"interaction_cooldown_scale": value / 100.0})

    def _on_activity_toggled(self, checked: bool) -> None:
        if self._syncing:
            return
        self._emit_update({"activity_awareness_enabled": bool(checked)})

    def _on_activity_thresholds_changed(self) -> None:
        if self._syncing:
            return
        short_s = self.short_idle_spin.value()
        ext_s = self.extended_idle_spin.value()
        if ext_s < short_s:
            ext_s = short_s * 2
            self._syncing = True
            try:
                self.extended_idle_spin.setValue(ext_s)
            finally:
                self._syncing = False
        self._emit_update(
            {
                "inactivity_threshold_seconds": float(short_s),
                "extended_inactivity_threshold_seconds": float(ext_s),
            }
        )

    def _on_focus_defaults_changed(self) -> None:
        if self._syncing:
            return
        preset = str(self.focus_preset_combo.currentData() or "classic")
        self._emit_update(
            {
                "utility_default_focus_preset": preset,
                "utility_custom_focus_minutes": int(self.custom_focus_spin.value()),
                "utility_custom_break_minutes": int(self.custom_break_spin.value()),
            }
        )

    def _on_break_settings_changed(self) -> None:
        if self._syncing:
            return
        self._emit_update(
            {
                "break_reminder_interval_minutes": int(self.break_interval_spin.value()),
                "break_reminder_duration_minutes": int(self.break_duration_spin.value()),
            }
        )

    def _on_quiet_hours_changed(self) -> None:
        if self._syncing:
            return
        start = normalize_hhmm(self.qh_start_edit.text(), default=None)
        end = normalize_hhmm(self.qh_end_edit.text(), default=None)
        if start is None or end is None:
            self.qh_error_label.setText("Enter valid 24-hour times such as 22:00 and 07:00.")
            self.qh_error_label.setVisible(True)
            self._set_status_message("Invalid time", error=True)
            return
        self.qh_error_label.setVisible(False)
        self._emit_update(
            {
                "utility_quiet_hours_enabled": bool(self.quiet_hours_cb.isChecked()),
                "utility_quiet_hours_start": start,
                "utility_quiet_hours_end": end,
            }
        )

    def _on_privacy_quiet_toggled(self, checked: bool) -> None:
        if self._syncing:
            return
        self._emit_update({"interaction_preference": "quiet" if checked else "balanced"})

    def _on_online_mode_changed(self, _index: int) -> None:
        if self._syncing or self.online_mode_combo is None:
            return
        mode = str(self.online_mode_combo.currentData() or "offline")
        self._emit_update({"conversation_mode": mode})

    def _on_online_model_changed(self, _index: int) -> None:
        if self._syncing or self.groq_model_combo is None:
            return
        model_id = str(self.groq_model_combo.currentData() or DEFAULT_GROQ_MODEL)
        self._emit_update({"groq_model": model_id})

    def _refresh_groq_credential_status_ui(self) -> None:
        if self.groq_key_status_label is None:
            return
        configured, source, masked = self._context.groq_credential_status()
        if configured:
            self.groq_key_status_label.setText(f"API Key: {masked} (source: {source})")
            self.groq_key_status_label.setStyleSheet(f"color: {_P.OK_FG}; font-size: 11px; font-weight: 600;")
        else:
            self.groq_key_status_label.setText("API Key: Not configured (Offline Mode active)")
            self.groq_key_status_label.setStyleSheet(f"color: {_P.MUTED_STARLIGHT}; font-size: 11px;")

    def _on_save_groq_key_clicked(self) -> None:
        if self.groq_key_edit is None:
            return
        raw = self.groq_key_edit.text()
        self.groq_key_edit.clear()
        res = self._context.save_groq_api_key(raw)
        self._refresh_groq_credential_status_ui()
        if res.success:
            self._set_status_message("Saved API key securely")
        else:
            if self.groq_key_status_label is not None:
                self.groq_key_status_label.setText(res.error_message or "Could not save key")
                self.groq_key_status_label.setStyleSheet(f"color: {_P.ERR_FG}; font-size: 11px; font-weight: 600;")
            self._set_status_message("Invalid API key", error=True)

    def _on_remove_groq_key_clicked(self) -> None:
        if self.groq_key_edit is not None:
            self.groq_key_edit.clear()
        res = self._context.delete_groq_api_key()
        self._refresh_groq_credential_status_ui()
        if res.success:
            self._set_status_message("Removed API key")
        else:
            self._set_status_message(res.error_message or "Failed to remove key", error=True)

    def _on_open_folder_clicked(self) -> None:
        self._context.app_data_dir.mkdir(parents=True, exist_ok=True)
        if not self._open_folder_fn(self._context.app_data_dir):
            self._set_status_message("Could not open folder", error=True)

    def _on_reset_current_section(self) -> None:
        row = self.sidebar.currentRow()
        if not (0 <= row < len(self._section_keys)):
            return
        section_key = self._section_keys[row]
        if section_key == "about":
            return
        self._context.reset_settings(section_key=section_key)
        self._set_status_message(f"Reset {SETTINGS_SECTIONS[row][1]} defaults")

    # ------------------------------------------------------------------ Backup, Restore & Data Resets
    def _set_backup_feedback(self, message: str, *, error: bool = False) -> None:
        self.backup_feedback_label.setText(message)
        color = _P.ERR_FG if error else _P.OK_FG
        self.backup_feedback_label.setStyleSheet(f"color: {color}; font-size: 11px; font-weight: 600;")
        self.backup_feedback_label.setVisible(True)

    def create_backup_to_path(self, destination_path: Path | str) -> Path | None:
        """Create backup directly to ``destination_path`` cleanly for UI or tests."""
        try:
            saved_path = self._context.create_backup(destination_path)
        except (BackupError, OSError) as exc:
            self._set_backup_feedback(str(exc), error=True)
            self._set_status_message("Backup failed", error=True)
            return None
        self._set_backup_feedback(f"Backup saved cleanly to {saved_path.name}.")
        self._set_status_message("Backup created")
        self.refresh_data_overview()
        return saved_path

    def _on_create_backup_clicked(self) -> None:
        default_dir = str(self._context.app_data_dir / "desktop_buddy_backup.zip")
        chosen = self._save_file_fn(
            self,
            "Save Desktop Buddy Backup",
            default_dir,
            "Desktop Buddy Backups (*.zip)",
        )
        if not chosen:
            return
        self.create_backup_to_path(chosen)

    @staticmethod
    def format_backup_preview(preview: BackupPreview) -> str:
        """Format validated backup metadata cleanly into a user-friendly confirmation summary."""
        char_names = ", ".join(name for _cid, name in preview.custom_characters) or "None"
        return (
            f"Backup created: {preview.created_at_utc[:19].replace('T', ' ') or 'Unknown'}\n"
            f"App version: {preview.app_version} (Backup v{preview.backup_format_version})\n"
            f"Includes settings: {'Yes' if preview.has_settings else 'No'}\n"
            f"Daily tasks: {preview.task_count}\n"
            f"Conversation memory entries: {preview.history_count}\n"
            f"Companion memory items: {preview.companion_memory_count if preview.has_companion_memory else 'None'}\n"
            f"Relationship profiles: {preview.relationship_profile_count if preview.has_relationship else 'None'}\n"
            f"Custom characters: {len(preview.custom_characters)} ({char_names})\n\n"
            "Restoring replaces your current Desktop Buddy settings, tasks, history, and custom characters with this backup."
        )

    def restore_backup_from_path(self, archive_path: Path | str) -> bool:
        """Validate, confirm with preview, and atomically restore ``archive_path``."""
        try:
            preview = self._context.preview_backup(archive_path)
        except (BackupError, OSError) as exc:
            self._set_backup_feedback(str(exc), error=True)
            self._set_status_message("Invalid backup", error=True)
            return False

        confirmed = self._confirm_fn(
            self,
            "Restore Desktop Buddy Backup?",
            self.format_backup_preview(preview),
            True,
        )
        if not confirmed:
            self._set_backup_feedback("Backup restore canceled; existing data untouched.")
            return False

        try:
            result = self._context.restore_from_backup(archive_path)
        except (BackupError, OSError) as exc:
            self._set_backup_feedback(str(exc), error=True)
            self._set_status_message("Restore failed", error=True)
            return False

        self.refresh_data_overview()
        self._set_backup_feedback(
            f"Restored {result.restored_files_count} item(s) successfully."
        )
        self._set_status_message("Backup restored")
        return True

    def _on_restore_backup_clicked(self) -> None:
        chosen = self._open_file_fn(
            self,
            "Select Desktop Buddy Backup Archive",
            "Desktop Buddy Backups (*.zip)",
        )
        if not chosen:
            return
        self.restore_backup_from_path(chosen)

    def _on_clear_history_clicked(self) -> None:
        if not self._confirm_fn(
            self,
            "Clear Conversation History?",
            "Delete all stored local conversation history? Your settings, tasks, and characters will stay.",
            True,
        ):
            return
        try:
            self._context.clear_conversation_history()
        except OSError as exc:
            self._set_status_message(f"Error: {type(exc).__name__}", error=True)
            return
        self.refresh_data_overview()
        self._set_status_message("History cleared")

    def _on_delete_companion_memory_item(self, item_id: str) -> None:
        if self._context.delete_companion_memory_item(item_id):
            self._set_status_message("Memory item forgotten")
        else:
            self.refresh_data_overview()
            self._set_status_message("Could not forget item", error=True)

    def _on_clear_companion_memory_clicked(self) -> None:
        if not self._confirm_fn(
            self,
            "Clear Companion Memory?",
            "Delete all durable companion facts, preferences, and learned communication style from disk and live context?",
            True,
        ):
            return
        try:
            self._context.clear_companion_memory()
        except OSError as exc:
            self._set_status_message(f"Error: {type(exc).__name__}", error=True)
            return
        self.refresh_data_overview()
        self._set_status_message("Companion memory cleared")

    def _on_clear_tasks_clicked(self) -> None:
        if not self._confirm_fn(
            self,
            "Clear All Daily Tasks?",
            "Delete all tasks from your local tasks list? This cannot be undone unless you have a backup.",
            True,
        ):
            return
        try:
            self._context.clear_tasks_data_store()
        except OSError as exc:
            self._set_status_message(f"Error: {type(exc).__name__}", error=True)
            return
        self.refresh_data_overview()
        self._set_status_message("Tasks cleared")

    def _on_remove_custom_chars_clicked(self) -> None:
        if not self._confirm_fn(
            self,
            "Remove Custom Characters?",
            "Remove all imported custom character packs? Built-in characters (Mochi, Byte, Bubbles, Boo) are never deleted. If a custom buddy is currently active, Desktop Buddy switches safely back to Mochi first.",
            True,
        ):
            return
        try:
            res = self._context.remove_custom_characters_store()
        except (DataResetError, OSError) as exc:
            self._set_status_message(str(exc), error=True)
            return
        self.refresh_data_overview()
        if res.warnings:
            self._set_status_message("Partial removal", error=True)
            self._set_backup_feedback("; ".join(res.warnings), error=True)
        else:
            self._set_status_message("Custom packs removed")

    def _on_reset_all_settings_clicked(self) -> None:
        if not self._confirm_fn(
            self,
            "Reset All Settings?",
            "Restore all Desktop Buddy preferences to defaults? Your tasks, conversation history, and custom characters stay intact.",
            True,
        ):
            return
        try:
            self._context.reset_settings(section_key=None)
        except (DataResetError, OSError) as exc:
            self._set_status_message(str(exc), error=True)
            return
        self.refresh_data_overview()
        self._set_status_message("Settings reset")

    def _on_reset_all_data_clicked(self) -> None:
        if not self._confirm_fn(
            self,
            "Reset All Personal Application Data?",
            "This will permanently delete:\n"
            "• All saved preferences and customizations\n"
            "• All daily tasks\n"
            "• Local conversation history\n"
            "• All imported custom character packs\n\n"
            "Built-in companions (Mochi, Byte, Bubbles, Boo) and application files are safe. Next launch will start fresh onboarding.\n\n"
            "Continue?",
            True,
        ):
            return
        try:
            self._context.reset_all_personal_data()
        except (DataResetError, OSError) as exc:
            self._set_status_message(str(exc), error=True)
            return
        self.refresh_data_overview()
        self._set_backup_feedback("All personal application data was reset to clean defaults.")
        self._set_status_message("All data reset")

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Allow Escape to close the settings window cleanly."""
        if event.key() == Qt.Key.Key_Escape:
            self.close()
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        """Close settings cleanly without quitting BuddyWindow."""
        super().closeEvent(event)
