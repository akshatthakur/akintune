// The recommender. Everything here runs in the visitor's browser, and nothing they pick leaves it.

export function createEngine(catalog, vectors, scales) {
  const { dim, learned, smooth, inPower, heard } = catalog;
  const total = heard.length;

  function taste(picks) {
    const u = new Float32Array(dim);
    for (const p of picks) for (let d = 0; d < dim; d++) u[d] += vectors[p * dim + d] * scales[p];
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

  function top(from, to, count, score, skip) {
    const best = [];
    for (let i = from; i < to; i++) {
      if (skip.has(i)) continue;
      const s = score(i);
      if (best.length < count || s > best[best.length - 1].score) {
        let j = best.length;
        while (j > 0 && best[j - 1].score < s) j--;
        best.splice(j, 0, { i, score: s });
        if (best.length > count) best.pop();
      }
    }
    return best;
  }

  // power: 0 is familiar, 0.8 is obscure. It sets how strongly widely heard artists are marked down.
  function recommend(picks, { power = catalog.outPower, count = 20 } = {}) {
    const u = taste(picks);
    return top(0, learned, count, (i) => dot(i, u) * (heard[i] + smooth) ** (inPower - power), new Set(picks));
  }

  // Artists with too few listeners to learn from, placed by tags, country, era and collaborators.
  function unheard(picks, { count = 8 } = {}) {
    const u = taste(picks);
    return top(learned, total, count, (i) => dot(i, u), new Set(picks));
  }

  return { recommend, unheard, because };
}

export const plain = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
  .replace(/[\u2010-\u2015]/g, "-").replace(/[\u2018\u2019]/g, "'").trim();

export function createSearch(catalog) {
  const keys = catalog.name.map((n, i) => [plain(n), catalog.latin[i] ? plain(catalog.latin[i]) : ""]);
  // The catalog is sorted by listeners, so the first matches found are the best known.
  return function search(text, limit = 8) {
    const q = plain(text);
    if (!q) return [];
    const exact = [], start = [], word = [];
    for (let i = 0; i < keys.length; i++) {
      const [a, b] = keys[i];
      if (a === q || b === q) exact.push(i);
      else if (a.startsWith(q) || a.startsWith("the " + q) || b.startsWith(q)) start.length < limit && start.push(i);
      else if (a.includes(" " + q) || b.includes(" " + q)) word.length < limit && word.push(i);
    }
    return [...exact, ...start, ...word].slice(0, limit);
  };
}
