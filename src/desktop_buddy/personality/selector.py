"""Personality-driven message selection with repetition avoidance."""

from __future__ import annotations

import random
from collections.abc import Sequence

from desktop_buddy.personality.models import PersonalityProfile


class _SafeFormatDict(dict):
    """Return literal placeholder name if an optional token is unexpectedly referenced."""

    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


class ResponseSelector:
    """Selects varied, personalized responses without immediate repeats."""

    def __init__(self, rng: random.Random | None = None) -> None:
        self._rng = rng or random.Random()

    def select_response(
        self,
        profile: PersonalityProfile,
        category: str,
        *,
        user_name: str = "",
        buddy_display_name: str = "",
        recent_messages: Sequence[str] = (),
        mood: str = "calm",
        time_of_day: str = "day",
    ) -> str:
        """Pick a varied response matching ``category`` while avoiding recently shown lines."""
        templates = profile.templates_for(category)
        clean_user = user_name.strip()
        clean_buddy = buddy_display_name.strip() or profile.default_display_name
        context_map = _SafeFormatDict(
            user_name=clean_user or "friend",
            user_or_friend=clean_user or "friend",
            buddy_name=clean_buddy,
            mood=(mood or "calm").replace("_", " "),
            time_of_day=(time_of_day or "day").replace("_", " "),
        )

        rendered_candidates = [tpl.format_map(context_map) for tpl in templates]
        recent_set = set(recent_messages)

        fresh = [msg for msg in rendered_candidates if msg not in recent_set]
        pool = fresh if fresh else [
            msg for msg in rendered_candidates if msg != (recent_messages[-1] if recent_messages else None)
        ]
        if not pool:
            pool = rendered_candidates

        return self._rng.choice(pool)
