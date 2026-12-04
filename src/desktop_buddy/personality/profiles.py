"""Built-in character personality data, custom pack inline parsing, and loader."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from desktop_buddy.core.constants import DEFAULT_BUDDY_DISPLAY_NAME, DEFAULT_CHARACTER_ID
from desktop_buddy.personality.models import ConversationChoice, PersonalityProfile

if TYPE_CHECKING:
    from desktop_buddy.characters.models import CharacterManifest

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

BYTE_PERSONALITY_PROFILE = PersonalityProfile(
    character_id="byte",
    default_display_name="Byte",
    traits=("clever", "curious", "witty", "helpful", "task-oriented"),
    tone_summary="Short, crisp, playfully nerdy robot who loves clean workflows, timers, and completed tasks.",
    proactive_frequency_multiplier=0.85,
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
    },
)

BUBBLES_PERSONALITY_PROFILE = PersonalityProfile(
    character_id="bubbles",
    default_display_name="Bubbles",
    traits=("energetic", "cheerful", "playful", "celebratory", "bouncy"),
    tone_summary="Super bouncy, bubbly, upbeat slime companion who turns every tiny win into confetti.",
    proactive_frequency_multiplier=1.15,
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
    },
)

BOO_PERSONALITY_PROFILE = PersonalityProfile(
    character_id="boo",
    default_display_name="Boo",
    traits=("calm", "quiet", "soft-spoken", "gentle", "comforting"),
    tone_summary="Soft-spoken, peaceful moonlight ghost offering gentle encouragement with zero pressure.",
    proactive_frequency_multiplier=0.45,
    emotion_overrides={
        "hug": "happy",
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
    },
)

CUTIE_GADHI_PERSONALITY_PROFILE = PersonalityProfile(
    character_id="cutie_gadhi",
    default_display_name="cutie gadhi",
    traits=("gentle", "affectionate", "shy", "curious", "comforting"),
    tone_summary="Gentle, affectionate handmade pink octopus who is a tiny bit shy, endlessly caring, and softly curious beside you.",
    proactive_frequency_multiplier=0.85,
    conversation_choices=CUTIE_GADHI_CONVERSATION_CHOICES,
    responses_by_category={
        "greeting": (
            "Oh! Hii, {user_or_friend}... so cozy to see you!",
            "*tiny pink tentacle wave* {buddy_name} is right here with you.",
            "Soft hello, {user_or_friend}! I kept your desk warm for you.",
            "Yay... you opened my corner! Gentle hugs whenever you want one.",
        ),
        "pet": (
            "Mmm... soft head pats make my pink yarn feel extra warm!",
            "*happy blush* Hehe, right on top of my stitched head, please!",
            "Aw, you're so gentle with me, {user_or_friend}...",
            "*wiggles little tentacles* Cozy pat-pats unlocked!",
        ),
        "hug": (
            "*wraps all eight tiny pink tentacles around you* Softest hug for {user_or_friend}!",
            "Holding on nice and cozy... take all the warmth you need.",
            "Aww... best handmade yarn squeeze ever! Thank you, {user_or_friend}.",
            "*blushes softly* Can we stay in this little hug a second longer?",
        ),
        "play": (
            "*happy tentacle wiggle!* Hehe, catch my tiny wave!",
            "Boop! Did you see my little bounce?",
            "Peek-a-boo from {buddy_name}! Ready for a gentle smile break?",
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

    return PersonalityProfile(
        character_id=normalized,
        default_display_name=(display_name or manifest.display_name).strip() or base.default_display_name,
        traits=tuple(inline.get("traits") or base.traits),
        tone_summary=str(inline.get("tone_summary") or base.tone_summary),
        responses_by_category=merged_responses,
        conversation_choices=base.conversation_choices,
        emotion_overrides=dict(base.emotion_overrides),
        proactive_frequency_multiplier=float(
            inline.get("proactive_frequency_multiplier", base.proactive_frequency_multiplier)
        ),
    )
