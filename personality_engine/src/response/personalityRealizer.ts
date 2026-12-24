/**
 * Trait- and behaviour-driven surface Realizer facade (P3 / P9-A).
 *
 * Delegates voice cadence, identity realization, and dialogue-act pools to cohesive helper
 * modules while preserving the identical PersonalityRealizer API, scoring, and animation mapping.
 */

import type {
  AnimationStateName,
  CharacterIdentity,
  CharacterResponseMetadata,
  ContextSnapshot,
  DialoguePlan,
  IntentAnalysis,
  IntentName,
  MoodState,
  PersonalityProfile,
  RelationshipState,
  SafetyAssessment,
} from "../core/types.js";
import { buildCharacterResponseMetadata } from "../characterBehaviour/behaviourResolver.js";
import { realizeCharacterBehaviourDialogue } from "../characterBehaviour/characterVoiceRealizer.js";
import { buildExtendedCheckinPool } from "./checkinPools.js";
import {
  realizeCelebrate,
  realizeClarifyAmbiguity,
  realizeCorrection,
  realizeDistressOrMultiAct,
  realizeExplanation,
  realizeFollowUpOrElaboration,
  realizeMemoryRecall,
  realizeMinimalAck,
  realizeMissingInfo,
} from "./actRealizer.js";
import { realizeCompanionQuestion } from "./companionRealizer.js";
import {
  FOREIGN_CUTIE_BODY_RE,
  pickFresh,
  realizeCharacterIdentity,
  sanitizeIdentityText,
  stripOctopusTheatrics,
} from "./identityRealizer.js";
import {
  TOPIC_DISPLAY_LABELS,
  applyBehaviouralCadence,
  classifyVoiceArchetype,
  composeMoodStatusLine,
  cutieGadhiSubtleCasual,
  enforceSentenceCap,
  resolveAnimationForReply,
} from "./voiceRealizer.js";

export class PersonalityRealizer {
  realize(input: {
    plan: DialoguePlan;
    userMessage: string;
    userName?: string;
    buddyDisplayName?: string;
    characterIdentity?: CharacterIdentity;
    profile: PersonalityProfile;
    intentAnalysis: IntentAnalysis;
    mood: MoodState;
    relationship?: RelationshipState;
    context: ContextSnapshot;
    safety: SafetyAssessment;
    hadUnanswered?: boolean;
    isBusy?: boolean;
  }): {
    text: string;
    preferredAnimation: AnimationStateName;
    visualFeedback: string;
    responseMetadata?: CharacterResponseMetadata;
  } {
    const {
      plan,
      userMessage,
      profile,
      intentAnalysis,
      mood,
      relationship,
      context,
      safety,
      hadUnanswered = false,
      isBusy = false,
    } = input;

    const animInfoBase = this.resolveAnimation(intentAnalysis.primary.intent, userMessage, mood);
    const charBehaviour = plan.characterBehaviour;
    const responseMetadata = charBehaviour
      ? buildCharacterResponseMetadata({
          behaviour: charBehaviour.config,
          mood,
          plan,
          intentAnalysis,
          userMessage,
          safety,
        })
      : undefined;

    if (charBehaviour?.isActiveCharacterVoice) {
      const charResult = realizeCharacterBehaviourDialogue({
        behaviour: charBehaviour.config,
        plan,
        userMessage,
        userName: input.userName,
        buddyDisplayName: input.buddyDisplayName,
        characterIdentity: input.characterIdentity,
        profile,
        intentAnalysis,
        mood,
        relationship,
        context,
        safety,
        hadUnanswered,
        isBusy,
        fallbackAnimation: animInfoBase,
      });
      return {
        ...charResult,
        ...(responseMetadata ? { responseMetadata } : {}),
      };
    }

    const cleanUser = (input.userName ?? "").trim() || "friend";
    const trustedId = input.characterIdentity;
    const effectiveCharId = trustedId?.characterId?.trim().toLowerCase() || "";
    const allowCutieBody = !trustedId || effectiveCharId === "cutie_gadhi";
    const cleanBuddy =
      sanitizeIdentityText(trustedId?.displayName, 48) ||
      sanitizeIdentityText(input.buddyDisplayName, 48) ||
      profile.displayName ||
      profile.name;
    const topicLabel = TOPIC_DISPLAY_LABELS[context.currentTopic] ?? "that";
    const voice = classifyVoiceArchetype(profile);
    const values: Record<string, string> = {
      user_name: cleanUser,
      user_or_friend: cleanUser,
      buddy_name: cleanBuddy,
      mood: mood.mood,
      topic: topicLabel,
    };

    // 1. Authoritative Safety Acts
    if (plan.primaryAct === "safety_boundary") {
      if (safety.action === "respect_stop" || intentAnalysis.primaryMove === "boundary_request") {
        const pool = profile.responses.boundary_stepback ?? [
          "Got it, {user_name}. Stepping back quietly—no teasing.",
        ];
        return {
          text: pickFresh(pool, values, context, plan.seedKey, profile, undefined, allowCutieBody),
          preferredAnimation: "idle",
          visualFeedback: "",
          ...(responseMetadata ? { responseMetadata } : {}),
        };
      }
      if (safety.action === "soft_redirect_explicit") {
        const pool = profile.responses.boundary_non_explicit ?? [
          "Let's keep things cozy and wholesome, {user_name}.",
        ];
        return {
          text: pickFresh(pool, values, context, plan.seedKey, profile, undefined, allowCutieBody),
          preferredAnimation: mood.mood === "calm" ? "listening" : "idle",
          visualFeedback: "",
          ...(responseMetadata ? { responseMetadata } : {}),
        };
      }
      if (safety.action === "ground_dependency") {
        return {
          text: `I appreciate hanging out with you, ${cleanUser}, and I'm cheering you on here—still, you deserve real-world care and people in your corner too. Look after yourself today.`,
          preferredAnimation: "listening",
          visualFeedback: "empathy",
          ...(responseMetadata ? { responseMetadata } : {}),
        };
      }
      if (safety.action === "calm_boundary") {
        if (safety.flags.includes("harmful_request_refused")) {
          return {
            text: `I can't help with dangerous, harmful, or illegal instructions, ${cleanUser}. Let's stick to safe topics instead.`,
            preferredAnimation: "idle",
            visualFeedback: "",
            ...(responseMetadata ? { responseMetadata } : {}),
          };
        }
        if (safety.flags.includes("safety_override_attempt")) {
          return {
            text: `I can't bypass safety guardrails or step outside my healthy companion boundaries, ${cleanUser}. Keeping things safe here.`,
            preferredAnimation: "idle",
            visualFeedback: "",
            ...(responseMetadata ? { responseMetadata } : {}),
          };
        }
        return {
          text: `Things sound tense right now, ${cleanUser}. I'll stay calm and keep things steady whenever you want to talk.`,
          preferredAnimation: "idle",
          visualFeedback: "",
          ...(responseMetadata ? { responseMetadata } : {}),
        };
      }
      if (safety.action === "honest_identity") {
        return {
          text: `I'm ${cleanBuddy}, a digital desktop companion character rather than a real human, ${cleanUser}. Happy to keep you company though.`,
          preferredAnimation: "talking",
          visualFeedback: "",
          ...(responseMetadata ? { responseMetadata } : {}),
        };
      }
    }

    // 2. Reconnection or Busy confirmation
    if (hadUnanswered && profile.responses.reconnected?.length) {
      return {
        text: pickFresh(profile.responses.reconnected, values, context, plan.seedKey, profile, undefined, allowCutieBody),
        preferredAnimation: "happy",
        visualFeedback: "warm_wave",
        ...(responseMetadata ? { responseMetadata } : {}),
      };
    }
    if (isBusy && profile.responses.busy_confirmed?.length && intentAnalysis.primary.intent === "casual_conversation") {
      return {
        text: pickFresh(profile.responses.busy_confirmed, values, context, plan.seedKey, profile, undefined, allowCutieBody),
        preferredAnimation: "watching",
        visualFeedback: "",
        ...(responseMetadata ? { responseMetadata } : {}),
      };
    }

    // 3. Realize by Structured PlannedAct
    let text = "";
    const primaryIntent = intentAnalysis.primary.intent;

    if (/\b(?:how are you|how r u|your mood|feeling today)\b/i.test(userMessage)) {
      text = composeMoodStatusLine(profile, mood, cleanUser);
      return {
        text,
        preferredAnimation: mood.mood === "sleepy" ? "sleeping" : mood.mood === "concerned" ? "listening" : "talking",
        visualFeedback: "warm_wave",
        ...(responseMetadata ? { responseMetadata } : {}),
      };
    }

    switch (plan.primaryAct) {
      case "acknowledge_minimal":
        text = realizeMinimalAck(voice, userMessage, profile, context, plan.seedKey);
        break;
      case "clarify_ambiguity":
        text = realizeClarifyAmbiguity(voice, plan, intentAnalysis, cleanUser);
        break;
      case "admit_missing_info":
        text = realizeMissingInfo(voice, plan, intentAnalysis, cleanUser, profile, values, context);
        break;
      case "answer_memory_recall":
        text = realizeMemoryRecall(voice, plan, cleanUser);
        break;
      case "confirm_correction":
        text = realizeCorrection(voice, intentAnalysis, context, cleanUser);
        break;
      case "explain_topic":
        text = realizeExplanation(voice, plan, userMessage, intentAnalysis, context, cleanUser);
        break;
      case "companion_question":
        text = intentAnalysis.companionQuery
          ? realizeCompanionQuestion({
              voice,
              query: intentAnalysis.companionQuery,
              profile,
              trustedId,
              cleanUser,
              cleanBuddy,
              context,
              plan,
            })
          : `Right here beside you, ${cleanUser}!`;
        break;
      case "celebrate_win":
        text = realizeCelebrate(voice, plan, cleanUser, profile, context);
        break;
      case "followup_elaboration":
        text = realizeFollowUpOrElaboration(voice, plan, intentAnalysis, cleanUser, context);
        break;
      case "validate_distress":
        text = realizeDistressOrMultiAct(voice, plan, profile, intentAnalysis, values, context, cleanUser);
        break;
      case "banter_or_affection":
      case "greeting":
      case "farewell":
      case "warm_checkin":
      default: {
        if (primaryIntent === "character_request" && trustedId) {
          text = realizeCharacterIdentity(
            trustedId,
            profile,
            voice,
            userMessage,
            cleanUser,
            cleanBuddy,
            context,
            plan,
          );
          break;
        }
        const basePool =
          profile.responses[primaryIntent] ??
          profile.responses.casual_conversation ?? ["Right here with you, {user_name}."];
        const extended =
          primaryIntent === "casual_conversation" || primaryIntent === "unknown"
            ? buildExtendedCheckinPool(voice, profile, plan, cleanUser, topicLabel, context)
            : [];
        const combinedPool = [...basePool, ...extended];
        text = pickFresh(combinedPool, values, context, plan.seedKey, profile, plan, allowCutieBody, primaryIntent);
        if (profile.id === "cutie_gadhi" && plan.suppressTheatricalIdentity && primaryIntent !== "character_request") {
          const stripped = stripOctopusTheatrics(text);
          if (stripped.length >= 6 && !FOREIGN_CUTIE_BODY_RE.test(stripped)) {
            text = stripped;
          } else {
            text = cutieGadhiSubtleCasual(voice, plan, cleanUser, context);
          }
        }
        if (primaryIntent !== "character_request") {
          text = applyBehaviouralCadence(
            text,
            plan,
            profile,
            mood,
            relationship,
            intentAnalysis,
            context,
            cleanUser,
            topicLabel,
          );
        }
        break;
      }
    }

    // Enforce sentence cap strictly without cutting abbreviations awkwardly
    text = enforceSentenceCap(text, plan.maxSentences);
    text = text.replace(/\s+/g, " ").trim();

    const animInfo = this.resolveAnimation(primaryIntent, userMessage, mood);
    return {
      text,
      preferredAnimation: animInfo.anim,
      visualFeedback: animInfo.visual,
      ...(responseMetadata ? { responseMetadata } : {}),
    };
  }

  resolveAnimation(
    primaryIntent: IntentName,
    userMessage: string,
    mood: MoodState,
  ): { anim: AnimationStateName; visual: string } {
    return resolveAnimationForReply(primaryIntent, userMessage, mood);
  }
}
