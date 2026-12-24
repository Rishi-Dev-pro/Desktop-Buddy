/**
 * Zero-dependency messy English & conservative Hinglish/code-switching NLU normalizer (Phase 15.1).
 * Used strictly on non-mutating NLU scoring copies so raw user names, stored memory values,
 * and privacy filters remain untouched.
 */

export interface NormalizedMessyResult {
  normalized: string;
  hadStretchedChars: boolean;
  hadHinglish: boolean;
}

const TYPO_AND_SLANG_MAP: ReadonlyArray<[RegExp, string]> = [
  [/\bmaknig\b/gi, "making"],
  [/\bsily\b/gi, "silly"],
  [/\bhii+\b/gi, "hi"],
  [/\bheyy+\b/gi, "hey"],
  [/\bchilin\b|\bchillin\b/gi, "chilling"],
  [/\bwth\b/gi, "with"],
  [/\bcoffeee+\b/gi, "coffee"],
  [/\bsmol\b/gi, "small"],
  [/\bquiett+\b/gi, "quiet"],
  [/\btonightt+\b/gi, "tonight"],
  [/\bmesy\b/gi, "messy"],
  [/\bgeting\b/gi, "getting"],
  [/\bjus\b/gi, "just"],
  [/\bnotes\b/gi, "notes"],
  [/\bbugg+\b/gi, "bug"],
  [/\bkk+\b/gi, "ok"],
  [/\bteh\b/gi, "the"],
  [/\brecieve\b/gi, "receive"],
  [/\bfinall?y\b/gi, "finally"],
  [/\btirred\b/gi, "tired"],
  [/\bfixd\b/gi, "fixed"],
  [/\bfeelng\b/gi, "feeling"],
  [/\btday\b/gi, "today"],
  [/\bcuz\b/gi, "because"],
  [/\bbecoz\b/gi, "because"],
  [/\bpls\b/gi, "please"],
  [/\bplz\b/gi, "please"],
  [/\bthx\b/gi, "thanks"],
  [/\btyvm\b/gi, "thank you"],
  [/\bnvm\b/gi, "nevermind"],
  [/\bidk\b/gi, "i don't know"],
  [/\bwanna\b/gi, "want to"],
  [/\bgonna\b/gi, "going to"],
  [/\bgotta\b/gi, "got to"],
  [/\bim\b/gi, "i'm"],
  [/\bdont\b/gi, "don't"],
  [/\bdidnt\b/gi, "didn't"],
  [/\bcant\b/gi, "can't"],
  [/\bwont\b/gi, "won't"],
  [/\bdoesnt\b/gi, "doesn't"],
  [/\bisnt\b/gi, "isn't"],
  [/\bits\s+(?=(?:fine|okay|ok|not|broken|working|failing|great|good|bad|hard|weird|annoying|whatever)\b)/gi, "it's "],
];

const HINGLISH_GLOSSES: ReadonlyArray<[RegExp, string]> = [
  [/\bmood\s+(?:thoda\s+)?(?:off|kharab)\s*(?:hai)?\b/gi, "feeling sad and low"],
  [/\bmann\s+(?:bilkul\s+)?off\s*(?:hai)?\b/gi, "feeling sad and low"],
  [/\blow\s+feel\s*(?:ho\s+raha(?:\s+hai)?)?\b/gi, "feeling sad and low"],
  [/\bdebug\s+bhi\s+nahi\s+ho\s+raha\b/gi, "debugging is failing"],
  [/\bfix(?:\s+hi)?\s+nahi\s+ho\s+raha\b/gi, "bug fix is failing"],
  [/\bchal\s+hi\s+nahi\s+raha\b/gi, "failing and broken"],
  [/\bnahi\s+ho\s+raha(?:\s+hai)?\b/gi, "struggling with it"],
  [/\bthak\s+gay[aei](?:\s+hoon)?\b/gi, "exhausted and stressed"],
  [/\bdimaag\s+(?:kharab|hang)(?:\s+ho\s+gaya)?\b/gi, "stressed and frustrated"],
  [/\btension\s+ho(?:\s+rahi(?:\s+hai)?)?\b/gi, "worried and anxious"],
  [/\bkuch\s+(?:samajh|acha)\s+nahi(?:\s+(?:aa|lag)\s+raha)?\b/gi, "overwhelmed and confused"],
  [/\bsamajh\s+nahi(?:\s+aa\s+raha)?\b/gi, "didn't understand"],
  [/\b(?:short|chhota)\s+rakho\b/gi, "keep replies short"],
  [/\b(?:batao|samjhao)\b/gi, "explain"],
  [/\bshukriya\b/gi, "thank you"],
  [/\bbahut\b/gi, "very"],
  [/\bthoda\b/gi, "a bit"],
  [/\b(?:yaar|bhai)\b/gi, "friend"],
  [/\baaj\b/gi, "today"],
];

export function normalizeMessyEnglish(raw: string): NormalizedMessyResult {
  const input = String(raw ?? "").trim();
  if (!input) {
    return { normalized: "", hadStretchedChars: false, hadHinglish: false };
  }

  let hadStretchedChars = false;
  let text = input.replace(/\b[A-Za-z]*([A-Za-z])\1{2,}[A-Za-z]*\b/g, (word) => {
    if (!/[aeiouy]/i.test(word)) {
      return word;
    }
    hadStretchedChars = true;
    return word.replace(/([A-Za-z])\1{2,}/g, "$1");
  });
  // Handle common double trailing typo like "exhaustedd" / "pleasee" -> strip doubled final consonant/vowel on >=7 char words if needed
  text = text.replace(/\b([a-z]{5,})(dd|ss|tt|nn|pp|ll|ee)\b/gi, (full, stem: string, dbl: string) => {
    if (/(?:bless|stress|guess|pass|less|still|small|agree|coffee|between)$/i.test(full)) {
      return full;
    }
    if (dbl.toLowerCase() === "dd" || dbl.toLowerCase() === "tt" || dbl.toLowerCase() === "nn") {
      hadStretchedChars = true;
      return `${stem}${dbl[0]!}`;
    }
    return full;
  });

  let hadHinglish = false;
  for (const [re, rep] of HINGLISH_GLOSSES) {
    if (re.test(text)) {
      hadHinglish = true;
      re.lastIndex = 0;
      text = text.replace(re, rep);
    }
  }

  for (const [re, rep] of TYPO_AND_SLANG_MAP) {
    text = text.replace(re, rep);
  }

  return {
    normalized: text.replace(/\s+/g, " ").trim(),
    hadStretchedChars,
    hadHinglish,
  };
}
