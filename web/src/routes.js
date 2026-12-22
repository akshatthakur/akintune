// The way from one artist to another. Every step goes to someone close by, and `long` decides how
// close: at 1 it takes big jumps to get there quickly, and higher up it takes many small ones.

export function createRoutes(buffer, alike) {
  const all = new Uint16Array(buffer), [count, close] = all;
  const stops = all.subarray(2, 2 + count), near = all.subarray(2 + count);
  const place = new Map([...stops].map((i, j) => [i, j]));

  // Being close goes both ways, even when only one of them lists the other.
  const links = Array.from({ length: count }, () => new Map());
  const link = (a, b, far) => { links[a].set(b, far); links[b].set(a, far); };
  let measured = false;
  const measure = () => {
    if (measured) return;
    measured = true;
    for (let a = 0; a < count; a++) for (let k = 0; k < close; k++) {
      const b = near[a * close + k];
      if (!links[a].has(b)) link(a, b, 1 - alike(stops[a], stops[b]));
    }
  };

  // An artist who isn't a stop joins at the stops nearest to them.
  function join(i) {
    if (place.has(i)) return [[place.get(i), 0]];
    return Array.from(stops, (s, j) => [j, 1 - alike(i, s)]).sort((a, b) => a[1] - b[1]).slice(0, close);
  }

  return function route(from, to, long = 1.6, avoid = []) {
    measure();
    const START = count, END = count + 1, cost = new Float64Array(count + 2).fill(Infinity), back = new Int32Array(count + 2).fill(-1);
    const done = new Uint8Array(count + 2), last = new Map(join(to)), heap = [[0, START]];
    cost[START] = 0;
    for (const i of avoid) if (place.has(i) && i !== from && i !== to) done[place.get(i)] = 1;
    const push = (c, x) => {
      let k = heap.push([c, x]) - 1;
      while (k && heap[(k - 1) >> 1][0] > c) { heap[k] = heap[(k - 1) >> 1]; k = (k - 1) >> 1; }
      heap[k] = [c, x];
    };
    const pop = () => {
      const first = heap[0], end = heap.pop();
      if (heap.length) {
        let k = 0;
        for (;;) {
          let c = 2 * k + 1;
          if (c >= heap.length) break;
          if (c + 1 < heap.length && heap[c + 1][0] < heap[c][0]) c++;
          if (heap[c][0] >= end[0]) break;
          heap[k] = heap[c]; k = c;
        }
        heap[k] = end;
      }
      return first;
    };
    while (heap.length) {
      const [, x] = pop();
      if (done[x]) continue;
      if (x === END) break;
      done[x] = 1;
      const next = x === START ? join(from) : [...links[x], ...(last.has(x) ? [[END, last.get(x)]] : [])];
      for (const [y, far] of next) {
        if (done[y]) continue;
        const c = cost[x] + Math.max(0, far) ** long;
        if (c < cost[y]) { cost[y] = c; back[y] = x; push(c, y); }
      }
    }
    const path = [];
    for (let x = back[END]; x >= 0 && x !== START; x = back[x]) path.unshift(stops[x]);
    if (!path.length) return [];
    if (path[0] !== from) path.unshift(from);
    if (path.at(-1) !== to) path.push(to);
    return path;
  };
}
