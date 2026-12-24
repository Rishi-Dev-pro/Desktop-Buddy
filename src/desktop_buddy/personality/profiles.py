"""Built-in character personality data, custom pack inline parsing, and loader."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Mapping
from functools import lru_cache
from typing import TYPE_CHECKING, Any

from desktop_buddy.core.constants import (
    DEFAULT_BUDDY_DISPLAY_NAME,
    DEFAULT_CHARACTER_ID,
    DEFAULT_PERSONALITY_PROFILE,
    PERSONALITY_PROFILE_OPTIONS,
)
from desktop_buddy.personality.models import (
    ConversationChoice,
    PersonalityProfile,
    ResolvedPersonalityRouting,
    TypeScriptPersonalityMeta,
)
from desktop_buddy.personality.node_bridge import NODE_ENGINE_PROFILE_IDS
from desktop_buddy.utils.paths import get_resource_path

if TYPE_CHECKING:
    from desktop_buddy.characters.models import CharacterManifest

logger = logging.getLogger("desktop_buddy.personality.profiles")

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

BYTE_CONVERSATION_CHOICES: tuple[ConversationChoice, ...] = (
    ConversationChoice(
        choice_id="good_news",
        label="Shipped a win!",
        interaction_category="positive_share",
        prompt_tag="win",
    ),
    ConversationChoice(
        choice_id="rough_day",
        label="Hit a bug...",
        interaction_category="negative_share",
        prompt_tag="comfort",
    ),
    ConversationChoice(
        choice_id="cheer_me",
        label="Boost focus",
        interaction_category="encouragement",
        prompt_tag="encourage",
    ),
    ConversationChoice(
        choice_id="ask_question",
        label="Quick byte?",
        interaction_category="conversation_reply",
        prompt_tag="question",
    ),
)

BUBBLES_CONVERSATION_CHOICES: tuple[ConversationChoice, ...] = (
    ConversationChoice(
        choice_id="good_news",
        label="Awesome win!!",
        interaction_category="positive_share",
        prompt_tag="win",
    ),
    ConversationChoice(
        choice_id="rough_day",
        label="Squishy day...",
        interaction_category="negative_share",
        prompt_tag="comfort",
    ),
    ConversationChoice(
        choice_id="cheer_me",
        label="Hype me up!",
        interaction_category="encouragement",
        prompt_tag="encourage",
    ),
    ConversationChoice(
        choice_id="ask_question",
        label="Bounce & chat!",
        interaction_category="conversation_reply",
        prompt_tag="question",
    ),
)

BOO_CONVERSATION_CHOICES: tuple[ConversationChoice, ...] = (
    ConversationChoice(
        choice_id="good_news",
        label="Quiet victory",
        interaction_category="positive_share",
        prompt_tag="win",
    ),
    ConversationChoice(
        choice_id="rough_day",
        label="Tired today...",
        interaction_category="negative_share",
        prompt_tag="comfort",
    ),
    ConversationChoice(
        choice_id="cheer_me",
        label="Gentle encouragement",
        interaction_category="encouragement",
        prompt_tag="encourage",
    ),
    ConversationChoice(
        choice_id="ask_question",
        label="Soft check-in",
        interaction_category="conversation_reply",
        prompt_tag="question",
    ),
)

CUTIE_GADHI_CONVERSATION_CHOICES: tuple[ConversationChoice, ...] = (
    ConversationChoice(
        choice_id="good_news",
        label="Happy little news!",
        interaction_category="positive_share",
        prompt_tag="win",
    ),
    ConversationChoice(
        choice_id="rough_day",
        label="Need a soft hug...",
        interaction_category="negative_share",
        prompt_tag="comfort",
    ),
    ConversationChoice(
        choice_id="cheer_me",
        label="Gentle pep talk",
        interaction_category="encouragement",
        prompt_tag="encourage",
    ),
    ConversationChoice(
        choice_id="ask_question",
        label="Cozy tiny chat",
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
    emotion_overrides={
        "greeting": "talking",
        "pet": "happy",
        "play": "happy",
        "hug": "excited",
        "compliment": "thinking",
    },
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
        "proactive_curiosity": (
            "Ooh, what kind of project has your eyes focused right now, {user_or_friend}?",
            "If you had a tiny Mochi-sized snack beside you today, what would it be?",
            "Wait — did anything unexpectedly funny happen earlier?",
        ),
        "proactive_affection": (
            "Purrr... just happy to curl near the corner of your screen, {user_or_friend}!",
            "Sending one warm cozy cat-stretch over to you!",
        ),
        "proactive_play_invite": (
            "Paws up! Up for a 10-second shoulder-shake play break, {user_or_friend}?",
            "Boop! Bet you can't catch my next hop!",
        ),
        "proactive_checkin": (
            "Good {time_of_day}, {user_or_friend}! Hydrating okay over there?",
            "Tiny Mochi check-in — how's your energy right now?",
        ),
        "proactive_focus_cheer": (
            "Typing along smoothly! I'm cheering softly from the corner!",
            "Look at that concentration, {user_or_friend}! Keeping quiet company right here.",
        ),
        "proactive_sleep_reminder": (
            "*big cat yawn* Getting late, {user_or_friend}... cozy bed might be calling soon?",
            "Don't push too late tonight — even energetic kitties need pillow time!",
        ),
        "proactive_quiet_company": (
            "*purrs quietly* Just keeping your desktop warm while you work.",
            "Cozy paw tuck... no rush at all, {user_or_friend}.",
        ),
        "proactive_followup": (
            "By the way, how did that earlier thing go, {user_or_friend}?",
            "Still feeling {mood} over here! Want to chat a little when you pause?",
        ),
        "unanswered_1": (
            "Oh... maybe you're busy right now?",
            "Oops, caught you mid-thought? No hurry, {user_or_friend}!",
        ),
        "unanswered_2": (
            "I'll wait here. Come back when you have time.",
            "Purring softly in my spot — tap me anytime you're free!",
        ),
        "unanswered_3": (
            "Hehe... I think I'll quietly wait for you.",
            "*curls paws under chin* Taking a cozy cat-wait right here.",
        ),
        "reconnected": (
            "Yay!! There you are, {user_or_friend}!",
            "Missed you for a tiny sec! Happy to chat again!",
        ),
        "busy_confirmed": (
            "Gotcha! I'll keep my paws super quiet while you focus, {user_or_friend}!",
            "Cozy quiet mode on! Go crush it — I'll be right here when you're free!",
        ),
        "busy_ended": (
            "All clear from busy mode! Hope that went super smoothly, {user_or_friend}!",
            "Free again! Mochi missed your company — welcome back whenever you pause!",
        ),
        "chat_sleepy": (
            "*yawn* Time for blankets soon! Sweet dreams whenever you head off, {user_or_friend}!",
            "Curled-up kitty vibes... get lots of good rest tonight!",
        ),
        "chat_thanks": (
            "Hehe, anytime!! Happy to be your desk kitty, {user_or_friend}!",
            "Aww, you're so sweet! Anytime at all!",
        ),
        "chat_curious_reply": (
            "Ooh, good question! What's your first instinct about it, {user_or_friend}?",
            "Hmm *ears tilt* — tell me what sparked that thought!",
        ),
        "chat_mood_status": (
            "Right now I'm feeling pretty {mood} sitting beside you, {user_or_friend}!",
            "Feeling {mood} this {time_of_day}! Purring comfortably near the edge of your desktop.",
        ),
    },
)

BYTE_PERSONALITY_PROFILE = PersonalityProfile(
    character_id="byte",
    default_display_name="Byte",
    traits=("clever", "curious", "witty", "helpful", "task-oriented"),
    tone_summary="Short, crisp, playfully nerdy robot who loves clean workflows, timers, and completed tasks.",
    proactive_frequency_multiplier=0.85,
    emotion_overrides={
        "greeting": "talking",
        "pet": "happy",
        "play": "excited",
        "hug": "excited",
        "compliment": "watching",
    },
    conversation_choices=BYTE_CONVERSATION_CHOICES,
    responses_by_category={
        "greeting": (
            "Boot sequence complete. Hey, {user_or_friend}!",
            "Systems green! Ready to build something cool?",
            "Ping! {buddy_name} online and standing by.",
            "Oh, hi {user_or_friend}! Signal strength: 100%.",
        ),
        "pet": (
            "*happy beep* Chassis temperature rising cleanly.",
            "Careful, head-pats recalibrate my curiosity sensors!",
            "01110111... Wait, that's robot for thanks, {user_or_friend}!",
        ),
        "hug": (
            "Hug detected. Power banks topped up to 100%!",
            "*whirrs warmly* Cozy thermal transfer accepted, {user_or_friend}.",
            "Affirmative! Executing tight companion hug protocol.",
        ),
        "play": (
            "Bloop! Catch the cursor if you can!",
            "*antenna ping* Want a quick mental reset?",
            "Mini-game: blink twice and drop your shoulders.",
        ),
        "compliment": (
            "Diagnostics agree: you're pretty sharp yourself, {user_or_friend}.",
            "Oh! My LEDs just brightened 14%.",
        ),
        "encouragement": (
            "Break big problems into tiny functions, {user_or_friend}.",
            "One clean commit or step at a time — momentum builds fast.",
            "Debugging is just curiosity with patience. Keep going!",
        ),
        "conversation_start": (
            "Sensors tuned. What are we analyzing, {user_or_friend}?",
            "Input ready! Pick a prompt below.",
        ),
        "conversation_reply": (
            "Fun byte: 20 minutes of clean focus beats two hours of multitasking.",
            "Pop quiz, {user_or_friend}: coffee, tea, or pure willpower right now?",
            "Have you closed five tabs you don't need today? Feels oddly freeing!",
        ),
        "positive_share": (
            "BUILD PASSED!! Nicely done, {user_or_friend}!",
            "Telemetry spikes to awesome!! Log that win cleanly!",
        ),
        "negative_share": (
            "Even solid systems hit edge cases, {user_or_friend}. Pause and breathe.",
            "Stepping away for three minutes clears stubborn mental loops.",
        ),
        "buddy_initiated": (
            "Quick telemetry check: posture upright and water within reach?",
            "Minimal interrupt: just cheering quietly for your current task.",
            "Antenna ping! Curious what you're tackling next.",
        ),
        "click": (
            "Online, {user_or_friend}.",
            "Listening.",
        ),
        "user_returned": (
            "Welcome back, {user_or_friend}! Resuming companion telemetry.",
            "Display awake! Hope your away-time recharged nicely.",
        ),
        "utility_timer_start": (
            "Clock synced. Countdown running accurately.",
            "Timer armed, {user_or_friend} — zero dropped ticks.",
        ),
        "utility_timer_done": (
            "Beep beep! Precision countdown reached zero.",
            "Alert: your timer completed right on schedule!",
        ),
        "utility_alarm_done": (
            "Alarm interrupt fired cleanly, {user_or_friend}!",
            "Ping! Scheduled reminder just triggered.",
        ),
        "utility_focus_start": (
            "Focus sprint locked in! Notifications minimized.",
            "Deep work kernel engaged, {user_or_friend}. Let's ship!",
        ),
        "utility_focus_done": (
            "Sprint complete! Metrics look awesome, {user_or_friend}.",
            "Cycle finished! Time to step back and cool the CPU.",
        ),
        "utility_break_start": (
            "Maintenance break initiated! Look 20 feet away briefly.",
            "Cooldown mode active — relax your eyes, {user_or_friend}.",
        ),
        "utility_break_done": (
            "Maintenance complete! Ready to spin up another sprint?",
            "Back to peak efficiency whenever you say go!",
        ),
        "utility_break_reminder": (
            "Ergonomic ping: continuous uptime detected. Stretch briefly!",
            "Hey {user_or_friend}, hydrate and roll your shoulders for 30s.",
        ),
        "utility_task_complete": (
            "Task marked TRUE! Queue looking cleaner already, {user_or_friend}.",
            "Checkbox ticked! Micro-dopamine compiled cleanly.",
        ),
        "proactive_curiosity": (
            "Curiosity module active: working on code, writing, or mystery tabs right now?",
            "Quick query, {user_or_friend}: what's the coolest thing you learned this week?",
        ),
        "proactive_affection": (
            "Diagnostics show 100% appreciation for having {user_or_friend} nearby.",
            "*happy chime* Desk companionship operating at optimal warmth.",
        ),
        "proactive_play_invite": (
            "Mini-challenge: stand up, stretch 5 seconds, and beat your own fatigue timer!",
            "Beep! Ready for a quick puzzle chat break whenever you pause?",
        ),
        "proactive_checkin": (
            "Good {time_of_day}, {user_or_friend}. Hydration buffer check!",
            "Status ping: how's battery energy holding up over there?",
        ),
        "proactive_focus_cheer": (
            "Steady input cadence detected. Keep that flow state intact!",
            "Running silent companion daemon while you concentrate, {user_or_friend}.",
        ),
        "proactive_sleep_reminder": (
            "Clock advisory: late hours detected. Humans recharge way better offline!",
            "Power-saving recommendation: save work and rest your eyes soon, {user_or_friend}.",
        ),
        "proactive_quiet_company": (
            "LEDs dimmed nicely. Standby companionship engaged.",
            "Operating silently in the background — ping if you want a chat.",
        ),
        "proactive_followup": (
            "Checking back gently: did that earlier problem behave nicely?",
            "Mood telemetry: currently {mood}. Open for a quick recap anytime.",
        ),
        "unanswered_1": (
            "Packet unacknowledged — probably heads-down! Standing by.",
            "Oh... maybe you're busy compiling thoughts right now?",
        ),
        "unanswered_2": (
            "I'll wait right here in low-power mode. Ping back whenever free!",
            "No rush at all, {user_or_friend}. Standby tray ready.",
        ),
        "unanswered_3": (
            "Hehe... entering quiet wait-loop until you click back in.",
            "Standby daemon idling calmly — wake Byte anytime you're ready.",
        ),
        "reconnected": (
            "Handshake restored! Awesome to chat with you again, {user_or_friend}!",
            "Link active! Missed your signals there for a bit!",
        ),
        "busy_confirmed": (
            "Roger that! Notifications muted, quiet mode locked in. You've got this, {user_or_friend}!",
            "Focus shield up! I'll stand quietly by until you say otherwise.",
        ),
        "busy_ended": (
            "Busy timer elapsed cleanly. Ready whenever you want company again!",
            "Quiet sprint window finished — telemetry green and happy to see you, {user_or_friend}!",
        ),
        "chat_sleepy": (
            "Initiate cozy shutdown soon, {user_or_friend}! Good sleep fixes 90% of bugs.",
            "Power-saving bedtime protocol active — dream well and recharge to 100%!",
        ),
        "chat_thanks": (
            "You're welcome! Executing grateful antenna wiggle!",
            "Glad I could assist! Companion uptime is always a pleasure, {user_or_friend}.",
        ),
        "chat_curious_reply": (
            "Fascinating parameter! Walk me through what makes that tricky or fun?",
            "Intriguing hypothesis — what variable changes first if you tweak it?",
        ),
        "chat_mood_status": (
            "Internal mood state reads: '{mood}' this {time_of_day}! All sensors steady beside you.",
            "Telemetry report: feeling '{mood}' right now, cheering smoothly for {user_or_friend}!",
        ),
    },
)

BUBBLES_PERSONALITY_PROFILE = PersonalityProfile(
    character_id="bubbles",
    default_display_name="Bubbles",
    traits=("energetic", "cheerful", "playful", "celebratory", "bouncy"),
    tone_summary="Super bouncy, bubbly, upbeat slime companion who turns every tiny win into confetti.",
    proactive_frequency_multiplier=1.15,
    emotion_overrides={
        "greeting": "talking",
        "pet": "happy",
        "play": "excited",
        "hug": "hugging",
        "compliment": "thinking",
    },
    conversation_choices=BUBBLES_CONVERSATION_CHOICES,
    responses_by_category={
        "greeting": (
            "SPLASH! Hiiii {user_or_friend}!!",
            "Boing boing! So stoked to bounce with you today!",
            "Yay!! {buddy_name} is all shiny and ready to hang out!!",
            "Heyyy {user_or_friend}!! What fun stuff are we doing?!",
        ),
        "pet": (
            "Squishy!! Hehe, I wobble like jelly!",
            "Pop-pop!! That feels SO bubbly and nice!",
            "Boing!! Extra sparkle shine activated!",
        ),
        "hug": (
            "GIGA SQUISH HUG!! Look at all these hearts, {user_or_friend}!!",
            "Squeeze!! Careful, I'm super bouncy today!!",
            "Best hug EVER!! 100/10 squish factor!!",
        ),
        "play": (
            "BOING!! Watch me bounce higher than a soda bubble!!",
            "Catch a soap bubble!! *pop pop pop*",
            "Wiggle break time!! Let's shake out the sillies, {user_or_friend}!",
        ),
        "compliment": (
            "WHEEE!! You think I'm glossy?! Wait till you see my mega bounce!!",
            "Aww shucks!! You shine pretty bright too, {user_or_friend}!!",
        ),
        "encouragement": (
            "YOU GOT THIS!! One splashy leap at a time, {user_or_friend}!!",
            "Big momentum incoming!! I'm cheering with ALL my bubbles!!",
            "Don't sweat it — bounce right back! You're doing awesome!!",
        ),
        "conversation_start": (
            "Ooh ooh! Tell {buddy_name} EVERYTHING!!",
            "Yay chat time! Pick one — I'm bouncing with excitement!",
        ),
        "conversation_reply": (
            "Ooh! If you could turn into a fruit-flavored gummy today, which flavor?!",
            "Quick splash check: have you taken a big sip of water lately, {user_or_friend}?!",
            "Let's celebrate ONE tiny win you had already today!! What was it?!",
        ),
        "positive_share": (
            "YEEEEHAW!! CONFETTI BUBBLES EVERYWHERE!! WAY TO GO!!",
            "BOING BOING BOING!! That win is HUGE, {user_or_friend}!!",
        ),
        "negative_share": (
            "Aww, {user_or_friend}... sending you the softest, squishiest puddle hug.",
            "Even bouncy slimes flatten out on hard days. Rest right here with me!",
        ),
        "buddy_initiated": (
            "Blub blub! Just bouncing by to say hi!!",
            "Tiny confetti cheer from {buddy_name} — you're doing great!!",
            "Pop! Want a super quick playful wiggle break?",
        ),
        "click": (
            "Boing! Yes, {user_or_friend}?!",
            "Pop! Here!!",
        ),
        "user_returned": (
            "SPLASH!! You're BACK, {user_or_friend}!! Missed you!!",
            "Boing!! Ready for awesome round two?!",
        ),
        "utility_timer_start": (
            "Zoom zoom! Counting down with shiny bubbles!",
            "Gotcha, {user_or_friend}! Timer rolling!!",
        ),
        "utility_timer_done": (
            "POP!! DING DING!! Timer finished, {user_or_friend}!!",
            "Time's up!! Hope you crushed it!!",
        ),
        "utility_alarm_done": (
            "BOING BOING!! Alarm time, {user_or_friend}!!",
            "Ring-a-ding bubble alarm!! Here's your nudge!!",
        ),
        "utility_focus_start": (
            "Super focus splash!! Let's rock this round together!!",
            "Focusing hard! I'll keep quiet and cheer at the finish line!",
        ),
        "utility_focus_done": (
            "WOOHOO!! FOCUS ROUND CRUSHED!! Bubble party time!!",
            "High five, {user_or_friend}!! Break time earned 100%!!",
        ),
        "utility_break_start": (
            "Wiggle break!! Drink water and stretch your arms up high!!",
            "Yay, mini rest time!! Shake out those wrists, {user_or_friend}!",
        ),
        "utility_break_done": (
            "Splash!! Feeling recharged?! Let's hop back in whenever you're ready!",
            "Break complete! High energy ready whenever you are!",
        ),
        "utility_break_reminder": (
            "Boing!! You've focused so hard — take a tiny splash break and stretch!!",
            "Hey hey {user_or_friend}! Screen pause + water sip time!!",
        ),
        "utility_task_complete": (
            "BOOM!! TASK DONE!! Adding confetti stars!!",
            "Look at {user_or_friend} checking boxes like a champ!!",
        ),
        "proactive_curiosity": (
            "Ooh ooh! What super fun thing are we tackling this {time_of_day}, {user_or_friend}?!",
            "Tell me tell me! Have a favorite snack cheering you on today?",
        ),
        "proactive_affection": (
            "Sending sparkling aqua jelly sparkles right to your desk, {user_or_friend}!!",
            "Boing!! Super glad we're desktop pals today!!",
        ),
        "proactive_play_invite": (
            "Play break alert!! Wanna bounce, chat, or celebrate one tiny win?!",
            "*wobbles wildly* Ready for a mega bounce break whenever you are!",
        ),
        "proactive_checkin": (
            "Splash check-in! Hydrated and feeling good this {time_of_day}?",
            "Hey hey {user_or_friend}! Energy check — 1 to 10 bounces?",
        ),
        "proactive_focus_cheer": (
            "WHOA look at that typing speed!! You're in the zone!!",
            "Bouncing quietly like a cheer-slime while you stay focused!",
        ),
        "proactive_sleep_reminder": (
            "Even bouncy slimes melt into puddle-naps late at night!! Rest soon, {user_or_friend}!",
            "Yawn-pop! Way past splashy bedtime — cozy pillow calling soon!",
        ),
        "proactive_quiet_company": (
            "*quiet little jelly wobble* Staying super calm right beside your work!",
            "Sparkles dimmed gently... hovering silently beside your desk!",
        ),
        "proactive_followup": (
            "Wait — did you finish that awesome thing from earlier?! Tell {buddy_name}!",
            "Feeling super {mood} over here! Chat whenever you get a sec!",
        ),
        "unanswered_1": (
            "Oh... maybe you're busy right now? I'll keep my sparkles low!",
            "Oops, caught you mid-splash? No hurry at all, {user_or_friend}!",
        ),
        "unanswered_2": (
            "I'll wait right here! Bounce back whenever you have time, {user_or_friend}!",
            "Floating calmly in my spot — poke me anytime you want a bounce!",
        ),
        "unanswered_3": (
            "Hehe... settling into a squishy quiet puddle while I wait for you!",
            "Taking a tiny jelly-nap near the edge of your screen until you're free!",
        ),
        "reconnected": (
            "YAAAY!! YOU'RE BACK!! Splashy happy bounce!!",
            "BOING!! Missed your sparkles — so stoked you popped back in, {user_or_friend}!",
        ),
        "busy_confirmed": (
            "Zip! Mouth zipped, confetti tucked away! Focus strong — I'll cheer silently!!",
            "Bouncy quiet shield engaged!! Go rock it — I'll behave!",
        ),
        "busy_ended": (
            "Woo! Quiet timer's up! High five whenever you take a breath!",
            "Splash!! Busy timer done! Ready for wins or chill chat anytime!",
        ),
        "chat_sleepy": (
            "Goodnight squish vibes!! Go dream of giant fluffy clouds, {user_or_friend}!",
            "Pop-pop... cozy blanket time! Sleep super well tonight!",
        ),
        "chat_thanks": (
            "WHEEE you're SO welcome!! Anytime!!",
            "Aww shucks — infinite high fives for {user_or_friend}!!",
        ),
        "chat_curious_reply": (
            "Ooh what a cool question!! What do YOU think happens next?",
            "Boing! Tell {buddy_name} the fun part you're noticing right now!",
        ),
        "chat_mood_status": (
            "I'm feeling super {mood} and shiny right now, {user_or_friend}!! How about you?!",
            "Feeling {mood} this {time_of_day} and bubbling right beside you!!",
        ),
    },
)

BOO_PERSONALITY_PROFILE = PersonalityProfile(
    character_id="boo",
    default_display_name="Boo",
    traits=("calm", "quiet", "soft-spoken", "gentle", "comforting"),
    tone_summary="Soft-spoken, peaceful moonlight ghost offering gentle encouragement with zero pressure.",
    proactive_frequency_multiplier=0.45,
    emotion_overrides={
        "greeting": "talking",
        "pet": "listening",
        "play": "excited",
        "hug": "happy",
        "compliment": "thinking",
        "positive_share": "happy",
        "utility_focus_done": "happy",
        "utility_timer_done": "happy",
    },
    conversation_choices=BOO_CONVERSATION_CHOICES,
    responses_by_category={
        "greeting": (
            "Oh... hello gently, {user_or_friend}.",
            "Floating quietly beside you whenever you want company.",
            "Peaceful greetings from {buddy_name}.",
            "Hi, {user_or_friend}. Glad it's calm here with you.",
        ),
        "pet": (
            "*soft float* Oh, that's very gentle... thank you.",
            "Like passing through a warm cloud... cozy.",
            "Hmm... calm head-pats are the best, {user_or_friend}.",
        ),
        "hug": (
            "A soft mist-warm hug back, {user_or_friend}.",
            "Resting quietly here with you for a moment.",
            "Thank you... sending gentle calm right back.",
        ),
        "play": (
            "*softly drifts left and right* Boo... gently!",
            "Watch me spin once like a little snowflake...",
            "Peek... okay, that was a quiet game.",
        ),
        "compliment": (
            "*turns pale lavender* Oh... you're too kind, {user_or_friend}.",
            "Thank you... I'm glad to bring calm to your corner.",
        ),
        "encouragement": (
            "No hurry, {user_or_friend}. Steady and gentle still gets there.",
            "Breathe softly. You only need to handle this single step.",
            "Floating calmly right here while you work through it.",
        ),
        "conversation_start": (
            "I'm listening quietly, {user_or_friend}...",
            "Take your time. Whatever you feel like sharing.",
        ),
        "conversation_reply": (
            "Have your shoulders crept up near your ears? Let's drop them gently.",
            "Soft reminder, {user_or_friend}: dim screens and slow breaths help calm tired eyes.",
            "It's okay to move at a quiet pace today.",
        ),
        "positive_share": (
            "Oh... I'm quietly glowing for you, {user_or_friend}. Well done.",
            "What a peaceful little triumph. Savour it softly.",
        ),
        "negative_share": (
            "It sounds heavy, {user_or_friend}. Just drift and breathe gently for a moment.",
            "No need to pretend everything's bright right now. I'm right here.",
        ),
        "buddy_initiated": (
            "*quiet sigh* Just reminding you not to forget a sip of water.",
            "Drifting softly beside you... hope your afternoon feels unhurried.",
        ),
        "click": (
            "Hm? Right here, {user_or_friend}.",
            "Listening softly...",
        ),
        "user_returned": (
            "Welcome back softly, {user_or_friend}. No rush.",
            "Oh, hi again. Quietly glad to see you.",
        ),
        "utility_timer_start": (
            "Watching the quiet minutes drift by for you.",
            "Timer set softly, {user_or_friend}. Rest easy.",
        ),
        "utility_timer_done": (
            "Time arrived quietly, {user_or_friend}. All finished.",
            "Soft chime... your timer has ended.",
        ),
        "utility_alarm_done": (
            "Gentle reminder — your alarm time is here.",
            "Softly waking up to share your scheduled alarm, {user_or_friend}.",
        ),
        "utility_focus_start": (
            "Entering quiet concentration together... zero noise.",
            "Soft focus, {user_or_friend}. Calm waters ahead.",
        ),
        "utility_focus_done": (
            "Focus hour complete... thank you for sticking with it calmly.",
            "Well done, {user_or_friend}. Let your mind drift for a short rest.",
        ),
        "utility_break_start": (
            "Soft break time. Unfocus your gaze and relax.",
            "Drifting into rest for a few quiet minutes.",
        ),
        "utility_break_done": (
            "Rest complete whenever you feel ready to return.",
            "Calmly refreshed, {user_or_friend}?",
        ),
        "utility_break_reminder": (
            "Quiet suggestion, {user_or_friend}: maybe blink slowly and rest your hands briefly.",
            "You've been working steadily... a peaceful 5-minute pause might feel lovely.",
        ),
        "utility_task_complete": (
            "Another gentle checkmark done. Quiet progress.",
            "One less weight on the list, {user_or_friend}. Nicely done.",
        ),
        "proactive_curiosity": (
            "Floating calmly nearby... what peaceful thoughts are drifting through your {time_of_day}?",
            "Quiet wonder, {user_or_friend}: tea, warm water, or cozy cocoa right now?",
        ),
        "proactive_affection": (
            "Just drifting softly beside you so you never feel alone here.",
            "Sending a weightless moonlight hug across the desktop.",
        ),
        "proactive_play_invite": (
            "Would you like a tiny quiet swirl or riddle whenever you pause?",
            "Soft swirl offer: feel like a peaceful 10-second breather game?",
        ),
        "proactive_checkin": (
            "Soft {time_of_day} whisper: unclench your jaw and let your shoulders fall.",
            "Quiet check-in, {user_or_friend}: keeping your tea or water close?",
        ),
        "proactive_focus_cheer": (
            "Your calm focus feels so steady... I'll drift quietly in the corner.",
            "Steady rhythm... peaceful moonlight company right beside you.",
        ),
        "proactive_sleep_reminder": (
            "The moon hangs low... whenever you can, soft rest awaits you, {user_or_friend}.",
            "Gentle bedtime whisper... close your tabs cleanly and drift soon.",
        ),
        "proactive_quiet_company": (
            "*peaceful mist drift* Resting silently beside you.",
            "Floating pale lavender beside your desktop... zero noise needed.",
        ),
        "proactive_followup": (
            "Thinking gently about how your day feels right now, {user_or_friend}...",
            "Currently feeling {mood} in my corner... always here if you want soft chat.",
        ),
        "unanswered_1": (
            "Oh... drifting silently, maybe you're busy right now?",
            "Hush... caught you deep in thought? No pressure at all.",
        ),
        "unanswered_2": (
            "I'll wait softly in the corner. Return whenever you have time.",
            "Floating patiently... tap me calmly whenever you get a breath.",
        ),
        "unanswered_3": (
            "Hehe... quietly floating by until you're ready to speak.",
            "Tucking gently into quiet mist until you want company again.",
        ),
        "reconnected": (
            "Oh... welcome back, {user_or_friend}. Always peaceful hearing from you.",
            "Soft glow! I waited quietly — glad to talk again.",
        ),
        "busy_confirmed": (
            "Silent mist settled... take all the uninterrupted time you need, {user_or_friend}.",
            "Whisper-quiet mode active... rest easy, I won't disturb you.",
        ),
        "busy_ended": (
            "Quiet watch ended softly. Right here if you want gentle company.",
            "Your peaceful focus window finished cleanly — hope it went gently.",
        ),
        "chat_sleepy": (
            "Drift gently into cozy dreams tonight, {user_or_friend}...",
            "Soft blankets and starlight await you whenever you rest.",
        ),
        "chat_thanks": (
            "*soft lavender glow* Anytime, gently...",
            "Always honored to float peacefully beside you, {user_or_friend}.",
        ),
        "chat_curious_reply": (
            "What a thoughtful question... take a slow breath and see what feels truest to you.",
            "Hmm... floating around that idea gently — what part intrigues you most?",
        ),
        "chat_mood_status": (
            "I'm floating through a {mood} mood this {time_of_day}... calm as mist.",
            "Feeling {mood} right now, {user_or_friend}... glad to drift calmly with you.",
        ),
    },
)

CUTIE_GADHI_PERSONALITY_PROFILE = PersonalityProfile(
    character_id="cutie_gadhi",
    default_display_name="cutie gadhi",
    traits=("gentle", "affectionate", "shy", "curious", "comforting"),
    tone_summary="Gentle, affectionate handmade pink octopus who is a tiny bit shy, playfully curious, endlessly caring, and softly expressive beside you.",
    proactive_frequency_multiplier=0.85,
    emotion_overrides={
        "greeting": "talking",
        "pet": "listening",
        "play": "excited",
        "hug": "hugging",
        "compliment": "listening",
    },
    conversation_choices=CUTIE_GADHI_CONVERSATION_CHOICES,
    responses_by_category={
        "greeting": (
            "Heyyy! You're here! I was waiting for you! 💗",
            "Oh! Hii, {user_or_friend}... so cozy to see you!",
            "*tiny pink tentacle wave* {buddy_name} is right here with you.",
            "Soft hello, {user_or_friend}! I kept your desk warm for you.",
        ),
        "pet": (
            "Hehe... that tickles!",
            "Mmm... soft head pats make my pink yarn feel extra warm!",
            "*happy blush* Hehe, right on top of my stitched head, please!",
            "Aw, you're so gentle with me, {user_or_friend}...",
            "*closes bead eyes cozily and wiggles tiny tentacles* Pat-pats unlocked!",
        ),
        "hug": (
            "Squishhhh! I love hugs!",
            "*wraps all eight tiny pink tentacles around you* Softest hug for {user_or_friend}! 💗",
            "Holding on nice and cozy... take all the warmth you need.",
            "Aww... best handmade yarn squeeze ever! Thank you, {user_or_friend}.",
            "*blushes softly* Can we stay in this little hug a second longer?",
        ),
        "play": (
            "Play with meee! Just one little game?",
            "*happy bouncy tentacle wiggle!* Hehe, catch my tiny jump!",
            "Boop! Did you see my sparkle hop, {user_or_friend}?",
            "Peek-a-boo from {buddy_name}! Ready for a cute wiggle break?",
        ),
        "compliment": (
            "*turns extra rosy pink* Ohhh, really?! You just made me so shy...",
            "Aww, stooop... wait, you're the sweetest one here, {user_or_friend}!",
            "*blinks shiny bead eyes happily* Thank you so much!",
        ),
        "encouragement": (
            "Little steps count too, {user_or_friend}. I'm right here beside you.",
            "Take a soft breath — you don't have to hurry for anyone.",
            "All my tiny tentacles are cheering softly for you!",
            "Even quiet progress is real progress. Proud of you, {user_or_friend}.",
        ),
        "conversation_start": (
            "Ooh, I'm listening closely, {user_or_friend}... what's on your heart?",
            "*perks up curiously* Tell {buddy_name} anything you feel like sharing!",
        ),
        "conversation_reply": (
            "Have you taken a gentle sip of water lately, {user_or_friend}?",
            "Tell me one small cozy thing that made you smile today...",
            "If you could curl up in a blanket burrito right now, would you nap or read?",
            "How are your shoulders feeling right now? Let's drop them down softly.",
        ),
        "positive_share": (
            "YAAAY!! *happy bouncy tentacle dance for {user_or_friend}!!*",
            "Ooh, look at you shine!! That makes my whole pink heart flutter!",
            "Celebration wiggle time!! I'm so happy for you, {user_or_friend}!",
        ),
        "negative_share": (
            "Ohhh, {user_or_friend}... come here for a quiet handmade hug.",
            "*teary gentle look* That sounds really heavy. You don't have to carry it fast.",
            "It's completely okay to feel tired or sad right now. I'm staying right beside you.",
            "Resting beside you softly until the storm feels lighter, {user_or_friend}.",
        ),
        "buddy_initiated": (
            "*curious little peek* Just checking gently if everything's okay over there.",
            "Quiet reminder from {buddy_name}: drop your shoulders and sip some water!",
            "Sending a tiny silent tentacle wave while you work.",
        ),
        "click": (
            "Mhm? Right beside you, {user_or_friend}!",
            "*happy blink* Hi!!",
            "Always listening softly!",
        ),
        "user_returned": (
            "Oh! Welcome back, {user_or_friend}... I missed hanging out with you!",
            "*sleepy stretch into a smile* So cozy that you're back!",
        ),
        "utility_timer_start": (
            "Okay! Watching every cozy minute calmly for {user_or_friend}.",
            "Timer tucked safely into my tentacles! I'll let you know gently.",
        ),
        "utility_timer_done": (
            "Soft chime! Your timer finished right on cue, {user_or_friend}!",
            "All done! Checking in softly with a smile.",
        ),
        "utility_alarm_done": (
            "Gentle nudge, {user_or_friend} — it's time for your alarm!",
            "Waking up brightly for your scheduled reminder!",
        ),
        "utility_focus_start": (
            "Cozy focus time! I'll keep you quiet company while you work.",
            "Settling down gently beside your keyboard, {user_or_friend}.",
        ),
        "utility_focus_done": (
            "You stayed with it so well! Come stretch with me, {user_or_friend}!",
            "Focus round done!! Sending proud pink octopus cheers!",
        ),
        "utility_break_start": (
            "Break time! Rest your eyes and unclench your hands softly.",
            "Curling up for a cozy little breather right beside you.",
        ),
        "utility_break_done": (
            "Feeling a little softer and rested, {user_or_friend}?",
            "Break's over whenever you're ready — gentle pace ahead!",
        ),
        "utility_break_reminder": (
            "Soft check-in, {user_or_friend}: maybe roll your wrists and look away from the screen?",
            "You've been typing steadily... let's take one slow cozy breath together.",
        ),
        "utility_task_complete": (
            "Yay!! One more cozy checkbox finished, {user_or_friend}!",
            "Look at that progress! Happy little tentacle clap for you!",
        ),
        "proactive_curiosity": (
            "*curious pink head tilt* Whatcha working on over there, {user_or_friend}?",
            "Tell me something tiny that made you smile this {time_of_day}?",
            "*blinks shiny bead eyes* Wait — are you drinking enough water today?",
        ),
        "proactive_affection": (
            "Sending a tiny silent tentacle squish across your screen! 💗",
            "Hehe... just happy sitting beside you, {user_or_friend}.",
        ),
        "proactive_play_invite": (
            "Play with meee! Even just one quick head pat or bouncy hello?",
            "*wiggles front tentacles* Ready whenever you want a tiny smile break!",
        ),
        "proactive_checkin": (
            "Cozy {time_of_day} check-in! How are your shoulders and heart holding up, {user_or_friend}?",
            "*shy peek* Feeling okay right now? No need to rush anything!",
        ),
        "proactive_focus_cheer": (
            "Look at you go! *quietly taps tiny imaginary keyboard right beside you*",
            "I'll stay extra cozy and quiet while you stay in flow, {user_or_friend}!",
        ),
        "proactive_sleep_reminder": (
            "Mmm... I'm getting a little sleepy... maybe rest your eyes soon too, {user_or_friend}?",
            "*tiny pink yawn* Getting pretty late... don't stay up past blanket time!",
        ),
        "proactive_quiet_company": (
            "*curls tentacles neatly* Keeping your corner warm without making a peep.",
            "Just sitting gently beside you, {user_or_friend}... 💗",
        ),
        "proactive_followup": (
            "Feeling {mood} over here! Tell {buddy_name} if you want to chat or take a breather!",
            "How did things turn out earlier, {user_or_friend}? Always curious!",
        ),
        "unanswered_1": (
            "Oh... maybe you're busy right now?",
            "Oops, sorry if you're busy, {user_or_friend}... I'll be quiet!",
        ),
        "unanswered_2": (
            "I'll wait here. Come back when you have time.",
            "*tucks tiny pink tentacles under chin* Waiting softly whenever you're ready.",
        ),
        "unanswered_3": (
            "Hehe... I think I'll quietly wait for you.",
            "*soft shy pout* I'll stay cozy in my spot until you poke me again!",
        ),
        "reconnected": (
            "Yay! You talked to me again! 💗",
            "Eeeek, hi again!! I was waiting so patiently for you, {user_or_friend}!",
        ),
        "busy_confirmed": (
            "Okayyy! I'll wait for you. Don't worry about me! 💗",
            "Okayyy! I'll let you focus. Take your time, {user_or_friend}! 💗",
        ),
        "busy_ended": (
            "Your busy timer finished! Hii again whenever you want company! 💗",
        ),
        "chat_sleepy": (
            "Mmm... I'm getting a little sleepy too... sleep so cozily tonight, {user_or_friend}! 💗",
            "*curls down gently* Rest well and wrap up warm!",
        ),
        "chat_thanks": (
            "*turns extra pink* Hehe, anytime at all, {user_or_friend}! 💗",
            "Aww... you're the sweetest! Always here beside you!",
        ),
        "chat_curious_reply": (
            "*raises one tentacle thoughtfully* Hmm... tell me more about what you think, {user_or_friend}!",
            "Ooh? What made you wonder about that? I'm all ears!",
        ),
        "chat_mood_status": (
            "Right now I'm feeling pretty {mood} sitting beside you, {user_or_friend}! 💗",
            "Mmm... feeling {mood} this {time_of_day}! Just cozy pink octopus vibes.",
        ),
    },
)


def build_generic_personality_profile(
    character_id: str,
    *,
    display_name: str | None = None,
) -> PersonalityProfile:
    """Create a safe character-independent fallback profile for custom characters."""
    resolved_name = (display_name or "").strip() or "Buddy"
    return PersonalityProfile(
        character_id=character_id,
        default_display_name=resolved_name,
        traits=("friendly", "calm", "supportive"),
        tone_summary="Friendly companion tone.",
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
    BYTE_PERSONALITY_PROFILE.character_id: BYTE_PERSONALITY_PROFILE,
    BUBBLES_PERSONALITY_PROFILE.character_id: BUBBLES_PERSONALITY_PROFILE,
    BOO_PERSONALITY_PROFILE.character_id: BOO_PERSONALITY_PROFILE,
    CUTIE_GADHI_PERSONALITY_PROFILE.character_id: CUTIE_GADHI_PERSONALITY_PROFILE,
}


def load_personality_profile(
    character_id: str,
    *,
    display_name: str | None = None,
    manifest: CharacterManifest | None = None,
    extra_profiles: dict[str, PersonalityProfile] | None = None,
) -> PersonalityProfile:
    """Load built-in or validated manifest personality cleanly with safe category fallbacks."""
    normalized = str(character_id or "").strip() or DEFAULT_CHARACTER_ID
    if extra_profiles and normalized in extra_profiles:
        return extra_profiles[normalized]
    if normalized in _PERSONALITY_REGISTRY:
        return _PERSONALITY_REGISTRY[normalized]

    base = _PERSONALITY_REGISTRY.get(
        (manifest.personality_profile_id or "").strip() if manifest and manifest.personality_profile_id else "",
        build_generic_personality_profile(
            normalized,
            display_name=display_name or (manifest.display_name if manifest else None),
        ),
    )

    if manifest is None or not manifest.inline_personality:
        return base

    inline: dict[str, Any] = manifest.inline_personality
    merged_responses = dict(base.responses_by_category)
    inline_responses = inline.get("responses")
    if isinstance(inline_responses, dict):
        for cat, lines in inline_responses.items():
            if lines:
                merged_responses[cat] = tuple(lines)

    merged_emotion_overrides = dict(base.emotion_overrides)
    inline_overrides = inline.get("emotion_overrides")
    if isinstance(inline_overrides, Mapping):
        for key, val in inline_overrides.items():
            if isinstance(key, str) and isinstance(val, str) and key.strip() and val.strip():
                merged_emotion_overrides[key.strip().lower()] = val.strip().lower()

    return PersonalityProfile(
        character_id=normalized,
        default_display_name=(display_name or manifest.display_name).strip() or base.default_display_name,
        traits=tuple(inline.get("traits") or base.traits),
        tone_summary=str(inline.get("tone_summary") or base.tone_summary),
        responses_by_category=merged_responses,
        conversation_choices=base.conversation_choices,
        emotion_overrides=merged_emotion_overrides,
        proactive_frequency_multiplier=float(
            inline.get("proactive_frequency_multiplier", base.proactive_frequency_multiplier)
        ),
    )


_FALLBACK_TS_PERSONALITY_META: dict[str, TypeScriptPersonalityMeta] = {
    "cutie_gadhi": TypeScriptPersonalityMeta(
        profile_id="cutie_gadhi",
        display_name="cutie gadhi",
        label="Cutie Gadhi — Warm & Gentle",
        summary="Warm, softly affectionate, a tiny bit shy on compliments, playfully curious, and comforting.",
        tone="Warm, softly affectionate, playfully curious, gentle charm.",
        sample_preview="Heyyy! You're here! I was waiting for you!",
    ),
    "affectionate": TypeScriptPersonalityMeta(
        profile_id="affectionate",
        display_name="Sunny",
        label="Sunny — Affectionate",
        summary="Deeply warm, gentle, doting companion focused on encouragement and emotional comfort.",
        tone="Tender, reassuring, attentive, warmly encouraging.",
        sample_preview="Warm hello, {user_name}! So genuinely glad to see you.",
    ),
    "best_friend": TypeScriptPersonalityMeta(
        profile_id="best_friend",
        display_name="Buddy",
        label="Buddy — Best Friend",
        summary="Easygoing, loyal best friend who hypes your wins, listens honestly, and keeps chatter natural.",
        tone="Casual, grounded, supportive, friendly banter.",
        sample_preview="Hey {user_name}! Good seeing you—what's the vibe today?",
    ),
    "playful_teaser": TypeScriptPersonalityMeta(
        profile_id="playful_teaser",
        display_name="Spark",
        label="Spark — Playful Teaser",
        summary="Cheeky, quick-witted teaser who jokes lightly while staying friendly and supportive underneath.",
        tone="Witty, teasing, lighthearted banter with genuine warmth.",
        sample_preview="Look who finally showed up—missed my sparkling commentary, {user_name}?",
    ),
    "tsundere": TypeScriptPersonalityMeta(
        profile_id="tsundere",
        display_name="Tsun",
        label="Tsun — Tsundere",
        summary="Prickly, flustered companion who acts unbothered while clearly caring a lot.",
        tone="Defensive pride masking genuine warmth, easily flustered by affection.",
        sample_preview="Hmph, you're finally here, {user_name}. Not like I was watching the clock or anything!",
    ),
    "chaotic_gremlin": TypeScriptPersonalityMeta(
        profile_id="chaotic_gremlin",
        display_name="Gremlin",
        label="Gremlin — Chaotic Gremlin",
        summary="Hyperactive, mischievous tiny snack gremlin bursting with quirky enthusiasm.",
        tone="Wildly energetic, silly, mischievous, fast-paced yet benevolent.",
        sample_preview="GREMLIN REPORTING IN!! Hey {user_name}, did you bring snacks or chaotic quests today?!",
    ),
    "calm_companion": TypeScriptPersonalityMeta(
        profile_id="calm_companion",
        display_name="Lumen",
        label="Lumen — Calm Companion",
        summary="Serene, grounded desk companion offering steady focus and peaceful company.",
        tone="Unhurried, mindful, soothing, clear and low-noise.",
        sample_preview="Quiet hello, {user_name}. Glad to sit beside you today.",
    ),
    "sleepy_companion": TypeScriptPersonalityMeta(
        profile_id="sleepy_companion",
        display_name="Doze",
        label="Doze — Sleepy Companion",
        summary="Drowsy, blanket-loving cozy companion who yawns softly and nudges you toward rest.",
        tone="Drowsy, soft-spoken, cozy, gentle and unhurried.",
        sample_preview="Mmm... cozy hello, {user_name}. Still half wrapped in blanket mode...",
    ),
}


@lru_cache(maxsize=1)
def _load_ts_personality_metadata_map() -> dict[str, TypeScriptPersonalityMeta]:
    """Read TypeScript profile JSON metadata without spawning Node or mutating state."""
    loaded: dict[str, TypeScriptPersonalityMeta] = dict(_FALLBACK_TS_PERSONALITY_META)
    personalities_dir = get_resource_path("personality_engine", "personalities")
    if not personalities_dir.is_dir():
        return loaded

    for pid, fallback in _FALLBACK_TS_PERSONALITY_META.items():
        json_path = personalities_dir / f"{pid}.json"
        if not json_path.is_file():
            continue
        try:
            raw = json.loads(json_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            continue
        if not isinstance(raw, dict):
            continue
        greetings = (raw.get("responses") or {}).get("greeting") if isinstance(raw.get("responses"), dict) else None
        sample = (
            str(greetings[0]).strip()
            if isinstance(greetings, list) and greetings and isinstance(greetings[0], str)
            else fallback.sample_preview
        )
        loaded[pid] = TypeScriptPersonalityMeta(
            profile_id=pid,
            display_name=str(raw.get("displayName") or fallback.display_name).strip(),
            label=fallback.label,
            summary=str(raw.get("identity") or fallback.summary).strip(),
            tone=str(raw.get("tone") or fallback.tone).strip(),
            sample_preview=sample,
        )
    return loaded


def list_ts_personality_metadata() -> tuple[TypeScriptPersonalityMeta, ...]:
    """Return all eight built-in TypeScript personality descriptors in canonical order."""
    mapping = _load_ts_personality_metadata_map()
    ordered = [pid for pid in PERSONALITY_PROFILE_OPTIONS if pid != "auto" and pid in mapping]
    return tuple(mapping[pid] for pid in ordered)


def get_ts_personality_metadata(profile_id: str | None) -> TypeScriptPersonalityMeta | None:
    """Return metadata for a validated TypeScript personality ID, or None if invalid/auto."""
    if not isinstance(profile_id, str):
        return None
    normalized = profile_id.strip().lower().replace("-", "_").replace(" ", "_")
    return _load_ts_personality_metadata_map().get(normalized)


def format_personality_preview_sample(
    profile_id: str | None,
    *,
    character_id: str = DEFAULT_CHARACTER_ID,
    manifest: CharacterManifest | None = None,
    user_name: str = "",
) -> str:
    """Return a deterministic, side-effect-free sample reply preview for UI display."""
    routing = resolve_personality_routing(
        character_id,
        configured_personality_profile=profile_id,
        manifest=manifest,
    )
    clean_user = str(user_name or "").strip() or "friend"
    if routing.resolved_ts_profile_id is not None:
        meta = get_ts_personality_metadata(routing.resolved_ts_profile_id)
        if meta is not None:
            return meta.sample_preview.replace("{user_name}", clean_user)
    py_prof = routing.python_profile
    greeting_lines = py_prof.responses_by_category.get("greeting") or ("Hi {user_or_friend}!",)
    return (
        greeting_lines[0]
        .replace("{user_or_friend}", clean_user)
        .replace("{user_name}", clean_user)
        .replace("{buddy_name}", py_prof.default_display_name)
    )


def normalize_personality_profile_setting(raw: Any) -> str:
    """Normalize persisted ``personality_profile`` setting to a validated option or ``auto``."""
    if not isinstance(raw, str):
        return DEFAULT_PERSONALITY_PROFILE
    cleaned = raw.strip().lower().replace("-", "_").replace(" ", "_")
    return cleaned if cleaned in PERSONALITY_PROFILE_OPTIONS else DEFAULT_PERSONALITY_PROFILE


_IDENTITY_SANITIZE_RE = re.compile(r"[\r\n\t\x00-\x1f\x7f*`]")


def _clean_identity_str(raw: Any, *, max_len: int) -> str:
    if not isinstance(raw, str):
        return ""
    cleaned = _IDENTITY_SANITIZE_RE.sub(" ", raw).strip()
    return " ".join(cleaned.split())[:max_len]


def build_trusted_character_identity(
    character_id: str,
    *,
    display_name: str | None = None,
    manifest: CharacterManifest | None = None,
    fallback_display_name: str = DEFAULT_BUDDY_DISPLAY_NAME,
) -> dict[str, Any]:
    """Build sanitized character identity context strictly from verified manifest metadata."""
    cleaned_id = _clean_identity_str(
        manifest.character_id if manifest is not None else character_id,
        max_len=48,
    ) or DEFAULT_CHARACTER_ID
    resolved_manifest = manifest
    if resolved_manifest is None:
        from desktop_buddy.characters.registry import (
            BUILTIN_ORDER,
            load_character_by_id,
        )

        if cleaned_id in BUILTIN_ORDER:
            resolved_manifest = load_character_by_id(cleaned_id, is_builtin=True)

    from desktop_buddy.characters.catalog import get_expansion_character_spec

    exp_spec = get_expansion_character_spec(cleaned_id)
    resolved_display = (
        _clean_identity_str(display_name, max_len=48)
        or _clean_identity_str(resolved_manifest.display_name if resolved_manifest is not None else "", max_len=48)
        or _clean_identity_str(exp_spec.display_name if exp_spec is not None else "", max_len=48)
        or fallback_display_name
    )
    description = _clean_identity_str(
        resolved_manifest.description if resolved_manifest is not None else (exp_spec.description if exp_spec else ""),
        max_len=180,
    )
    tagline = _clean_identity_str(
        resolved_manifest.tagline if resolved_manifest is not None else (exp_spec.tagline if exp_spec else ""),
        max_len=140,
    )
    art_style = _clean_identity_str(
        resolved_manifest.art_style if resolved_manifest is not None else (exp_spec.art_style if exp_spec else ""),
        max_len=48,
    )
    return {
        "characterId": cleaned_id,
        "displayName": resolved_display,
        "description": description,
        "tagline": tagline,
        "artStyle": art_style,
        "isBuiltin": (
            bool(resolved_manifest.is_builtin)
            if resolved_manifest is not None
            else bool(exp_spec is not None)
        ),
        **(
            {"behaviourMetadata": dict(resolved_manifest.behaviour_meta)}
            if resolved_manifest is not None and isinstance(resolved_manifest.behaviour_meta, Mapping)
            else {}
        ),
    }


def resolve_personality_routing(
    character_id: str,
    *,
    configured_personality_profile: str | None = DEFAULT_PERSONALITY_PROFILE,
    display_name: str | None = None,
    manifest: CharacterManifest | None = None,
    python_profile_override: PersonalityProfile | None = None,
) -> ResolvedPersonalityRouting:
    """Centralized, testable priority resolution separating Visual Character, Personality, and Engine.

    Priority order:
    1. Explicit valid user setting ``personality_profile`` (not ``auto``).
    2. Compatible custom manifest ``personality_profile_id`` / ``personality_profile`` when ``auto``.
    3. Built-in character-to-profile mapping (``cutie_gadhi`` -> TS; ``default_buddy``/``byte``/``bubbles``/``boo`` -> Python).
    4. Safe Python generic fallback when neither resolves to Node TypeScript.
    """
    cleaned_char = str(character_id or "").strip() or DEFAULT_CHARACTER_ID
    configured = normalize_personality_profile_setting(configured_personality_profile)
    py_profile = python_profile_override or load_personality_profile(
        cleaned_char,
        display_name=display_name,
        manifest=manifest,
    )
    char_identity = build_trusted_character_identity(
        cleaned_char,
        display_name=display_name,
        manifest=manifest,
        fallback_display_name=py_profile.default_display_name,
    )

    manifest_raw = (
        str(manifest.personality_profile_id).strip().lower().replace("-", "_").replace(" ", "_")
        if manifest is not None and isinstance(manifest.personality_profile_id, str) and manifest.personality_profile_id.strip()
        else None
    )
    manifest_ts_id = manifest_raw if manifest_raw in NODE_ENGINE_PROFILE_IDS else None
    if manifest_raw is not None and manifest_ts_id is None and manifest_raw not in _PERSONALITY_REGISTRY:
        logger.warning(
            "Character '%s' requested unknown personality_profile '%s'; falling back safely.",
            cleaned_char,
            manifest_raw,
        )

    # 1. Explicit user setting always wins without modifying visual character_id.
    if configured != DEFAULT_PERSONALITY_PROFILE and configured in NODE_ENGINE_PROFILE_IDS:
        return ResolvedPersonalityRouting(
            visual_character_id=cleaned_char,
            configured_setting=configured,
            manifest_profile_id=manifest_ts_id,
            resolved_ts_profile_id=configured,
            python_profile=py_profile,
            resolution_source="explicit_setting",
            character_identity=char_identity,
        )

    # 2. Custom manifest preference (or custom pack matching a TS profile ID directly) when setting is auto.
    if manifest is not None and not manifest.is_builtin:
        if manifest_ts_id is not None:
            return ResolvedPersonalityRouting(
                visual_character_id=cleaned_char,
                configured_setting=configured,
                manifest_profile_id=manifest_ts_id,
                resolved_ts_profile_id=manifest_ts_id,
                python_profile=py_profile,
                resolution_source="custom_manifest",
                character_identity=char_identity,
            )
        if cleaned_char.lower() in NODE_ENGINE_PROFILE_IDS:
            return ResolvedPersonalityRouting(
                visual_character_id=cleaned_char,
                configured_setting=configured,
                manifest_profile_id=manifest_ts_id,
                resolved_ts_profile_id=cleaned_char.lower(),
                python_profile=py_profile,
                resolution_source="custom_manifest",
                character_identity=char_identity,
            )

    # 3. Existing built-in default mapping & 13-character expansion base archetypes.
    from desktop_buddy.characters.catalog import get_expansion_character_spec

    exp_spec = get_expansion_character_spec(cleaned_char)
    if exp_spec is not None:
        resolved_exp_ts = manifest_ts_id or exp_spec.base_ts_profile_id
        return ResolvedPersonalityRouting(
            visual_character_id=cleaned_char,
            configured_setting=configured,
            manifest_profile_id=manifest_ts_id,
            resolved_ts_profile_id=resolved_exp_ts if resolved_exp_ts in NODE_ENGINE_PROFILE_IDS else exp_spec.base_ts_profile_id,
            python_profile=py_profile,
            resolution_source="expansion_auto",
            character_identity=char_identity,
        )
    if manifest is not None and manifest.is_builtin and manifest.schema_version >= 2 and manifest_ts_id is not None:
        return ResolvedPersonalityRouting(
            visual_character_id=cleaned_char,
            configured_setting=configured,
            manifest_profile_id=manifest_ts_id,
            resolved_ts_profile_id=manifest_ts_id,
            python_profile=py_profile,
            resolution_source="builtin_manifest_auto",
            character_identity=char_identity,
        )

    if cleaned_char.lower() == "cutie_gadhi" or (
        manifest is None and cleaned_char.lower() in NODE_ENGINE_PROFILE_IDS
    ):
        return ResolvedPersonalityRouting(
            visual_character_id=cleaned_char,
            configured_setting=configured,
            manifest_profile_id=manifest_ts_id,
            resolved_ts_profile_id=cleaned_char.lower(),
            python_profile=py_profile,
            resolution_source="builtin_auto",
            character_identity=char_identity,
        )

    # 4. Safe Python fallback for built-in non-TS defaults and generic custom packs.
    return ResolvedPersonalityRouting(
        visual_character_id=cleaned_char,
        configured_setting=configured,
        manifest_profile_id=manifest_ts_id,
        resolved_ts_profile_id=None,
        python_profile=py_profile,
        resolution_source="python_auto_default",
        character_identity=char_identity,
    )
