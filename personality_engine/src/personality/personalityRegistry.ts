/**
 * File-backed registry for the 8 built-in profiles and custom user-created profiles.
 */

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import type { PersonalityProfile, TraitConflictWarning } from "../core/types.js";
import { validateTraitConflicts } from "./personalityMixer.js";
import { ProfileValidationError, validateAndNormalizeProfile } from "./profileValidator.js";

function resolveDefaultPersonalitiesDir(): string {
  let cursor = path.dirname(fileURLToPath(import.meta.url));
  for (let i = 0; i < 6; i += 1) {
    const candidate = path.join(cursor, "personalities");
    if (fs.existsSync(candidate)) {
      return candidate;
    }
    const parent = path.dirname(cursor);
    if (parent === cursor) {
      break;
    }
    cursor = parent;
  }
  return path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../personalities");
}

const DEFAULT_PERSONALITIES_DIR = resolveDefaultPersonalitiesDir();

export { ProfileValidationError };

export class PersonalityRegistry {
  private readonly profiles = new Map<string, PersonalityProfile>();
  private readonly customDir: string | null;

  constructor(options: { personalitiesDir?: string; customDir?: string } = {}) {
    const dir = options.personalitiesDir ?? DEFAULT_PERSONALITIES_DIR;
    this.customDir = options.customDir ?? null;
    this.loadDirectory(dir, false);
    if (this.customDir && fs.existsSync(this.customDir)) {
      this.loadDirectory(this.customDir, true);
    }
  }

  private loadDirectory(dir: string, markCustom: boolean): void {
    if (!fs.existsSync(dir)) {
      return;
    }
    const entries = fs.readdirSync(dir).filter((f) => f.endsWith(".json")).sort();
    for (const file of entries) {
      const full = path.join(dir, file);
      const raw = JSON.parse(fs.readFileSync(full, "utf8")) as unknown;
      const normalized = this.normalizeProfile(raw, markCustom);
      this.profiles.set(normalized.id, normalized);
    }
  }

  normalizeProfile(profile: unknown, isCustom = false): PersonalityProfile {
    return validateAndNormalizeProfile(profile, isCustom);
  }

  get(profileId: string): PersonalityProfile | undefined {
    return this.profiles.get(String(profileId ?? "").trim().toLowerCase());
  }

  getOrDefault(profileId?: string): PersonalityProfile {
    if (profileId) {
      const found = this.get(profileId);
      if (found) {
        return found;
      }
    }
    return this.get("cutie_gadhi") ?? this.list()[0]!;
  }

  list(): PersonalityProfile[] {
    return [...this.profiles.values()];
  }

  registerCustomProfile(
    profile: unknown,
    options: { persist?: boolean } = {},
  ): { profile: PersonalityProfile; warnings: TraitConflictWarning[] } {
    const normalized = this.normalizeProfile(profile, true);
    const warnings = validateTraitConflicts(normalized.traits);
    this.profiles.set(normalized.id, normalized);

    if (options.persist && this.customDir) {
      fs.mkdirSync(this.customDir, { recursive: true });
      const target = path.join(this.customDir, `${normalized.id}.json`);
      fs.writeFileSync(target, JSON.stringify(normalized, null, 2), "utf8");
    }
    return { profile: normalized, warnings };
  }
}
