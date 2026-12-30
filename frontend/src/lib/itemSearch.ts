/** Fuzzy, partial, word-order-independent filtering for the item catalog. */

type SearchableItem = { name: string; category: string; sku: string | null };

export type ItemSearchResult<T> = {
  items: T[];
  /** True when nothing matched every word and items matching some words are shown. */
  loose: boolean;
};

const FILLER_WORDS = new Set(["a", "an", "and", "the", "of", "for", "with"]);

// Scores below this are typo-tolerant matches; at or above are literal ones.
const LITERAL = 50;

function tokenize(text: string): string[] {
  return text
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
    .replace(/['’]/g, "")
    .split(/[^\p{L}\p{N}]+/u)
    .filter(Boolean);
}

function singular(word: string): string {
  if (word.length <= 3) return word;
  let stem = word;
  if (/(ch|sh|x|ss|z)es$/.test(word)) stem = word.slice(0, -2);
  else if (word.endsWith("s") && !word.endsWith("ss")) stem = word.slice(0, -1);
  // "batteries"/"battery" and "pinnies"/"pinnie" both reduce to the same stem.
  return stem.length > 3 && stem.endsWith("ie") ? `${stem.slice(0, -2)}y` : stem;
}

/** Edit distance where swapping two neighbouring letters counts as one edit. */
function editDistance(a: string, b: string): number {
  const d: number[][] = Array.from({ length: a.length + 1 }, (_, i) => [i]);
  for (let j = 1; j <= b.length; j++) d[0][j] = j;
  for (let i = 1; i <= a.length; i++) {
    for (let j = 1; j <= b.length; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      let best = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) {
        best = Math.min(best, d[i - 2][j - 2] + 1);
      }
      d[i][j] = best;
    }
  }
  return d[a.length][b.length];
}

function typoLimit(token: string): number {
  if (/\d/.test(token) || token.length < 4) return 0;
  return token.length < 7 ? 1 : 2;
}

type Field = { words: string[]; compounds: string[]; joined: string };

function makeField(text: string | null): Field {
  const words = tokenize(text ?? "");
  const compounds: string[] = [];
  for (let i = 0; i < words.length - 1; i++) {
    compounds.push(words[i] + words[i + 1]);
    if (i + 2 < words.length) compounds.push(words[i] + words[i + 1] + words[i + 2]);
  }
  return { words, compounds, joined: words.join("") };
}

function literalScore(token: string, field: Field): number {
  const stem = singular(token);
  let best = 0;
  for (const word of field.words) {
    if (word === token) return 100;
    if (singular(word) === stem) best = Math.max(best, 95);
    else if (word.startsWith(token)) best = Math.max(best, 85);
    else if (stem !== token && word.startsWith(stem)) best = Math.max(best, 80);
    else if (word.includes(token)) best = Math.max(best, 65);
    else if (stem !== token && stem.length >= 3 && word.includes(stem)) {
      best = Math.max(best, 60);
    }
  }
  if (best === 0 && token.length >= 3) {
    // "beanbag" finds "Bean Bag"
    for (const compound of field.compounds) {
      if (compound === token || singular(compound) === stem) return 90;
      if (compound.startsWith(token)) best = 75;
    }
  }
  return best;
}

function fuzzyScore(token: string, field: Field): number {
  const limit = typoLimit(token);
  if (limit === 0) return 0;
  let best = 0;

  const compare = (word: string, allowPrefix: boolean) => {
    if (Math.abs(word.length - token.length) <= limit) {
      const dist = editDistance(token, word);
      if (dist <= limit) {
        best = Math.max(best, 40 - dist * 8);
        return;
      }
    }
    // Typo in a partially typed word: "baskt" finds "Basketball".
    if (allowPrefix && token.length >= 5 && word.length > token.length) {
      for (const len of [token.length - 1, token.length, token.length + 1]) {
        if (len >= word.length) continue;
        if (editDistance(token, word.slice(0, len)) <= 1) {
          best = Math.max(best, 25);
          return;
        }
      }
    }
  };

  for (const word of field.words) {
    compare(word, true);
    // "football" loosely finds "Ball - Soccer".
    if (word.length >= 4 && token.length - word.length >= 3 && token.includes(word)) {
      best = Math.max(best, 15);
    }
  }
  if (best === 0 && token.length >= 6) {
    for (const compound of field.compounds) compare(compound, false);
  }
  return best;
}

function tokenScore(token: string, fields: Field[]): number {
  let best = 0;
  fields.forEach((field, i) => {
    const score = literalScore(token, field);
    // Name matches outrank category and SKU matches.
    if (score > 0) best = Math.max(best, i === 0 ? score : Math.max(LITERAL, score - 25));
  });
  if (best > 0) return best;
  return Math.max(...fields.slice(0, 2).map((field) => fuzzyScore(token, field)));
}

export function searchItems<T extends SearchableItem>(
  items: T[],
  query: string,
): ItemSearchResult<T> {
  const raw = tokenize(query);
  if (raw.length === 0) return { items, loose: false };
  const meaningful = raw.filter((t) => !FILLER_WORDS.has(t));
  const tokens = meaningful.length > 0 ? meaningful : raw;
  const joinedQuery = tokens.join("");

  const scored = items.map((item, index) => {
    const fields = [makeField(item.name), makeField(item.category), makeField(item.sku)];
    const scores = tokens.map((t) => tokenScore(t, fields));
    const matched = scores.filter((s) => s > 0).length;
    let score = scores.reduce((sum, s) => sum + s, 0);
    let all = matched === tokens.length;
    let literal = scores.every((s) => s >= LITERAL);

    // "bean bag" finds "Beanbag"; "tball" style spacing differences.
    if (tokens.length > 1 && fields[0].joined.includes(joinedQuery)) {
      score += 30;
      if (!literal) {
        all = true;
        literal = true;
        score = Math.max(score, 80 * tokens.length);
      }
    }
    if (fields[0].joined === joinedQuery) score += 50;
    else if (fields[0].joined.startsWith(joinedQuery)) score += 15;

    const looseScores = scores.filter((s, i) => s > 0 && tokens[i].length >= 3);
    const looseMatches = looseScores.length;
    const looseLiteral = looseScores.some((s) => s >= LITERAL);
    return { item, index, score, all, literal, looseMatches, looseLiteral };
  });

  // Only fall back to typo matches when nothing matches literally, so a
  // correctly spelled search ("bell") isn't padded with lookalikes ("ball").
  const literalHits = scored.filter((s) => s.literal);
  const strict = literalHits.length > 0 ? literalHits : scored.filter((s) => s.all);
  if (strict.length > 0) {
    strict.sort((a, b) => b.score - a.score || a.index - b.index);
    return { items: strict.map((s) => s.item), loose: false };
  }

  if (tokens.length < 2) return { items: [], loose: false };
  const anyLooseLiteral = scored.some((s) => s.looseLiteral);
  const loose = scored
    .filter((s) => (anyLooseLiteral ? s.looseLiteral : s.looseMatches > 0))
    .sort(
      (a, b) => b.looseMatches - a.looseMatches || b.score - a.score || a.index - b.index,
    );
  return { items: loose.map((s) => s.item), loose: loose.length > 0 };
}
