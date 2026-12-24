"""Validated character-ID checks and Demon Slayer x Christmas 13-character identity definitions."""

from __future__ import annotations

import re
from dataclasses import dataclass

CHARACTER_ID_REGEX = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")

RESERVED_WINDOWS_CHARACTER_IDS: frozenset[str] = frozenset(
    {
        "con",
        "prn",
        "aux",
        "nul",
        *(f"com{i}" for i in range(1, 10)),
        *(f"lpt{i}" for i in range(1, 10)),
    }
)


def is_valid_character_id(raw_id: object) -> bool:
    """Return True iff ``raw_id`` is a safe, immutable character identifier slug."""
    if not isinstance(raw_id, str):
        return False
    cleaned = raw_id.strip()
    if not cleaned or cleaned != cleaned.lower():
        return False
    if not CHARACTER_ID_REGEX.match(cleaned):
        return False
    return cleaned not in RESERVED_WINDOWS_CHARACTER_IDS


def normalize_character_id(raw_id: object) -> str | None:
    """Normalize and validate a character ID slug safely; return None if unsafe or invalid."""
    if not isinstance(raw_id, str):
        return None
    cleaned = raw_id.strip().lower()
    if not cleaned or not CHARACTER_ID_REGEX.match(cleaned):
        return None
    if cleaned in RESERVED_WINDOWS_CHARACTER_IDS:
        return None
    return cleaned


@dataclass(frozen=True)
class ExpansionCharacterSpec:
    """Phase 02 identity foundation specification for one planned expansion companion."""

    character_id: str
    display_name: str
    category: str  # "original" | "anime" | "christmas"
    base_ts_profile_id: str
    species_or_form: str
    description: str
    tagline: str
    universe: str
    art_style: str = "hybrid_2_5d_chibi"
    onboarding_eligible: bool = False
    behaviour_summary: str = ""


EXPANSION_CHARACTER_DEFINITIONS: tuple[ExpansionCharacterSpec, ...] = (
    ExpansionCharacterSpec(
        character_id="snowman",
        display_name="Snowball",
        category="original",
        base_ts_profile_id="best_friend",
        species_or_form="christmas_snowman",
        description="Cheerful, innocent, playful Christmas snowman companion with crisp frosty charm.",
        tagline="Cheerful snowman companion ready for cozy desk adventures.",
        universe="desktop_buddy_original",
        onboarding_eligible=True,
        behaviour_summary="Cheerful, innocent, and playful everyday companion with upbeat warmth.",
    ),
    ExpansionCharacterSpec(
        character_id="minecraft_steve",
        display_name="Steve",
        category="original",
        base_ts_profile_id="best_friend",
        species_or_form="blocky_adventurer",
        description="Helpful, practical guide and adventurous blocky best-friend companion.",
        tagline="Practical blocky companion ready to build and problem-solve together.",
        universe="desktop_buddy_original",
        behaviour_summary="Helpful, practical, and adventurous partner for steady building and focus.",
    ),
    ExpansionCharacterSpec(
        character_id="shinobu",
        display_name="Shinobu",
        category="anime",
        base_ts_profile_id="calm_companion",
        species_or_form="butterfly_swordswoman_chibi",
        description="Quiet, composed, and gently observant companion with graceful butterfly poise.",
        tagline="Composed, gentle companion offering steady focus beside your screen.",
        universe="demon_slayer",
        onboarding_eligible=True,
        behaviour_summary="Composed, observant, and subtly teasing companion with calm poise.",
    ),
    ExpansionCharacterSpec(
        character_id="mitsuri",
        display_name="Mitsuri",
        category="anime",
        base_ts_profile_id="affectionate",
        species_or_form="sakura_braided_chibi",
        description="Warmhearted, expressive, and enthusiastically encouraging chibi companion.",
        tagline="Bubbly, affectionate companion who cheers every win wholeheartedly.",
        universe="demon_slayer",
        behaviour_summary="Affectionate, energetic, and expressive supporter celebrating every step.",
    ),
    ExpansionCharacterSpec(
        character_id="obanai",
        display_name="Obanai",
        category="anime",
        base_ts_profile_id="tsundere",
        species_or_form="serpent_companion_chibi",
        description="Reserved, sharp-tongued, yet quietly attentive chibi companion with a small snake friend.",
        tagline="Guarded yet secretly attentive desk companion.",
        universe="demon_slayer",
        behaviour_summary="Reserved, protective, and secretly caring with dry, understated warmth.",
    ),
    ExpansionCharacterSpec(
        character_id="giyu",
        display_name="Giyu",
        category="anime",
        base_ts_profile_id="calm_companion",
        species_or_form="water_cloak_chibi",
        description="Introverted, quiet, and steadfastly loyal companion with understated calm.",
        tagline="Steady, quiet companion keeping calm company beside you.",
        universe="demon_slayer",
        behaviour_summary="Quiet, reserved, and steadfastly supportive through long sessions.",
    ),
    ExpansionCharacterSpec(
        character_id="tanjiro",
        display_name="Tanjiro",
        category="anime",
        base_ts_profile_id="best_friend",
        species_or_form="checkered_haori_chibi",
        description="Earnest, supportive, and emotionally attentive companion who encourages steady effort.",
        tagline="Kindhearted and encouraging companion walking through tasks beside you.",
        universe="demon_slayer",
        behaviour_summary="Caring, earnest, and determined companion who listens closely.",
    ),
    ExpansionCharacterSpec(
        character_id="nezuko",
        display_name="Nezuko",
        category="anime",
        base_ts_profile_id="affectionate",
        species_or_form="bamboo_ribbon_chibi",
        description="Adorable, playful, and warmly expressive chibi companion with protective coziness.",
        tagline="Expressive, sweet companion keeping warm, playful company nearby.",
        universe="demon_slayer",
        behaviour_summary="Playful, adorable, and warmly expressive companion full of affection.",
    ),
    ExpansionCharacterSpec(
        character_id="yuki",
        display_name="Yuki",
        category="christmas",
        base_ts_profile_id="cutie_gadhi",
        species_or_form="snow_fox_girl",
        description="Shy, sweet, and playfully curious snow fox girl with fluffy silver-white ears.",
        tagline="Curious snow fox companion nestled beside your screen.",
        universe="desktop_buddy_christmas",
        behaviour_summary="Shy, sweet, and playfully curious companion with gentle shyness.",
    ),
    ExpansionCharacterSpec(
        character_id="ginger",
        display_name="Ginger",
        category="christmas",
        base_ts_profile_id="chaotic_gremlin",
        species_or_form="gingerbread_girl",
        description="Playful, funny, and high-spirited gingerbread companion full of festive sparks.",
        tagline="Bouncy gingerbread companion bringing bright holiday mischief.",
        universe="desktop_buddy_christmas",
        behaviour_summary="Funny, energetic, and mischievous companion full of festive sparks.",
    ),
    ExpansionCharacterSpec(
        character_id="peppermint",
        display_name="Peppermint",
        category="christmas",
        base_ts_profile_id="affectionate",
        species_or_form="candy_fairy",
        description="Bubbly, imaginative candy fairy companion bursting with sweet winter cheer.",
        tagline="Imaginative candy fairy fluttering cheer beside your work.",
        universe="desktop_buddy_christmas",
        behaviour_summary="Bubbly, imaginative, and cheerful companion bringing bright sparkle.",
    ),
    ExpansionCharacterSpec(
        character_id="lumi",
        display_name="Lumi",
        category="christmas",
        base_ts_profile_id="calm_companion",
        species_or_form="winter_angel",
        description="Peaceful, gentle winter angel companion radiating quiet comfort and calm.",
        tagline="Peaceful winter angel bringing serene focus and gentle rest cues.",
        universe="desktop_buddy_christmas",
        onboarding_eligible=True,
        behaviour_summary="Peaceful, gentle, and comforting companion bringing calm focus.",
    ),
    ExpansionCharacterSpec(
        character_id="holly",
        display_name="Holly",
        category="christmas",
        base_ts_profile_id="best_friend",
        species_or_form="reindeer_girl",
        description="Adventurous, energetic, and charmingly clumsy reindeer companion with jingle bells.",
        tagline="Spirited reindeer companion cheering every task adventure.",
        universe="desktop_buddy_christmas",
        behaviour_summary="Adventurous, energetic, and charmingly clumsy holiday helper.",
    ),
)

_EXPANSION_BY_ID: dict[str, ExpansionCharacterSpec] = {
    spec.character_id: spec for spec in EXPANSION_CHARACTER_DEFINITIONS
}


def get_expansion_character_spec(character_id: object) -> ExpansionCharacterSpec | None:
    """Look up a planned 13-character expansion identity definition safely by slug."""
    cleaned = normalize_character_id(character_id)
    if cleaned is None:
        return None
    return _EXPANSION_BY_ID.get(cleaned)


def list_expansion_character_specs(category: str | None = None) -> tuple[ExpansionCharacterSpec, ...]:
    """Return ordered expansion character specs optionally filtered by category."""
    if category is None or category.strip().lower() == "all":
        return EXPANSION_CHARACTER_DEFINITIONS
    target = category.strip().lower()
    return tuple(spec for spec in EXPANSION_CHARACTER_DEFINITIONS if spec.category == target)


def is_expansion_character(character_id: object) -> bool:
    """Return True if ``character_id`` belongs to the 13-character expansion catalogue."""
    return get_expansion_character_spec(character_id) is not None
