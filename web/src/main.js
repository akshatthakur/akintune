import { createEngine, createSearch, plain } from "./engine.js";
import { calm, createRecord, shuffle } from "./record.js";

const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...kids);
  return e;
};
const EXAMPLES = {
  artists: ["Björk", "Fela Kuti", "Jeff Buckley", "Nina Simone", "Fishmans"],
  albums: ["Homogenic", "In the Aeroplane Over the Sea", "To Pimp a Butterfly", "Kind of Blue"],
  songs: ["Hyper-Ballad", "Feeling Good Nina Simone", "Lover, You Should've Come Over", "Redbone"],
};
const PAGE = { artists: "artist", albums: "album", songs: "track" };
const B_NOTE = {
  artists: "almost nobody has played these, so I'm going off genre, country, era and who they've worked with. some of these will miss. that's side B for you.",
  albums: "almost nobody has played these, so I'm going off who made them, the genre and the era. some of these will miss. that's side B for you.",
  songs: "not many people have played these, so I'm going off who made them and their genre. some of these will miss. that's side B for you.",
};
const MAX = 10;
const MODEL = 2; // raise this whenever the model files change, so browsers don't mix old and new ones
const loaded = {}, chosen = { artists: [], albums: [], songs: [] };
let kind = "artists", catalog, engine, search, ids, picks = chosen.artists, matches = [], active = -1;

async function get(path, type, onProgress) {
  const res = await fetch(`./model/${path}?v=${MODEL}`);
  if (!res.ok) throw new Error(path);
  if (!onProgress || !res.body) return res[type]();
  const parts = []; let n = 0;
  for (const r = res.body.getReader(); ;) {
    const { done, value } = await r.read();
    if (done) break;
    parts.push(value); n += value.length; onProgress(n);
  }
  return new Blob(parts).arrayBuffer();
}

const mbid = (i) => {
  const h = [...ids.subarray(i * 16, i * 16 + 16)].map((b) => b.toString(16).padStart(2, "0")).join("");
  return h.replace(/^(.{8})(.{4})(.{4})(.{4})/, "$1-$2-$3-$4-");
};
const maker = (i) => catalog.by ? catalog.credits[catalog.by[i]] : "";
const label = (i) => catalog.by ? `${catalog.name[i]} by ${maker(i)}` : catalog.latin[i] ? `${catalog.name[i]} (${catalog.latin[i]})` : catalog.name[i];

// Type weight and shade follow the share of listeners who have heard an artist, on a log scale.
function weigh(i) {
  const t = Math.min(1, Math.max(0, Math.log(catalog.heard[i] / 30) / Math.log(5000 / 30))) ** 1.5;
  const c = Math.round(105 - 88 * t);
  return `font-weight:${Math.round(100 + 800 * t)};color:rgb(${c},${c},${c})`;
}

function track({ i }) {
  const country = catalog.countries?.[catalog.country[i]];
  const facts = [catalog.genre[i].map((g) => catalog.genres[g]).join(", "), country,
    catalog.year?.[i] && (catalog.by ? catalog.year[i] : `first release ${catalog.year[i]}`)].filter(Boolean).join(" · ");
  const link = el("a", { className: "name", href: `https://listenbrainz.org/${PAGE[kind]}/${mbid(i)}/`, target: "_blank", rel: "noopener", textContent: catalog.name[i], dir: "auto" });
  link.style = weigh(i);
  const main = el("div", {}, link);
  if (catalog.by) main.append(el("div", { className: "by", textContent: maker(i), dir: "auto" }));
  if (catalog.latin?.[i]) main.append(" ", el("span", { className: "latin", textContent: catalog.latin[i] }));
  main.append(el("div", { className: "facts", textContent: facts }));
  const one = Math.round(catalog.listeners / catalog.heard[i]), share = 100 * catalog.heard[i] / catalog.listeners;
  const percent = share.toFixed(share >= 10 ? 0 : share >= .1 ? 1 : 2);
  const meta = el("div", { className: "meta" }, el("span", { className: "heard" }, el("span", { textContent: `heard by 1 in ${one.toLocaleString("en")}` }), el("span", { className: "percent", textContent: ` (${percent}%)` })));
  if (picks.length > 1) {
    const why = el("span", { className: "why" }, "because of ");
    engine.because(i, picks).slice(0, 2).filter((x) => x.share >= .05).forEach((x, j) =>
      why.append(j ? ", " : "", el("b", { textContent: catalog.name[x.pick] }), ` ${Math.round(x.share * 100)}%`));
    meta.append(why);
  }
  if (picks.length < MAX) {
    const plus = el("button", { type: "button", className: "add", textContent: "+ add" });
    plus.setAttribute("aria-label", `add ${label(i)} to your picks`);
    plus.onclick = () => addFrom(li, i);
    meta.append(plus);
  }
  const li = el("li", {}, main, meta);
  li.dataset.id = `${kind}${i}`;
  return li;
}

function render() {
  $("picks").replaceChildren(...picks.map((i) => {
    const b = el("button", { type: "button", textContent: catalog.name[i] });
    if (catalog.by) b.append(" ", el("small", { textContent: maker(i) }));
    b.setAttribute("aria-label", `remove ${label(i)}`);
    b.onclick = () => { picks = chosen[kind] = picks.filter((p) => p !== i); update(); $("q").focus(); };
    b.onpointerenter = b.onfocus = () => record.point(i);
    b.onpointerleave = b.onblur = () => record.point(null);
    return el("li", {}, b);
  }));
  record.point(null);
  record.setPicks(engine ? picks : [], engine?.numbers, kind);
  // For Jeff Mangum.
  record.setPlane(picks.some((i) => plain(catalog.name[i]) === "in the aeroplane over the sea"));
  $("out").hidden = !picks.length || !engine;
  $("q").disabled = picks.length >= MAX;
  if (!engine) return;
  if (!picks.length) {
    $("hint").replaceChildren("or start with ", ...EXAMPLES[kind].map((name) => {
      const i = search(name)[0], b = el("button", { type: "button", textContent: catalog.latin?.[i] || catalog.name[i] });
      b.onclick = () => add(i);
      return b;
    }));
    return;
  }
  $("hint").textContent = picks.length >= MAX ? "that's all 10. drop one if you want to swap it."
    : picks.length < 3 ? "add a couple more. the first few tell me the most." : "";
  const power = $("power").value / 10;
  shuffle($("a"), engine.recommend(picks, { power }).map(track));
  shuffle($("b"), engine.unheard(picks).map(track));
}

function update() {
  const h = picks.length ? `#${kind === "artists" ? "" : `k=${kind}&`}p=${picks.map((i) => mbid(i).slice(0, 8)).join(",")}&o=${$("power").value}` : location.pathname;
  try { history.replaceState(null, "", h); } catch { /* embedded previews may block this */ }
  render();
}

function add(i) {
  if (i === undefined) return;
  if (!picks.includes(i) && picks.length < MAX) picks.push(i);
  $("q").value = ""; show([]); update();
}

// Add something straight from the results. The page stays where it is, and the name drops onto the small record.
function addFrom(li, i) {
  const list = li.parentElement, row = [...list.children].indexOf(li);
  const name = li.querySelector(".name"), from = name.getBoundingClientRect(), disc = $("flip").getBoundingClientRect();
  if (!calm.matches) {
    const ghost = el("span", { className: "ghost", textContent: name.textContent });
    ghost.style.cssText = `left:${from.left}px;top:${from.top}px;font-size:${getComputedStyle(name).fontSize};max-width:${from.width + 2}px`;
    document.body.append(ghost);
    const x = disc.left + disc.width / 2 - from.left, y = disc.top + disc.height / 2 - from.top;
    ghost.animate([{ transform: "none", opacity: 1 }, { transform: `translate(${x}px, ${y}px) scale(.08)`, opacity: .5 }],
      { duration: 520, easing: "cubic-bezier(.5,0,.3,1)" }).finished.finally(() => {
      ghost.remove();
      $("flip").animate([{ transform: "scale(1)" }, { transform: "scale(1.25)" }, { transform: "scale(1)" }], { duration: 260 });
    });
  }
  const top = $("out").getBoundingClientRect().top;
  add(i);
  scrollBy({ top: $("out").getBoundingClientRect().top - top, behavior: "instant" });
  $("said").textContent = `added ${label(i)}. ${picks.length} of ${MAX} picks.`;
  (list.children[Math.min(row, list.children.length - 1)]?.querySelector(".add") || $("power")).focus({ preventScroll: true });
}

function show(list) {
  matches = list; active = list.length ? 0 : -1;
  $("matches").hidden = !list.length;
  $("q").setAttribute("aria-expanded", String(!!list.length));
  $("matches").replaceChildren(...list.map((i, j) => {
    const li = el("li", { id: `m${j}` }, el("span", { textContent: catalog.by ? catalog.name[i] : label(i) }), el("small", { textContent: catalog.by ? maker(i) : catalog.note[i] }));
    li.setAttribute("role", "option");
    li.onpointerdown = (e) => { e.preventDefault(); add(i); };
    return li;
  }));
  mark();
}
function mark() {
  [...$("matches").children].forEach((li, j) => li.setAttribute("aria-selected", String(j === active)));
  if (active >= 0) $("q").setAttribute("aria-activedescendant", `m${active}`); else $("q").removeAttribute("aria-activedescendant");
}

function readLink() {
  const h = new URLSearchParams(location.hash.slice(1));
  const want = (h.get("p") || "").split(",").filter((x) => /^[0-9a-f]{8}$/.test(x)).slice(0, MAX);
  if (/^[0-8]$/.test(h.get("o") || "")) $("power").value = h.get("o");
  if (!want.length) return;
  const at = new Map(want.map((w) => [parseInt(w, 16), w])), found = new Map();
  for (let i = 0; i < catalog.name.length; i++) {
    const v = ((ids[i * 16] << 24) | (ids[i * 16 + 1] << 16) | (ids[i * 16 + 2] << 8) | ids[i * 16 + 3]) >>> 0;
    if (at.has(v) && !found.has(at.get(v))) found.set(at.get(v), i);
  }
  picks = chosen[kind] = [...new Set(want.map((w) => found.get(w)).filter((i) => i !== undefined))];
}

$("q").oninput = () => {
  const list = search($("q").value).filter((i) => !picks.includes(i));
  show(list);
  if (engine) $("hint").textContent = $("q").value.trim() && !list.length ? "can't find that one. check the spelling, or it might be too obscure even for this." : "";
};
$("q").onkeydown = (e) => {
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    if (!matches.length) return;
    e.preventDefault();
    active = (active + (e.key === "ArrowDown" ? 1 : matches.length - 1)) % matches.length; mark();
  } else if (e.key === "Enter" && active >= 0) { e.preventDefault(); add(matches[active]); }
  else if (e.key === "Escape") show([]);
};
$("q").onblur = () => show([]);
// The slider, the tonearm and the weight of the headline all move together.
function reach() {
  const step = Number($("power").value);
  record.setStep(step);
  document.documentElement.style.setProperty("--reach", step / 8);
}
const record = createRecord($("record"), { steps: 8, onDrag: (step) => { $("power").value = step; reach(); update(); } });
$("power").oninput = () => { reach(); update(); };

// The small record in the bar turns over as you pass from side A to side B, and takes you across.
let onB = false;
const turnOver = () => {
  const b = !$("out").hidden && $("side-b").getBoundingClientRect().top < innerHeight * .5;
  if (b === onB) return;
  onB = b;
  $("flip").classList.toggle("b", b);
  $("flip").setAttribute("aria-label", `go to side ${b ? "A" : "B"}`);
};
addEventListener("scroll", turnOver, { passive: true });
$("flip").onclick = () => $(onB ? "side-a" : "side-b").scrollIntoView({ behavior: calm.matches ? "auto" : "smooth" });
$("share").onclick = async () => {
  let ok = true;
  try { await navigator.clipboard.writeText(location.href); } catch { ok = false; }
  $("share").textContent = ok ? "copied" : "copy it from the address bar";
  setTimeout(() => { $("share").textContent = "copy link"; }, 2000);
};

const place = () => {
  $("kind").textContent = kind;
  record.setLabel(kind);
  $("q").setAttribute("aria-label", `search for ${kind === "songs" ? "a song" : `an ${kind.slice(0, -1)}`}`);
  $("b-note").textContent = B_NOTE[kind];
};

// Each catalog is fetched the first time it's needed, and kept.
async function open(next, linked) {
  kind = next; picks = chosen[kind]; catalog = engine = search = null;
  document.querySelector(`#kinds [value=${kind}]`).checked = true;
  show([]); place(); $("q").value = ""; $("q").disabled = true; $("out").hidden = true; $("picks").replaceChildren();
  const mine = () => kind === next;
  const use = (c) => { ({ catalog, ids, search, engine } = c); };
  record.progress(loaded[next] ? 1 : 0);
  if (loaded[next]) { use(loaded[next]); update(); return; }
  $("hint").textContent = "digging through the crates";
  try {
    const slow = get(`${next}/vectors.bin`, "arrayBuffer", (n) => {
      if (mine()) { record.progress(n / 11e6); $("hint").textContent = `digging through the crates: ${(n / 1e6).toFixed(0)} of ${next === "artists" ? 10 : 11} MB`; }
    });
    slow.catch(() => {});
    const scales = get(`${next}/scales.bin`, "arrayBuffer");
    scales.catch(() => {});
    const [c, m] = await Promise.all([get(`${next}/catalog.json`, "json"), get(`${next}/ids.bin`, "arrayBuffer").then((b) => new Uint8Array(b))]);
    const set = { catalog: c, ids: m, search: createSearch(c), engine: null };
    if (mine()) { use(set); if (linked) { readLink(); reach(); } render(); }
    set.engine = createEngine(c, new Int8Array(await slow), new Float32Array(await scales));
    loaded[next] = set;
    if (mine()) record.progress(1);
    if (mine()) { use(set); if (linked) render(); else update(); }
  } catch (e) {
    console.error(e);
    if (mine()) $("hint").textContent = "the catalog didn't load. check your connection and reload the page.";
  }
}

$("kinds").onchange = (e) => open(e.target.value);
reach();
const wanted = new URLSearchParams(location.hash.slice(1)).get("k");
open(wanted in EXAMPLES ? wanted : "artists", true);
