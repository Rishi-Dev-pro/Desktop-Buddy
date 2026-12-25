"""Individual screen widgets for the 6-step Desktop Buddy onboarding experience."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QFrame,
    QGridLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from desktop_buddy.core.constants import (
    DEFAULT_BUDDY_DISPLAY_NAME,
    DEFAULT_CHARACTER_ID,
    USER_NAME_MAX_LENGTH,
)
from desktop_buddy.onboarding.controller import CharacterOption
from desktop_buddy.onboarding.profile import OnboardingProfile


class WelcomeScreen(QWidget):
    """Screen 1 — Warm introduction to Desktop Buddy and Mochi."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("welcomeScreen")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(10)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.heading_label = QLabel("Hey there! Welcome to Desktop Buddy!", self)
        self.heading_label.setObjectName("welcomeHeading")
        self.heading_label.setProperty("role", "heading")
        self.heading_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.heading_label.setWordWrap(True)

        self.body_label = QLabel(
            "I'm Mochi! I'll be keeping you company while you work, study, or relax.",
            self,
        )
        self.body_label.setObjectName("welcomeBody")
        self.body_label.setProperty("role", "subtitle")
        self.body_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.body_label.setWordWrap(True)

        self.hint_label = QLabel("Let's get acquainted in just a few quick steps.", self)
        self.hint_label.setObjectName("welcomeHint")
        self.hint_label.setProperty("role", "muted")
        self.hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint_label.setWordWrap(True)

        layout.addWidget(self.heading_label)
        layout.addWidget(self.body_label)
        layout.addWidget(self.hint_label)


class UserNameScreen(QWidget):
    """Screen 2 — Ask the user for their name or nickname."""

    submit_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("userNameScreen")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(10)

        self.heading_label = QLabel("First things first... what should I call you?", self)
        self.heading_label.setObjectName("userNameHeading")
        self.heading_label.setProperty("role", "heading")
        self.heading_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.heading_label.setWordWrap(True)

        self.prompt_label = QLabel("A first name or nickname works great!", self)
        self.prompt_label.setProperty("role", "muted")
        self.prompt_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.name_input = QLineEdit(self)
        self.name_input.setObjectName("userNameInput")
        self.name_input.setPlaceholderText("Enter your name or nickname")
        self.name_input.setAccessibleName("Your name or nickname")
        self.name_input.setMaxLength(USER_NAME_MAX_LENGTH * 2)
        self.prompt_label.setBuddy(self.name_input)

        self.error_label = QLabel("", self)
        self.error_label.setObjectName("userNameError")
        self.error_label.setProperty("role", "error")
        self.error_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.error_label.setWordWrap(True)
        self.error_label.setVisible(False)

        self.name_input.textChanged.connect(lambda _text: self.clear_error())
        self.name_input.returnPressed.connect(self.submit_requested.emit)

        layout.addWidget(self.heading_label)
        layout.addWidget(self.prompt_label)
        layout.addWidget(self.name_input)
        layout.addWidget(self.error_label)

    def set_value(self, value: str) -> None:
        """Populate saved draft user name without triggering spurious errors."""
        self.name_input.setText(value)
        self.clear_error()

    def value(self) -> str:
        """Return current raw text from the name field."""
        return self.name_input.text()

    def show_error(self, message: str) -> None:
        """Display inline validation feedback cleanly."""
        self.error_label.setText(message)
        self.error_label.setVisible(True)

    def clear_error(self) -> None:
        """Hide inline validation message."""
        if self.error_label.isVisible():
            self.error_label.clear()
            self.error_label.setVisible(False)


class ChooseBuddyScreen(QWidget):
    """Screen 3 — Dynamic companion selection populated via CharacterRegistry."""

    selection_changed = Signal(str)

    def __init__(self, options: Sequence[CharacterOption], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("chooseBuddyScreen")
        self._selected_id: str = (
            options[0].character_id if options else DEFAULT_CHARACTER_ID
        )
        self._option_buttons: dict[str, QPushButton] = {}
        self._options_by_id: dict[str, CharacterOption] = {
            opt.character_id: opt for opt in options
        }

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(8)

        self.heading_label = QLabel("Choose Your Buddy", self)
        self.heading_label.setObjectName("chooseBuddyHeading")
        self.heading_label.setProperty("role", "heading")
        self.heading_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.subtitle_label = QLabel(
            "Pick a desktop companion to start with — you can switch anytime!",
            self,
        )
        self.subtitle_label.setProperty("role", "muted")
        self.subtitle_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.subtitle_label.setWordWrap(True)

        layout.addWidget(self.heading_label)
        layout.addWidget(self.subtitle_label)

        scroll_area = QScrollArea(self)
        scroll_area.setObjectName("chooseBuddyScrollArea")
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_area.setStyleSheet("QScrollArea, QWidget#buddyGridContainer { background: transparent; border: none; }")
        self._scroll_area = scroll_area

        grid_container = QWidget(scroll_area)
        grid_container.setObjectName("buddyGridContainer")
        cards_grid = QGridLayout(grid_container)
        cards_grid.setContentsMargins(0, 0, 4, 0)
        cards_grid.setSpacing(6)
        cols = 3 if len(options) == 3 else 2
        for col in range(cols):
            cards_grid.setColumnStretch(col, 1)

        self._thumbnail_labels: dict[str, QLabel] = {}
        self._title_labels: dict[str, QLabel] = {}
        for idx, option in enumerate(options):
            card = QPushButton(grid_container)
            card.setObjectName(f"buddyOption_{option.character_id}")
            card.setProperty("role", "characterCard")
            card.setCheckable(True)
            is_sel = option.character_id == self._selected_id
            card.setChecked(is_sel)
            card.setAccessibleName(f"{option.display_name} — {option.tagline}")
            card.setMinimumHeight(132)

            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(8, 5, 8, 5)
            card_layout.setSpacing(2)

            thumb = QLabel(card)
            thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
            thumb.setFixedHeight(36)
            self._thumbnail_labels[option.character_id] = thumb

            title_suffix = " (Selected)" if is_sel else ""
            title = QLabel(f"{option.display_name}{title_suffix}", card)
            title.setObjectName(f"buddyTitle_{option.character_id}")
            title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            title.setProperty("role", "cardTitle")
            title.setWordWrap(True)
            self._title_labels[option.character_id] = title

            desc = QLabel(option.tagline, card)
            desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
            desc.setProperty("role", "mutedSmall")
            desc.setWordWrap(True)

            card_layout.addWidget(thumb)
            card_layout.addWidget(title)
            card_layout.addWidget(desc)
            card.clicked.connect(
                lambda _checked=False, cid=option.character_id: self._handle_card_clicked(cid)
            )
            self._option_buttons[option.character_id] = card
            cards_grid.addWidget(card, idx // cols, idx % cols)

            if option.preview_path:
                pm = QPixmap(option.preview_path)
                if not pm.isNull():
                    self.set_character_thumbnail(option.character_id, pm)

        scroll_area.setWidget(grid_container)
        layout.addWidget(scroll_area, 1)

    def _handle_card_clicked(self, character_id: str) -> None:
        self.set_selected_id(character_id)
        self.selection_changed.emit(character_id)

    def set_character_thumbnail(self, character_id: str, pixmap: QPixmap | None) -> None:
        """Display a scaled preview icon inside the matching companion card."""
        label = self._thumbnail_labels.get(character_id)
        if label is None or pixmap is None or pixmap.isNull():
            return
        scaled = pixmap.scaled(36, 36, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        label.setPixmap(scaled)

    def set_selected_id(self, character_id: str) -> None:
        """Select an available character card cleanly."""
        if character_id not in self._option_buttons:
            return
        self._selected_id = character_id
        for cid, button in self._option_buttons.items():
            is_sel = cid == character_id
            button.setChecked(is_sel)
            lbl = self._title_labels.get(cid)
            opt = self._options_by_id.get(cid)
            if lbl is not None and opt is not None:
                lbl.setText(f"{opt.display_name} (Selected)" if is_sel else opt.display_name)
        self._scroll_area.ensureWidgetVisible(self._option_buttons[character_id])

    def selected_id(self) -> str:
        """Return currently selected character ID."""
        return self._selected_id


class NameBuddyScreen(QWidget):
    """Screen 4 — Customize Mochi's display name while keeping character_id intact."""

    submit_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("nameBuddyScreen")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(10)

        self.heading_label = QLabel("Do you want to give me a special name?", self)
        self.heading_label.setObjectName("nameBuddyHeading")
        self.heading_label.setProperty("role", "heading")
        self.heading_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.heading_label.setWordWrap(True)

        self.hint_label = QLabel(
            f"Keep '{DEFAULT_BUDDY_DISPLAY_NAME}' or pick any nickname you like!",
            self,
        )
        self.hint_label.setProperty("role", "muted")
        self.hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint_label.setWordWrap(True)

        self.buddy_name_input = QLineEdit(self)
        self.buddy_name_input.setObjectName("buddyNameInput")
        self.buddy_name_input.setText(DEFAULT_BUDDY_DISPLAY_NAME)
        self.buddy_name_input.setPlaceholderText(DEFAULT_BUDDY_DISPLAY_NAME)
        self.buddy_name_input.setAccessibleName("Buddy display name")
        self.buddy_name_input.setMaxLength(USER_NAME_MAX_LENGTH * 2)
        self.hint_label.setBuddy(self.buddy_name_input)

        self.error_label = QLabel("", self)
        self.error_label.setObjectName("buddyNameError")
        self.error_label.setProperty("role", "error")
        self.error_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.error_label.setWordWrap(True)
        self.error_label.setVisible(False)

        self.buddy_name_input.textChanged.connect(lambda _text: self.clear_error())
        self.buddy_name_input.returnPressed.connect(self.submit_requested.emit)

        layout.addWidget(self.heading_label)
        layout.addWidget(self.hint_label)
        layout.addWidget(self.buddy_name_input)
        layout.addWidget(self.error_label)

    def set_value(self, value: str) -> None:
        """Populate buddy display name cleanly."""
        self.buddy_name_input.setText(value or DEFAULT_BUDDY_DISPLAY_NAME)
        self.clear_error()

    def value(self) -> str:
        """Return raw buddy display name text."""
        return self.buddy_name_input.text()

    def show_error(self, message: str) -> None:
        """Show inline validation feedback."""
        self.error_label.setText(message)
        self.error_label.setVisible(True)

    def clear_error(self) -> None:
        """Clear validation error label."""
        if self.error_label.isVisible():
            self.error_label.clear()
            self.error_label.setVisible(False)


class PreferencesScreen(QWidget):
    """Screen 5 — Minimal Phase 04 companion preferences."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("preferencesScreen")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 4, 12, 4)
        layout.setSpacing(8)

        self.heading_label = QLabel("A few quick preferences", self)
        self.heading_label.setObjectName("preferencesHeading")
        self.heading_label.setProperty("role", "heading")
        self.heading_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.start_with_windows_cb = QCheckBox("Start with Windows", self)
        self.start_with_windows_cb.setObjectName("startWithWindowsCheckbox")
        self.start_with_windows_cb.setChecked(False)

        start_hint = QLabel(
            "Saves your preference now — you can change this anytime, and OS startup integration arrives in a later phase.",
            self,
        )
        start_hint.setProperty("role", "mutedSmall")
        start_hint.setWordWrap(True)
        start_hint.setContentsMargins(24, 0, 0, 2)

        self.always_on_top_cb = QCheckBox("Keep buddy above other windows", self)
        self.always_on_top_cb.setObjectName("alwaysOnTopCheckbox")
        self.always_on_top_cb.setChecked(True)

        aot_hint = QLabel(
            "Keeps your companion visible gently on top of everyday apps.",
            self,
        )
        aot_hint.setProperty("role", "mutedSmall")
        aot_hint.setWordWrap(True)
        aot_hint.setContentsMargins(24, 0, 0, 2)

        interaction_label = QLabel("Companion interaction style:", self)
        interaction_label.setProperty("role", "sectionLabel")

        self.interaction_group = QButtonGroup(self)
        self.radio_buttons: dict[str, QRadioButton] = {}
        options = [
            ("quiet", "Quiet — calm && minimal reactions"),
            ("balanced", "Balanced — friendly occasional reactions (Default)"),
            ("very_interactive", "Very Interactive — playful && expressive"),
        ]

        layout.addWidget(self.heading_label)
        layout.addWidget(self.start_with_windows_cb)
        layout.addWidget(start_hint)
        layout.addWidget(self.always_on_top_cb)
        layout.addWidget(aot_hint)
        layout.addWidget(interaction_label)

        for key, text in options:
            rb = QRadioButton(text, self)
            rb.setObjectName(f"interaction_{key}")
            if key == "balanced":
                rb.setChecked(True)
            self.interaction_group.addButton(rb)
            self.radio_buttons[key] = rb
            layout.addWidget(rb)

        self.seasonal_appearance_cb = QCheckBox(
            "Seasonal Appearance (Enable optional Christmas mode)",
            self,
        )
        self.seasonal_appearance_cb.setObjectName("onboardingSeasonalCheckbox")
        self.seasonal_appearance_cb.setChecked(False)
        seasonal_hint = QLabel(
            "OFF by default — you can toggle festive outfits anytime in Character Library or Settings.",
            self,
        )
        seasonal_hint.setProperty("role", "mutedSmall")
        seasonal_hint.setWordWrap(True)
        seasonal_hint.setContentsMargins(24, 0, 0, 2)
        layout.addWidget(self.seasonal_appearance_cb)
        layout.addWidget(seasonal_hint)

    def load_from_profile(self, profile: OnboardingProfile) -> None:
        """Populate controls from draft profile."""
        self.start_with_windows_cb.setChecked(profile.start_with_windows)
        self.always_on_top_cb.setChecked(profile.always_on_top)
        target = self.radio_buttons.get(profile.interaction_preference, self.radio_buttons["balanced"])
        target.setChecked(True)
        self.seasonal_appearance_cb.setChecked(bool(profile.seasonal_appearance_enabled))

    def selected_interaction_preference(self) -> str:
        """Return the currently selected interaction preference key."""
        for key, rb in self.radio_buttons.items():
            if rb.isChecked():
                return key
        return "balanced"


class MeetBuddyScreen(QWidget):
    """Screen 6 — Personalized celebration greeting before launching BuddyWindow."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("meetBuddyScreen")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(10)

        self.heading_label = QLabel("Yay! It's official!", self)
        self.heading_label.setObjectName("meetHeading")
        self.heading_label.setProperty("role", "heading")
        self.heading_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.heading_label.setWordWrap(True)

        self.body_label = QLabel("", self)
        self.body_label.setObjectName("meetBody")
        self.body_label.setProperty("role", "subtitle")
        self.body_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.body_label.setWordWrap(True)

        self.summary_label = QLabel("", self)
        self.summary_label.setObjectName("meetSummary")
        self.summary_label.setProperty("role", "mutedSmall")
        self.summary_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.summary_label.setWordWrap(True)

        layout.addWidget(self.heading_label)
        layout.addWidget(self.body_label)
        layout.addWidget(self.summary_label)

    def update_greeting(self, profile: OnboardingProfile) -> None:
        """Render personalized final greeting using the user's and buddy's chosen names."""
        user_display = profile.user_name or "friend"
        buddy_display = profile.character_display_name or DEFAULT_BUDDY_DISPLAY_NAME
        pref_labels = {
            "quiet": "Quiet",
            "balanced": "Balanced",
            "very_interactive": "Very Interactive",
        }
        pref_text = pref_labels.get(profile.interaction_preference, "Balanced")
        aot_text = "Always on top" if profile.always_on_top else "Normal window layer"
        seasonal_text = "Christmas mode ON" if profile.seasonal_appearance_enabled else "Classic appearance"

        self.heading_label.setText(f"Yay! It's official, {user_display}!")
        self.body_label.setText(
            f"I'm {buddy_display}, your new little desktop companion!\n"
            "Let's spend some time together!"
        )
        self.summary_label.setText(f"{pref_text} mode  •  {aot_text}  •  {seasonal_text}")
