# Changelog

All notable releases and packaging milestones for **Desktop Buddy** are recorded in this file.

The project follows `MAJOR.MINOR.PATCH` versioning synchronized across:
- `src/desktop_buddy/core/constants.py` (`APP_VERSION`)
- `pyproject.toml` (`project.version`)
- `packaging/version_info.txt`
- `packaging/desktop_buddy.iss` (`#define MyAppVersion`)

## [2.0.0] — Christmas × Demon Slayer Edition

**Release Title:** `Desktop Buddy v2.0.0 — Christmas × Demon Slayer Edition` (`v2.0.0`)

### Highlights
- **18 Built-in Companions (Christmas × Demon Slayer Expansion):** Full support for the 5 original companions (*Mochi*, *Byte*, *Bubbles*, *Boo*, *cutie gadhi*) plus 13 redesigned 2.5D animated chibi companions (*Snowball*, *Steve*, *Shinobu*, *Mitsuri*, *Obanai*, *Giyu*, *Tanjiro*, *Nezuko*, *Yuki*, *Ginger*, *Peppermint*, *Lumi*, *Holly*), Character Library discovery & preview, custom `.zip` pack import, and opt-in seasonal Christmas outfits (**OFF by default**).
- **Bundled Offline TypeScript Personality Engine & Node Runtime:** Ships compiled TypeScript personality intelligence (`personality_engine/dist/src/`) and standalone `node.exe` runtime inside the Windows bundle so multi-turn memory, dialogue planning, grounding, and character voices run natively out-of-the-box without installing Node.js or Python manually, with automatic offline Python fallback if `node.exe` is absent. Strictly 100% offline (`ONLINE_INTELLIGENCE_ENABLED = False`).
- **Authentic Character Voices & Offline Windows TTS:** Native Windows OneCore/SAPI5 speech via `PySide6.QtTextToSpeech` + `QtMultimedia`, tuned voice profiles, phonetic stage-action sanitization, and three user-selectable automatic speech modes (`Off`, `Replies Only`, `All`) honoring Quiet Mode, Busy Mode, Do Not Disturb, Quiet Hours, Paused, and Hidden Buddy states.
- **Anime Winter UI & Collision-Free Popups:** Unified Winter Wonderland theme, companion-colored chat accents, and collision-aware `SpeechBubble` positioning around `BuddyInteractionMenu` with temporary overlap hiding and automatic restore on close.
- **Standalone Windows Release Packaging:** Reproducible PyInstaller `onedir` bundle (`Desktop Buddy.exe`), per-user Inno Setup installer (`DesktopBuddy-Setup-2.0.0-win64.exe`), portable ZIP (`DesktopBuddy-Portable-2.0.0-win64.zip`), `SHA256SUMS.txt`, release manifest, and `THIRD_PARTY_NOTICES.md`.
