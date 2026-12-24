/**
 * Combined frozen registry of all 13 expansion CharacterBehaviour configurations.
 */

import { deepFreezeBehaviour, validateAndNormalizeCharacterBehaviour } from "./behaviourSchema.js";
import { CHRISTMAS_PRESETS } from "./presetsChristmas.js";
import { ORIGINAL_AND_ANIME_PRESETS } from "./presetsOriginalAndAnime.js";
import { normalizeCharacterId, type CharacterBehaviourConfig } from "../core/types.js";

const _ALL_RAW: readonly CharacterBehaviourConfig[] = [
  ...ORIGINAL_AND_ANIME_PRESETS,
  ...CHRISTMAS_PRESETS,
];

const _FROZEN_PRESETS = new Map<string, CharacterBehaviourConfig>(
  _ALL_RAW.map((cfg) => [cfg.character_id, deepFreezeBehaviour(cfg)]),
);

export const EXPANSION_CHARACTER_IDS: readonly string[] = Array.from(_FROZEN_PRESETS.keys());

export function getExpansionBehaviourPreset(characterId: string | null | undefined): CharacterBehaviourConfig | undefined {
  const clean = normalizeCharacterId(characterId);
  if (!clean) return undefined;
  return _FROZEN_PRESETS.get(clean);
}

export function listExpansionBehaviourPresets(): CharacterBehaviourConfig[] {
  return [..._FROZEN_PRESETS.values()];
}

export { validateAndNormalizeCharacterBehaviour };
