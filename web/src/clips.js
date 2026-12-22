// Thirty-second clips from Apple. Nothing is asked for until someone presses play, and then only
// for that one thing.

import { plain } from "./engine.js";

const HUSH = "data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAESsAABErAAABAAgAZGF0YQAAAAA=";
const loose = (s) => plain(s).replace(/&/g, "and").replace(/[^\p{L}\p{N}]+/gu, " ").trim();
const known = new Map();

// Names are written many ways, so one just has to contain the other.
const same = (a, b) => { const [x, y] = [loose(a), loose(b)]; return !!x && !!y && (` ${x} `.includes(` ${y} `) || ` ${y} `.includes(` ${x} `)); };

export function choose(results, { kind, name, by, latin }) {
  const who = kind === "artists" ? [name, latin] : [by, by.split(/ feat\. | & |, | with | x /i)[0]];
  return results.find((r) => r.previewUrl && who.some((w) => w && same(r.artistName, w))
    && (kind !== "albums" || same(r.collectionName || "", name)) && (kind !== "songs" || same(r.trackName || "", name)));
}

async function find(thing) {
  const key = JSON.stringify(thing);
  if (known.has(key)) return known.get(key);
  const { kind, name, by, latin } = thing;
  let clip = null;
  for (const term of kind === "artists" ? [name, latin].filter(Boolean) : [`${by} ${name}`]) {
    const q = new URLSearchParams({ term, media: "music", entity: "song", limit: kind === "artists" ? 10 : 25, ...(kind === "artists" && { attribute: "artistTerm" }) });
    const res = await fetch(`https://itunes.apple.com/search?${q}`);
    if (!res.ok) throw new Error("clips");
    clip = choose((await res.json()).results, thing) || null;
    if (clip) break;
  }
  known.set(key, clip);
  return clip;
}

// onChange is told what's happening: { id, state: "looking" | "playing" | "none" | "failed", clip }, or null when it stops.
export function createPlayer(onChange) {
  let audio, turn = 0, now = null;
  const tell = (x) => { now = x; onChange(x); };
  function stop() { turn++; audio?.pause(); if (now) tell(null); }

  // Resolves to true once the clip has finished by itself.
  async function play(id, thing) {
    const mine = ++turn;
    if (!audio) audio = new Audio();
    // Phones only allow sound that starts with a tap, so start with silence while the clip is found.
    audio.src = HUSH; audio.play().catch(() => {});
    tell({ id, state: "looking" });
    let clip;
    try { clip = await find(thing); } catch { if (mine === turn) tell({ id, state: "failed" }); return false; }
    if (mine !== turn) return false;
    if (!clip) { tell({ id, state: "none" }); return true; }
    audio.src = clip.previewUrl;
    try { await audio.play(); } catch { if (mine === turn) tell({ id, state: "failed" }); return false; }
    if (mine !== turn) return false;
    tell({ id, state: "playing", clip });
    return new Promise((done) => {
      const over = () => { clear(); if (mine === turn) tell(null); done(mine === turn); };
      const cut = () => { if (mine !== turn) { clear(); done(false); } };
      const clear = () => { for (const [e, f] of [["ended", over], ["pause", cut], ["emptied", cut]]) audio.removeEventListener(e, f); };
      for (const [e, f] of [["ended", over], ["pause", cut], ["emptied", cut]]) audio.addEventListener(e, f);
    });
  }
  return { play, stop, get now() { return now; } };
}
