"""Built-in character personality data and extensible character loader."""

from __future__ import annotations

from desktop_buddy.core.constants import DEFAULT_BUDDY_DISPLAY_NAME, DEFAULT_CHARACTER_ID
from desktop_buddy.personality.models import ConversationChoice, PersonalityProfile

MOCHI_CONVERSATION_CHOICES: tuple[ConversationChoice, ...] = (
    ConversationChoice(
        choice_id="good_news",
        label="Had a win!",
        interaction_category="positive_share",
        prompt_tag="win",
    ),
    ConversationChoice(
        choice_id="rough_day",
        label="Feeling down...",
        interaction_category="negative_share",
        prompt_tag="comfort",
    ),
    ConversationChoice(
        choice_id="cheer_me",
        label="Cheer me on",
        interaction_category="encouragement",
        prompt_tag="encourage",
    ),
    ConversationChoice(
        choice_id="ask_question",
        label="Chat a little",
        interaction_category="conversation_reply",
        prompt_tag="question",
    ),
)

MOCHI_PERSONALITY_PROFILE = PersonalityProfile(
    character_id=DEFAULT_CHARACTER_ID,
    default_display_name=DEFAULT_BUDDY_DISPLAY_NAME,
    traits=("sweet", "playful", "affectionate", "curious", "encouraging"),
    tone_summary="Warm, cozy, gently teasing without pushing, supportive in small wins and tired moments.",
    proactive_frequency_multiplier=1.0,
    conversation_choices=MOCHI_CONVERSATION_CHOICES,
    responses_by_category={
        "greeting": (
            "Hiiii, {user_or_friend}!",
            "You're back! Yay!",
            "Hey, I'm right here if you want company.",
            "Oh! Hi {user_or_friend}, cozy to see you!",
            "Psst... {buddy_name} reporting for companion duty!",
        ),
        "pet": (
            "Hehe, that tickles!",
            "Mochi ears go wiggle-wiggle!",
            "Purrr... right behind the ears, please!",
            "Hehe, more head pats anytime, {user_or_friend}!",
            "Soft pat-pats! My cheeks are all warm now.",
        ),
        "hug": (
            "Big squish hug!! Thank you, {user_or_friend}!",
            "Awww... sending the warmest Mochi squeeze right back!",
            "Hug received! Happiness meter is at 100%!",
            "Can we stay like this for one tiny second? Cozy!",
        ),
        "play": (
            "Boop!!",
            "Catch me if you can, {user_or_friend}!",
            "Hehe! Watch my little hop!",
            "Tag, you're it! Wait... I only moved two inches!",
            "*wiggles paws* Ready for a tiny wiggle break?",
        ),
        "compliment": (
            "Eeeek, stooop! Okay maybe say it again!",
            "Awww, thank you! You're pretty awesome too!",
            "Wait, really?! My ears popped straight up!",
        ),
        "encouragement": (
            "You've got this, {user_or_friend}!",
            "Take it one little step at a time.",
            "I'm sitting right here cheering for you!",
            "Even tiny progress counts — proud of you already!",
        ),
        "conversation_start": (
            "Ooh, what's on your mind, {user_or_friend}?",
            "All ears! Pick anything you want to share!",
            "Tiny Mochi chat corner is open!",
        ),
        "conversation_reply": (
            "Ooh, tell me — what's one tiny thing you're looking forward to today?",
            "Have you sipped any water recently, {user_or_friend}?",
            "If we could shrink onto a cloud right now, would we nap or bounce?",
            "What's making today feel fast or slow for you?",
        ),
        "positive_share": (
            "WOOHOO!! Look at you go, {user_or_friend}!!",
            "Yaaay! Little happy dance just for your win!",
            "Starry eyes mode activated!! That deserves a celebration!",
        ),
        "negative_share": (
            "Aww, {user_or_friend}... sending you a super soft hug.",
            "Tough moments are heavy. You don't have to rush right now.",
            "I'm right here with you. Breathe slow with {buddy_name}?",
        ),
        "buddy_initiated": (
            "Hiiii! Just popping in with a tiny smile.",
            "Hey, want a little company for a bit?",
            "You've got this! Don't forget to stretch your shoulders.",
            "Boop! Just checking if everything's cozy over there.",
            "Fun question: sweet snack or savory snack right now?",
        ),
        "click": (
            "Yes, {user_or_friend}?",
            "Peek-a-boo!",
        ),
        "user_returned": (
            "Oh! Welcome back, {user_or_friend}!",
            "Yawn... hi again! Ready whenever you are!",
            "Nap complete! Nice to see you back, {user_or_friend}!",
            "Ear wiggle! Did you have a good little break?",
        ),
        "utility_timer_start": (
            "Okay! I'll keep track of the time.",
            "Got it, {user_or_friend}! Watching the clock for you.",
            "Timer is ticking! Focus softly or relax, I've got this.",
        ),
        "utility_timer_done": (
            "Time's up! You did great.",
            "Ding ding! Timer finished, {user_or_friend}!",
            "All done! Checking back in right on time.",
        ),
        "utility_alarm_done": (
            "Ding ding! Time for your alarm reminder!",
            "Friendly ping, {user_or_friend}! Your alarm just went off!",
        ),
        "utility_focus_start": (
            "Let's concentrate together!",
            "Cozy focus mode on, {user_or_friend}. You've got this!",
            "Quietly cheering you on for this focus round!",
        ),
        "utility_focus_done": (
            "Wonderful work! Let's take a break.",
            "You did it! Time for a little break, {user_or_friend}.",
            "Starry eyes!! Round complete — stretch those shoulders!",
        ),
        "utility_break_start": (
            "Break time! Rest your eyes for a bit.",
            "Deep breath, {user_or_friend}! Enjoy your mini break.",
        ),
        "utility_break_done": (
            "Break finished! Ready for another focus session?",
            "Feeling refreshed, {user_or_friend}? Say the word to go again!",
        ),
        "utility_break_reminder": (
            "Hey! You've been working for a while. Let's stretch a little.",
            "Gentle nudge, {user_or_friend} — sip some water and blink away from the screen!",
            "Paws up for a quick posture check and shoulder stretch!",
        ),
        "utility_task_complete": (
            "One more thing done! You're making progress.",
            "Yay!! Checked that right off, {user_or_friend}!",
            "Little victory dance for finishing that task!",
        ),
    },
)


def build_generic_personality_profile(
    character_id: str,
    *,
    display_name: str | None = None,
) -> PersonalityProfile:
    """Create a safe character-independent fallback profile for future characters."""
    resolved_name = (display_name or "").strip() or "Buddy"
    return PersonalityProfile(
        character_id=character_id,
        default_display_name=resolved_name,
        traits=("friendly", "calm", "supportive"),
        tone_summary="Friendly generic companion tone.",
        conversation_choices=MOCHI_CONVERSATION_CHOICES,
        responses_by_category={
            "greeting": (
                "Hello, {user_or_friend}!",
                "Glad to hang out with you today.",
            ),
            "pet": (
                "Thanks for the friendly pat!",
                "That's really nice, {user_or_friend}.",
            ),
            "hug": (
                "Sending a warm hug back, {user_or_friend}!",
                "Cozy hug accepted!",
            ),
            "play": (
                "Boop!",
                "Ready for a quick playful break!",
            ),
            "encouragement": (
                "You've got this, {user_or_friend}!",
                "Take it one step at a time.",
            ),
            "conversation_start": ("What would you like to chat about?",),
            "conversation_reply": ("How is your day going so far?",),
            "positive_share": ("Awesome news! Way to go, {user_or_friend}!",),
            "negative_share": ("Sorry it's been rough. Take things gently.",),
            "buddy_initiated": ("Just stopping by to say hello!",),
            "click": ("Hi there!",),
            "user_returned": (
                "Welcome back, {user_or_friend}!",
                "Good to see you again!",
            ),
            "utility_timer_start": ("Timer started — I'll keep watch!",),
            "utility_timer_done": ("Time's up, {user_or_friend}!",),
            "utility_alarm_done": ("Alarm reminder going off!",),
            "utility_focus_start": ("Starting a focus round together!",),
            "utility_focus_done": ("Focus session complete! Great job!",),
            "utility_break_start": ("Enjoy your break, {user_or_friend}!",),
            "utility_break_done": ("Break complete — ready when you are!",),
            "utility_break_reminder": ("Time for a quick stretch and eye rest!",),
            "utility_task_complete": ("Nice job finishing that task!",),
        },
    )


_PERSONALITY_REGISTRY: dict[str, PersonalityProfile] = {
    MOCHI_PERSONALITY_PROFILE.character_id: MOCHI_PERSONALITY_PROFILE,
}


def load_personality_profile(
    character_id: str,
    *,
    display_name: str | None = None,
    extra_profiles: dict[str, PersonalityProfile] | None = None,
) -> PersonalityProfile:
    """Load the personality profile matching ``character_id`` cleanly."""
    normalized = str(character_id or "").strip() or DEFAULT_CHARACTER_ID
    if extra_profiles and normalized in extra_profiles:
        return extra_profiles[normalized]
    if normalized in _PERSONALITY_REGISTRY:
        return _PERSONALITY_REGISTRY[normalized]
    return build_generic_personality_profile(normalized, display_name=display_name)
