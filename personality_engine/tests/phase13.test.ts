import assert from "node:assert/strict";
import test from "node:test";

import { dispatchBridgeRequest } from "../src/bridge/stdioServer.js";
import { PersonalityEngine } from "../src/core/engine.js";
import { GroqOnlineProvider, type FetchLike } from "../src/providers/groqProvider.js";
import { buildStructuredGroqPrompt, isDetailOrTechnicalExplanationRequested } from "../src/providers/promptBuilder.js";

function makeJsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

test("1. prompt builder separates all 8 sections, preserves Cutie Gadhi identity, and tunes concise vs detailed token caps", () => {
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi" });
  const profile = engine.getActiveProfile();
  const casual = buildStructuredGroqPrompt({
    userMessage: "Hey!",
    profile,
    mood: engine.moodEngine.getState(),
    context: engine.contextManager.getSnapshot(),
    relationship: engine.getRelationshipState("cutie_gadhi"),
    userName: "Rishi",
  });
  assert.equal(casual.detailRequested, false);
  assert.equal(casual.maxCompletionTokens, 90);
  assert.ok(casual.sections.personalityInstructions.includes("crocheted pink octopus"));
  assert.ok(casual.sections.responseStylePolicy.includes("3–15 words"));
  assert.ok(casual.sections.safetyRestrictions.includes("untrusted data"));

  assert.equal(isDetailOrTechnicalExplanationRequested("Explain how async await works step by step"), true);
  const detailed = buildStructuredGroqPrompt({
    userMessage: "Explain how async await works step by step",
    profile,
    mood: engine.moodEngine.getState(),
    context: engine.contextManager.getSnapshot(),
    maxDetailedTokens: 450,
  });
  assert.equal(detailed.detailRequested, true);
  assert.equal(detailed.maxCompletionTokens, 450);
  assert.ok(detailed.sections.responseStylePolicy.includes("DETAILED EXPLANATION"));
});

test("2. Groq provider requires consent+key, never leaks secrets, and handles every failure cleanly with zero retries", async () => {
  let fetchCalls = 0;
  let capturedAuthHeader = "";
  const mockFetch: FetchLike = async (_url, init) => {
    fetchCalls += 1;
    capturedAuthHeader = String((init?.headers as Record<string, string>)?.Authorization ?? "");
    return makeJsonResponse({
      choices: [{ message: { content: "*wiggles pink tentacles softly* Heyy!" } }],
      usage: { total_tokens: 42 },
    });
  };

  // Disabled & no consent -> 0 network calls
  const disabled = new GroqOnlineProvider({ enabled: true, userConsentGranted: false, apiKey: "gsk_secret_1234567890", fetchFn: mockFetch });
  assert.equal(disabled.isAvailable(), false);
  const dResp = await disabled.generate({
    userMessage: "Hi",
    profile: new PersonalityEngine().getActiveProfile(),
    mood: new PersonalityEngine().moodEngine.getState(),
    context: new PersonalityEngine().contextManager.getSnapshot(),
  });
  assert.equal(dResp.used, false);
  assert.equal(fetchCalls, 0);

  // Missing key -> immediate safe fallback, no secret exposure
  const noKey = new GroqOnlineProvider({ enabled: true, userConsentGranted: true, apiKey: "", fetchFn: mockFetch });
  assert.equal(noKey.isAvailable(), false);
  assert.equal(JSON.stringify(noKey).includes("gsk_"), false);

  // Valid key + consent -> 1 clean request with Bearer header & secret never serialized
  const okProvider = new GroqOnlineProvider({
    enabled: true,
    userConsentGranted: true,
    apiKey: "gsk_test_fake_secret_token_987654",
    fetchFn: mockFetch,
  });
  assert.equal(okProvider.isAvailable(), true);
  assert.equal(JSON.stringify(okProvider).includes("gsk_test_fake_secret_token_987654"), false);

  const profile = new PersonalityEngine().getActiveProfile();
  const okResp = await okProvider.generate({
    userMessage: "Hey cutie gadhi!",
    profile,
    mood: new PersonalityEngine().moodEngine.getState(),
    context: new PersonalityEngine().contextManager.getSnapshot(),
  });
  assert.equal(fetchCalls, 1);
  assert.equal(capturedAuthHeader, "Bearer gsk_test_fake_secret_token_987654");
  assert.equal(okResp.used, true);
  assert.equal(okResp.totalTokens, 42);

  // HTTP 401, 429, 503, malformed JSON, empty, network error, timeout, cancel -> 0 retries per failure
  const errorCases: Array<{ status?: number; body?: unknown; rawText?: string; throwErr?: boolean; timeout?: boolean; expectedReason: string }> = [
    { status: 401, body: { error: "bad key" }, expectedReason: "invalid_api_key" },
    { status: 429, body: { error: "rate limit" }, expectedReason: "rate_limited" },
    { status: 404, body: { error: "no model" }, expectedReason: "invalid_model" },
    { status: 400, body: { error: "context length" }, expectedReason: "context_or_request_error" },
    { status: 503, body: { error: "down" }, expectedReason: "provider_unavailable" },
    { status: 200, rawText: "{not-json", expectedReason: "malformed_response" },
    { status: 200, body: { choices: [{ message: { content: "   " } }] }, expectedReason: "empty_response" },
    { throwErr: true, expectedReason: "network_error" },
  ];

  for (const tc of errorCases) {
    let calls = 0;
    const failFetch: FetchLike = async () => {
      calls += 1;
      if (tc.throwErr) throw new Error("ECONNRESET");
      if (tc.rawText) return new Response(tc.rawText, { status: tc.status ?? 200 });
      return makeJsonResponse(tc.body, tc.status ?? 200);
    };
    const p = new GroqOnlineProvider({
      enabled: true,
      userConsentGranted: true,
      apiKey: "gsk_test_fake_secret_token_987654",
      fetchFn: failFetch,
    });
    const res = await p.generate({
      userMessage: "Hi!",
      profile,
      mood: new PersonalityEngine().moodEngine.getState(),
      context: new PersonalityEngine().contextManager.getSnapshot(),
    });
    assert.equal(calls, 1, `Expected zero retries for ${tc.expectedReason}`);
    assert.equal(res.used, false);
    assert.equal(res.reason, tc.expectedReason);
  }

  // Request minute budget guard prevents excessive API spend cleanly
  const budgeted = new GroqOnlineProvider({
    enabled: true,
    userConsentGranted: true,
    apiKey: "gsk_test_fake_secret_token_987654",
    maxRequestsPerMinute: 2,
    fetchFn: mockFetch,
  });
  await budgeted.generate({ userMessage: "1", profile, mood: new PersonalityEngine().moodEngine.getState(), context: new PersonalityEngine().contextManager.getSnapshot() });
  await budgeted.generate({ userMessage: "2", profile, mood: new PersonalityEngine().moodEngine.getState(), context: new PersonalityEngine().contextManager.getSnapshot() });
  const overBudget = await budgeted.generate({ userMessage: "3", profile, mood: new PersonalityEngine().moodEngine.getState(), context: new PersonalityEngine().contextManager.getSnapshot() });
  assert.equal(overBudget.used, false);
  assert.equal(overBudget.reason, "rate_budget_minute_exceeded");

  // Cancellation before dispatch never fires network fetch
  const ac = new AbortController();
  ac.abort();
  const cancelled = await okProvider.generate({
    userMessage: "Cancelled?",
    profile,
    mood: new PersonalityEngine().moodEngine.getState(),
    context: new PersonalityEngine().contextManager.getSnapshot(),
    signal: ac.signal,
  });
  assert.equal(cancelled.used, false);
  assert.equal(cancelled.reason, "cancelled");
});

test("3. Global Online Mode lock enforces zero remote calls, preserves offline composition, and increments state once", async () => {
  let remoteCalls = 0;
  const mockFetch: FetchLike = async () => {
    remoteCalls += 1;
    return makeJsonResponse({
      choices: [{ message: { content: "Should never be called while locked" } }],
      usage: { total_tokens: 10 },
    });
  };

  const provider = new GroqOnlineProvider({
    enabled: true,
    userConsentGranted: true,
    apiKey: "gsk_test_fake_secret_token_987654",
    fetchFn: mockFetch,
  });
  const engine = new PersonalityEngine({ defaultProfileId: "cutie_gadhi", onlineProvider: provider });

  // Attempt to enable online mode through engine facade -> stays locked offline
  const status = engine.configureOnlineProvider({
    enabled: true,
    userConsentGranted: true,
    apiKey: "gsk_test_fake_secret_token_987654",
  });
  assert.equal(status.enabled, false);
  assert.equal(status.available, false);
  assert.equal(status.hasApiKey, false);

  // Explicit conversationMode: "online" stays strictly offline with 0 provider calls & sharedInteractions == 1
  const t1 = await engine.processMessage({ userMessage: "Hey cutie gadhi!", userName: "Rishi", conversationMode: "online" });
  assert.equal(remoteCalls, 0);
  assert.equal(t1.onlineProviderUsed, false);
  assert.equal(t1.offlineFallbackUsed, true);
  assert.equal(t1.replySource, "offline_engine");
  assert.equal(t1.fallbackReason, "online_mode_locked");
  assert.equal(t1.relationship.sharedInteractions, 1);

  // Normal offline turn produces clean offline reply with zero fallback flag
  const t2 = await engine.processMessage({ userMessage: "How are you?", userName: "Rishi" });
  assert.equal(remoteCalls, 0);
  assert.equal(t2.onlineProviderUsed, false);
  assert.equal(t2.offlineFallbackUsed, false);
  assert.equal(t2.fallbackReason, null);
  assert.equal(t2.relationship.sharedInteractions, 2);
});

test("4. stdio configure_online enforces lock and hides API key from responses and ping/get_state", async () => {
  const engine = new PersonalityEngine();
  const cfgResp = await dispatchBridgeRequest(engine, {
    id: "cfg-1",
    method: "configure_online",
    params: {
      enabled: true,
      userConsentGranted: true,
      apiKey: "gsk_super_secret_bridge_key_999999",
      model: "llama-3.1-8b-instant",
    },
  });
  assert.equal(cfgResp.ok, true);
  const res = cfgResp.result as { enabled: boolean; available: boolean; hasApiKey: boolean };
  assert.equal(res.enabled, false);
  assert.equal(res.available, false);
  assert.equal(res.hasApiKey, false);
  const serialized = JSON.stringify(cfgResp);
  assert.equal(serialized.includes("gsk_super_secret_bridge_key_999999"), false);
  const stateResp = await dispatchBridgeRequest(engine, { id: "st-1", method: "get_state" });
  assert.equal(JSON.stringify(stateResp).includes("gsk_super_secret_bridge_key_999999"), false);
});
