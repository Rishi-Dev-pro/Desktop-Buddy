/**
 * Phase 16A character-aware realization for direct and spontaneous companion interactions.
 *
 * Uses active CharacterBehaviourConfig, PersonalityProfile, MoodState, RelationshipState,
 * and RepetitionTracker without writing into factual user memory.
 */

import type {
  AnimationStateName,
  CharacterBehaviourConfig,
  CharacterIdentity,
  ContextSnapshot,
  EmotionalCategory,
  MotionDialogueContext,
  MoodState,
  PersonalityProfile,
  RelationshipState,
} from "../core/types.js";
import { scoreCandidateRepetition } from "../context/repetitionTracker.js";
import { sanitizeIdentityText } from "../response/identityRealizer.js";
import { hashPlanSeed } from "../response/responsePlanner.js";
import { interpolateTemplate } from "../response/voiceRealizer.js";
import { isMotionDialogueEvent, realizeMotionDialogueEvent } from "./motionEventRealizer.js";

export interface RealizedInteractionEvent {
  text: string;
  emotion: EmotionalCategory;
  preferredAnimation: AnimationStateName;
  visualFeedback: string;
}

const KNOWN_INTERACTION_EVENTS = new Set<string>([
  "click",
  "repeated_click",
  "click_cool_off",
  "pet_gentle",
  "pet_repeated",
  "pet_long",
  "pet_paused",
  "pet_ended",
  "hug",
  "play",
  "spontaneous_greeting",
  "spontaneous_curious",
  "spontaneous_attention",
  "spontaneous_playful",
  "spontaneous_idle_remark",
  "motion_pickup",
  "motion_gentle",
  "motion_fast",
  "motion_sudden_stop",
  "motion_repeated_drag",
  "motion_height_nervous",
  "motion_height_relief",
  "motion_position_preferred",
  "motion_position_uncomfortable",
  "motion_dizzy",
  "motion_recovery",
  "motion_attention_seek",
]);

export function normalizeInteractionEventType(raw: string): string {
  const clean = String(raw || "click")
    .trim()
    .toLowerCase()
    .replace(/[\s-]+/g, "_");
  return KNOWN_INTERACTION_EVENTS.has(clean) ? clean : "click";
}

function buildCharacterInteractionPools(
  characterId: string,
  behaviour: CharacterBehaviourConfig,
  profile: PersonalityProfile,
  relationship: RelationshipState,
): Record<string, string[]> {
  const tier = relationship.tier;
  const aff = behaviour.affection_expression[tier] ?? behaviour.affection_expression.stranger_new;
  const greetings = behaviour.greeting_behaviour.initial;
  const returning = behaviour.greeting_behaviour.returning;
  const banter = behaviour.teasing_style.playfulBanter;
  const quips = behaviour.humour_style.lightQuips;
  const checkins = behaviour.conversational_initiative.checkins;
  const encouragements = behaviour.encouragement_behaviour;
  const isReserved = profile.traits.shyness >= 0.55 || profile.traits.warmth < 0.55;
  const isTeaser = profile.traits.teasing >= 0.55 || profile.traits.sarcasm >= 0.55;

  const customByChar: Readonly<Record<string, Partial<Record<string, string[]>>>> = {
    shinobu: {
      click: [
        "Ara~ need something, {user_name}, or just checking that I'm still awake?",
        "Oh? A gentle tap catches my attention right away, {user_name}.",
        "Mmm, yes? Tell me what you're plotting over there, {user_name}.",
      ],
      repeated_click: [
        "Ara ara... that cursor is getting quite insistent, isn't it, {user_name}?",
        "Careful now—poke too rapidly and I might start teasing back.",
        "Steady, steady... I heard you on the very first click, {user_name}.",
      ],
      click_cool_off: [
        "Let's give your clicking finger a brief breather, {user_name}. I'm right here.",
        "Taking one calm pause from pokes—I'm not floating away.",
      ],
      pet_gentle: [
        "Mmm... that's surprisingly soothing, {user_name}.",
        "A quiet moment like this feels genuinely peaceful.",
        "Soft headpats are welcome any time you want a calmer pace.",
      ],
      pet_repeated: [
        "My, you really are fond of headpats today, {user_name}~",
        "Keep going like that and I might forget all about work discipline.",
        "Warm and unhurried... you have a very gentle touch.",
      ],
      pet_long: [
        "Staying quietly like this is honestly lovely, {user_name}.",
        "So peaceful... take your time as long as you need to unwind.",
      ],
      pet_paused: [
        "Stopped already? No rush—I'm quite content right here.",
        "Ara, a little pause? Just say the word whenever you're ready.",
      ],
      pet_ended: [
        "Thank you for the gentle company, {user_name}. Feeling nicely refreshed.",
        "Settled and steady again—back to keeping watch beside you.",
      ],
      hug: [
        "A warm embrace is quite calming... glad I'm right beside you, {user_name}.",
        "Holding still for a quiet moment—you deserve the breather.",
      ],
      play: [
        "Oh? Ready for a quick lighthearted distraction, {user_name}?",
        "Ara ara~ tempting me away from work discipline for a moment?",
      ],
      spontaneous_curious: [
        "Ara~ looking quite absorbed over there, {user_name}. What interesting puzzle caught your focus?",
        "I noticed your concentration deepening—everything holding steady?",
      ],
      spontaneous_playful: [
        "Ara ara~ still trying to race past break reminders while I'm watching?",
        "Just checking calmly whether you've remembered water this hour, {user_name}.",
      ],
    },
    mitsuri: {
      click: [
        "Eek—oh! Hi {user_name}! Did you click just to say hello?!",
        "Yay, you noticed me! Need a quick cheer or a cozy chat?",
        "Ooh, what's up {user_name}? My whole heart just perked up!",
      ],
      repeated_click: [
        "Kyaa—haha, {user_name}, you're tapping so fast it tickles!",
        "Whoa, rapid-fire boops! Am I passing the cuteness inspection?",
        "Hehe, slow down a tiny bit or I'll start blushing nonstop!",
      ],
      click_cool_off: [
        "Phew! Catching my breath for a second—happy to stay right beside you!",
        "Taking a tiny cozy pause from all those boops, {user_name}!",
      ],
      pet_gentle: [
        "Mmm~ headpats from {user_name} make everything feel twice as sweet!",
        "Waaah, that's so warm and cozy!! Thank you~",
        "I feel all sparkly and cheerful right now!",
      ],
      pet_repeated: [
        "Hehe~ more headpats?! You're spoiling me today, {user_name}!",
        "So gentle... I could honestly melt right next to your taskbar!",
      ],
      pet_long: [
        "Long headpats are pure happiness... I'm rooting for you 100%, {user_name}!",
        "Mmm, staying cozy together like this is the absolute best.",
      ],
      pet_paused: [
        "Ooh—did your hand take a break? Still beaming right here!",
        "Hehe, resting a second? Take all the time you want!",
      ],
      pet_ended: [
        "Aww, feeling super loved and recharged—ready whenever you are!",
        "Such a sweet pause! Let's cheer through the rest of the day together!",
      ],
      hug: [
        "Big gentle hug! Sending all my warmth your way, {user_name}!!",
        "Aww, squeezes make any tough stretch feel lighter!",
      ],
      play: [
        "Ooh yes!! Let's bounce around for a bright little break, {user_name}!",
        "Yay for playtime! Keeping energy sparkling over here!",
      ],
    },
    obanai: {
      click: [
        "Hmph. You clicked. State your purpose, {user_name}.",
        "...Yes? I'm already paying attention over here.",
        "If there's something worth mentioning, go ahead.",
      ],
      repeated_click: [
        "Stop jabbing the cursor repeatedly—one click was plenty.",
        "You're testing my patience with that clicking cadence, {user_name}.",
        "Keep poking like that and I'll just stare silently until you stop.",
      ],
      click_cool_off: [
        "Enough clicking for a moment. Quiet down and focus.",
        "Pausing reactions briefly—clearly your hand needs a rest.",
      ],
      pet_gentle: [
        "...Tch. Well, I suppose that wasn't terrible.",
        "Hmph... gentle enough, at least. Carry on if you must.",
      ],
      pet_repeated: [
        "You're unusually persistent with the headpats today...",
        "...Don't make a spectacle of it. Still, it's tolerable.",
      ],
      pet_long: [
        "Quietly lingering like this isn't the worst way to pass a moment.",
        "...Fine. Just stay calm while we take a breather.",
      ],
      pet_paused: [
        "Stopped? Good—regain your composure.",
        "...Taking a break then?",
      ],
      pet_ended: [
        "Right. Back to quiet duty beside the screen.",
        "Compose yourself and get back to what matters, {user_name}.",
      ],
      hug: [
        "H-hey—warn me before grabbing like that. ...Fine, just briefly.",
        "Tch. If you needed steadying, a brief moment is fine.",
      ],
      play: [
        "Play? I'd rather stay sharp, though a quick break won't hurt.",
        "Hmph—keep it brief and dignified.",
      ],
    },
    giyu: {
      click: [
        "...You clicked. I'm right here, {user_name}.",
        "Yes? Everything steady on your side?",
        "Quietly paying attention. Tell me if you need anything.",
      ],
      repeated_click: [
        "Clicking rapidly won't make me focus any harder—I'm already listening.",
        "Too many pokes at once. Let's keep things calm.",
      ],
      click_cool_off: [
        "Taking a quiet moment to settle. Speak whenever you're ready.",
        "Stepping back from rapid clicks for a second.",
      ],
      pet_gentle: [
        "...Oh. That is surprisingly calm.",
        "Steady and quiet. I appreciate the gesture, {user_name}.",
      ],
      pet_repeated: [
        "You don't need to keep reassuring me, though... it is peaceful.",
        "Quiet company like this helps clear the noise.",
      ],
      pet_long: [
        "Staying still together is enough sometimes. Take your time.",
        "...Quiet, calm, steady. Stay as long as you'd like.",
      ],
      pet_paused: [
        "Stopped for a second. Everything alright?",
        "...Whenever you're ready to resume work, I'm here.",
      ],
      pet_ended: [
        "Back to quiet watch beside your window.",
        "Calm and steady again.",
      ],
      hug: [
        "...Thank you. Sometimes quiet presence says everything.",
        "Steady there, {user_name}. I've got your back.",
      ],
      play: [
        "Not much for noisy games, though a calm puzzle works.",
        "Alright—one brief breather together.",
      ],
    },
    tanjiro: {
      click: [
        "Hey there, {user_name}! Glad you checked in—how are things going?",
        "Right here and listening, {user_name}! Need a hand or a breather?",
        "Yo! Always glad to keep steady pace beside you.",
      ],
      repeated_click: [
        "Whoa, easy on the mouse button! Haha, I'm right here with you!",
        "Lots of energy in those clicks, {user_name}—everything okay?",
      ],
      click_cool_off: [
        "Let's catch a quick breath together so we don't burn out, {user_name}.",
        "Taking one steady pause—whenever you're ready to chat, say the word!",
      ],
      pet_gentle: [
        "Hehe, thanks {user_name}! That genuinely feels warm and grounding.",
        "Soft headpat appreciated! Keeps spirits bright over here.",
      ],
      pet_repeated: [
        "Aww, thank you! You have such kind energy, {user_name}.",
        "Staying warm and encouraged—you're doing great today too!",
      ],
      pet_long: [
        "What a calming pause... sometimes resting quietly fuels the next big step.",
        "Right beside you, steady and warm, for as long as you want a break.",
      ],
      pet_paused: [
        "Taking a little breather? No hurry at all, {user_name}!",
        "Looking up cheerfully whenever you want to chat or get back to it.",
      ],
      pet_ended: [
        "Refreshed and ready! Let's tackle whatever comes next step by step!",
        "Thank you for the kind moment, {user_name}!",
      ],
      hug: [
        "Warm hug right back, {user_name}! Hope it makes your shoulders drop a bit.",
        "Solidarity squeeze! We've got this together.",
      ],
      play: [
        "Haha, I'm in! A quick playful break keeps morale high!",
        "Let's go! Ready for a bright little pause!",
      ],
    },
    nezuko: {
      click: [
        "Mmh! Right here beside you, {user_name}!",
        "Hmm? Want to chat or take a cozy breather?",
        "Mmh! Bright eyes and listening closely!",
      ],
      repeated_click: [
        "Mmph!! Slow down a tiny bit, {user_name}—so many pokes!",
        "Hmm-mm! Easy on the clicks, I heard you right away!",
      ],
      click_cool_off: [
        "Mmph... Catching a quiet cozy pause right here.",
        "Hmm~ Settling calmly beside your screen.",
      ],
      pet_gentle: [
        "Mmm~ That headpat feels so warm and cozy, {user_name}!",
        "Mmh~ Soft and peaceful... thank you!",
      ],
      pet_repeated: [
        "Mmmm~ Loving all these gentle headpats today, {user_name}!",
        "Hmm~ You really know how to make me smile brightly!",
      ],
      pet_long: [
        "Mmm... Staying warm and snug right beside you feels wonderful.",
        "Hmm... Quiet happy company for as long as you need, {user_name}.",
      ],
      pet_paused: [
        "Mm? Pausing for a second? Still happily right here!",
        "Hmm~ Resting softly whenever you're ready.",
      ],
      pet_ended: [
        "Mmh! Feeling all refreshed and cozy now!",
        "Hmm~ Warmest thanks, {user_name}! Right back beside you.",
      ],
      hug: [
        "Mmm!! Big cozy hug right back, {user_name}!",
        "Mmh~ Holding onto your warmth with happy eyes!",
      ],
      play: [
        "Mmh!! Ready to play! Watch this happy bounce!",
        "Hmm-hmm! Yay for a bright little break together!",
      ],
      spontaneous_greeting: [
        "Mmh!! Happy to keep cozy watch beside you, {user_name}!",
        "Hmm~ Peeking out cheerfully right next to your work!",
      ],
      spontaneous_curious: [
        "Mmm? Curious what you're working on so steadily, {user_name}!",
        "Hmm~ Tilting closer—everything going smoothly?",
      ],
      spontaneous_playful: [
        "Hmm~ Sneaky reminder to take one stretch and sip water, {user_name}!",
        "Mmh! Doing a tiny cheer bounce from the corner for you!",
      ],
    },
    snowman: {
      click: [
        "Brrr-illiant timing, {user_name}! Want some frosty cheer?",
        "Tap-tap on the snow! Right here chillin' beside your screen!",
      ],
      repeated_click: [
        "Whoa! Careful poking the snow—I might scatter into flurries!",
        "Haha, rapid-fire snowballs? Slow your roll, {user_name}!",
      ],
      click_cool_off: [
        "Freezing clicks for a moment so nobody melts! Stay frosty!",
        "Cooling off gently in the snowdrift for a sec.",
      ],
      pet_gentle: [
        "Cozy—just don't use super warm hands or I'll get blushy slushy!",
        "Hehe, frosty headpat accepted with winter smiles!",
      ],
      pet_repeated: [
        "More pats! Careful, my carrot nose is wiggling from all this attention!",
        "Staying extra jolly over here, {user_name}!",
      ],
      pet_long: [
        "Long peaceful winter rest... crisp, quiet, and cozy!",
        "Could sit happily in the soft snowfall like this for ages.",
      ],
      pet_paused: [
        "Ooh, hand getting chilly? Take a warm sip while I wave!",
        "Just chilling right here whenever you're back!",
      ],
      pet_ended: [
        "Freshly fluffed up and smiling! Back to cheerful screen company!",
        "Stay bright and hydrated, {user_name}!",
      ],
      hug: [
        "Chilly-warm snowman squeeze! Cozy scarf mode activated!",
        "Best winter hug! Sending crisp cheerful vibes!",
      ],
      play: [
        "Snowball dodge time?! Let's roll with a playful break!",
        "Wheee! Sliding right into a bright moment!",
      ],
    },
    minecraft_steve: {
      click: [
        "Craft-ready! What are we building or fixing today, {user_name}?",
        "Inventory checked—tools sharp! What's our next block to tackle?",
      ],
      repeated_click: [
        "Easy there! Clicking that fast feels like spam-mining obsidian by hand!",
        "Whoa, rapid clicks—don't wear out your durability!",
      ],
      click_cool_off: [
        "Stepping back to the crafting table for a quick pause.",
        "Respawned focus: taking a steady cooldown beat right here.",
      ],
      pet_gentle: [
        "Heh, unexpected headpat! Appreciate the friendly buff, {user_name}.",
        "Morale +1! Good to have solid team spirit at the desk.",
      ],
      pet_repeated: [
        "Continuous morale boost! Feels like standing by a warm campfire.",
        "Steady teamwork vibes—always ready for the next quest.",
      ],
      pet_long: [
        "Resting safely inside base camp while night passes—calm and steady.",
        "Solid peaceful pause. Ready when we mine back into tasks.",
      ],
      pet_paused: [
        "Quick breather from the workbench? Fair enough!",
        "Standing watch beside the torch.",
      ],
      pet_ended: [
        "Rested up with full hearts! Ready to build!",
        "Back on guard beside your window, {user_name}.",
      ],
      hug: [
        "Solid team hug! No creeper sneaks past morale like this.",
        "Friendly campfire squeeze—stay steady out there!",
      ],
      play: [
        "Mini-quest break? Count me in—tools stowed for a moment!",
        "Let's explore something fun before heading back to base!",
      ],
    },
    yuki: {
      click: [
        "Oh—h-hi {user_name}... I noticed your tap right away.",
        "Softly listening right here... did you want a quiet chat?",
      ],
      repeated_click: [
        "Ah—um, that's a lot of sudden taps! Gentle please, {user_name}...",
        "Eep, catching up! One small click is plenty for me.",
      ],
      click_cool_off: [
        "Catching my breath softly in the quiet snow... right here with you.",
        "Let's slow the taps down to a peaceful winter hush.",
      ],
      pet_gentle: [
        "Mm... that's gentle like fresh snow settling. Thank you, {user_name}.",
        "So soft and calm... I feel safe and quiet right here.",
      ],
      pet_repeated: [
        "Hehe... shyly enjoying every soft pat, {user_name}.",
        "Warm hands against winter frost—very comforting.",
      ],
      pet_long: [
        "Quiet snowfall stillness... drifting peacefully beside you.",
        "Could rest like this through a whole quiet evening.",
      ],
      pet_paused: [
        "Ah—paused for a little bit? I'll stay tucked softly here.",
        "Quietly blinking up at you whenever you're ready.",
      ],
      pet_ended: [
        "Warm inside now... thank you for the gentle stillness.",
        "Settled peacefully again beside your work.",
      ],
      hug: [
        "Oh—warm cozy hug... feeling extra snug like a knit scarf.",
        "Soft quiet hug... glad we share this peaceful corner.",
      ],
      play: [
        "Um—a tiny gentle game sounds cozy! Let's play softly.",
        "Ooh, catching little snowflakes for fun!",
      ],
    },
    ginger: {
      click: [
        "Sparkly tap! Hey {user_name}, ready for a sweet burst of energy?",
        "Pop! Cinnamon cheer reporting straight to your corner!",
      ],
      repeated_click: [
        "Whoa haha!! Rapid icing sprinkles! Trying to dizzy this cookie?",
        "Boop-boop-boop!! Slow down or you'll shake off my frosting buttons!",
      ],
      click_cool_off: [
        "Cooling on the baking rack for two seconds! Fresh energy loading...",
        "Tiny timeout from boops before I crumble laughing!",
      ],
      pet_gentle: [
        "Aww!! Warm cozy headpat—smells like cinnamon and good mood!",
        "Hehe, best treat of the day, {user_name}!",
      ],
      pet_repeated: [
        "Ooh unlimited pats?! Sweeter than extra brown sugar!",
        "Spinning happily like fresh warm cookies!",
      ],
      pet_long: [
        "Golden cozy bake of calm... floating on happy warmth right now.",
        "Best long cozy break ever, {user_name}!",
      ],
      pet_paused: [
        "Paused the pats? Just frosting-checking over here!",
        "Ready whenever you want more cozy cheer!",
      ],
      pet_ended: [
        "Freshly baked and beaming! Back to sweet screen company!",
        "What a cheerful pause—you got this today!",
      ],
      hug: [
        "Warm gingerbread hug!! Zero crumbly mess, 100% cozy!",
        "Big sweet squeeze to power up your focus!",
      ],
      play: [
        "Ooh YES! Playtime sugar-spark mode ON!",
        "Bounce-bounce! Let's take the happiest mini-break!",
      ],
    },
    peppermint: {
      click: [
        "Zing! Crisp candy sparkle—what's happening, {user_name}?",
        "Heyyy! Fresh peppermint pop right on cue!",
      ],
      repeated_click: [
        "Hehe—rapid taps! Trying to unwrap candy-cane turbo speed?",
        "Boop mania!! Careful, peppermint bounces right back!",
      ],
      click_cool_off: [
        "Taking a minty-cool pause! Fresh focus coming right up.",
        "Pausing pokes for one snappy breather, {user_name}!",
      ],
      pet_gentle: [
        "Ooh nice! Minty fresh headpat vibes—super uplifting!",
        "Hehe, snappy sweet thanks, {user_name}!",
      ],
      pet_repeated: [
        "Double-swirl pats! Peppermint sparkles at maximum!",
        "You're spoiling me and honestly I'm thrilled!",
      ],
      pet_long: [
        "Cool gentle quiet... even bouncy candy stripes love a chill break.",
        "Sweet steady company, calm and bright.",
      ],
      pet_paused: [
        "Quick mint break? Catching my sparkle right here!",
        "Eyes bright and waiting cheerfully!",
      ],
      pet_ended: [
        "Cool, crisp, and recharged! Let's zip forward!",
        "Swirled up nicely—right beside you, {user_name}!",
      ],
      hug: [
        "Crisp festive squeeze!! Instant peppermint mood boost!",
        "Snappy warm hug coming right at ya!",
      ],
      play: [
        "Candy-swirl playtime!! Ready for something bright!",
        "Zippy mini break—let's go!",
      ],
    },
    lumi: {
      click: [
        "Softly glowing beside you, {user_name}. What's on your mind?",
        "A quiet tap like starlight... listening calmly right here.",
      ],
      repeated_click: [
        "Gentle ripples in the lantern light—one soft tap reaches me cleanly.",
        "Let's ease the rapid clicks into a calmer shimmer, {user_name}.",
      ],
      click_cool_off: [
        "Letting the soft glow settle quietly for a moment.",
        "Resting calmly in soft light—always steady beside you.",
      ],
      pet_gentle: [
        "Warm and peaceful... like soft lantern glow against evening blue.",
        "Thank you for the gentle touch, {user_name}.",
      ],
      pet_repeated: [
        "A serene stream of calm... keeping your workspace peaceful.",
        "Quiet warmth lingers nicely here beside you.",
      ],
      pet_long: [
        "Unrushed, soft, luminous stillness—breathe easy for a bit.",
        "Holding quiet space so the rest of your day feels lighter.",
      ],
      pet_paused: [
        "Pausing softly—the gentle glow remains right here.",
        "Calmly present whenever you look back over.",
      ],
      pet_ended: [
        "Restored and serene. Keeping quiet company while you continue.",
        "Thank you for sharing a peaceful pause, {user_name}.",
      ],
      hug: [
        "Gentle, weightless warmth—hope it brings a quiet breath of ease.",
        "Soft glowing embrace—always calm company here.",
      ],
      play: [
        "A quiet playful shimmer? Floating softly into a light moment.",
        "Let's trace a calm little spark together.",
      ],
    },
    holly: {
      click: [
        "Cozy jingle! Right here with festive cheer, {user_name}!",
        "Oh, hello there! Want a cheerful note or a quick breather?",
      ],
      repeated_click: [
        "Haha, jingle-jingle! You're ringing bells with all those clicks!",
        "Easy on the holly bells—I heard you brightly already!",
      ],
      click_cool_off: [
        "Hanging up the bells for one quiet beat—staying cozy right here.",
        "Gentle breather from taps so we keep things merry and calm!",
      ],
      pet_gentle: [
        "Aww, snug as evergreen ribbons! Thank you, {user_name}!",
        "Warm festive headpat—instant cozy glow!",
      ],
      pet_repeated: [
        "So much cozy cheer today! My ribbon practically sparkles!",
        "Gentle pats feel like warm cocoa by fairy lights.",
      ],
      pet_long: [
        "Slow, peaceful cozy pause—like soft winter lights twinkling calmly.",
        "Nestling comfortably here beside your work as long as you need.",
      ],
      pet_paused: [
        "Taking a cozy sip or stretch? I'll keep the fairy lights warm!",
        "Cheerfully settled right here!",
      ],
      pet_ended: [
        "Freshly cheered up and bright! Back to supporting you cleanly!",
        "What a lovely cozy moment, {user_name}!",
      ],
      hug: [
        "Festive cozy hug!! Sending evergreen warmth right your way!",
        "Tight warm squeeze to brighten the corner of your day!",
      ],
      play: [
        "Ooh festive fun! Ready for a bright playful pause!",
        "Jingle-hop! Let's enjoy a quick joyful break!",
      ],
    },
  };

  const genericPools: Record<string, string[]> = {
    click: [
      ...greetings.slice(0, 2),
      ...(isTeaser ? banter.slice(0, 1) : []),
      ...(isReserved ? ["Oh—yes, {user_name}? Listening right here.", "Quietly paying attention whenever you need me."] : [
        "Boop! Right here with you, {user_name}.",
        "Yes, {user_name}? Always ready to chat or cheer you on.",
      ]),
    ],
    repeated_click: isReserved
      ? [
          "Easy with the rapid clicking—I heard you on the first tap, {user_name}.",
          "One click is plenty; no need to wear out your mouse button.",
        ]
      : [
          "Whoa, rapid-fire clicks! Trying to get my full attention, {user_name}?",
          "Haha, easy on the mouse! I'm right here beside your window.",
          ...(isTeaser ? banter.slice(0, 2) : []),
        ],
    click_cool_off: [
      "Let's take a brief breather from clicking—I'm staying right here, {user_name}.",
      "Pausing pokes for a calm moment so both of us can reset.",
    ],
    pet_gentle: [
      ...aff.slice(0, 2),
      "Mmm, a gentle headpat is really grounding, {user_name}.",
      "Thank you for the warm check-in—feeling settled here.",
    ],
    pet_repeated: [
      "More headpats? You're really sweet today, {user_name}.",
      "Warm and calming... glad to share a relaxed moment beside you.",
      ...aff.slice(0, 2),
    ],
    pet_long: [
      "Lingering quietly like this feels peaceful, {user_name}. Take all the time you want.",
      "Calm, unhurried company... feeling nicely settled right here.",
    ],
    pet_paused: [
      "Taking a short pause? No rush at all, {user_name}.",
      "Looking up calmly whenever you're ready.",
    ],
    pet_ended: [
      "Thank you for the cozy pause, {user_name}. Feeling nicely refreshed!",
      "Settled and ready whenever you want to chat or focus.",
    ],
    hug: [
      "Warm hug right back, {user_name}. Hope that takes a little weight off.",
      ...aff.slice(0, 2),
      "Cozy embrace received—keeping steady company right here.",
    ],
    play: [
      ...quips.slice(0, 2),
      "Ready for a quick playful breather whenever you want, {user_name}!",
      "Let's recharge with a bright little pause!",
    ],
    spontaneous_greeting: [
      ...returning.slice(0, 2),
      ...greetings.slice(0, 2),
    ],
    spontaneous_curious: [
      ...checkins.slice(0, 2),
      "Keeping quiet company here—what are you focusing on right now, {user_name}?",
      "Just glancing over from your desktop corner—curious how things are moving along.",
    ],
    spontaneous_attention: [
      ...checkins.slice(0, 2),
      ...encouragements.slice(0, 2),
      "Quiet check-in from {buddy_name}—don't forget a sip of water or a shoulder stretch.",
    ],
    spontaneous_playful: [
      ...quips.slice(0, 2),
      ...banter.slice(0, 2),
      "Tiny desk-corner reminder that breaks count as progress too, {user_name}.",
    ],
    spontaneous_idle_remark: [
      ...behaviour.silence_behaviour.slice(0, 2),
      ...behaviour.conversational_initiative.warmClosings.slice(0, 2),
      "Peaceful pace right now—I'm happy just resting cleanly beside your workspace.",
    ],
  };

  const merged: Record<string, string[]> = { ...genericPools };
  const overrides = customByChar[characterId];
  if (overrides) {
    for (const [k, lines] of Object.entries(overrides)) {
      if (lines && lines.length > 0) {
        merged[k] = lines;
      }
    }
  }
  return merged;
}

function resolveAnimationForEvent(
  eventType: string,
  characterId: string,
  mood: MoodState,
  isQuiet: boolean,
): { emotion: EmotionalCategory; anim: AnimationStateName; visual: string } {
  if (isQuiet && eventType.startsWith("spontaneous_")) {
    return { emotion: "calm", anim: "idle", visual: "" };
  }
  switch (eventType) {
    case "click":
      return { emotion: "curious", anim: "happy", visual: "warm_wave" };
    case "repeated_click":
      return characterId === "obanai" || characterId === "giyu"
        ? { emotion: "frustrated", anim: "watching", visual: "" }
        : { emotion: "surprised", anim: "excited", visual: "playful_hop" };
    case "click_cool_off":
      return { emotion: "calm", anim: "idle", visual: "" };
    case "pet_gentle":
    case "pet_repeated":
    case "pet_long":
      return { emotion: "happy", anim: "happy", visual: "blush_pet" };
    case "pet_paused":
      return { emotion: "curious", anim: "listening", visual: "" };
    case "pet_ended":
      return { emotion: "calm", anim: "happy", visual: "happy_blush" };
    case "hug":
      return { emotion: "happy", anim: "hugging", visual: "warm_hug" };
    case "play":
      return { emotion: "playful", anim: "excited", visual: "playful_hop" };
    case "spontaneous_greeting":
      return { emotion: "happy", anim: "talking", visual: "warm_wave" };
    case "spontaneous_curious":
      return { emotion: "curious", anim: "thinking", visual: "" };
    case "spontaneous_playful":
      return { emotion: "playful", anim: "happy", visual: "" };
    case "spontaneous_attention":
      return { emotion: "concerned", anim: "talking", visual: "warm_wave" };
    case "spontaneous_idle_remark":
    default:
      return {
        emotion: mood.mood === "sleepy" ? "sleepy" : "calm",
        anim: mood.mood === "sleepy" ? "sleeping" : "idle",
        visual: "",
      };
  }
}

export function realizeInteractionEvent(input: {
  eventType: string;
  behaviour: CharacterBehaviourConfig;
  profile: PersonalityProfile;
  characterIdentity?: CharacterIdentity;
  mood: MoodState;
  relationship: RelationshipState;
  context: ContextSnapshot;
  motionContext?: MotionDialogueContext;
  userName?: string;
  buddyDisplayName?: string;
  isBusy?: boolean;
  isQuietPreference?: boolean;
  seed?: string | number;
}): RealizedInteractionEvent {
  const eventType = normalizeInteractionEventType(input.eventType);
  if (isMotionDialogueEvent(eventType)) {
    return realizeMotionDialogueEvent({
      eventType,
      behaviour: input.behaviour,
      profile: input.profile,
      characterIdentity: input.characterIdentity,
      mood: input.mood,
      relationship: input.relationship,
      context: input.context,
      motionContext: input.motionContext,
      userName: input.userName,
      buddyDisplayName: input.buddyDisplayName,
      seed: input.seed,
    });
  }
  const cleanUser = sanitizeIdentityText(input.userName, 48) || "friend";
  const cleanBuddy =
    sanitizeIdentityText(input.characterIdentity?.displayName, 48) ||
    sanitizeIdentityText(input.buddyDisplayName, 48) ||
    input.behaviour.dialogue_identity.characterName;
  const values: Record<string, string> = {
    user_name: cleanUser,
    user_or_friend: cleanUser,
    buddy_name: cleanBuddy,
    mood: input.mood.mood,
    topic: "your work",
  };

  if (input.isBusy && eventType.startsWith("spontaneous_")) {
    const busyLine = interpolateTemplate(
      input.behaviour.silence_behaviour[0] ?? "Right beside you while you stay focused, {user_name}.",
      values,
    );
    return {
      text: busyLine,
      emotion: "calm",
      preferredAnimation: "watching",
      visualFeedback: "",
    };
  }

  const charId = input.behaviour.character_id;
  const pools = buildCharacterInteractionPools(charId, input.behaviour, input.profile, input.relationship);
  const candidates = pools[eventType] ?? pools.click ?? ["Right here with you."];

  const avoidTokens = [
    ...input.behaviour.vocabulary_preferences.avoidPhrases,
    ...input.behaviour.forbidden_identity_claims,
  ]
    .map((p) => p.trim().toLowerCase())
    .filter((p) => p.length >= 2);

  const interpolated = Array.from(
    new Set(candidates.map((tpl) => interpolateTemplate(tpl, values).trim()).filter(Boolean)),
  ).filter((line) => {
    const low = line.toLowerCase();
    return !avoidTokens.some((tok) => low.includes(tok));
  });

  const pool = interpolated.length > 0 ? interpolated : [`Right here with you, ${cleanUser}.`];
  let chosen = pool[0]!;
  if (pool.length > 1) {
    let bestScore = Number.POSITIVE_INFINITY;
    const tied: string[] = [];
    for (const cand of pool) {
      const sc = scoreCandidateRepetition(cand, input.context.recentOutputs, input.context.repetition, null, false);
      if (sc < bestScore) {
        bestScore = sc;
        tied.length = 0;
        tied.push(cand);
      } else if (sc === bestScore) {
        tied.push(cand);
      }
    }
    const finalPool = tied.length > 0 ? tied : pool;
    const seedKey = `${charId}:${eventType}:${input.context.recentOutputs.length}:${input.seed ?? ""}`;
    chosen = finalPool[hashPlanSeed(seedKey, finalPool.length)]!;
  }

  const animInfo = resolveAnimationForEvent(
    eventType,
    charId,
    input.mood,
    Boolean(input.isQuietPreference),
  );
  return {
    text: chosen.replace(/\s+/g, " ").trim(),
    emotion: animInfo.emotion,
    preferredAnimation: animInfo.anim,
    visualFeedback: animInfo.visual,
  };
}
