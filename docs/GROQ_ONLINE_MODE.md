# Online Conversation Mode & Groq Configuration (Paused / Globally Locked)

> [!IMPORTANT]
> **Status:** Online intelligence is **paused and globally locked** (`ONLINE_INTELLIGENCE_ENABLED = False` / `ONLINE_INTELLIGENCE_LOCKED = true`). Desktop Buddy operates 100% locally offline and does not expose API-key configuration or online-mode controls in the UI, and does not send any Groq API requests. The Phase 13 provider/credential modules remain preserved in the repository for future reactivation.

Desktop Buddy stays **100% offline by default**. When explicitly enabled with your consent, **Online Mode** pairs the local TypeScript Personality Engine (personality traits, mood, relationship state, bounded context, and safety guardrails) with Groq's high-speed OpenAI-compatible Chat Completions API (`https://api.groq.com/openai/v1/chat/completions`).

---

## 1. Obtaining a Groq API Key
1. Sign in to the [Groq Console](https://console.groq.com/).
2. Navigate to **API Keys** and create a new secret key (`gsk_...`).
3. Keep the key private—Desktop Buddy never bundles or shares API keys.

---

## 2. Configuring the API Key Securely
- Open Desktop Buddy **Settings -> Privacy & Data -> Online Conversation Mode (Optional Groq AI)**.
- Paste your key into the password-masked API key input and click **Save Key**.
- The key is written directly to **Windows Credential Manager** (`DesktopBuddy/GroqApiKey`) and immediately cleared from the text box.
- **Development Fallback:** If no key is saved in Windows Credential Manager, Desktop Buddy checks the `GROQ_API_KEY` environment variable.
- Keys are **never** stored in `settings.json`, backup ZIP archives, diagnostic logs, crash reports, or UI labels (UI displays masked previews such as `gsk_********1234`).

---

## 3. Activating Online Mode & Returning to Offline Mode
- **Activate Online Mode:**
  1. Save a valid Groq API key (or set `GROQ_API_KEY`).
  2. Check **"I consent to sending sanitized chat text & active companion persona to Groq when Online Mode is selected"**.
  3. Switch **Conversation mode** to **Online Mode (Groq AI with local safety fallback)**.
- **Return to Offline Mode / Disable Completely:**
  - Switch **Conversation mode** back to **Offline Mode (Local Default)** and/or uncheck the consent box. Desktop Buddy immediately stops all outbound Groq requests while keeping all 8 personalities, moods, and relationships functional locally.

---

## 4. Removing the Saved Credential
- Click **Remove Key** inside **Settings -> Privacy & Data**, or run credential deletion via Windows Credential Manager (`DesktopBuddy/GroqApiKey`).

---

## 5. Model Selection & Fallback Behaviour
- **Default Model:** `llama-3.1-8b-instant` (fast, concise responses, configurable in Settings among `llama-3.1-8b-instant`, `llama-3.3-70b-versatile`, `openai/gpt-oss-20b`, and `openai/gpt-oss-120b`).
- **Response Length Policy:** Casual conversation asks for short natural replies (1 sentence / ~3–15 words; 1–2 sentences for emotional support) and expands cleanly only when you ask for explanations or technical help.
- **Automatic Graceful Fallback:** On missing/invalid keys, rate limits (`429`), provider outages, network timeouts (`8s` default), malformed/empty responses, minute/daily request budget limits, or unsafe/inconsistent outputs caught by local `SafetyGuard`, Desktop Buddy automatically falls back to the local offline engine and notifies you cleanly in Chat without freezing the UI or retrying endlessly.

---

## 6. Data Sent vs. Local Data
- **Sent to Groq (only in consented Online Mode when local SafetyGuard allows):** Active personality identity/style instructions, temporary mood, abstract relationship tier (`stranger_new` .. `close_companion`), non-PII topic tag, sanitized recent turns (`<= 6` turns, optional toggle), and your current chat message.
- **Always Local Only:** Your Groq API key, `settings.json`, `relationship_state.json`, full `conversation_history.json`, tasks/timers/focus data, desktop idle timing, Raw Input keyboard timing headers, and custom character packs.
