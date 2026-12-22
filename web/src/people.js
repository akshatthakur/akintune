// Who plays what, without names or play counts. The file is a list of gaps between listener numbers,
// one item after another, and the catalog says how many listeners each item has.

const SIZE = 100, LEAST = 4, FLOOR = 0.08;

export function createPeople(buffer, heard) {
  const [listeners, items] = new Uint32Array(buffer.slice(0, 8)), bytes = new Uint8Array(buffer, 8);
  const start = new Uint32Array(items + 1), library = new Uint32Array(listeners);
  for (let i = 0; i < items; i++) start[i + 1] = start[i] + heard[i];
  const who = new Uint16Array(start[items]);
  let at = 0;
  for (let i = 0; i < items; i++) {
    let u = 0;
    for (let j = start[i]; j < start[i + 1]; j++) {
      let gap = 0, shift = 0, b;
      do { b = bytes[at++]; gap |= (b & 127) << shift; shift += 7; } while (b > 127);
      u += gap; who[j] = u; library[u]++;
    }
  }
  // Someone who plays everything says less about any one thing.
  const say = Float32Array.from(library, (n) => (n + SIZE) ** -0.5);

  // Everyone who plays all of these.
  function whoPlay(picks) {
    const has = new Uint8Array(listeners), inside = new Uint8Array(listeners);
    let size = 0;
    if (!picks.length || picks.some((p) => p >= items)) return { size, inside };
    for (const p of picks) for (let j = start[p]; j < start[p + 1]; j++) has[who[j]]++;
    for (let u = 0; u < listeners; u++) if (has[u] === picks.length) { inside[u] = 1; size++; }
    return { size, inside };
  }

  // What else they play. `down` marks down things that everyone plays.
  function also({ size, inside }, down) {
    const score = new Float32Array(items), both = new Uint32Array(items), least = Math.max(LEAST, FLOOR * size);
    for (let i = 0; i < items; i++) {
      let s = 0, n = 0;
      for (let j = start[i]; j < start[i + 1]; j++) if (inside[who[j]]) { s += say[who[j]]; n++; }
      both[i] = n;
      if (n >= least) score[i] = s * down(i);
    }
    return { score, both };
  }

  // The share of one item's listeners who also play another.
  function share(from, to) {
    if (from >= items || to >= items) return null;
    const { inside } = whoPlay([from]);
    let n = 0;
    for (let j = start[to]; j < start[to + 1]; j++) n += inside[who[j]];
    return n / heard[from];
  }

  return { items, listeners, whoPlay, also, share };
}
