# Phase 15.1 — Planning-Level 13-Character Intelligence

## 1. Beyond Template Swaps: Structural Dispositions (`characterBehaviour/characterPlannerProfiles.ts`)

Every one of the 13 expansion characters (`snowman`, `minecraft_steve`, `shinobu`, `mitsuri`, `obanai`, `giyu`, `tanjiro`, `nezuko`, `yuki`, `ginger`, `peppermint`, `lumi`, `holly`) now carries a distinct planning-level `CharacterPlanningDisposition`:

- **`StructuralOrder`** (`observe_first`, `empathy_first`, `direct_first`, `action_first`, `quiet_brief`) with character-specific alternate rotation (`selectCharacterOrder`) when adjacent turns repeat the same structural strategy or as Yuki warms up (`familiarity >= 0.45`).
- **`SupportGoal`** (`validate`, `comfort`, `help_solve`, `sit_quietly`, `distract_gently`, `respect_silence`, `celebrate`) distinguishing repeated task failure (`help_solve`), resigned shutdown (`sit_quietly` / `resignedCheckin`), anxious anticipation (`excited_nervous`), and humor-masked frustration (`frustrated_joking`).
- **Planning-Stage Question Bias & Explanation Framing**:
  - Terse characters (`obanai`, `giyu`, `nezuko`) keep concise technical framing (`"Direct point:"`, `"Briefly:"`, `"Mmm! *attentive nod*"`) without verbose tails, staying 100% distinct from `"In measured terms:"` (`shinobu`) or `"Honestly and clearly:"` (`tanjiro`) even on conceptual technical questions.

## 2. Observed 13-Character Differentiation & Nuance Behaviour

On shared prompts in `evaluation/run_phase15_1_eval.mjs`, all **13 / 13** expansion characters produced distinct replies on every tested dimension:
- Celebration (`"broooo i finally fixed that stupid bug"`): `13/13` unique
- Resigned chill (`"its fine whatever"`): `13/13` unique (0 inappropriate cheerleading; `suppressHumour: true`)
- Downplayed win (`"eh i finally solved the hard algorithm problem, no big deal i guess"`): `13/13` unique (`celebrate_win`)
- Dark debugging humour (`"haha my app just crashed for the 10th time lol i'm losing it"`): `13/13` unique (`validate_distress`, no missing-pronoun hallucination)
- Hinglish stress (`"yaar aaj mood thoda off hai, debug bhi nahi ho raha"`): `13/13` unique (`validate_distress`, no `character_request` collision)
- Technical (`"Explain how binary search works in C++ or Python."`): `13/13` unique (`explain_topic`)
- Past boundary (`"you know what happened yesterday?"`): `13/13` unique (`admit_missing_info`)

Cross-character identity boundaries (`forbidden_identity_claims` and `Cutie Gadhi` pink-octopus anatomy guards) reported **0 leaks** across all 5,200 evaluation checks and all 13,000 continuous stress-test turns.
