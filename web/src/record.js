// The turntable. Every pick cuts a groove, and the shape of the groove is the pick's own
// numbers from the model. The tonearm is the "how far out?" slider: the rim is familiar,
// the middle is obscure. It can be dragged.

const NS = "http://www.w3.org/2000/svg";
const C = 200, RIM = 178, LABEL = 74;            // centre, first groove, edge of the label
const PIVOT = [425, 60], ARM = 245;
const make = (tag, attrs, parent) => {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  parent?.append(e);
  return e;
};
export const calm = matchMedia("(prefers-reduced-motion: reduce)");

// Wrap the numbers around a circle, with a smooth curve through every one of them.
function groove(values, radius, height) {
  const n = values.length, top = values.reduce((a, v) => Math.max(a, Math.abs(v)), 1e-9);
  const at = (i) => {
    const r = radius + (values[((i % n) + n) % n] / top) * height, t = (i / n) * 2 * Math.PI;
    return [C + r * Math.cos(t), C + r * Math.sin(t)];
  };
  let d = `M${at(0).map((x) => x.toFixed(1))}`;
  for (let i = 0; i < n; i++) {
    const [a, b, c, e] = [at(i - 1), at(i), at(i + 1), at(i + 2)];
    d += `C${[b[0] + (c[0] - a[0]) / 6, b[1] + (c[1] - a[1]) / 6, c[0] - (e[0] - b[0]) / 6, c[1] - (e[1] - b[1]) / 6, c[0], c[1]].map((x) => x.toFixed(1))}`;
  }
  return d + "Z";
}

// Where the arm has to point for the needle to rest at a given radius (law of cosines).
function angle(radius) {
  const dx = C - PIVOT[0], dy = C - PIVOT[1], far = Math.hypot(dx, dy);
  const turn = Math.acos((far ** 2 + ARM ** 2 - radius ** 2) / (2 * far * ARM));
  return ((Math.atan2(dy, dx) - turn) * 180) / Math.PI;
}

export function createRecord(host, { steps, onDrag }) {
  const svg = make("svg", { viewBox: "0 0 450 400", "aria-hidden": "true" }, host);
  const disc = make("g", { class: "disc" }, svg);
  make("circle", { cx: C, cy: C, r: 192, class: "vinyl" }, disc);
  const blank = make("g", { class: "blank" }, disc);
  for (let r = RIM + 6; r > LABEL + 6; r -= 6) make("circle", { cx: C, cy: C, r }, blank);
  const cut = make("g", { class: "cut" }, disc);
  make("circle", { cx: C, cy: C, r: LABEL - 6, class: "label" }, disc);
  const id = "around-the-label";
  make("path", { id, d: `M${C - 50},${C}a50,50 0 1 1 100,0a50,50 0 1 1 -100,0`, fill: "none" }, disc);
  const words = make("textPath", { href: `#${id}`, textLength: 308 }, make("text", { class: "words" }, disc));
  const side = make("text", { x: C, y: C - 14, class: "side-name" }, disc);
  side.textContent = "A";
  make("circle", { cx: C, cy: C, r: 4, class: "hole" }, disc);
  const arm = make("g", { class: "arm" }, svg);
  const [px, py] = PIVOT;
  make("line", { x1: px - 14, y1: py, x2: px + ARM, y2: py, class: "grab" }, arm);
  make("line", { x1: px - 30, y1: py, x2: px + ARM - 18, y2: py }, arm);
  make("rect", { x: px + ARM - 26, y: py - 6, width: 28, height: 12, rx: 2 }, arm);
  make("circle", { cx: px, cy: py, r: 13, class: "pivot" }, svg);

  // The disc spins up when something changes, then coasts to a stop.
  const spin = disc.animate([{ transform: "rotate(0deg)" }, { transform: "rotate(360deg)" }], { duration: 7000, iterations: Infinity });
  spin.pause();
  let speed = 0, power = 0, last = 0, running = false;
  function turn(now) {
    const dt = Math.min(50, now - last); last = now;
    power = Math.max(0, power - dt);
    speed += ((power ? 1 : 0) - speed) * Math.min(1, dt / (power ? 350 : 1100));
    if (!power && speed < 0.01) { speed = 0; running = false; spin.pause(); return; }
    spin.playbackRate = speed;
    requestAnimationFrame(turn);
  }
  function play(ms = 2600) {
    if (calm.matches) return;
    power = Math.max(power, ms);
    if (!running) { running = true; last = performance.now(); spin.play(); requestAnimationFrame(turn); }
  }

  const radius = (step) => RIM - 2 - (step / steps) * (RIM - LABEL - 24);
  let step = 0, resting = true;
  const place = () => { arm.style.transform = `rotate(${resting ? angle(232) : angle(radius(step))}deg)`; };
  place();

  arm.addEventListener("pointerdown", (e) => {
    if (resting) return;
    e.preventDefault(); arm.setPointerCapture(e.pointerId); arm.classList.add("held");
  });
  arm.addEventListener("pointermove", (e) => {
    if (!arm.hasPointerCapture(e.pointerId)) return;
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse());
    const t = (RIM - 2 - Math.hypot(p.x - C, p.y - C)) / (RIM - LABEL - 24);
    const to = Math.round(Math.min(1, Math.max(0, t)) * steps);
    if (to !== step) onDrag(to);
  });
  for (const end of ["pointerup", "pointercancel"]) arm.addEventListener(end, () => arm.classList.remove("held"));

  const cuts = new Map();
  return {
    // Grooves appear as the catalog downloads.
    progress(share) {
      [...blank.children].forEach((c, i, all) => { c.style.opacity = i / all.length <= share ? 1 : 0; });
    },
    setStep(to) { if (to !== step) play(1400); step = to; place(); },
    setLabel(kind) { words.textContent = `akin tune · ${kind} · akin tune · ${kind} · `; },
    setPicks(picks, numbers, key) {
      const keys = picks.map((p) => `${key}:${p}`);
      for (const [k, g] of cuts) if (!keys.includes(k)) { g.remove(); cuts.delete(k); }
      const gap = Math.min(20, (RIM - LABEL - 16) / Math.max(1, picks.length));
      picks.forEach((p, j) => {
        const k = keys[j], r = RIM - 6 - gap * (j + 0.35), v = numbers(p);
        let g = cuts.get(k);
        const fresh = !g;
        if (fresh) { g = make("g", { "data-pick": p }, cut); cuts.set(k, g); for (let i = 0; i < 2; i++) make("path", { pathLength: 1 }, g); }
        [...g.children].forEach((path, i) => path.setAttribute("d", groove(v, r - i * gap * 0.28, gap * 0.42)));
        if (fresh && !calm.matches) [...g.children].forEach((path, i) => path.animate(
          [{ strokeDasharray: "1 1", strokeDashoffset: 1 }, { strokeDasharray: "1 1", strokeDashoffset: 0 }],
          { duration: 1500, delay: i * 180, easing: "cubic-bezier(.3,0,.2,1)", fill: "backwards" }));
      });
      resting = !picks.length; place();
      if (picks.length) play();
    },
    // Point at a pick and the other grooves step back.
    point(pick) {
      cut.classList.toggle("pointing", pick !== null);
      for (const g of cut.children) g.classList.toggle("on", Number(g.dataset.pick) === pick);
    },
  };
}

// Rows slide to their new places, and new ones are inked in from hairline to full weight.
export function shuffle(list, rows, idOf) {
  const was = new Map([...list.children].map((li) => [li.dataset.id, li.getBoundingClientRect().top]));
  list.replaceChildren(...rows);
  if (calm.matches) return;
  let fresh = 0;
  const now = rows.map((li) => li.getBoundingClientRect());
  rows.forEach((li, j) => {
    const box = now[j];
    if (box.top > innerHeight + 200 || box.bottom < -200) return;
    const before = was.get(li.dataset.id);
    if (before !== undefined) {
      if (Math.abs(before - box.top) > 1) li.animate([{ transform: `translateY(${before - box.top}px)` }, { transform: "none" }], { duration: 420, easing: "cubic-bezier(.2,.8,.2,1)" });
      return;
    }
    const name = li.querySelector(".name"), delay = Math.min(12, fresh++) * 28;
    li.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 260, delay, fill: "backwards" });
    name.animate([{ fontWeight: 100 }, { fontWeight: name.style.fontWeight }], { duration: 620, delay, easing: "cubic-bezier(.2,.7,.2,1)", fill: "backwards" });
  });
}
