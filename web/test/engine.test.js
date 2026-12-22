import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createEngine, createSearch } from "../src/engine.js";

function load(kind) {
  const file = (n) => readFileSync(new URL(`../public/model/${kind}/${n}`, import.meta.url));
  const catalog = JSON.parse(file("catalog.json"));
  const v = file("vectors.bin"), s = file("scales.bin");
  const n = catalog.name.length;
  assert.equal(v.length, n * catalog.dim);
  assert.equal(file("ids.bin").length, n * 16);
  return { catalog, search: createSearch(catalog),
    engine: createEngine(catalog, new Int8Array(v.buffer, v.byteOffset, v.length), new Float32Array(s.buffer.slice(s.byteOffset, s.byteOffset + s.length))),
    cases: JSON.parse(readFileSync(new URL(`./${kind}.json`, import.meta.url))) };
}

for (const kind of ["artists", "albums", "songs"]) {
  const { catalog, engine, search, cases } = load(kind);

  test(`${kind}: the browser gives the same recommendations as Python`, () => {
    for (const c of cases) {
      const got = engine.recommend(c.picks);
      got.forEach((r, j) => assert.ok(Math.abs(r.score - c.score[j]) < 1e-3, `${r.score} vs ${c.score[j]}`));
      assert.deepEqual(got.map((r) => r.i), c.top);
    }
  });

  test(`${kind}: picks never come back, artists appear once, and shares add up`, () => {
    const picks = [1, 50, 900], out = new Set(picks);
    for (const list of [engine.recommend(picks), engine.unheard(picks)]) {
      const seen = new Set();
      for (const r of list) {
        assert.ok(!out.has(r.i));
        if (catalog.by) {
          const who = catalog.people[catalog.by[r.i]];
          for (const p of picks) assert.ok(!catalog.people[catalog.by[p]].some((a) => who.includes(a)));
          assert.ok(!seen.has(who[0])); seen.add(who[0]);
        }
        assert.ok(Math.abs(engine.because(r.i, picks).reduce((a, x) => a + x.share, 0) - 1) < 1e-6);
      }
    }
  });

  test(`${kind}: the obscure end of the slider goes less heard`, () => {
    const mean = (power) => engine.recommend([0, 1, 2], { power }).reduce((a, r) => a + catalog.heard[r.i], 0);
    assert.ok(mean(0.8) < mean(0.3) && mean(0.3) < mean(0));
  });

  if (kind === "artists") test("search ignores accents and finds romanised names", () => {
    assert.equal(catalog.name[search("bjork")[0]], "Björk");
    assert.equal(catalog.name[search("beatles")[0]], "The Beatles");
    assert.equal(catalog.name[search("fishmans")[0]], "フィッシュマンズ");
    assert.deepEqual(search("  "), []);
  });
  else test(`${kind}: search takes a title, an artist, or both`, () => {
    const at = (q) => { const i = search(q)[0]; return `${catalog.name[i]} / ${catalog.credits[catalog.by[i]]}`; };
    if (kind === "albums") { assert.equal(at("ok computer"), "OK Computer / Radiohead"); assert.equal(at("aeroplane neutral"), "In the Aeroplane Over the Sea / Neutral Milk Hotel"); }
    else { assert.equal(at("creep radiohead"), "Creep / Radiohead"); assert.equal(at("grace jeff buck"), "Grace / Jeff Buckley"); assert.ok(at("hyperballad").endsWith("/ Björk")); }
  });
}
