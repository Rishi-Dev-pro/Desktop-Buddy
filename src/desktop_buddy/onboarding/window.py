"""Friendly, centered 6-screen onboarding window reusing the Mochi animation engine."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from desktop_buddy.animation.animation_state import AnimationState
from desktop_buddy.core.constants import APP_NAME
from desktop_buddy.onboarding.controller import OnboardingController, OnboardingStep
from desktop_buddy.onboarding.profile import OnboardingValidationError
from desktop_buddy.onboarding.screens import (
    ChooseBuddyScreen,
    MeetBuddyScreen,
    NameBuddyScreen,
    PreferencesScreen,
    UserNameScreen,
    WelcomeScreen,
)
from desktop_buddy.ui.buddy_surface import BuddySurface
from desktop_buddy.ui.positioning import get_qt_screen_bounds
from desktop_buddy.ui.theme import (
    FONT_STACK,
    FrostHairlineDivider,
    SnowfallOverlay,
    WinterFrame,
    WinterPalette,
    winter_controls_qss,
    winter_scrollbar_qss,
)

if TYPE_CHECKING:
    from desktop_buddy.animation.animation_controller import AnimationController

_P = WinterPalette
_ONBOARDING_STYLESHEET = f"""
QWidget#onboardingWindow {{
    background-color: {_P.MIDNIGHT_NAVY};
    color: {_P.SNOW_WHITE};
    font-family: {FONT_STACK};
}}
QFrame#onboardingCard {{
    background-color: {_P.DEEP_WINTER_BLUE};
    border: 1.5px solid {_P.BORDER_BRIGHT};
    border-radius: 18px;
}}
QFrame#onboardingPreviewStage {{
    background-color: {_P.MIDNIGHT_NAVY};
    border: 1.5px solid {_P.BORDER_BRIGHT};
    border-radius: 68px;
}}
QLabel[role="stepText"] {{
    color: {_P.WARM_GOLD};
    font-size: 12px;
    font-weight: 700;
    background: transparent;
}}
QLabel[role="heading"] {{
    color: {_P.SNOW_WHITE};
    font-size: 19px;
    font-weight: 700;
    background: transparent;
}}
QLabel[role="subtitle"] {{
    color: {_P.FROSTED_BLUE};
    font-size: 14px;
    background: transparent;
}}
QLabel[role="muted"] {{
    color: {_P.MUTED_STARLIGHT};
    font-size: 13px;
    background: transparent;
}}
QLabel[role="mutedSmall"] {{
    color: {_P.MUTED_STARLIGHT};
    font-size: 11px;
    background: transparent;
}}
QLabel[role="sectionLabel"] {{
    color: {_P.ICY_CYAN};
    font-size: 13px;
    font-weight: 600;
    margin-top: 4px;
    background: transparent;
}}
QLabel[role="error"] {{
    color: {_P.ERR_FG};
    font-size: 12px;
    font-weight: 600;
    background: transparent;
}}
QLineEdit {{
    background-color: {_P.FROST_INPUT};
    border: 1.5px solid {_P.BORDER_FROST};
    border-radius: 10px;
    padding: 8px 12px;
    font-size: 14px;
    color: {_P.SNOW_WHITE};
}}
QLineEdit:focus {{
    border-color: {_P.ICY_CYAN};
    background-color: {_P.MIDNIGHT_NAVY};
}}
QPushButton[role="primary"] {{
    background-color: {_P.PRIMARY_BG};
    color: {_P.SNOW_WHITE};
    border: 1px solid {_P.PRIMARY_BORDER};
    border-radius: 10px;
    padding: 9px 22px;
    font-size: 13px;
    font-weight: 600;
}}
QPushButton[role="primary"]:hover {{
    background-color: {_P.PRIMARY_HOVER};
}}
QPushButton[role="primary"]:focus {{
    border: 2px solid {_P.ICY_CYAN};
}}
QPushButton[role="secondary"] {{
    background-color: {_P.FROST_ELEVATED};
    color: {_P.FROSTED_BLUE};
    border: 1px solid {_P.BORDER_FROST};
    border-radius: 10px;
    padding: 9px 18px;
    font-size: 13px;
    font-weight: 600;
}}
QPushButton[role="secondary"]:hover {{
    background-color: {_P.FROST_HOVER};
    color: {_P.SNOW_WHITE};
    border-color: {_P.BORDER_BRIGHT};
}}
QPushButton[role="characterCard"] {{
    background-color: {_P.FROST_ELEVATED};
    border: 1.5px solid {_P.BORDER_FROST};
    border-radius: 14px;
    text-align: center;
}}
QPushButton[role="characterCard"]:hover {{
    background-color: {_P.FROST_HOVER};
    border-color: {_P.BORDER_BRIGHT};
}}
QPushButton[role="characterCard"]:checked {{
    background-color: {_P.FROST_SELECTED};
    border-color: {_P.ICY_CYAN};
}}
QLabel[role="cardTitle"] {{
    color: {_P.SNOW_WHITE};
    font-size: 13px;
    font-weight: 700;
    background-color: transparent;
}}
QPushButton[role="characterCard"] QLabel {{
    background-color: transparent;
}}
QPushButton[role="characterCard"]:checked QLabel[role="cardTitle"] {{
    color: {_P.ICY_CYAN};
}}
QFrame[role="comingSoonCard"] {{
    background-color: {_P.MIDNIGHT_NAVY};
    border: 1px dashed {_P.BORDER_FROST};
    border-radius: 14px;
}}
""" + winter_controls_qss(indicator_size=14, font_size=13) + winter_scrollbar_qss()


class OnboardingWindow(QWidget):
    """6-screen onboarding window sharing the app's single AnimationController."""

    onboarding_finished = Signal(dict)
    onboarding_canceled = Signal()

    def __init__(
        self,
        controller: OnboardingController,
        *,
        animation_controller: AnimationController | None = None,
        enable_transitions: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._controller = controller
        self._animation_controller = animation_controller
        self._enable_transitions = bool(enable_transitions)
        self._finished_cleanly = False
        self._preview_connected = False
        self._initial_preview_character_id: str | None = (
            animation_controller.manifest.character_id
            if animation_controller is not None and animation_controller.manifest is not None
            else None
        )
        self._initial_seasonal_enabled: bool = (
            animation_controller.seasonal_state.enabled
            if animation_controller is not None
            else False
        )
        self._fade_animation: QPropertyAnimation | None = None

        self.setObjectName("onboardingWindow")
        self.setWindowTitle(f"{APP_NAME} — Welcome")
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, True)
        self.setMinimumSize(520, 620)
        self.resize(560, 660)
        self.setStyleSheet(_ONBOARDING_STYLESHEET)

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(20, 18, 20, 18)
        root_layout.setSpacing(12)

        # Header row: step counter + subtle 6-dot progress bar
        header_row = QHBoxLayout()
        self.step_label = QLabel("", self)
        self.step_label.setObjectName("stepIndicator")
        self.step_label.setProperty("role", "stepText")
        header_row.addWidget(self.step_label)
        header_row.addStretch(1)

        self._step_dots: list[QLabel] = []
        for idx in range(OnboardingController.TOTAL_STEPS):
            dot = QLabel(self)
            dot.setFixedSize(10, 10)
            dot.setObjectName(f"stepDot_{idx}")
            self._step_dots.append(dot)
            header_row.addWidget(dot)
        root_layout.addLayout(header_row)

        # Card container hosting live companion preview + current onboarding screen
        self.card = WinterFrame(self, show_motif=True)
        self.card.setObjectName("onboardingCard")
        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(22, 18, 22, 18)
        card_layout.setSpacing(10)

        # Reuses BuddySurface + single AnimationController without duplicating renderers
        preview_stage = QFrame(self.card)
        preview_stage.setObjectName("onboardingPreviewStage")
        preview_stage.setFixedSize(136, 136)
        pstage_layout = QVBoxLayout(preview_stage)
        pstage_layout.setContentsMargins(6, 6, 6, 6)
        pstage_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_surface = BuddySurface(preview_stage)
        self.preview_surface.setFixedSize(124, 124)
        self.preview_surface.setObjectName("onboardingPreviewSurface")
        pstage_layout.addWidget(self.preview_surface)

        preview_row = QHBoxLayout()
        preview_row.addStretch(1)
        preview_row.addWidget(preview_stage)
        preview_row.addStretch(1)
        card_layout.addLayout(preview_row)
        card_layout.addWidget(FrostHairlineDivider(self.card))

        self._snowfall = SnowfallOverlay(self.card, animations_enabled=self._enable_transitions)
        self._snowfall.setGeometry(self.card.rect())

        self.stack = QStackedWidget(self.card)
        self.stack.setObjectName("onboardingStack")
        self._opacity_effect = QGraphicsOpacityEffect(self.stack)
        self._opacity_effect.setOpacity(1.0)
        self.stack.setGraphicsEffect(self._opacity_effect)

        self.welcome_screen = WelcomeScreen(self.stack)
        self.user_name_screen = UserNameScreen(self.stack)
        self.choose_buddy_screen = ChooseBuddyScreen(
            self._controller.available_characters(),
            self.stack,
        )
        self.name_buddy_screen = NameBuddyScreen(self.stack)
        self.preferences_screen = PreferencesScreen(self.stack)
        self.meet_buddy_screen = MeetBuddyScreen(self.stack)

        for screen in (
            self.welcome_screen,
            self.user_name_screen,
            self.choose_buddy_screen,
            self.name_buddy_screen,
            self.preferences_screen,
            self.meet_buddy_screen,
        ):
            self.stack.addWidget(screen)

        card_layout.addWidget(self.stack, 1)
        root_layout.addWidget(self.card, 1)

        # Footer navigation
        footer_row = QHBoxLayout()
        self.back_button = QPushButton("Back", self)
        self.back_button.setObjectName("backButton")
        self.back_button.setProperty("role", "secondary")
        self.back_button.setAccessibleName("Back to previous onboarding step")

        self.skip_button = QPushButton("Skip", self)
        self.skip_button.setObjectName("skipButton")
        self.skip_button.setProperty("role", "secondary")
        self.skip_button.setAccessibleName("Skip onboarding and keep default companion")

        self.next_button = QPushButton("Continue", self)
        self.next_button.setObjectName("nextButton")
        self.next_button.setProperty("role", "primary")
        self.next_button.setDefault(True)

        footer_row.addWidget(self.back_button)
        footer_row.addWidget(self.skip_button)
        footer_row.addStretch(1)
        footer_row.addWidget(self.next_button)
        root_layout.addLayout(footer_row)

        self.back_button.clicked.connect(self.handle_back)
        self.skip_button.clicked.connect(self.handle_skip)
        self.next_button.clicked.connect(self.handle_next)
        self.choose_buddy_screen.selection_changed.connect(self._on_character_selection_changed)
        self.preferences_screen.seasonal_appearance_cb.toggled.connect(self._on_seasonal_toggled)
        self.user_name_screen.submit_requested.connect(self.handle_next)
        self.name_buddy_screen.submit_requested.connect(self.handle_next)

        self._bind_preview_controller()
        self._sync_fields_from_profile()
        self._sync_ui_to_step(animate=False)
        self.center_on_primary_screen()

    @property
    def controller(self) -> OnboardingController:
        """Return the underlying OnboardingController."""
        return self._controller

    def center_on_primary_screen(self) -> None:
        """Center the onboarding window cleanly within the primary screen work area."""
        screens = get_qt_screen_bounds()
        if not screens:
            return
        primary = next((s for s in screens if s.is_primary), screens[0])
        avail = primary.available_geometry
        x = avail.x() + max(0, (avail.width() - self.width()) // 2)
        y = avail.y() + max(0, (avail.height() - self.height()) // 2)
        self.move(x, y)

    def _bind_preview_controller(self) -> None:
        if self._animation_controller is None:
            return
        if not self._preview_connected:
            self._animation_controller.frame_ready.connect(self.preview_surface.set_frame)
            self._animation_controller.rig_bundle_changed.connect(self.preview_surface.set_rig_bundle)
            self._animation_controller.pose_ready.connect(self.preview_surface.set_rig_pose)
            self._animation_controller.seasonal_effect_changed.connect(
                self.preview_surface.set_seasonal_effect_config
            )
            self._preview_connected = True
        active_cid = (
            self._animation_controller.manifest.character_id
            if self._animation_controller.manifest is not None
            else None
        )
        if active_cid != self._controller.profile.character_id:
            target_manifest = self._controller.character_registry.load_manifest(
                self._controller.profile.character_id
            )
            if target_manifest is not None:
                self._animation_controller.switch_character(target_manifest)
                active_cid = target_manifest.character_id
        self.preview_surface.set_rig_bundle(self._animation_controller.active_rig_bundle())
        self.preview_surface.set_rig_pose(self._animation_controller.active_rig_pose())
        current_pm = self._animation_controller.current_pixmap()
        self.preview_surface.set_frame(current_pm)
        if current_pm is not None and active_cid == self._controller.profile.character_id:
            opt = next(
                (
                    item
                    for item in self._controller.available_characters()
                    if item.character_id == active_cid
                ),
                None,
            )
            if opt is not None and not opt.preview_path:
                self.choose_buddy_screen.set_character_thumbnail(active_cid, current_pm)

    def _on_seasonal_toggled(self, enabled: bool) -> None:
        self._controller.profile.seasonal_appearance_enabled = bool(enabled)
        if self._animation_controller is not None:
            self._animation_controller.configure_seasonal(
                enabled=bool(enabled),
                theme_id="christmas" if enabled else "none",
                snowfall_enabled=False,
                smooth=True,
            )

    def _on_character_selection_changed(self, character_id: str) -> None:
        options = {opt.character_id: opt for opt in self._controller.available_characters()}
        default_names = {opt.display_name for opt in options.values()}
        chosen = options.get(character_id)
        if chosen is not None:
            current_name = self.name_buddy_screen.value().strip()
            if not current_name or current_name in default_names:
                self.name_buddy_screen.set_value(chosen.display_name)
                self._controller.profile.character_display_name = chosen.display_name
        if self._animation_controller is not None:
            manifest = self._controller.character_registry.load_manifest(character_id)
            if manifest is not None:
                self._animation_controller.switch_character(manifest)

    def _unbind_preview_controller(self) -> None:
        if not self._preview_connected or self._animation_controller is None:
            return
        self._preview_connected = False
        for sig, slot in (
            (self._animation_controller.frame_ready, self.preview_surface.set_frame),
            (self._animation_controller.rig_bundle_changed, self.preview_surface.set_rig_bundle),
            (self._animation_controller.pose_ready, self.preview_surface.set_rig_pose),
            (
                self._animation_controller.seasonal_effect_changed,
                self.preview_surface.set_seasonal_effect_config,
            ),
        ):
            try:
                sig.disconnect(slot)
            except (RuntimeError, TypeError):
                pass

    def _sync_fields_from_profile(self) -> None:
        profile = self._controller.profile
        self.user_name_screen.set_value(profile.user_name)
        self.choose_buddy_screen.set_selected_id(profile.character_id)
        self.name_buddy_screen.set_value(profile.character_display_name)
        self.preferences_screen.load_from_profile(profile)
        self.meet_buddy_screen.update_greeting(profile)

    def _sync_ui_to_step(self, *, animate: bool = True) -> None:
        step = self._controller.current_step
        self.stack.setCurrentIndex(int(step))
        self.step_label.setText(f"Step {int(step) + 1} of {OnboardingController.TOTAL_STEPS}")

        for idx, dot in enumerate(self._step_dots):
            if idx < int(step):
                dot.setStyleSheet(f"background-color: {WinterPalette.WARM_GOLD}; border-radius: 5px;")
            elif idx == int(step):
                dot.setStyleSheet(f"background-color: {WinterPalette.ICY_CYAN}; border-radius: 5px;")
            else:
                dot.setStyleSheet(f"background-color: {WinterPalette.BORDER_FROST}; border-radius: 5px;")

        self.back_button.setVisible(self._controller.can_go_back())
        self.back_button.setEnabled(self._controller.can_go_back())

        if step == OnboardingStep.MEET_BUDDY:
            self.meet_buddy_screen.update_greeting(self._controller.profile)
            self.next_button.setText("Finish")
            self.next_button.setAccessibleName("Finish onboarding and launch Desktop Buddy")
            if self._animation_controller is not None:
                self._animation_controller.request_state(AnimationState.HAPPY, force=True)
        else:
            self.next_button.setText("Continue")
            self.next_button.setAccessibleName("Continue to next onboarding step")
            if self._animation_controller is not None:
                self._animation_controller.request_state(AnimationState.IDLE)

        if step == OnboardingStep.USER_NAME:
            self.user_name_screen.name_input.setFocus()
        elif step == OnboardingStep.NAME_BUDDY:
            self.name_buddy_screen.buddy_name_input.setFocus()

        if animate and self._enable_transitions:
            self._run_fade_transition()

    def _run_fade_transition(self) -> None:
        if self._fade_animation is not None:
            self._fade_animation.stop()
        self._opacity_effect.setOpacity(0.25)
        anim = QPropertyAnimation(self._opacity_effect, b"opacity", self)
        anim.setDuration(150)
        anim.setStartValue(0.25)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_animation = anim
        anim.start()

    def handle_back(self) -> None:
        """Return to the previous onboarding screen while retaining entered data."""
        if not self._controller.can_go_back():
            return
        self._controller.go_back()
        self._sync_ui_to_step(animate=True)

    def handle_next(self) -> None:
        """Validate current screen input and advance or finish onboarding."""
        step = self._controller.current_step
        if step == OnboardingStep.WELCOME:
            self._controller.advance_from_welcome()
            self._sync_ui_to_step(animate=True)
            return

        if step == OnboardingStep.USER_NAME:
            try:
                self._controller.submit_user_name(self.user_name_screen.value())
            except OnboardingValidationError as exc:
                self.user_name_screen.show_error(str(exc))
                self.user_name_screen.name_input.setFocus()
                return
            self.user_name_screen.set_value(self._controller.profile.user_name)
            self._sync_ui_to_step(animate=True)
            return

        if step == OnboardingStep.CHOOSE_BUDDY:
            picked_id = self.choose_buddy_screen.selected_id()
            if (
                self._animation_controller is not None
                and self._animation_controller.manifest is not None
                and self._animation_controller.manifest.character_id != picked_id
            ):
                self._on_character_selection_changed(picked_id)
            self._controller.select_character(picked_id)
            self._sync_ui_to_step(animate=True)
            return

        if step == OnboardingStep.NAME_BUDDY:
            try:
                self._controller.submit_buddy_name(self.name_buddy_screen.value())
            except OnboardingValidationError as exc:
                self.name_buddy_screen.show_error(str(exc))
                self.name_buddy_screen.buddy_name_input.setFocus()
                return
            self.name_buddy_screen.set_value(self._controller.profile.character_display_name)
            self._sync_ui_to_step(animate=True)
            return

        if step == OnboardingStep.PREFERENCES:
            self._controller.submit_preferences(
                start_with_windows=self.preferences_screen.start_with_windows_cb.isChecked(),
                always_on_top=self.preferences_screen.always_on_top_cb.isChecked(),
                interaction_preference=self.preferences_screen.selected_interaction_preference(),
                seasonal_appearance_enabled=self.preferences_screen.seasonal_appearance_cb.isChecked(),
            )
            self._sync_ui_to_step(animate=True)
            return

        if step == OnboardingStep.MEET_BUDDY:
            persisted: dict[str, Any] = self._controller.complete_onboarding()
            self._finished_cleanly = True
            self._unbind_preview_controller()
            self.onboarding_finished.emit(persisted)
            self.close()

    def handle_skip(self) -> None:
        """Skip onboarding and retain default companion and seasonal settings."""
        persisted = self._controller.skip_onboarding()
        if self._animation_controller is not None:
            default_manifest = self._controller.character_registry.load_manifest(
                persisted["character_id"],
                allow_fallback_to_default=True,
            )
            if default_manifest is not None:
                self._animation_controller.switch_character(default_manifest)
            self._animation_controller.configure_seasonal(
                enabled=False,
                theme_id="none",
                snowfall_enabled=False,
                smooth=False,
            )
        self._finished_cleanly = True
        self._unbind_preview_controller()
        self.onboarding_finished.emit(persisted)
        self.close()

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        self._snowfall.setGeometry(self.card.rect())
        self._snowfall.set_animations_enabled(self._enable_transitions)

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._snowfall.setGeometry(self.card.rect())

    def hideEvent(self, event) -> None:  # type: ignore[override]
        self._snowfall.set_animations_enabled(False)
        super().hideEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        """Ensure signal disconnection and emit cancellation if closed before Finish."""
        self._snowfall.set_animations_enabled(False)
        if self._fade_animation is not None:
            self._fade_animation.stop()
        self._unbind_preview_controller()
        if not self._finished_cleanly:
            if self._animation_controller is not None and self._initial_preview_character_id:
                orig = self._controller.character_registry.load_manifest(
                    self._initial_preview_character_id
                )
                if orig is not None:
                    self._animation_controller.switch_character(orig)
                self._animation_controller.configure_seasonal(
                    enabled=self._initial_seasonal_enabled,
                    theme_id="christmas" if self._initial_seasonal_enabled else "none",
                    smooth=False,
                )
            self.onboarding_canceled.emit()
        super().closeEvent(event)
