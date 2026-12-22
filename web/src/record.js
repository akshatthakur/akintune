// The turntable. Every pick cuts a groove, and the shape of the groove is the pick's own
// numbers from the model. The tonearm is the "how far out?" slider: the rim is familiar,
// the middle is obscure. It can be dragged.

import { createScratch, playGroove } from "./sound.js";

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
  // The run-out: ten picks fill the record, and there's a message scratched in after the last groove.
  const runout = make("text", { class: "runout" }, disc);
  make("path", { id: "run-out", d: `M${C - 76},${C}a76,76 0 1 1 152,0a76,76 0 1 1 -152,0`, fill: "none" }, disc);
  make("textPath", { href: "#run-out", startOffset: 60 }, runout).textContent = "same blood, different face";
  make("circle", { cx: C, cy: C, r: LABEL - 6, class: "label" }, disc);
  const id = "around-the-label";
  make("path", { id, d: `M${C - 50},${C}a50,50 0 1 1 100,0a50,50 0 1 1 -100,0`, fill: "none" }, disc);
  const words = make("textPath", { href: `#${id}`, textLength: 308 }, make("text", { class: "words" }, disc));
  const side = make("text", { x: C, y: C - 14, class: "side-name" }, disc);
  side.textContent = "A";
  make("circle", { cx: C, cy: C, r: 4, class: "hole" }, disc);
  const dust = make("g", { class: "dust" }, svg);
  const flight = make("g", { class: "flight" }, svg);
  const plane = make("g", { class: "plane", transform: `translate(${C} ${C - 198})` }, flight);
  make("path", { d: "M-17,0q2,-5 9,-5h16q9,0 9,4q0,4 -8,5h-17q-6,0 -9,-4l-5,-8h4l5,5" }, plane);
  make("path", { d: "M-5,-5l3,-7h12l-3,7M-4,4l3,5h11l-2,-5" }, plane);
  make("path", { d: "M18,-7v13", class: "prop" }, plane);
  const arm = make("g", { class: "arm" }, svg);
  const [px, py] = PIVOT;
  make("line", { x1: px - 14, y1: py, x2: px + ARM, y2: py, class: "grab" }, arm);
  make("line", { x1: px - 30, y1: py, x2: px + ARM - 18, y2: py }, arm);
  make("rect", { x: px + ARM - 26, y: py - 6, width: 28, height: 12, rx: 2 }, arm);
  make("circle", { cx: px, cy: py, r: 13, class: "pivot" }, svg);

  // The disc spins up when something changes, then coasts to a stop.
  let turned = 0, flown = 0;                       // degrees
  const show = () => {
    disc.style.transform = `rotate(${turned}deg)`;
    flight.style.transform = `rotate(${flown}deg)`;
  };
  let held = null, tune = null;
  let speed = 0, power = 0, last = 0, running = false;
  function turn(now) {
    if (held) { running = false; speed = 0; return; }
    const dt = Math.max(0, Math.min(50, now - last)); // the first frame can be stamped before play() was called
    last = now;
    power = Math.max(0, power - dt);
    speed += ((power ? 1 : 0) - speed) * Math.min(1, dt / (power ? 350 : 1100));
    if (!power && speed < 0.012) { speed = 0; running = false; return; }
    turned = (turned + speed * dt * 0.0514) % 360;   // once every 7 seconds
    flown = (flown + speed * dt * 0.0327) % 360;     // the aeroplane only flies while the record turns
    show();
    requestAnimationFrame(turn);
  }
  function play(ms = 2600) {
    if (calm.matches || held) return;
    power = Math.max(power, ms);
    if (!running) { running = true; last = performance.now(); requestAnimationFrame(turn); }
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

  // Drag the record to scratch it, or tap a groove to hear it.
  const scratch = createScratch();
  const where = (e) => {
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse());
    return { turn: (Math.atan2(p.y - C, p.x - C) * 180) / Math.PI, r: Math.hypot(p.x - C, p.y - C) };
  };
  disc.addEventListener("pointerdown", (e) => {
    if (e.button) return;
    e.preventDefault(); disc.setPointerCapture(e.pointerId);
    held = { ...where(e), x: e.clientX, y: e.clientY, at: e.timeStamp, scratching: false };
  });
  disc.addEventListener("pointermove", (e) => {
    if (!held) return;
    if (!held.scratching) {
      if (Math.hypot(e.clientX - held.x, e.clientY - held.y) < 6) return;
      held.scratching = true; stopTune(); scratch.start(); disc.classList.add("held");
    }
    const now = where(e), by = ((now.turn - held.turn + 540) % 360) - 180;
    turned = (turned + by) % 360;
    show();
    scratch.move(by / Math.max(4, e.timeStamp - held.at));
    held.turn = now.turn; held.at = e.timeStamp;
  });
  const letGo = (e) => {
    if (!held) return;
    const was = held; held = null; disc.classList.remove("held");
    if (was.scratching) { scratch.stop(); play(900); return; }
    if (e.type === "pointerup") listen(was.r);
  };
  disc.addEventListener("pointerup", letGo);
  disc.addEventListener("pointercancel", letGo);

  function stopTune() { tune?.stop(); }
  function listen(r) {
    let best = null;
    for (const g of cut.children) {
      const off = Math.abs(g.radius - r);
      if (off < 14 && (!best || off < Math.abs(best.radius - r))) best = g;
    }
    const again = tune?.groove === best;
    stopTune();
    if (!best || again) return;
    light(Number(best.dataset.pick));
    const now = playGroove(best.numbers, () => { if (tune === now) tune = null; light(null); });
    now.groove = best; tune = now;
    play(now.length);
  }
  function light(pick) {
    cut.classList.toggle("pointing", pick !== null);
    for (const g of cut.children) g.classList.toggle("on", Number(g.dataset.pick) === pick);
  }

  // Leave the record alone for a minute and dust settles on it. Any movement blows it off.
  let idle;
  const settle = () => {
    if (calm.matches || document.hidden || tune || held) return wait();
    for (let i = 0; i < 90; i++) {
      const r = LABEL + 6 + Math.sqrt(Math.random()) * (186 - LABEL - 6), t = Math.random() * 2 * Math.PI;
      const x = C + r * Math.cos(t), y = C + r * Math.sin(t), lint = i % 9 === 0;
      const speck = lint
        ? make("path", { d: `M${x},${y}q${Math.random() * 8 - 4},${Math.random() * 8 - 4} ${Math.random() * 12 - 6},${Math.random() * 12 - 6}`, class: "lint" }, dust)
        : make("circle", { cx: x, cy: y, r: 0.6 + Math.random() * 1.3 }, dust);
      speck.animate([{ opacity: 0, transform: "translateY(-14px)" }, { opacity: 1, transform: "none" }], { duration: 1800, delay: Math.random() * 14000, easing: "ease-out", fill: "both" });
    }
  };
  const wait = () => { clearTimeout(idle); idle = setTimeout(settle, 60000); };
  const stir = () => {
    wait();
    if (!dust.children.length) return;
    for (const s of [...dust.children]) {
      if (s.blown) continue;
      s.blown = true;
      const seen = getComputedStyle(s).opacity;
      s.animate([{ opacity: seen, transform: "none" }, { opacity: 0, transform: `translate(${70 + Math.random() * 130}px, ${-60 + Math.random() * 70}px)` }],
        { duration: 500 + Math.random() * 700, easing: "cubic-bezier(.1,.6,.3,1)", fill: "forwards" }).finished.then(() => s.remove());
    }
  };
  for (const type of ["pointermove", "pointerdown", "keydown", "scroll"]) addEventListener(type, stir, { passive: true });
  wait();

  return {
    play,
    rest() { power = 0; },
    // Grooves appear as the catalog downloads.
    progress(share) {
      [...blank.children].forEach((c, i, all) => { c.style.opacity = i / all.length <= share ? 1 : 0; });
    },
    setStep(to) { if (to !== step) play(1400); step = to; place(); },
    setLabel(kind) { words.textContent = `akin tune · ${kind} · akin tune · ${kind} · `; },
    setPicks(picks, numbers, key, wait = 0) {
      const keys = picks.map((p) => `${key}:${p}`);
      if (tune && !keys.includes(tune.groove.key)) stopTune();
      runout.classList.toggle("shown", picks.length >= 10);
      for (const [k, g] of cuts) if (!keys.includes(k)) { g.remove(); cuts.delete(k); }
      const gap = Math.min(20, (RIM - LABEL - 16) / Math.max(1, picks.length));
      picks.forEach((p, j) => {
        const k = keys[j], r = RIM - 6 - gap * (j + 0.35), v = numbers(p);
        let g = cuts.get(k);
        const fresh = !g;
        if (fresh) { g = make("g", { "data-pick": p }, cut); cuts.set(k, g); for (let i = 0; i < 2; i++) make("path", { pathLength: 1 }, g); }
        Object.assign(g, { radius: r, numbers: v, key: k });
        [...g.children].forEach((path, i) => path.setAttribute("d", groove(v, r - i * gap * 0.28, gap * 0.42)));
        if (fresh && !calm.matches) [...g.children].forEach((path, i) => path.animate(
          [{ strokeDasharray: "1 1", strokeDashoffset: 1 }, { strokeDasharray: "1 1", strokeDashoffset: 0 }],
          { duration: 1500, delay: i * 180 + j * wait, easing: "cubic-bezier(.3,0,.2,1)", fill: "backwards" }));
      });
      resting = !picks.length; place();
      if (picks.length) play();
    },
    // Point at a pick and the other grooves step back.
    point(pick) {
      light(pick === null && tune ? Number(tune.groove.dataset.pick) : pick);
    },
    setPlane(on) {
      if (on === flight.classList.contains("up")) return;
      flight.classList.toggle("up", on);
      if (on) play(11000);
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
