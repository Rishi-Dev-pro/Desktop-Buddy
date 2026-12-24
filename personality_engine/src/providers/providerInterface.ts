/**
 * Abstract future-ready Online Provider boundary.
 * Disabled by default; requires explicit user enablement & consent.
 */

import type {
  OnlineProviderConfig,
  OnlineProviderGenerateInput,
  OnlineProviderInterface,
  OnlineProviderResponse,
} from "../core/types.js";

export const ONLINE_INTELLIGENCE_LOCKED = true;

export const DEFAULT_ONLINE_PROVIDER_CONFIG: OnlineProviderConfig = {
  enabled: false,
  providerName: "none",
  requiresUserConsent: true,
  userConsentGranted: false,
  allowHistoryTransmission: false,
  timeoutMs: 8000,
  fallbackToOffline: true,
  model: "llama-3.1-8b-instant",
  maxCasualTokens: 90,
  maxDetailedTokens: 450,
  temperature: 0.7,
  maxRequestsPerMinute: 15,
  maxDailyRequests: 250,
};

export class DisabledOnlineProvider implements OnlineProviderInterface {
  readonly config: OnlineProviderConfig;

  constructor(overrides: Partial<OnlineProviderConfig> = {}) {
    this.config = {
      ...DEFAULT_ONLINE_PROVIDER_CONFIG,
      ...overrides,
      // Safety invariant: online provider stays inactive without explicit enable + consent.
      enabled: Boolean(overrides.enabled && overrides.userConsentGranted),
    };
  }

  isAvailable(): boolean {
    if (!this.config.enabled) {
      return false;
    }
    if (this.config.requiresUserConsent && !this.config.userConsentGranted) {
      return false;
    }
    return false;
  }

  async generate(_input: OnlineProviderGenerateInput): Promise<OnlineProviderResponse> {
    if (!this.config.enabled || !this.config.userConsentGranted) {
      return {
        used: false,
        text: null,
        providerName: this.config.providerName,
        reason: "disabled_or_no_user_consent_offline_fallback",
      };
    }
    return {
      used: false,
      text: null,
      providerName: this.config.providerName,
      reason: "offline_only_provider_stub",
    };
  }
}
