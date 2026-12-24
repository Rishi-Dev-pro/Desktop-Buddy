/**
 * Official Groq OpenAI-compatible Chat Completions provider (Phase 13).
 *
 * Security & Cost Guarantees:
 * - Strictly opt-in: inactive unless enabled === true, userConsentGranted === true, and non-empty API key configured.
 * - API key stays strictly inside private `#apiKey` field (never serialized, logged, or echoed in errors).
 * - Sliding per-minute & daily request counters prevent runaway API usage.
 * - Zero uncontrolled retries on errors: returns structured fallback reasons immediately for offline fallback.
 */

import type {
  OnlineProviderConfig,
  OnlineProviderGenerateInput,
  OnlineProviderInterface,
  OnlineProviderResponse,
} from "../core/types.js";
import { buildStructuredGroqPrompt } from "./promptBuilder.js";
import { DEFAULT_ONLINE_PROVIDER_CONFIG } from "./providerInterface.js";

export const DEFAULT_GROQ_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions";
export const DEFAULT_GROQ_MODEL = "llama-3.1-8b-instant";
export const SUPPORTED_GROQ_MODELS = [
  "llama-3.1-8b-instant",
  "llama-3.3-70b-versatile",
  "openai/gpt-oss-20b",
  "openai/gpt-oss-120b",
] as const;

export type FetchLike = typeof fetch;

export interface GroqProviderOptions extends Partial<OnlineProviderConfig> {
  apiKey?: string | null;
  fetchFn?: FetchLike;
}

export class GroqOnlineProvider implements OnlineProviderInterface {
  config: OnlineProviderConfig;
  #apiKey: string | null = null;
  private readonly fetchFn: FetchLike;
  private minuteTimestamps: number[] = [];
  private dayKey: string = new Date().toISOString().slice(0, 10);
  private dailyCount = 0;
  private totalErrors = 0;

  constructor(options: GroqProviderOptions = {}) {
    const { apiKey = null, fetchFn = globalThis.fetch, ...rest } = options;
    this.fetchFn = fetchFn;
    this.config = {
      ...DEFAULT_ONLINE_PROVIDER_CONFIG,
      ...rest,
      providerName: "groq",
      model: rest.model?.trim() || DEFAULT_GROQ_MODEL,
      endpointUrl: rest.endpointUrl?.trim() || DEFAULT_GROQ_ENDPOINT,
      enabled: Boolean(rest.enabled && rest.userConsentGranted),
    };
    this.setApiKey(apiKey);
  }

  setApiKey(apiKey: string | null | undefined): void {
    const cleaned = String(apiKey ?? "").trim();
    this.#apiKey = cleaned.length > 0 ? cleaned : null;
  }

  clearApiKey(): void {
    this.#apiKey = null;
  }

  hasApiKey(): boolean {
    return Boolean(this.#apiKey);
  }

  configure(updates: Partial<OnlineProviderConfig> & { apiKey?: string | null; clearApiKey?: boolean }): void {
    const { apiKey, clearApiKey, ...cfgUpdates } = updates;
    const nextEnabled = cfgUpdates.enabled !== undefined ? cfgUpdates.enabled : this.config.enabled;
    const nextConsent =
      cfgUpdates.userConsentGranted !== undefined ? cfgUpdates.userConsentGranted : this.config.userConsentGranted;

    this.config = {
      ...this.config,
      ...cfgUpdates,
      providerName: "groq",
      model: (cfgUpdates.model ?? this.config.model ?? DEFAULT_GROQ_MODEL).trim() || DEFAULT_GROQ_MODEL,
      endpointUrl: (cfgUpdates.endpointUrl ?? this.config.endpointUrl ?? DEFAULT_GROQ_ENDPOINT).trim() || DEFAULT_GROQ_ENDPOINT,
      timeoutMs: Math.max(1000, Math.min(30000, Number(cfgUpdates.timeoutMs ?? this.config.timeoutMs) || 8000)),
      maxCasualTokens: Math.max(30, Math.min(200, Number(cfgUpdates.maxCasualTokens ?? this.config.maxCasualTokens ?? 90))),
      maxDetailedTokens: Math.max(120, Math.min(1024, Number(cfgUpdates.maxDetailedTokens ?? this.config.maxDetailedTokens ?? 450))),
      maxRequestsPerMinute: Math.max(1, Math.min(60, Number(cfgUpdates.maxRequestsPerMinute ?? this.config.maxRequestsPerMinute ?? 15))),
      maxDailyRequests: Math.max(1, Math.min(2000, Number(cfgUpdates.maxDailyRequests ?? this.config.maxDailyRequests ?? 250))),
      enabled: Boolean(nextEnabled && nextConsent),
    };

    if (clearApiKey) {
      this.clearApiKey();
    } else if (apiKey !== undefined) {
      this.setApiKey(apiKey);
    }
  }

  isAvailable(): boolean {
    if (!this.config.enabled) {
      return false;
    }
    if (this.config.requiresUserConsent && !this.config.userConsentGranted) {
      return false;
    }
    return Boolean(this.#apiKey);
  }

  getUsageStats(): {
    requestsInLastMinute: number;
    dailyCount: number;
    maxRequestsPerMinute: number;
    maxDailyRequests: number;
    totalErrors: number;
  } {
    const now = Date.now();
    this.pruneUsageWindows(now);
    return {
      requestsInLastMinute: this.minuteTimestamps.length,
      dailyCount: this.dailyCount,
      maxRequestsPerMinute: this.config.maxRequestsPerMinute ?? 15,
      maxDailyRequests: this.config.maxDailyRequests ?? 250,
      totalErrors: this.totalErrors,
    };
  }

  private pruneUsageWindows(nowMs: number): void {
    const today = new Date(nowMs).toISOString().slice(0, 10);
    if (today !== this.dayKey) {
      this.dayKey = today;
      this.dailyCount = 0;
    }
    const cutoff = nowMs - 60_000;
    this.minuteTimestamps = this.minuteTimestamps.filter((ts) => ts >= cutoff);
  }

  private checkAndRecordRateBudget(nowMs: number): string | null {
    this.pruneUsageWindows(nowMs);
    const maxMin = this.config.maxRequestsPerMinute ?? 15;
    const maxDay = this.config.maxDailyRequests ?? 250;
    if (this.minuteTimestamps.length >= maxMin) {
      return "rate_budget_minute_exceeded";
    }
    if (this.dailyCount >= maxDay) {
      return "rate_budget_daily_exceeded";
    }
    this.minuteTimestamps.push(nowMs);
    this.dailyCount += 1;
    return null;
  }

  async generate(input: OnlineProviderGenerateInput): Promise<OnlineProviderResponse> {
    if (!this.config.enabled || (this.config.requiresUserConsent && !this.config.userConsentGranted)) {
      return {
        used: false,
        text: null,
        providerName: "groq",
        reason: "disabled_or_no_user_consent",
      };
    }

    if (!this.#apiKey) {
      return {
        used: false,
        text: null,
        providerName: "groq",
        reason: "missing_api_key",
      };
    }

    if (input.signal?.aborted) {
      return {
        used: false,
        text: null,
        providerName: "groq",
        reason: "cancelled",
      };
    }

    const budgetError = this.checkAndRecordRateBudget(Date.now());
    if (budgetError) {
      return {
        used: false,
        text: null,
        providerName: "groq",
        reason: budgetError,
      };
    }

    const built = buildStructuredGroqPrompt({
      userMessage: input.userMessage,
      profile: input.profile,
      mood: input.mood,
      context: input.context,
      relationship: input.relationship,
      intentAnalysis: input.intentAnalysis,
      userName: input.userName,
      buddyDisplayName: input.buddyDisplayName,
      allowHistoryTransmission: this.config.allowHistoryTransmission,
      maxCasualTokens: this.config.maxCasualTokens ?? 90,
      maxDetailedTokens: this.config.maxDetailedTokens ?? 450,
      baseTemperature: this.config.temperature ?? 0.7,
    });

    const model = this.config.model || DEFAULT_GROQ_MODEL;
    const endpoint = this.config.endpointUrl || DEFAULT_GROQ_ENDPOINT;
    const timeoutMs = this.config.timeoutMs || 8000;

    const timeoutController = new AbortController();
    let timedOut = false;
    const timer = setTimeout(() => {
      timedOut = true;
      timeoutController.abort();
    }, timeoutMs);

    const onExternalAbort = () => timeoutController.abort();
    if (input.signal) {
      input.signal.addEventListener("abort", onExternalAbort, { once: true });
    }

    const startedMs = performance.now();
    try {
      const resp = await this.fetchFn(endpoint, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${this.#apiKey}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          model,
          messages: built.messages,
          temperature: built.temperature,
          max_completion_tokens: built.maxCompletionTokens,
          stream: false,
        }),
        signal: timeoutController.signal,
      });

      const latencyMs = Number((performance.now() - startedMs).toFixed(2));
      if (!resp.ok) {
        this.totalErrors += 1;
        return {
          used: false,
          text: null,
          providerName: "groq",
          reason: mapGroqHttpStatusToReason(resp.status),
          model,
          latencyMs,
          detailRequested: built.detailRequested,
        };
      }

      let payload: unknown;
      try {
        payload = await resp.json();
      } catch {
        this.totalErrors += 1;
        return {
          used: false,
          text: null,
          providerName: "groq",
          reason: "malformed_response",
          model,
          latencyMs,
          detailRequested: built.detailRequested,
        };
      }

      const extracted = extractChoiceContent(payload);
      if (!extracted) {
        this.totalErrors += 1;
        return {
          used: false,
          text: null,
          providerName: "groq",
          reason: "empty_response",
          model,
          latencyMs,
          detailRequested: built.detailRequested,
        };
      }

      const usage = (payload as { usage?: { total_tokens?: unknown } })?.usage;
      const totalTokens = typeof usage?.total_tokens === "number" ? usage.total_tokens : undefined;

      return {
        used: true,
        text: extracted,
        providerName: "groq",
        reason: "ok",
        model,
        totalTokens,
        latencyMs,
        detailRequested: built.detailRequested,
      };
    } catch {
      this.totalErrors += 1;
      const reason = input.signal?.aborted
        ? "cancelled"
        : timedOut
          ? "network_timeout"
          : "network_error";
      return {
        used: false,
        text: null,
        providerName: "groq",
        reason,
        model,
        latencyMs: Number((performance.now() - startedMs).toFixed(2)),
        detailRequested: built.detailRequested,
      };
    } finally {
      clearTimeout(timer);
      if (input.signal) {
        input.signal.removeEventListener("abort", onExternalAbort);
      }
    }
  }
}

function mapGroqHttpStatusToReason(status: number): string {
  if (status === 401 || status === 403) return "invalid_api_key";
  if (status === 404) return "invalid_model";
  if (status === 429) return "rate_limited";
  if (status === 400 || status === 413 || status === 422) return "context_or_request_error";
  if (status >= 500) return "provider_unavailable";
  return `http_error_${status}`;
}

function extractChoiceContent(payload: unknown): string | null {
  if (!payload || typeof payload !== "object") {
    return null;
  }
  const choices = (payload as { choices?: unknown }).choices;
  if (!Array.isArray(choices) || choices.length === 0) {
    return null;
  }
  const first = choices[0] as { message?: { content?: unknown } } | undefined;
  const content = first?.message?.content;
  if (typeof content !== "string") {
    return null;
  }
  const trimmed = content.trim();
  return trimmed.length > 0 ? trimmed : null;
}
