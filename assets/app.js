// BF6 Armory — vanilla JS, no build step. Data: data/weapons.json (tools/build_data.py)

const MAX_CMP = 6;
const FAR = 50; // metres for the "TTK far" column
const COLORS = ["--s1", "--s2", "--s3", "--s4", "--s5", "--s6"]; // see style.css
const CAT_LABEL = {
  "Assault Rifle": "Assault", Carbine: "Carbine", SMG: "SMG", LMG: "LMG",
  DMR: "DMR", "Sniper Rifle": "Sniper", Shotgun: "Shotgun", Pistol: "Pistol",
};
const DEFAULT_CMP = ["b36a4", "m4a1", "rspr"];

const $ = (s) => document.querySelector(s);
const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();

function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === "class") n.className = v;
    else if (k === "style") n.style.cssText = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat()) if (c != null && c !== false) n.append(c instanceof Node ? c : String(c));
  return n;
}
const svg = (tag, attrs = {}) => {
  const n = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  return n;
};

// ---------------------------------------------------------------- math

const band = (w, d) => w.damage?.find((b) => d >= b.from && (b.to == null || d < b.to)) ?? null;
// Chest damage inside a band at distance d; ramps (dmg -> dmgEnd) are linear.
const bandDmg = (b, d) => (b.dmgEnd != null && b.to != null ? b.dmg + ((b.dmgEnd - b.dmg) * (d - b.from)) / (b.to - b.from) : b.dmg);
const dmgAt = (w, d) => { const b = band(w, d); return b ? bandDmg(b, d) : null; };
const stkOf = (dmg) => Math.ceil(100 / dmg - 1e-6);
const ttkOf = (w, dmg) => (dmg == null || !w.rpm ? null : ((stkOf(dmg) - 1) * 60000) / w.rpm);
const ttkAt = (w, d) => ttkOf(w, dmgAt(w, d));
// Expected TTK when only `acc`% of shots hit: STK hits take STK / acc shots on average.
// If that empties the magazine, each reload adds the weapon's reload time.
function ttkAcc(w, dmg, acc = 100) {
  if (dmg == null || !w.rpm) return null;
  const shots = Math.max(1, Math.ceil(stkOf(dmg) / (acc / 100) - 1e-9));
  const reloads = w.mag ? Math.floor((shots - 1) / w.mag) : 0;
  return ((shots - 1) * 60000) / w.rpm + reloads * (w.reload ?? 0) * 1000;
}
const ACC_OPTIONS = [10, 25, 50, 100];
// Hit zone: chest damage times the weapon's limb or headshot multiplier.
const ZONES = { chest: "Chest", limb: "Limbs", head: "Head" };
const zoneMult = (w, zone = state.zone) => (zone === "head" ? w.hsMult ?? 1 : zone === "limb" ? w.limbMult ?? 1 : 1);
const zoneDmgAt = (w, d) => { const v = dmgAt(w, d); return v == null ? null : v * zoneMult(w); };
// Sweet spots: constant bands at the weapon's peak damage that hit harder than at close range.
const sweetSpots = (w) => {
  const a = w.damage ?? [];
  if (!a.length) return [];
  const peak = Math.max(...a.map((b) => Math.max(b.dmg, b.dmgEnd ?? b.dmg)));
  return peak > a[0].dmg ? a.filter((b) => b.dmgEnd == null && b.dmg === peak) : [];
};

const magText = (w) => (w.mag == null ? "—" : `${w.mag}${w.chamber ? `+${w.chamber}` : ""}`);
const fmt = {
  ms: (v) => (v == null ? "—" : `${Math.round(v)} ms`),
  ttk: (v) => (v == null ? "—" : v === 0 ? "1 shot" : `${Math.round(v)} ms`),
  num: (v, u = "") => (v == null ? "—" : `${+(+v).toFixed(2)}${u}`),
};
const dmgRange = (w) => {
  if (!w.damage) return "—";
  const last = w.damage[w.damage.length - 1];
  const a = w.damage[0].dmg, b = last.dmgEnd ?? last.dmg;
  return a === b ? fmt.num(a) : `${fmt.num(a)} → ${fmt.num(b)}`;
};

// ---------------------------------------------------------------- state

const state = { weapons: [], byId: new Map(), cat: "All", q: "", sort: { key: null, dir: 1 }, cmp: [], chart: "ttk", open: null, focus: null, acc: 100, zone: "chest", sourceNames: {} };

function readHash() {
  const p = new URLSearchParams(location.hash.slice(1));
  const ids = (p.get("w") ?? "").split(",").filter((id) => state.byId.has(id));
  state.cmp = p.has("w") ? ids.slice(0, MAX_CMP) : DEFAULT_CMP.filter((id) => state.byId.has(id));
  state.chart = p.get("c") === "dmg" ? "dmg" : "ttk";
  state.acc = ACC_OPTIONS.includes(+p.get("a")) ? +p.get("a") : 100;
  state.zone = p.get("z") in ZONES ? p.get("z") : "chest";
  const t = p.get("t");
  state.cat = state.weapons.some((w) => w.category === t) ? t : "All";
  // Sort is "s=key" (ascending) or "s=-key" (descending)
  const s = p.get("s") ?? "", key = s.replace(/^-/, "");
  state.sort = COLS.some((c) => c.key === key) ? { key, dir: s.startsWith("-") ? -1 : 1 } : { key: null, dir: 1 };
}
function writeHash() {
  const p = new URLSearchParams();
  p.set("w", state.cmp.join(","));
  if (state.chart !== "ttk") p.set("c", state.chart);
  if (state.acc !== 100) p.set("a", state.acc);
  if (state.zone !== "chest") p.set("z", state.zone);
  if (state.cat !== "All") p.set("t", state.cat);
  if (state.sort.key) p.set("s", (state.sort.dir < 0 ? "-" : "") + state.sort.key);
  history.replaceState(null, "", "#" + p.toString().replace(/%2C/g, ","));
}
const colorOf = (id) => css(COLORS[state.cmp.indexOf(id)]);

function toggleCmp(id) {
  const i = state.cmp.indexOf(id);
  if (i >= 0) state.cmp.splice(i, 1);
  else if (state.cmp.length < MAX_CMP) state.cmp.push(id);
  writeHash();
  renderCompare();
  renderTable();
}

// ---------------------------------------------------------------- table

const COLS = [
  { key: "name", label: "Weapon", get: (w) => w.name.toLowerCase(), dir: 1 },
  { key: "dmg", label: "Damage", get: (w) => w.damage?.[0].dmg, dir: -1, cell: dmgRange },
  { key: "rpm", label: "RPM", get: (w) => w.rpm, dir: -1, cell: (w) => fmt.num(w.rpm) },
  { key: "ttk0", label: "TTK close", get: (w) => ttkAt(w, 0), dir: 1, cell: (w) => fmt.ttk(ttkAt(w, 0)) },
  { key: "ttkf", label: `TTK ${FAR} m`, get: (w) => ttkAt(w, FAR), dir: 1, cell: (w) => fmt.ttk(ttkAt(w, FAR)) },
  { key: "velocity", label: "Velocity", get: (w) => w.velocity, dir: -1, cell: (w) => fmt.num(w.velocity, " m/s") },
  { key: "mag", label: "Mag", get: (w) => w.mag, dir: -1, cell: (w) => magText(w) },
  { key: "ads", label: "ADS", get: (w) => w.ads, dir: 1, cell: (w) => fmt.ms(w.ads) },
];

function renderHead() {
  const tr = el("tr", {}, el("th", { "aria-label": "Compare" }));
  for (const c of COLS) {
    const active = state.sort.key === c.key;
    const arrow = active ? (state.sort.dir === c.dir ? " ↓" : " ↑") : "";
    tr.append(el("th", {
      "data-sort": c.key,
      "aria-sort": active ? (state.sort.dir > 0 ? "ascending" : "descending") : null,
      title: "Sort",
      onclick: () => {
        state.sort = active ? { key: c.key, dir: -state.sort.dir } : { key: c.key, dir: c.dir };
        writeHash(); renderHead(); renderTable();
      },
    }, c.label + arrow));
  }
  $("#wtable thead").replaceChildren(tr);

  // Sort dropdown, shown instead of the header on phones
  const sel = $("#sortSel");
  const cur = state.sort.key ? `${state.sort.key}:${state.sort.dir}` : "";
  sel.replaceChildren(el("option", { value: "" }, "Sort"),
    ...COLS.flatMap((c) => {
      const best = c.dir, label = c.key === "name" ? ["A → Z", "Z → A"] : ["best first", "worst first"];
      return [best, -best].map((d, i) => el("option", { value: `${c.key}:${d}`, selected: cur === `${c.key}:${d}` }, `${c.label}: ${label[i]}`));
    }));
}

function visible() {
  const q = state.q.trim().toLowerCase().replace(/[\s.-]/g, "");
  let list = state.weapons.filter((w) =>
    (state.cat === "All" || w.category === state.cat) &&
    (!q || w.name.toLowerCase().replace(/[\s.-]/g, "").includes(q)));
  const col = COLS.find((c) => c.key === state.sort.key);
  if (col) {
    const d = state.sort.dir;
    list = [...list].sort((a, b) => {
      const x = col.get(a), y = col.get(b);
      if (x == null) return 1;
      if (y == null) return -1;
      return (x < y ? -1 : x > y ? 1 : 0) * d;
    });
  }
  return list;
}

function renderTable() {
  const rows = [];
  for (const w of visible()) {
    const on = state.cmp.includes(w.id);
    const full = !on && state.cmp.length >= MAX_CMP;
    const btn = el("button", {
      type: "button", class: "add-btn" + (on ? " on" : ""),
      style: on ? `--c:${colorOf(w.id)}` : null,
      disabled: full,
      "aria-pressed": on ? "true" : "false",
      title: on ? "Remove from compare" : full ? "Compare is full (6)" : "Add to compare",
      "aria-label": `${on ? "Remove" : "Add"} ${w.name} ${on ? "from" : "to"} compare`,
      onclick: (e) => { e.stopPropagation(); toggleCmp(w.id); },
    }, on ? "✓" : "＋");
    const tr = el("tr", {
      class: "w" + (on ? " sel" : ""), style: on ? `--c:${colorOf(w.id)}` : null,
      tabindex: "0", "aria-expanded": state.open === w.id ? "true" : "false",
      onclick: () => { state.open = state.open === w.id ? null : w.id; renderTable(); },
      onkeydown: (e) => { if (e.key === "Enter") e.currentTarget.click(); },
    }, el("td", { class: "add" }, btn));
    for (const c of COLS) {
      if (c.key === "name") {
        tr.append(el("td", { class: "c-name" }, el("span", { class: "name" }, w.name),
          el("span", { class: "cat" }, CAT_LABEL[w.category] ?? w.category),
          w.new && el("span", { class: "badge", title: "Added this season" }, "NEW")));
      } else {
        const v = c.cell(w);
        tr.append(el("td", { class: `c-${c.key}${v === "—" ? " na" : ""}`, "data-label": c.label }, v));
      }
    }
    rows.push(tr);
    if (state.open === w.id) rows.push(el("tr", { class: "detail" }, el("td", { colspan: COLS.length + 1 }, detail(w))));
  }
  $("#wtable tbody").replaceChildren(...rows);
}

// "✓3" when several independent sources agree, "unconfirmed" when only one does.
function confirmMark(srcs, alt) {
  const names = (srcs ?? []).map((k) => state.sourceNames[k] ?? k);
  const others = Object.entries(alt ?? {}).map(([k, v]) => `${state.sourceNames[k] ?? k} lists ${v}`);
  const title = [names.length ? `Confirmed by: ${names.join(", ")}` : "", ...others].filter(Boolean).join("\n");
  if (names.length >= 2) return el("span", { class: "conf", title }, `✓${names.length}`);
  return el("span", { class: "conf unconf", title: title || "Only one source" }, "unconfirmed");
}

function detail(w) {
  let dmgTable;
  if (w.damage) {
    // Time to kill for one zone over a band; ramps show the range from start to end.
    const zoneCell = (b, mult, label) => {
      const d0 = b.dmg * mult, d1 = (b.dmgEnd ?? b.dmg) * mult;
      const s0 = stkOf(d0), s1 = stkOf(d1);
      const t0 = ttkOf(w, d0), t1 = ttkOf(w, d1);
      const ttk = s0 === s1 ? fmt.ttk(t0) : `${fmt.ttk(Math.min(t0, t1))}–${fmt.ttk(Math.max(t0, t1))}`;
      const shots = s0 === s1 ? `${s0}×` : `${Math.min(s0, s1)}–${Math.max(s0, s1)}×`;
      return el("td", { class: "d-zone", "data-label": label, title: `${fmt.num(d0)}${b.dmgEnd != null ? ` → ${fmt.num(d1)}` : ""} damage per hit` },
        ttk, el("span", { class: "stk" }, ` ${shots}`));
    };
    dmgTable = el("table", { class: "dmg-table" },
      el("tr", { class: "d-head" }, ...["Range", "Damage", "Chest", "Stomach / limbs", "Head", ""].map((h) => el("th", {}, h))),
      ...w.damage.map((b) => el("tr", {},
        el("td", { class: "d-range" }, b.to == null ? `${b.from}+ m` : `${b.from}–${b.to} m`),
        el("td", { class: "d-dmg" }, b.dmgEnd != null ? `${fmt.num(b.dmg)} → ${fmt.num(b.dmgEnd)}` : fmt.num(b.dmg)),
        zoneCell(b, 1, "Chest"), zoneCell(b, w.limbMult ?? 1, "Limbs"), zoneCell(b, w.hsMult ?? 1, "Head"),
        el("td", { class: "d-src" }, confirmMark(b.src, null)))));
  } else {
    dmgTable = el("p", { class: "muted" }, "Damage by range hasn't been published for this weapon yet.");
  }
  const stat = (label, key, val) => [el("dt", {}, label), el("dd", {}, val, " ", key ? confirmMark(w.sources?.[key], w.alt?.[key]) : "")];
  const stats = el("dl", {},
    stat("Fire rate", "rpm", fmt.num(w.rpm, " rpm")),
    stat("Velocity", "velocity", fmt.num(w.velocity, " m/s")),
    stat("Magazine", "mag", magText(w)),
    stat("Reload", "reload", `${fmt.num(w.reload, " s")}${w.reloadEmpty ? ` (empty ${fmt.num(w.reloadEmpty, " s")})` : ""}`),
    stat("ADS", "ads", fmt.ms(w.ads)),
    stat("Headshot", "hsMult", w.hsMult ? `×${w.hsMult}` : "—"),
    stat("Limbs", "limbMult", w.limbMult ? `×${w.limbMult}` : "—"),
    w.recoilV != null && stat("Recoil (V / H)", null, `${w.recoilV} / ${w.recoilH}`),
    w.unlock && stat("Unlock", null, w.unlock));
  const disputes = (w.damage ?? []).flatMap((b) => (b.disputed ?? []).map((n) =>
    `${state.sourceNames[n.source] ?? n.source} measured ${n.measured.map(([d, v]) => `${v} at ${d} m`).join(", ")}`));
  return el("div", { class: "detail" },
    el("div", { class: "detail-grid" },
      el("div", {}, el("h3", {}, "Damage by range"), dmgTable),
      el("div", {}, el("h3", {}, "Stats"), stats)),
    el("p", { class: "src" },
      "✓ = number of independent sources that agree; hover for which. ",
      "Headshots assume standard ammo.",
      w.category === "Shotgun" ? " Damage assumes every pellet hits." : "",
      disputes.length ? ` Disputed: ${disputes.join("; ")}.` : ""));
}

// ---------------------------------------------------------------- compare

function renderCompare() {
  const ws = state.cmp.map((id) => state.byId.get(id));
  for (const b of document.querySelectorAll("[data-chart]")) b.setAttribute("aria-pressed", String(b.dataset.chart === state.chart));
  for (const b of document.querySelectorAll("[data-acc]")) b.setAttribute("aria-pressed", String(+b.dataset.acc === state.acc));
  $("#accCtl").hidden = state.chart !== "ttk";
  for (const b of document.querySelectorAll("[data-zone]")) b.setAttribute("aria-pressed", String(b.dataset.zone === state.zone));
  const setFocus = (id) => {
    if (state.focus === id) return;
    state.focus = id;
    for (const k of document.querySelectorAll("#legend .key")) k.classList.toggle("dim", id != null && k.dataset.id !== id);
    if (ws.length) drawChart(ws);
  };
  state.focus = null;
  $("#legend").replaceChildren(...ws.map((w) => el("span", {
    class: "key", "data-id": w.id, tabindex: "0", title: "Highlight on chart",
    onpointerenter: () => setFocus(w.id), onpointerleave: () => setFocus(null),
    onfocus: () => setFocus(w.id), onblur: () => setFocus(null),
  },
    el("span", { class: "swatch", style: `background:${colorOf(w.id)}` }), w.name,
    el("button", { class: "x", type: "button", "aria-label": `Remove ${w.name}`, onclick: () => toggleCmp(w.id) }, "×"))));
  // Say so when the chosen hit zone changes nothing for a weapon (e.g. shotguns: x1 headshots, no limb cut).
  const same = state.zone === "chest" ? [] : ws.filter((w) => w.damage && zoneMult(w) === 1);
  $("#zoneNote").hidden = !same.length;
  $("#zoneNote").textContent = same.length
    ? `${state.zone === "head" ? "No headshot bonus" : "No reduced limb damage"}: ${same.map((w) => w.name).join(", ")}`
    : "";
  if (ws.length) {
    $("#legend").append(el("button", {
      type: "button", class: "clear-btn", title: "Remove all weapons from the comparison",
      onclick: () => { state.cmp = []; writeHash(); renderCompare(); renderTable(); },
    }, "Clear all"));
  }
  const empty = ws.length === 0;
  $("#cmpStats").hidden = empty;
  drawChart(ws); // with no weapons it draws empty axes and a hint
  if (empty) return;
  statsTable(ws);
}

const accLabel = () => {
  const parts = [state.zone !== "chest" && ZONES[state.zone].toLowerCase(), state.acc < 100 && `${state.acc}% hits`].filter(Boolean);
  return parts.length ? ` (${parts.join(", ")})` : "";
};

function statsTable(ws) {
  const rows = [
    ["Fire rate (rpm)", (w) => w.rpm, -1, (v) => fmt.num(v)],
    [`TTK close${accLabel()}`, (w) => ttkAcc(w, zoneDmgAt(w, 0), state.acc), 1, fmt.ttk],
    [`TTK ${FAR} m${accLabel()}`, (w) => ttkAcc(w, zoneDmgAt(w, FAR), state.acc), 1, fmt.ttk],
    ["Velocity (m/s)", (w) => w.velocity, -1, (v) => fmt.num(v)],
    ["Magazine", (w) => w.mag, -1, (v) => fmt.num(v)],
    ["Reload (s)", (w) => w.reload, 1, (v) => fmt.num(v)],
    ["ADS", (w) => w.ads, 1, fmt.ms],
    ["Headshot ×", (w) => w.hsMult, -1, (v) => fmt.num(v)],
  ];
  const t = el("table", {}, el("thead", {}, el("tr", {}, el("th"), ...ws.map((w) => el("th", {}, w.name)))));
  const tb = el("tbody");
  for (const [label, get, dir, f] of rows) {
    const vals = ws.map(get);
    const nums = vals.filter((v) => v != null);
    // highlight the best value only when the weapons actually differ on this row
    const differ = new Set(nums).size > 1;
    const best = ws.length > 1 && differ ? (dir > 0 ? Math.min(...nums) : Math.max(...nums)) : null;
    tb.append(el("tr", {}, el("th", {}, label),
      ...vals.map((v) => el("td", { class: v != null && v === best ? "best" : null }, f(v)))));
  }
  t.append(tb);
  $("#cmpStats").replaceChildren(t);
}

function niceMax(v) {
  if (v <= 0) return 1;
  const p = 10 ** Math.floor(Math.log10(v));
  return [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].map((m) => m * p).find((m) => m >= v);
}

function drawChart(ws) {
  const box = $("#chart");
  const W = box.clientWidth, H = box.clientHeight;
  const spots = ws.flatMap((w) => sweetSpots(w).map((b) => ({ w, from: b.from, to: b.to, color: colorOf(w.id) })));
  const LANE = 7; // one thin row per sweet spot above the plot, so they never overlap
  const m = { l: 52, r: 12, t: 10 + (spots.length ? spots.length * LANE + 6 : 0), b: 28 };
  spots.forEach((sp, i) => (sp.lane = 8 + i * LANE));
  const focusOf = (sp) => state.focus === sp.w.id;
  const iw = W - m.l - m.r, ih = H - m.t - m.b;

  const lastBreak = Math.max(0, ...ws.flatMap((w) => (w.damage ?? []).map((b) => b.to ?? b.from)));
  // Distance axis: 25% past the last drop-off of any selected weapon, rounded up; 50-300 m.
  const xMax = ws.length ? Math.min(300, Math.max(50, niceMax(lastBreak * 1.25))) : 100;
  const isTtk = state.chart === "ttk";
  // Lines stay straight through sweet spots (the bars above the plot mark them): for
  // weapons with a sweet spot, damage is capped at the close-range value.
  const cap = (w) => (sweetSpots(w).length ? w.damage[0].dmg : Infinity);
  const lineDmgAt = (w, d) => { const v = dmgAt(w, d); return v == null ? null : Math.min(v, cap(w)) * zoneMult(w); };
  const val = (w, d) => { const v = lineDmgAt(w, d); return v == null ? null : isTtk ? ttkAcc(w, v, state.acc) : v; };
  const inSweet = (w, d) => sweetSpots(w).find((b) => d >= b.from && (b.to == null || d < b.to));
  const unit = isTtk ? " ms" : "";

  // Points of each line: constant bands are flat; ramps are sampled (straight pieces for
  // damage, steps for TTK where the shots-to-kill change).
  const series = ws.map((w) => {
    const pts = [];
    for (const b of w.damage ?? []) {
      if (b.from >= xMax) break;
      const to = Math.min(b.to ?? xMax, xMax);
      if (b.dmgEnd == null) {
        const v = val(w, b.from);
        pts.push([b.from, v], [to, v]);
        continue;
      }
      const stepM = isTtk ? 0.1 : 0.5;
      let prev = null;
      for (let d = b.from; d <= to + 1e-9; d += stepM) {
        const dd = Math.min(d, to - 1e-6), v = val(w, dd);
        if (isTtk) {
          if (prev == null) pts.push([b.from, v]);
          else if (v !== prev) pts.push([dd, prev], [dd, v]);
          prev = v;
        } else pts.push([Math.min(d, to), v]);
      }
      if (isTtk) pts.push([to, prev]);
    }
    return { w, pts, color: colorOf(w.id) };
  });
  const yMax = ws.length ? niceMax(Math.max(1, ...series.flatMap((s) => s.pts.map((p) => p[1]))) * 1.08) : isTtk ? 600 : 100;
  const x = (d) => m.l + (d / xMax) * iw;
  const y = (v) => m.t + ih - (v / yMax) * ih;

  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img",
    "aria-label": `${isTtk ? "Time to kill" : "Damage per shot"} by distance for ${ws.map((w) => w.name).join(", ")}` });

  const yt = 5;
  for (let i = 0; i <= yt; i++) {
    const v = (yMax / yt) * i;
    root.append(svg("line", { class: "grid", x1: m.l, x2: m.l + iw, y1: y(v), y2: y(v) }));
    const t = svg("text", { x: m.l - 8, y: y(v) + 4, "text-anchor": "end" });
    t.textContent = Math.round(v) + unit;
    root.append(t);
  }
  // tick spacing: the smallest clean step that leaves ~60 px between labels
  const step = [5, 10, 25, 50, 100].find((st) => (iw / xMax) * st >= 60) ?? 100;
  for (let d = 0; d <= xMax; d += step) {
    const t = svg("text", { x: x(d), y: H - 8, "text-anchor": "middle" });
    t.textContent = d + (d === xMax ? " m" : "");
    root.append(t);
  }

  const surface = css("--surface");
  // Sweet spots: thin dashed edges through the plot (the lane bars sit above it).
  for (const sp of spots) {
    for (const d of [sp.from, sp.to]) {
      if (d == null || d <= 0 || d >= xMax) continue;
      root.append(svg("line", { x1: x(d), x2: x(d), y1: m.t - 2, y2: m.t + ih, stroke: sp.color,
        "stroke-width": 1, "stroke-dasharray": "2 4", opacity: focusOf(sp) ? 0.9 : 0.45 }));
    }
    const x2 = x(Math.min(sp.to ?? xMax, xMax));
    root.append(svg("rect", { x: x(sp.from), y: sp.lane, width: Math.max(2, x2 - x(sp.from)), height: 4, rx: 2,
      fill: sp.color, opacity: focusOf(sp) ? 1 : 0.85 }));
  }

  if (spots.length) {
    const t = svg("text", { x: m.l - 6, y: spots[0].lane + 5, "text-anchor": "end", "font-size": 10 });
    t.textContent = "sweet spot";
    root.append(t);
  }

  // Split every line into straight pieces at every breakpoint of every weapon, then group
  // pieces that coincide, so overlapping weapons are drawn as alternating dashes.
  const r1 = (v) => +v.toFixed(1);
  const raw = series.map((s) => s.pts.map((p) => [r1(x(p[0])), r1(y(p[1]))]));
  const XS = [...new Set(raw.flat().map((p) => p[0]))].sort((a, b) => a - b);
  const YS = [...new Set(raw.flat().map((p) => p[1]))].sort((a, b) => a - b);
  const segs = new Map(); // key -> { c: [x1, y1, x2, y2], members: [series index] }
  const add = (c, si) => {
    const key = c.join(",");
    if (!segs.has(key)) segs.set(key, { c, members: [] });
    const g = segs.get(key);
    if (!g.members.includes(si)) g.members.push(si);
  };
  raw.forEach((pts, si) => {
    for (let i = 1; i < pts.length; i++) {
      let [[ax, ay], [bx, by]] = [pts[i - 1], pts[i]];
      if (ax === bx && ay === by) continue;
      if (ax !== bx && ay !== by) { add([ax, ay, bx, by], si); continue; } // ramp piece
      if (ay === by) { // horizontal: cut at every x breakpoint
        if (ax > bx) [ax, bx] = [bx, ax];
        const cuts = [ax, ...XS.filter((v) => v > ax && v < bx), bx];
        for (let k = 1; k < cuts.length; k++) add([cuts[k - 1], ay, cuts[k], ay], si);
      } else { // vertical: cut at every y level
        if (ay > by) [ay, by] = [by, ay];
        const cuts = [ay, ...YS.filter((v) => v > ay && v < by), by];
        for (let k = 1; k < cuts.length; k++) add([ax, cuts[k - 1], ax, cuts[k]], si);
      }
    }
  });
  const focus = series.findIndex((s) => s.w.id === state.focus);
  const DASH = 12;
  const lineAt = (c, attrs) => svg("line", { x1: c[0], y1: c[1], x2: c[2], y2: c[3], ...attrs });
  for (const { c } of segs.values()) root.append(lineAt(c, { stroke: surface, "stroke-width": 6, "stroke-linecap": "round" }));
  const top = [];
  for (const { c, members } of segs.values()) {
    const shown = focus >= 0 && members.includes(focus) ? [] : members; // focused line is drawn last, solid
    const n = shown.length;
    shown.forEach((si, i) => {
      const attrs = { stroke: series[si].color, "stroke-width": 2, "stroke-linecap": n > 1 ? "butt" : "round" };
      if (n > 1) Object.assign(attrs, { "stroke-dasharray": `${DASH} ${DASH * (n - 1)}`, "stroke-dashoffset": ((n - i) % n) * DASH });
      if (focus >= 0) attrs.opacity = 0.2;
      root.append(lineAt(c, attrs));
    });
    if (focus >= 0 && members.includes(focus)) {
      for (const si of members) if (si !== focus) root.append(lineAt(c, { stroke: series[si].color, "stroke-width": 2, opacity: 0.2 }));
      top.push(c);
    }
  }
  for (const c of top) {
    root.append(lineAt(c, { stroke: surface, "stroke-width": 6, "stroke-linecap": "round" }));
    root.append(lineAt(c, { stroke: series[focus].color, "stroke-width": 2.5, "stroke-linecap": "round" }));
  }

  if (!ws.length) {
    const lines = iw < 520
      ? ["Add weapons with ＋", "in the table below (up to 6)"]
      : ["Add weapons with ＋ in the table below to compare them (up to 6)"];
    lines.forEach((line, i) => {
      const t = svg("text", { x: m.l + iw / 2, y: m.t + ih / 2 + (i - (lines.length - 1) / 2) * 20, "text-anchor": "middle", class: "chart-hint" });
      t.textContent = line;
      root.append(t);
    });
    box.replaceChildren(root);
    return;
  }

  const hair = svg("line", { class: "hair", y1: m.t, y2: m.t + ih, visibility: "hidden" });
  const dots = svg("g");
  root.append(hair, dots);
  const hit = svg("rect", { x: m.l, y: m.t, width: iw, height: ih, fill: "transparent" });
  root.append(hit);

  const sweetNote = (w, d) => {
    const b = inSweet(w, d);
    if (!b) return "";
    return isTtk ? " · sweet spot" : ` · sweet spot: ${fmt.num(b.dmg * zoneMult(w))}`;
  };
  const tip = $("#tip");
  const move = (ev) => {
    const r = root.getBoundingClientRect();
    const d = Math.max(0, Math.min(xMax, Math.round(((ev.clientX - r.left) * (W / r.width) - m.l) / iw * xMax)));
    hair.setAttribute("x1", x(d)); hair.setAttribute("x2", x(d)); hair.setAttribute("visibility", "visible");
    dots.replaceChildren();
    const rows = series.map((s) => ({ s, v: val(s.w, d) }));
    for (const { s, v } of rows) if (v != null) dots.append(svg("circle", { cx: x(d), cy: y(v), r: 4, fill: s.color, stroke: surface, "stroke-width": 2 }));
    tip.replaceChildren(el("div", { class: "t-head" }, `${d} m`),
      ...rows.sort((a, b) => (a.v == null) - (b.v == null) || (isTtk ? a.v - b.v : b.v - a.v))
        .map(({ s, v }) => el("div", { class: "t-row" },
          el("span", { class: "t-key", style: `background:${s.color}` }),
          el("b", {}, v == null ? "—" : isTtk ? fmt.ttk(v) : fmt.num(v)),
          el("span", {}, s.w.name + sweetNote(s.w, d)))));
    tip.hidden = false;
    const tw = tip.offsetWidth, th = tip.offsetHeight;
    let left = ev.clientX + 14;
    if (left + tw > innerWidth - 8) left = ev.clientX - tw - 14;
    tip.style.left = left + "px";
    tip.style.top = Math.max(8, Math.min(innerHeight - th - 8, ev.clientY - th / 2)) + "px";
  };
  const leave = () => { tip.hidden = true; hair.setAttribute("visibility", "hidden"); dots.replaceChildren(); };
  hit.addEventListener("pointermove", move);
  hit.addEventListener("pointerdown", move); // tap on touch screens
  hit.addEventListener("pointerleave", leave);

  box.replaceChildren(root);
}

// ---------------------------------------------------------------- init

// "Game data: 10 Nov 2026", flagged once it is old enough that a patch may have changed it.
const STALE_DAYS = 30;
function showFreshness(meta) {
  const day = (iso) => iso && !isNaN(Date.parse(iso)) ? new Date(iso + "T00:00:00Z") : null;
  const fmt = (d) => d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
  const game = day(meta.gameData), built = day(meta.generated);
  if (!game) return;
  const age = Math.floor((Date.now() - game) / 86400000);
  const stale = age > STALE_DAYS;
  const box = $("#fresh");
  box.replaceChildren(" · Game data: ", el("time", { datetime: meta.gameData }, fmt(game)),
    stale ? el("span", { class: "stale" }, ` (${age} days old, may predate the latest patch)`) : "");
  box.title = built ? `Game data dated ${fmt(game)}; this page's data was rebuilt on ${fmt(built)}.` : "";
  box.hidden = false;
}

async function init() {
  const data = await (await fetch("data/weapons.json")).json();
  state.weapons = data.weapons;
  state.byId = new Map(data.weapons.map((w) => [w.id, w]));
  $("#count").textContent = data.weapons.length;
  if (data.meta.season) { $("#season").textContent = data.meta.season; $("#season").hidden = false; }
  showFreshness(data.meta);
  state.sourceNames = Object.fromEntries(data.meta.sources.map((s) => [s.id, s.name]));
  const linked = data.meta.sources.filter((s) => s.url);
  $("#sources").replaceChildren(...linked.flatMap((s, i) => [
    i ? (i === linked.length - 1 ? " and " : ", ") : "", el("a", { href: s.url, rel: "noopener" }, s.name)]));

  const cats = ["All", ...data.meta.categories.filter((c) => data.weapons.some((w) => w.category === c))];
  const renderCats = () => $("#cats").replaceChildren(...cats.map((c) => el("button", {
    type: "button", "aria-pressed": String(state.cat === c),
    onclick: () => { state.cat = c; writeHash(); renderCats(); renderTable(); },
  }, c === "All" ? "All" : CAT_LABEL[c] ?? c)));

  $("#q").addEventListener("input", (e) => { state.q = e.target.value; renderTable(); });
  $("#sortSel").addEventListener("change", (e) => {
    const [key, dir] = e.target.value.split(":");
    state.sort = key ? { key, dir: +dir } : { key: null, dir: 1 };
    writeHash(); renderHead(); renderTable();
  });
  for (const b of document.querySelectorAll("[data-chart]")) {
    b.addEventListener("click", () => { state.chart = b.dataset.chart; writeHash(); renderCompare(); });
  }
  for (const b of document.querySelectorAll("[data-zone]")) {
    b.addEventListener("click", () => { state.zone = b.dataset.zone; writeHash(); renderCompare(); });
  }
  for (const b of document.querySelectorAll("[data-acc]")) {
    b.addEventListener("click", () => { state.acc = +b.dataset.acc; writeHash(); renderCompare(); });
  }
  let rt;
  addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(renderCompare, 100); });
  matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => { renderCompare(); renderTable(); });

  // A pasted or hand-edited link (only the #... part changing) re-reads the state.
  // writeHash() uses replaceState, which doesn't fire this, so there's no loop.
  addEventListener("hashchange", () => { readHash(); renderCats(); renderHead(); renderCompare(); renderTable(); });

  readHash();
  renderCats();
  renderHead();
  renderCompare();
  renderTable();
}

init().catch((err) => {
  console.error(err);
  document.querySelector("main").prepend(el("p", { class: "empty" },
    "Couldn't load weapon data. Serve this folder over HTTP (e.g. python3 -m http.server) rather than opening the file directly."));
});
