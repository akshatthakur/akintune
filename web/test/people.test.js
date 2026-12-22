import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createEngine, createSearch } from "../src/engine.js";
import { createPeople } from "../src/people.js";
import { createRoutes } from "../src/routes.js";
import { choose } from "../src/clips.js";

const file = (n) => { const b = readFileSync(new URL(`../public/model/${n}`, import.meta.url)); return b.buffer.slice(b.byteOffset, b.byteOffset + b.length); };
const json = (n) => JSON.parse(readFileSync(new URL(n, import.meta.url)));
const sets = {};
for (const kind of ["artists", "albums", "songs"]) {
  const catalog = json(`../public/model/${kind}/catalog.json`);
  const engine = createEngine(catalog, new Int8Array(file(`${kind}/vectors.bin`)), new Float32Array(file(`${kind}/scales.bin`)));
  const people = createPeople(file(`${kind}/people.bin`), catalog.heard);
  sets[kind] = { catalog, engine, people, search: createSearch(catalog) };

  test(`${kind}: the browser finds the same people, and the same things in common, as Python`, () => {
    for (const c of json(`./${kind}-people.json`)) {
      const group = people.whoPlay(c.picks);
      assert.equal(group.size, c.people);
      const { score, both } = people.also(group, (i) => (catalog.heard[i] + catalog.smooth) ** -0.5);
      for (const p of c.picks) score[p] = 0;
      const top = [...score.keys()].sort((a, b) => score[b] - score[a] || a - b).slice(0, 8);
      c.top.forEach((i, j) => { assert.ok(Math.abs(score[top[j]] - c.score[j]) < 1e-3); assert.equal(both[i], c.both[j]); });
      assert.equal(both[c.picks[0]], c.people);
    }
  });

  test(`${kind}: every listener was read back`, () => {
    assert.ok(people.items > 5000);
    assert.equal(people.whoPlay([people.items - 1]).size, catalog.heard[people.items - 1]);
    assert.equal(people.whoPlay([people.items]).size, 0);
  });

  test(`${kind}: things turned down stay gone, and take what's like them along`, () => {
    const picks = [1, 50], before = engine.recommend(picks), not = [before[0].i], after = engine.recommend(picks, { not });
    assert.ok(!after.some((r) => r.i === not[0]));
    const near = (list) => list.reduce((s, r) => s + engine.alike(r.i, not[0]), 0) / list.length;
    assert.ok(near(after) < near(before.slice(1)));
    assert.ok(!engine.common(people, picks, { not }).list.some((r) => r.i === not[0]));
    assert.ok(!engine.unheard(picks, { not: [engine.unheard(picks)[0].i] }).some((r) => r.i === engine.unheard(picks)[0].i));
  });
}

test("too few people means nothing in common", () => {
  const { engine, people, search } = sets.artists, picks = ["Radiohead", "Slayer", "A. R. Rahman"].map((n) => search(n)[0]);
  assert.deepEqual(engine.common(people, picks).list, []);
});

test("paths join up, never repeat, get longer, and go around things", () => {
  const { engine, search, catalog } = sets.artists, route = createRoutes(file("artists/routes.bin"), engine.alike);
  const last = catalog.name.length - 1;             // someone almost nobody has played
  for (const [a, b] of [["Miles Davis", "Slayer"], ["ABBA", "Death Grips"], ["Bootie Brown", "Björk"]].map((x) => x.map((n) => search(n)[0])).concat([[last, 3], [3, last], [0, 1]])) {
    const quick = route(a, b, 1), slow = route(a, b, 2.6);
    for (const way of [quick, slow]) {
      assert.equal(way[0], a); assert.equal(way.at(-1), b);
      assert.equal(new Set(way).size, way.length);
    }
    assert.ok(slow.length >= quick.length);
    if (slow.length > 2) assert.ok(!route(a, b, 2.6, [slow[1]]).includes(slow[1]));
  }
});

test("a clip has to be by the right artist", () => {
  const r = (artistName, trackName, collectionName) => ({ artistName, trackName, collectionName, previewUrl: "x" });
  const songs = [r("Tribute Band", "Glory Box", "Hits"), r("Portishead", "Roads", "Dummy"), r("Portishead", "Glory Box", "Dummy")];
  assert.equal(choose(songs, { kind: "artists", name: "Portishead", by: "", latin: "" }), songs[1]);
  assert.equal(choose(songs, { kind: "songs", name: "Glory Box", by: "Portishead" }), songs[2]);
  assert.equal(choose(songs, { kind: "albums", name: "Third", by: "Portishead" }), undefined);
  assert.equal(choose([r("Mulatu Astatke", "Tezeta", "")], { kind: "artists", name: "ሙላቱ አስታጥቄ", by: "", latin: "Mulatu Astatke" })?.trackName, "Tezeta");
  assert.equal(choose([r("Airbourne", "x", "")], { kind: "artists", name: "Air", by: "", latin: "" }), undefined);
});
