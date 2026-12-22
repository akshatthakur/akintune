import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createEngine, createSearch } from "../src/engine.js";

const file = (n) => readFileSync(new URL(`../public/model/${n}`, import.meta.url));
const catalog = JSON.parse(file("catalog.json"));
const v = file("vectors.bin"), s = file("scales.bin");
const engine = createEngine(catalog, new Int8Array(v.buffer, v.byteOffset, v.length),
  new Float32Array(s.buffer.slice(s.byteOffset, s.byteOffset + s.length)));
const cases = JSON.parse(readFileSync(new URL("./fixture.json", import.meta.url)));

test("the browser gives the same recommendations as Python", () => {
  for (const c of cases) {
    const got = engine.recommend(c.picks);
    got.forEach((r, j) => assert.ok(Math.abs(r.score - c.score[j]) < 1e-3, `${r.score} vs ${c.score[j]}`));
    assert.deepEqual(got.map((r) => r.i), c.top);
  }
});

test("picks are never recommended back, and shares add up to 1", () => {
  const picks = [1, 50, 900];
  for (const r of [...engine.recommend(picks), ...engine.unheard(picks)]) {
    assert.ok(!picks.includes(r.i));
    const sum = engine.because(r.i, picks).reduce((a, x) => a + x.share, 0);
    assert.ok(Math.abs(sum - 1) < 1e-6);
  }
});

test("search ignores accents and finds romanised names", () => {
  const search = createSearch(catalog);
  assert.equal(catalog.name[search("bjork")[0]], "Björk");
  assert.equal(catalog.name[search("beatles")[0]], "The Beatles");
  assert.equal(catalog.name[search("fishmans")[0]], "フィッシュマンズ");
  assert.deepEqual(search("  "), []);
});

test("the obscure end of the slider recommends less heard artists", () => {
  const mean = (power) => engine.recommend([0, 1, 2], { power }).reduce((a, r) => a + catalog.heard[r.i], 0);
  assert.ok(mean(0.8) < mean(0.3) && mean(0.3) < mean(0));
});
