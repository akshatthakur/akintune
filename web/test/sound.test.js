import { test } from "node:test";
import assert from "node:assert/strict";
import { tuneOf } from "../src/sound.js";

const pick = (seed) => Float32Array.from({ length: 128 }, (_, i) => Math.sin(i * seed) * Math.cos(i / seed));

test("a groove always makes the same tune, with sixteen steps and some rests", () => {
  const a = tuneOf(pick(1.7));
  assert.deepEqual(a, tuneOf(pick(1.7)));
  assert.equal(a.length, 16);
  assert.ok(a.some((s) => s.hit < 0.25) && a.some((s) => s.hit > 0.9));
  assert.notDeepEqual(a, tuneOf(pick(2.3)));
});
