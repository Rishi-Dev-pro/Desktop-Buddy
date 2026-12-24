/**
 * Planned, personality-driven offline response composer (P3).
 * Delegates structured decision making to DialoguePlanner and behavioural expression
 * to PersonalityRealizer while preserving public compose() & resolveAnimation() contracts.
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
  ReferenceResolution,
  RelationshipState,
  SafetyAssessment,
} from "../core/types.js";
import { CharacterBehaviourResolver } from "../characterBehaviour/behaviourResolver.js";
import { PersonalityRealizer } from "./personalityRealizer.js";
import { DialoguePlanner } from "./responsePlanner.js";

export class ResponseComposer {
  readonly planner: DialoguePlanner;
  readonly realizer: PersonalityRealizer;
  readonly behaviourResolver: CharacterBehaviourResolver;

  constructor(
    planner = new DialoguePlanner(),
    realizer = new PersonalityRealizer(),
    behaviourResolver = new CharacterBehaviourResolver(),
  ) {
    this.planner = planner;
    this.realizer = realizer;
    this.behaviourResolver = behaviourResolver;
  }

  compose(input: {
    userMessage: string;
    userName?: string;
    buddyDisplayName?: string;
    characterId?: string | null;
    characterIdentity?: CharacterIdentity;
    profile: PersonalityProfile;
    intentAnalysis: IntentAnalysis;
    mood: MoodState;
    relationship?: RelationshipState;
    context: ContextSnapshot;
    safety: SafetyAssessment;
    referenceResolution?: ReferenceResolution | null;
    hadUnanswered?: boolean;
    isBusy?: boolean;
    seed?: string | number;
  }): {
    text: string;
    preferredAnimation: AnimationStateName;
    visualFeedback: string;
    plan: DialoguePlan;
    responseMetadata?: CharacterResponseMetadata;
  } {
    const characterBehaviour = this.behaviourResolver.resolve({
      characterId: input.characterId ?? input.characterIdentity?.characterId,
      characterIdentity: input.characterIdentity,
      profile: input.profile,
    });
    const plan = this.planner.plan({
      userMessage: input.userMessage,
      profile: input.profile,
      intentAnalysis: input.intentAnalysis,
      mood: input.mood,
      relationship: input.relationship,
      context: input.context,
      safety: input.safety,
      referenceResolution: input.referenceResolution,
      hadUnanswered: input.hadUnanswered,
      isBusy: input.isBusy,
      seed: input.seed,
      characterBehaviour,
    });

    const realized = this.realizer.realize({
      plan,
      userMessage: input.userMessage,
      userName: input.userName,
      buddyDisplayName: input.buddyDisplayName,
      characterIdentity: input.characterIdentity,
      profile: input.profile,
      intentAnalysis: input.intentAnalysis,
      mood: input.mood,
      relationship: input.relationship,
      context: input.context,
      safety: input.safety,
      hadUnanswered: input.hadUnanswered,
      isBusy: input.isBusy,
    });

    return {
      ...realized,
      plan,
    };
  }

  resolveAnimation(
    primaryIntent: IntentName,
    userMessage: string,
    mood: MoodState,
  ): { anim: AnimationStateName; visual: string } {
    return this.realizer.resolveAnimation(primaryIntent, userMessage, mood);
  }
}
