/**
 * Persistent Node.js NDJSON stdio bridge server (Phase 12).
 * Handles structured `{ id, method, params }` requests cleanly and shuts down gracefully on EOF/SIGTERM.
 */

import path from "node:path";
import readline from "node:readline";
import { pathToFileURL } from "node:url";
import { PersonalityEngine } from "../core/engine.js";
import { ONLINE_INTELLIGENCE_LOCKED } from "../providers/providerInterface.js";
import type { InteractionEventInput, PersonalityProfile, ProcessMessageInput, TraitWeights } from "../core/types.js";

export interface BridgeRequest {
  id: string;
  method: string;
  params?: Record<string, unknown>;
}

export interface BridgeResponse {
  id: string;
  ok: boolean;
  result?: unknown;
  error?: { code: string; message: string };
}

function parseCharacterIdentityParam(rawIdent: unknown) {
  if (!rawIdent || typeof rawIdent !== "object" || Array.isArray(rawIdent)) {
    return undefined;
  }
  const obj = rawIdent as Record<string, unknown>;
  const parsed = {
    characterId: String(obj.characterId ?? "").trim().slice(0, 48),
    displayName: String(obj.displayName ?? "").trim().slice(0, 48),
    description:
      typeof obj.description === "string" ? String(obj.description).trim().slice(0, 180) : undefined,
    tagline: typeof obj.tagline === "string" ? String(obj.tagline).trim().slice(0, 140) : undefined,
    artStyle: typeof obj.artStyle === "string" ? String(obj.artStyle).trim().slice(0, 48) : undefined,
    isBuiltin: Boolean(obj.isBuiltin),
    ...(obj.behaviourMetadata && typeof obj.behaviourMetadata === "object" && !Array.isArray(obj.behaviourMetadata)
      ? { behaviourMetadata: obj.behaviourMetadata as Record<string, unknown> }
      : {}),
  };
  return parsed.characterId ? parsed : undefined;
}

export async function dispatchBridgeRequest(
  engine: PersonalityEngine,
  req: BridgeRequest,
): Promise<BridgeResponse> {
  const id = String(req.id ?? "");
  const params = req.params ?? {};

  try {
    switch (req.method) {
      case "ping": {
        const onlineStatus = engine.getOnlineProviderStatus();
        const activeChar = engine.getActiveCharacterId();
        return {
          id,
          ok: true,
          result: {
            status: "ready",
            activeCharacterId: activeChar,
            activeProfile: engine.getActiveProfile().id,
            mood: engine.moodEngine.getState().mood,
            relationshipTier: engine.getRelationshipState(undefined, activeChar).tier,
            onlineProviderAvailable: onlineStatus.available,
            onlineModel: onlineStatus.model,
            rssBytes: process.memoryUsage().rss,
          },
        };
      }

      case "configure_online": {
        const status = engine.configureOnlineProvider(
          ONLINE_INTELLIGENCE_LOCKED
            ? {
                enabled: false,
                userConsentGranted: false,
                allowHistoryTransmission: false,
                clearApiKey: true,
              }
            : {
                enabled: params.enabled !== undefined ? Boolean(params.enabled) : undefined,
                userConsentGranted:
                  params.userConsentGranted !== undefined ? Boolean(params.userConsentGranted) : undefined,
                allowHistoryTransmission:
                  params.allowHistoryTransmission !== undefined ? Boolean(params.allowHistoryTransmission) : undefined,
                model: typeof params.model === "string" ? params.model : undefined,
                timeoutMs: typeof params.timeoutMs === "number" ? params.timeoutMs : undefined,
                maxCasualTokens: typeof params.maxCasualTokens === "number" ? params.maxCasualTokens : undefined,
                maxDetailedTokens: typeof params.maxDetailedTokens === "number" ? params.maxDetailedTokens : undefined,
                maxRequestsPerMinute:
                  typeof params.maxRequestsPerMinute === "number" ? params.maxRequestsPerMinute : undefined,
                apiKey: typeof params.apiKey === "string" ? params.apiKey : undefined,
                clearApiKey: Boolean(params.clearApiKey),
              },
        );
        // Never echo any API key back in bridge output
        return { id, ok: true, result: status };
      }

      case "list_profiles":
        return {
          id,
          ok: true,
          result: {
            profiles: engine.listProfiles().map((p) => ({
              id: p.id,
              name: p.name,
              displayName: p.displayName,
              tone: p.tone,
              humourStyle: p.humourStyle,
              traits: p.traits,
              custom: Boolean(p.custom),
            })),
          },
        };

      case "set_character": {
        const characterId = String(params.characterId ?? "");
        const profileId = typeof params.profileId === "string" ? params.profileId : undefined;
        const res = engine.switchCharacter(characterId, profileId);
        return {
          id,
          ok: true,
          result: {
            characterId: res.characterId,
            profileId: res.profile.id,
            displayName: res.profile.displayName,
            mood: res.mood,
            relationship: res.relationship,
            companionMemoryCount: engine.getMemoryItems(false, undefined, res.characterId).length,
          },
        };
      }

      case "set_profile": {
        const profileId = String(params.profileId ?? "");
        const res = engine.switchProfile(profileId);
        return {
          id,
          ok: true,
          result: {
            characterId: engine.getActiveCharacterId(),
            profileId: res.profile.id,
            displayName: res.profile.displayName,
            mood: engine.moodEngine.getState(),
            relationship: engine.getRelationshipState(undefined, engine.getActiveCharacterId()),
          },
        };
      }

      case "mix_traits": {
        const mixed = engine.mixTraits({
          baseProfileId: typeof params.baseProfileId === "string" ? params.baseProfileId : undefined,
          secondaryProfileId: typeof params.secondaryProfileId === "string" ? params.secondaryProfileId : undefined,
          traitOverrides: (params.traitOverrides as Partial<TraitWeights> | undefined) ?? undefined,
          blendRatio: typeof params.blendRatio === "number" ? params.blendRatio : undefined,
          customId: typeof params.customId === "string" ? params.customId : undefined,
          customName: typeof params.customName === "string" ? params.customName : undefined,
          saveCustom: Boolean(params.saveCustom),
        });
        return {
          id,
          ok: true,
          result: {
            profileId: mixed.profile.id,
            traits: mixed.profile.traits,
            warnings: mixed.warnings,
            compositionReport: mixed.compositionReport,
          },
        };
      }

      case "register_custom_profile": {
        const profile = params.profile as PersonalityProfile;
        if (!profile || typeof profile !== "object") {
          return { id, ok: false, error: { code: "INVALID_PARAMS", message: "Missing profile object." } };
        }
        const registered = engine.registerCustomProfile(profile, {
          activate: Boolean(params.activate),
          persist: Boolean(params.persist),
        });
        return {
          id,
          ok: true,
          result: { profileId: registered.profile.id, warnings: registered.warnings },
        };
      }

      case "process_message": {
        const characterIdentity = parseCharacterIdentityParam(params.characterIdentity);
        const msgInput: ProcessMessageInput = {
          userMessage: String(params.userMessage ?? ""),
          userName: typeof params.userName === "string" ? params.userName : undefined,
          buddyDisplayName: typeof params.buddyDisplayName === "string" ? params.buddyDisplayName : undefined,
          characterId:
            typeof params.characterId === "string" && params.characterId.trim()
              ? params.characterId
              : undefined,
          characterIdentity,
          profileId: typeof params.profileId === "string" ? params.profileId : undefined,
          hadUnanswered: Boolean(params.hadUnanswered),
          isBusy: Boolean(params.isBusy),
          recentMessages: Array.isArray(params.recentMessages) ? (params.recentMessages as string[]) : undefined,
          nowIso: typeof params.nowIso === "string" ? params.nowIso : undefined,
          seed: typeof params.seed === "string" || typeof params.seed === "number" ? params.seed : undefined,
          elapsedMinutesSinceLastTurn:
            typeof params.elapsedMinutesSinceLastTurn === "number" ? params.elapsedMinutesSinceLastTurn : undefined,
          conversationMode:
            params.conversationMode === "online" || params.conversationMode === "offline"
              ? params.conversationMode
              : undefined,
          newSession: typeof params.newSession === "boolean" ? params.newSession : undefined,
          persistMemory: typeof params.persistMemory === "boolean" ? params.persistMemory : undefined,
        };
        const reply = await engine.processMessage(msgInput);
        return { id, ok: true, result: reply };
      }

      case "process_interaction_event": {
        const characterIdentity = parseCharacterIdentityParam(params.characterIdentity);
        const evtInput: InteractionEventInput = {
          eventType: String(params.eventType ?? "click"),
          userName: typeof params.userName === "string" ? params.userName : undefined,
          buddyDisplayName: typeof params.buddyDisplayName === "string" ? params.buddyDisplayName : undefined,
          characterId:
            typeof params.characterId === "string" && params.characterId.trim()
              ? params.characterId
              : undefined,
          characterIdentity,
          profileId: typeof params.profileId === "string" ? params.profileId : undefined,
          interactionCount:
            typeof params.interactionCount === "number" ? params.interactionCount : undefined,
          streakCount: typeof params.streakCount === "number" ? params.streakCount : undefined,
          petDurationSeconds:
            typeof params.petDurationSeconds === "number" ? params.petDurationSeconds : undefined,
          motionContext:
            params.motionContext && typeof params.motionContext === "object" && !Array.isArray(params.motionContext)
              ? (params.motionContext as InteractionEventInput["motionContext"])
              : undefined,
          isBusy: Boolean(params.isBusy),
          isQuietPreference: Boolean(params.isQuietPreference),
          recentMessages: Array.isArray(params.recentMessages) ? (params.recentMessages as string[]) : undefined,
          nowIso: typeof params.nowIso === "string" ? params.nowIso : undefined,
          seed: typeof params.seed === "string" || typeof params.seed === "number" ? params.seed : undefined,
        };
        const reply = await engine.processInteractionEvent(evtInput);
        return { id, ok: true, result: reply };
      }

      case "get_state": {
        const cid =
          typeof params.characterId === "string" && params.characterId.trim()
            ? params.characterId
            : engine.getActiveCharacterId();
        return {
          id,
          ok: true,
          result: {
            activeCharacterId: cid,
            activeProfileId: engine.getActiveProfile().id,
            mood: engine.moodEngine.getState(),
            relationship: engine.getRelationshipState(undefined, cid),
            context: engine.contextManager.getSnapshot(),
            compositionReport: engine.getCompositionReport(),
            onlineProvider: engine.getOnlineProviderStatus(),
            memoryEnabled: engine.isMemoryEnabled(),
            companionMemoryCount: engine.getMemoryItems(false, undefined, cid).length,
          },
        };
      }

      case "clear_context": {
        const cid = typeof params.characterId === "string" && params.characterId.trim() ? params.characterId : undefined;
        engine.clearContext({
          preserveDurableMemory: Boolean(params.preserveDurableMemory),
          characterId: cid,
        });
        return { id, ok: true, result: { cleared: true, characterId: cid ?? null } };
      }

      case "set_memory_policy": {
        const policy = engine.setMemoryPolicy(Boolean(params.enabled));
        return { id, ok: true, result: policy };
      }

      case "get_memory": {
        const cid = typeof params.characterId === "string" && params.characterId.trim() ? params.characterId : undefined;
        const nowIso = typeof params.nowIso === "string" ? params.nowIso : undefined;
        const items = engine.getMemoryItems(Boolean(params.includeSuperseded), nowIso, cid);
        return {
          id,
          ok: true,
          result: {
            characterId: cid ?? engine.getActiveCharacterId(),
            memoryEnabled: engine.isMemoryEnabled(),
            items,
            snapshot: engine.companionMemory.exportSnapshot(nowIso, cid),
          },
        };
      }

      case "delete_memory_item": {
        const itemId = String(params.itemId ?? "").trim();
        const cid = typeof params.characterId === "string" && params.characterId.trim() ? params.characterId : undefined;
        if (!itemId) {
          return { id, ok: false, error: { code: "INVALID_PARAMS", message: "Missing itemId." } };
        }
        const deleted = engine.deleteMemoryItem(itemId, cid);
        return { id, ok: true, result: { deleted, items: engine.getMemoryItems(false, undefined, cid) } };
      }

      case "clear_memory": {
        const cid = typeof params.characterId === "string" && params.characterId.trim() ? params.characterId : undefined;
        engine.clearCompanionMemory(cid);
        return { id, ok: true, result: { cleared: true, characterId: cid ?? null } };
      }

      case "reload_memory": {
        const reloaded = engine.reloadCompanionMemory(
          typeof params.nowIso === "string" ? params.nowIso : undefined,
        );
        return {
          id,
          ok: true,
          result: { reloaded, items: engine.getMemoryItems(false) },
        };
      }

      case "reset_relationship": {
        const cid = typeof params.characterId === "string" && params.characterId.trim() ? params.characterId : undefined;
        const pid = typeof params.profileId === "string" && params.profileId.trim() ? params.profileId : undefined;
        if (cid) {
          engine.resetRelationship(cid, { scope: "character" });
          return { id, ok: true, result: { reset: true, characterId: cid, relationship: engine.getCharacterRelationshipState(cid) } };
        }
        engine.resetRelationship(pid, pid ? { scope: "profile" } : { scope: "all" });
        return { id, ok: true, result: { reset: true, relationship: engine.getRelationshipState(pid) } };
      }

      case "reload_relationship": {
        const reloaded = engine.reloadRelationship();
        return { id, ok: true, result: { reloaded, relationship: engine.getRelationshipState() } };
      }

      case "shutdown":
        engine.flushRelationship();
        return { id, ok: true, result: { shuttingDown: true } };

      default:
        return {
          id,
          ok: false,
          error: { code: "UNKNOWN_METHOD", message: `Unsupported method: ${String(req.method)}` },
        };
    }
  } catch (err) {
    return {
      id,
      ok: false,
      error: {
        code: "ENGINE_ERROR",
        message: err instanceof Error ? err.message : String(err),
      },
    };
  }
}

export function startStdioServer(engine?: PersonalityEngine): void {
  const memEnv = process.env.DESKTOP_BUDDY_MEMORY_ENABLED;
  const activeEngine =
    engine ??
    new PersonalityEngine({
      defaultCharacterId: process.env.DESKTOP_BUDDY_DEFAULT_CHARACTER_ID || null,
      relationshipStatePath: process.env.DESKTOP_BUDDY_RELATIONSHIP_STATE_PATH || null,
      companionMemoryPath: process.env.DESKTOP_BUDDY_COMPANION_MEMORY_PATH || null,
      memoryEnabled: memEnv === undefined ? true : memEnv !== "0" && memEnv.toLowerCase() !== "false",
    });
  const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
  let closed = false;
  let queue: Promise<void> = Promise.resolve();

  const shutdownCleanly = () => {
    if (closed) {
      return;
    }
    closed = true;
    activeEngine.flushRelationship();
    rl.close();
  };

  rl.on("line", (line) => {
    const trimmed = line.trim();
    if (!trimmed) {
      return;
    }
    // Process lines strictly in FIFO order so sync parse errors and async dispatches never reorder on stdout.
    queue = queue.then(async () => {
      let parsed: BridgeRequest;
      try {
        parsed = JSON.parse(trimmed) as BridgeRequest;
      } catch {
        process.stdout.write(
          `${JSON.stringify({ id: "", ok: false, error: { code: "INVALID_JSON", message: "Malformed JSON request." } })}\n`,
        );
        return;
      }

      const resp = await dispatchBridgeRequest(activeEngine, parsed);
      process.stdout.write(`${JSON.stringify(resp)}\n`);
      if (parsed.method === "shutdown") {
        shutdownCleanly();
      }
    }).catch((err) => {
      process.stdout.write(
        `${JSON.stringify({ id: "", ok: false, error: { code: "INTERNAL_ERROR", message: err instanceof Error ? err.message : String(err) } })}\n`,
      );
    });
  });

  rl.on("close", () => {
    closed = true;
    activeEngine.flushRelationship();
  });

  process.on("SIGTERM", shutdownCleanly);
  process.on("SIGINT", shutdownCleanly);
}

// Execute when invoked directly as CLI stdio sidecar
const isMain = Boolean(process.argv[1]) && import.meta.url === pathToFileURL(path.resolve(process.argv[1]!)).href;
if (isMain) {
  startStdioServer();
}
