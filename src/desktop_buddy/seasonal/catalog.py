"""Data-driven Christmas appearance, attachment, and animation definitions for all 13 companions."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from desktop_buddy.characters.catalog import normalize_character_id

SUPPORTED_SEASONAL_THEMES: tuple[str, ...] = ("christmas",)


@dataclass(frozen=True)
class SeasonalThemeDefinition:
    """Extensible registry descriptor for a supported desktop theme."""

    theme_id: str
    display_name: str
    default_effect_preset: str
    supports_snowfall: bool = True


SEASONAL_THEME_REGISTRY: dict[str, SeasonalThemeDefinition] = {
    "christmas": SeasonalThemeDefinition(
        theme_id="christmas",
        display_name="Christmas & Winter",
        default_effect_preset="gentle_snow",
        supports_snowfall=True,
    ),
}


@dataclass(frozen=True)
class SeasonalAttachmentDefault:
    """Data-driven character-specific accessory placement template."""

    attachment_id: str
    slot_kind: str  # "head" | "body" | "front" | "back"
    parent: str
    z: int
    pivot: tuple[float, float]
    offset: tuple[float, float]
    rotation: float
    scale: tuple[float, float]
    swing_lag: float
    replaces_slots: tuple[str, ...] = ()
    style_note: str = ""
    asset_relpath: str = ""


@dataclass(frozen=True)
class SeasonalAnimationVariation:
    """Non-destructive seasonal animation overlay merged onto permanent character clips."""

    preset_bias: str
    idle_amplitude_scale: float = 1.0
    bounce_scale_factor: float = 1.0
    breath_period_scale: float = 1.0
    clip_track_deltas: Mapping[str, Mapping[str, Mapping[str, tuple[float, ...]]]] = field(
        default_factory=dict
    )
    reaction_state: str = "happy"


@dataclass(frozen=True)
class CharacterSeasonalProfile:
    """Complete data-driven seasonal configuration for a single companion."""

    character_id: str
    theme_id: str
    accessory_style: str
    head_accessory: SeasonalAttachmentDefault
    body_accessory_note: str
    accent_colors: tuple[str, str]
    animation_variation: SeasonalAnimationVariation
    effect_preset: str = "gentle_snow"
    effect_intensity: float = 1.0
    prototype_assets_ready: bool = False
    production_assets_ready: bool = False
    notes: str = ""


_CHR_PROFILES: tuple[CharacterSeasonalProfile, ...] = (
    CharacterSeasonalProfile(
        character_id="snowman",
        theme_id="christmas",
        accessory_style="red_santa_hat_and_scarf",
        head_accessory=SeasonalAttachmentDefault(
            attachment_id="santa_hat",
            slot_kind="head",
            parent="head",
            z=120,
            pivot=(128.0, 72.0),
            offset=(2.0, -4.0),
            rotation=-6.0,
            scale=(1.0, 1.0),
            swing_lag=0.35,
            replaces_slots=("head_decoration",),
            style_note="Red plush Santa hat replacing blue winter earmuffs",
            asset_relpath="seasonal/christmas/santa_hat.png",
        ),
        body_accessory_note="Crisp red-and-white Christmas scarf accent around neck",
        accent_colors=("#EF4444", "#F8FAFC"),
        animation_variation=SeasonalAnimationVariation(
            preset_bias="cheerful_snow_bounce",
            idle_amplitude_scale=1.12,
            bounce_scale_factor=1.18,
            breath_period_scale=0.92,
            clip_track_deltas={
                "happy": {"head": {"rot": (0.0, 8.0, -7.0, 4.0, 0.0)}},
                "curious": {"head": {"rot": (0.0, -12.0, -10.0, 0.0)}},
            },
            reaction_state="excited",
        ),
        effect_preset="gentle_snow",
        effect_intensity=1.05,
        prototype_assets_ready=True,
        notes="Phase 04 prototype Santa hat art present under assets/prototypes/snowman.",
    ),
    CharacterSeasonalProfile(
        character_id="minecraft_steve",
        theme_id="christmas",
        accessory_style="voxel_santa_hat",
        head_accessory=SeasonalAttachmentDefault(
            attachment_id="santa_hat",
            slot_kind="head",
            parent="head",
            z=120,
            pivot=(128.0, 76.0),
            offset=(0.0, -10.0),
            rotation=0.0,
            scale=(1.04, 0.92),
            swing_lag=0.10,
            style_note="Square voxel-profile Santa cap preserving cube head silhouette",
            asset_relpath="seasonal/christmas/voxel_santa_hat.png",
        ),
        body_accessory_note="Pixel-trimmed winter cuff accent over cyan tunic",
        accent_colors=("#DC2626", "#38BDF8"),
        animation_variation=SeasonalAnimationVariation(
            preset_bias="blocky_festive_nod",
            idle_amplitude_scale=1.0,
            bounce_scale_factor=1.05,
            clip_track_deltas={
                "nodding": {"head": {"ty": (0.0, 4.5, 0.0, 4.5, 0.0)}},
            },
            reaction_state="nodding",
        ),
        effect_preset="gentle_snow",
        effect_intensity=0.95,
        notes="Production voxel hat art scheduled for Phase 06.",
    ),
    CharacterSeasonalProfile(
        character_id="shinobu",
        theme_id="christmas",
        accessory_style="angled_butterfly_santa_hat",
        head_accessory=SeasonalAttachmentDefault(
            attachment_id="santa_hat",
            slot_kind="head",
            parent="head",
            z=120,
            pivot=(124.0, 68.0),
            offset=(-6.0, 5.0),
            rotation=-10.0,
            scale=(0.94, 0.94),
            swing_lag=0.22,
            style_note="Delicate angled Santa cap resting beside butterfly kanzashi",
            asset_relpath="seasonal/christmas/santa_hat.png",
        ),
        body_accessory_note="Subtle violet-silver winter trim preserving butterfly haori motif",
        accent_colors=("#8B5CF6", "#E2E8F0"),
        animation_variation=SeasonalAnimationVariation(
            preset_bias="elegant_winter_poise",
            idle_amplitude_scale=0.95,
            bounce_scale_factor=0.92,
            breath_period_scale=1.05,
            clip_track_deltas={
                "head_tilt": {"head": {"rot": (0.0, 10.0, 10.0, 0.0)}},
            },
            reaction_state="head_tilt",
        ),
        effect_preset="floating_snowflakes",
        effect_intensity=0.80,
        prototype_assets_ready=True,
        notes="Phase 04 prototype angled Santa hat present under assets/prototypes/shinobu.",
    ),
    CharacterSeasonalProfile(
        character_id="mitsuri",
        theme_id="christmas",
        accessory_style="sakura_festive_hair_bows",
        head_accessory=SeasonalAttachmentDefault(
            attachment_id="festive_bow",
            slot_kind="head",
            parent="head",
            z=118,
            pivot=(134.0, 74.0),
            offset=(8.0, -8.0),
            rotation=12.0,
            scale=(0.92, 0.92),
            swing_lag=0.30,
            style_note="Sakura-pink & crimson twin holiday ribbons framing her braids",
            asset_relpath="seasonal/christmas/festive_bow.png",
        ),
        body_accessory_note="Heart-clasp holiday capelet accent",
        accent_colors=("#F472B6", "#EF4444"),
        animation_variation=SeasonalAnimationVariation(
            preset_bias="energetic_festive_cheer",
            idle_amplitude_scale=1.15,
            bounce_scale_factor=1.15,
            clip_track_deltas={
                "waving": {"arm_right": {"rot": (0.0, -40.0, -18.0, -38.0, 0.0)}},
            },
            reaction_state="excited",
        ),
        effect_preset="festive_sparkle",
        effect_intensity=1.10,
        notes="Production bow artwork scheduled for Phase 06.",
    ),
    CharacterSeasonalProfile(
        character_id="obanai",
        theme_id="christmas",
        accessory_style="understated_dark_winter_cap",
        head_accessory=SeasonalAttachmentDefault(
            attachment_id="winter_cap",
            slot_kind="head",
            parent="head",
            z=118,
            pivot=(126.0, 70.0),
            offset=(-2.0, -7.0),
            rotation=-4.0,
            scale=(0.90, 0.90),
            swing_lag=0.14,
            style_note="Reserved dark-crimson cap fitted cleanly without obscuring hair silhouette",
            asset_relpath="seasonal/christmas/winter_cap.png",
        ),
        body_accessory_note="Understated charcoal-and-crimson scarf tail compatible with shoulder snake",
        accent_colors=("#991B1B", "#CBD5E1"),
        animation_variation=SeasonalAnimationVariation(
            preset_bias="restrained_seasonal_nod",
            idle_amplitude_scale=0.85,
            bounce_scale_factor=0.80,
            reaction_state="calm",
        ),
        effect_preset="festive_glimmer",
        effect_intensity=0.65,
        notes="Production accessory art scheduled for Phase 06.",
    ),
    CharacterSeasonalProfile(
        character_id="giyu",
        theme_id="christmas",
        accessory_style="frost_blue_winter_pin",
        head_accessory=SeasonalAttachmentDefault(
            attachment_id="winter_pin",
            slot_kind="head",
            parent="head",
            z=116,
            pivot=(132.0, 72.0),
            offset=(4.0, -6.0),
            rotation=4.0,
            scale=(0.88, 0.88),
            swing_lag=0.12,
            style_note="Simple ice-blue snowflake clasp keeping dark hair silhouette clean",
            asset_relpath="seasonal/christmas/winter_pin.png",
        ),
        body_accessory_note="Subtle frost-white winter lapel fold matching mismatched haori",
        accent_colors=("#3B82F6", "#F1F5F9"),
        animation_variation=SeasonalAnimationVariation(
            preset_bias="quiet_acknowledgement",
            idle_amplitude_scale=0.80,
            bounce_scale_factor=0.75,
            breath_period_scale=1.10,
            reaction_state="nodding",
        ),
        effect_preset="floating_snowflakes",
        effect_intensity=0.70,
        notes="Production winter pin art scheduled for Phase 06.",
    ),
    CharacterSeasonalProfile(
        character_id="tanjiro",
        theme_id="christmas",
        accessory_style="warm_festive_scarf_band",
        head_accessory=SeasonalAttachmentDefault(
            attachment_id="holly_clasp",
            slot_kind="head",
            parent="head",
            z=118,
            pivot=(118.0, 74.0),
            offset=(-10.0, 2.0),
            rotation=-5.0,
            scale=(0.88, 0.88),
            swing_lag=0.20,
            style_note="Small holly berry hair clip preserving forehead scar & hanafuda silhouette",
            asset_relpath="seasonal/christmas/holly_clasp.png",
        ),
        body_accessory_note="Warm deep-red festive scarf draped cleanly over checkered green-black haori",
        accent_colors=("#16A34A", "#DC2626"),
        animation_variation=SeasonalAnimationVariation(
            preset_bias="warm_cheerful_support",
            idle_amplitude_scale=1.05,
            bounce_scale_factor=1.05,
            reaction_state="happy",
        ),
        effect_preset="gentle_snow",
        effect_intensity=0.95,
        notes="Production scarf/clasp art scheduled for Phase 06.",
    ),
    CharacterSeasonalProfile(
        character_id="nezuko",
        theme_id="christmas",
        accessory_style="festive_kimono_ribbon",
        head_accessory=SeasonalAttachmentDefault(
            attachment_id="festive_ribbon",
            slot_kind="head",
            parent="head",
            z=118,
            pivot=(138.0, 72.0),
            offset=(12.0, -10.0),
            rotation=14.0,
            scale=(0.92, 0.92),
            swing_lag=0.28,
            style_note="Festive holly-accented side ribbon matching her pink kimono aesthetic",
            asset_relpath="seasonal/christmas/festive_ribbon.png",
        ),
        body_accessory_note="Cozy red-white pom trim on kimono sash",
        accent_colors=("#FB7185", "#16A34A"),
        animation_variation=SeasonalAnimationVariation(
            preset_bias="cozy_playful_tilt",
            idle_amplitude_scale=1.10,
            bounce_scale_factor=1.12,
            clip_track_deltas={
                "head_tilt": {"head": {"rot": (0.0, 14.0, 12.0, 0.0)}},
            },
            reaction_state="happy",
        ),
        effect_preset="festive_sparkle",
        effect_intensity=1.0,
        notes="Production ribbon art scheduled for Phase 06.",
    ),
    CharacterSeasonalProfile(
        character_id="yuki",
        theme_id="christmas",
        accessory_style="snow_fox_earmuff_cap",
        head_accessory=SeasonalAttachmentDefault(
            attachment_id="mini_winter_cap",
            slot_kind="head",
            parent="head",
            z=120,
            pivot=(128.0, 68.0),
            offset=(0.0, -4.0),
            rotation=-8.0,
            scale=(0.86, 0.86),
            swing_lag=0.32,
            style_note="Compact fur-trimmed winter cap nestled cleanly between fox ears",
            asset_relpath="seasonal/christmas/mini_winter_cap.png",
        ),
        body_accessory_note="Frosted ribbon bow at winter caplet clasp",
        accent_colors=("#BAE6FD", "#F8FAFC"),
        animation_variation=SeasonalAnimationVariation(
            preset_bias="curious_snow_watch",
            idle_amplitude_scale=1.08,
            bounce_scale_factor=1.04,
            clip_track_deltas={
                "curious": {"head": {"rot": (0.0, -13.0, -9.0, 0.0)}},
            },
            reaction_state="curious",
        ),
        effect_preset="gentle_snow",
        effect_intensity=1.0,
        notes="Production fox-cap art scheduled for Phase 06.",
    ),
    CharacterSeasonalProfile(
        character_id="ginger",
        theme_id="christmas",
        accessory_style="gingerbread_icing_beanie",
        head_accessory=SeasonalAttachmentDefault(
            attachment_id="icing_beanie",
            slot_kind="head",
            parent="head",
            z=120,
            pivot=(130.0, 70.0),
            offset=(2.0, -9.0),
            rotation=7.0,
            scale=(0.96, 0.96),
            swing_lag=0.36,
            style_note="Icing-piped peppermint beanie fitted over twin-bun silhouette",
            asset_relpath="seasonal/christmas/icing_beanie.png",
        ),
        body_accessory_note="Gumdrop button garland across festive apron trim",
        accent_colors=("#D97706", "#DC2626"),
        animation_variation=SeasonalAnimationVariation(
            preset_bias="sprightly_bakery_bounce",
            idle_amplitude_scale=1.20,
            bounce_scale_factor=1.22,
            breath_period_scale=0.88,
            reaction_state="hopping",
        ),
        effect_preset="festive_sparkle",
        effect_intensity=1.12,
        notes="Production gingerbread beanie art scheduled for Phase 06.",
    ),
    CharacterSeasonalProfile(
        character_id="peppermint",
        theme_id="christmas",
        accessory_style="candy_cane_fascinator",
        head_accessory=SeasonalAttachmentDefault(
            attachment_id="candy_fascinator",
            slot_kind="head",
            parent="head",
            z=120,
            pivot=(136.0, 70.0),
            offset=(10.0, -8.0),
            rotation=15.0,
            scale=(0.94, 0.94),
            swing_lag=0.34,
            style_note="Swirled mint-red candy-cane bow accessory tilted side-right",
            asset_relpath="seasonal/christmas/candy_fascinator.png",
        ),
        body_accessory_note="Mint-sparkle holiday sash complementing fairy wings",
        accent_colors=("#F43F5E", "#A7F3D0"),
        animation_variation=SeasonalAnimationVariation(
            preset_bias="bubbly_holiday_flutter",
            idle_amplitude_scale=1.18,
            bounce_scale_factor=1.16,
            reaction_state="excited",
        ),
        effect_preset="festive_sparkle",
        effect_intensity=1.08,
        notes="Production candy-cane art scheduled for Phase 06.",
    ),
    CharacterSeasonalProfile(
        character_id="lumi",
        theme_id="christmas",
        accessory_style="halostar_snow_veil",
        head_accessory=SeasonalAttachmentDefault(
            attachment_id="starlight_wreath",
            slot_kind="head",
            parent="head",
            z=116,
            pivot=(128.0, 62.0),
            offset=(0.0, -14.0),
            rotation=0.0,
            scale=(1.02, 1.02),
            swing_lag=0.18,
            style_note="Luminous snow-star wreath floating softly beneath halo contour",
            asset_relpath="seasonal/christmas/starlight_wreath.png",
        ),
        body_accessory_note="Lantern gold-and-ivory winter stole",
        accent_colors=("#E0F2FE", "#FDE68A"),
        animation_variation=SeasonalAnimationVariation(
            preset_bias="peaceful_winter_drift",
            idle_amplitude_scale=0.90,
            bounce_scale_factor=0.85,
            breath_period_scale=1.15,
            reaction_state="calm",
        ),
        effect_preset="festive_glimmer",
        effect_intensity=0.85,
        notes="Production winter angel wreath art scheduled for Phase 06.",
    ),
    CharacterSeasonalProfile(
        character_id="holly",
        theme_id="christmas",
        accessory_style="reindeer_holly_antler_bells",
        head_accessory=SeasonalAttachmentDefault(
            attachment_id="holly_bells",
            slot_kind="head",
            parent="head",
            z=118,
            pivot=(128.0, 68.0),
            offset=(0.0, -6.0),
            rotation=5.0,
            scale=(0.98, 0.98),
            swing_lag=0.38,
            style_note="Festive holly sprigs & mini sleigh bells clipped to reindeer antlers",
            asset_relpath="seasonal/christmas/holly_bells.png",
        ),
        body_accessory_note="Red-and-green plaid vest bell collar",
        accent_colors=("#B91C1C", "#15803D"),
        animation_variation=SeasonalAnimationVariation(
            preset_bias="spirited_reindeer_hop",
            idle_amplitude_scale=1.18,
            bounce_scale_factor=1.20,
            reaction_state="hopping",
        ),
        effect_preset="gentle_snow",
        effect_intensity=1.08,
        notes="Production antler bell art scheduled for Phase 06.",
    ),
)

CHARACTER_SEASONAL_PROFILES: dict[tuple[str, str], CharacterSeasonalProfile] = {
    (prof.theme_id, prof.character_id): prof for prof in _CHR_PROFILES
}


def is_supported_seasonal_theme(theme_id: object) -> bool:
    """Return True if ``theme_id`` matches a supported non-empty theme ID."""
    if not isinstance(theme_id, str):
        return False
    return theme_id.strip().lower() in SEASONAL_THEME_REGISTRY


def get_character_seasonal_profile(
    character_id: object,
    *,
    theme_id: str = "christmas",
) -> CharacterSeasonalProfile | None:
    """Return data-driven seasonal config for any supported character and theme."""
    norm_char = normalize_character_id(character_id)
    norm_theme = str(theme_id or "").strip().lower()
    if norm_char is None or norm_theme not in SEASONAL_THEME_REGISTRY:
        return None
    return CHARACTER_SEASONAL_PROFILES.get((norm_theme, norm_char))


def list_character_seasonal_profiles(theme_id: str = "christmas") -> tuple[CharacterSeasonalProfile, ...]:
    """Return ordered character seasonal configs registered for ``theme_id``."""
    norm_theme = str(theme_id or "").strip().lower()
    return tuple(prof for prof in _CHR_PROFILES if prof.theme_id == norm_theme)
