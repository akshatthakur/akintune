// The recommender. Everything here runs in the visitor's browser, and nothing they pick leaves it.

const PUSH = 0.5, ENOUGH = 25;

export function createEngine(catalog, vectors, scales) {
  const { dim, learned, smooth, inPower, heard } = catalog;
  const total = heard.length;

  // Picks pull toward themselves. Anything turned down pushes away, half as hard.
  function taste(picks, not = []) {
    const u = new Float32Array(dim);
    for (const p of picks) for (let d = 0; d < dim; d++) u[d] += vectors[p * dim + d] * scales[p];
    for (const p of not) for (let d = 0; d < dim; d++) u[d] -= vectors[p * dim + d] * scales[p] * PUSH;
    return u;
  }

  const dot = (i, u) => {
    let s = 0;
    for (let d = 0, o = i * dim; d < dim; d++) s += vectors[o + d] * u[d];
    return s * scales[i];
  };

  // Share of a recommendation that comes from each pick. The score is a sum over picks, so this needs no
  // approximation. Picks that count against it are left out.
  function because(i, picks) {
    const parts = picks.map((p) => ({ pick: p, part: Math.max(0, dot(i, taste([p]))) }));
    const sum = parts.reduce((a, x) => a + x.part, 0) || 1;
    return parts.map((x) => ({ pick: x.pick, share: x.part / sum })).sort((a, b) => b.share - a.share);
  }

  // Albums and songs have makers. Nothing by an artist you picked comes back, and each artist appears once.
  const { by, people } = catalog;
  const makers = (i) => (by ? people[by[i]] : [i]);

  function top(from, to, count, score, gone) {
    const out = new Set(gone.flatMap(makers)), best = new Map();
    for (let i = from; i < to; i++) {
      const who = makers(i);
      if (who.some((a) => out.has(a))) continue;
      const s = score(i), had = best.get(who[0]);
      if (!had || s > had.score) best.set(who[0], { i, score: s });
    }
    return [...best.values()].sort((a, b) => b.score - a.score || a.i - b.i).slice(0, count);
  }

  // power: 0 is familiar, 0.8 is obscure. It sets how strongly widely heard items are marked down.
  function recommend(picks, { power = catalog.outPower, count = 20, not = [], shown = [] } = {}) {
    const u = taste(picks, not);
    return top(0, learned, count, (i) => dot(i, u) * (heard[i] + smooth) ** (inPower - power), [...picks, ...not, ...shown]);
  }

  // Items with too few listeners to learn from, placed by what's known about them.
  function unheard(picks, { count = 8, not = [] } = {}) {
    const u = taste(picks, not);
    return top(learned, total, count, (i) => dot(i, u), [...picks, ...not]);
  }

  // The numbers behind one item, for drawing its groove. The first few are always the largest, so each
  // is measured against what's usual for it, and they're spread around so similar grooves don't line up.
  const usual = new Float32Array(dim), sample = Math.min(2000, learned);
  for (let i = 0; i < sample; i++) for (let d = 0; d < dim; d++) usual[d] += (vectors[i * dim + d] * scales[i]) ** 2 / sample;
  const numbers = (i) => Float32Array.from({ length: dim }, (_, j) => {
    const d = (j * 53) % dim;
    return Math.tanh((vectors[i * dim + d] * scales[i]) / Math.sqrt(usual[d] || 1) / 2);
  });

  // What the people who play every pick also play, more than everyone else does.
  function common(people, picks, { count = 8, lift = 0.5, not = [] } = {}) {
    const group = people.whoPlay(picks);
    if (group.size < ENOUGH) return { people: group.size, list: [] };
    const { score, both } = people.also(group, (i) => (heard[i] + smooth) ** -lift);
    const list = top(0, people.items, count, (i) => score[i], [...picks, ...not]).filter((r) => r.score > 0);
    return { people: group.size, list: list.map((r) => ({ ...r, both: both[r.i] })) };
  }

  // How alike two items are, from -1 to 1.
  const size = (i) => Math.sqrt(vectors.subarray(i * dim, i * dim + dim).reduce((a, v) => a + v * v, 0)) || 1;
  const alike = (i, j) => {
    let s = 0;
    for (let d = 0, a = i * dim, b = j * dim; d < dim; d++) s += vectors[a + d] * vectors[b + d];
    return s / size(i) / size(j);
  };

  return { recommend, unheard, because, numbers, common, alike };
}

export const plain = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
  .replace(/[\u2010-\u2015]/g, "-").replace(/[\u2018\u2019]/g, "'").trim();

const bare = (s) => s.replace(/[^\p{L}\p{N}]/gu, "");

export function createSearch(catalog) {
  const { name, latin, by, credits } = catalog;
  const makers = credits?.map(plain);
  const keys = name.map((n, i) => [plain(n), latin?.[i] ? plain(latin[i]) : "", by ? makers[by[i]] : "", bare(plain(n))]);
  // Catalogs are sorted by listeners, so the first matches found are the best known.
  return function search(text, limit = 8) {
    const q = plain(text), b0 = bare(q), words = q.split(/\s+/);
    if (!q) return [];
    const exact = [], start = [], word = [];
    for (let i = 0; i < keys.length; i++) {
      const [a, b, m, z] = keys[i];
      if (a === q || b === q) exact.push(i);
      else if (a.startsWith(q) || a.startsWith("the " + q) || (b && b.startsWith(q))
        || (b0.length > 2 && z.startsWith(b0))) start.length < limit && start.push(i);
      else if (word.length < limit) {
        // Every word has to start a word somewhere in the title or artist, so "creep radiohead" works.
        const all = ` ${a} ${b} ${m}`;
        if (words.every((w) => all.includes(" " + w))) word.push(i);
      }
    }
    return [...exact, ...start, ...word].slice(0, limit);
  };
}
