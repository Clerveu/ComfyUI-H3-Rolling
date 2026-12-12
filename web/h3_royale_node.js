// The H3 Royale node's panel and the H3 Royale Words node's two boxes.
//
// The Royale node has one input for all of its settings, `settings`, and this file draws it: two fixed columns,
// every setting showing, from the field list the server sends along (royale_fields.py -> the input's "panel").
// The widget's value is a plain object {name: value}; that object is what is saved in the workflow and what the
// node receives. Keys that start with _ are the panel's own (which view the arms are in, what the seed does
// after a run) and the node ignores them.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const CSS_ID = "h3-royale-css";
function css() {
  if (document.getElementById(CSS_ID)) return;
  const l = document.createElement("link");
  l.id = CSS_ID; l.rel = "stylesheet"; l.href = new URL("./h3_royale.css", import.meta.url).href;
  document.head.appendChild(l);
}
const el = (tag, cls, html) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; };
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const opts = (list, cur, label) => list.map((o) => `<option value="${esc(o)}"${String(o) === String(cur) ? " selected" : ""}>${esc(label ? label(o) : o)}</option>`).join("");
const short = (f) => String(f).split(/[\\/]/).pop().replace(/\.safetensors$|\.gguf$|\.pt$/i, "");
const clone = (v) => JSON.parse(JSON.stringify(v));
// keys and clicks inside the panel stay in the panel (the canvas would otherwise take Delete, Ctrl+A, a drag ...)
function quiet(root) {
  for (const ev of ["keydown", "keyup", "keypress", "pointerdown", "mousedown", "dblclick", "wheel", "contextmenu", "paste", "copy", "cut"])
    root.addEventListener(ev, (e) => { if (ev !== "wheel" || e.target.closest("textarea, select")) e.stopPropagation(); });
}

// a dropdown that opens as a list with a search box on top: typing narrows it (every word typed must appear),
// arrows move, Enter picks, Escape closes. Picking sets the select and fires its change as a normal pick would.
function searchable(sel) {
  const open = (typed) => {
    document.querySelector(".h3r-pick")?.remove();
    const r = sel.getBoundingClientRect(), all = [...sel.options].filter((o) => !o.disabled);
    const pop = el("div", "h3r-pick"), q = el("input"), list = el("div", "items");
    q.type = "text"; q.placeholder = "search"; q.value = typed || ""; q.spellcheck = false;
    pop.style.left = r.left + "px"; pop.style.minWidth = Math.max(r.width, 180) + "px"; pop.style.maxWidth = Math.max(window.innerWidth - r.left - 8, 180) + "px";
    const below = window.innerHeight - r.bottom;
    if (below < 220 && r.top > below) pop.style.bottom = (window.innerHeight - r.top + 2) + "px"; else pop.style.top = (r.bottom + 2) + "px";
    pop.style.maxHeight = Math.max(below, r.top, 160) - 10 + "px";
    let shown = [], at = 0;
    const mark = () => list.querySelectorAll(".it").forEach((d, i) => { d.classList.toggle("at", i === at); if (i === at) d.scrollIntoView({ block: "nearest" }); });
    const fill = () => {
      const words = q.value.toLowerCase().split(/\s+/).filter(Boolean);
      shown = all.filter((o) => { const t = (o.text + " " + o.value).toLowerCase(); return words.every((w) => t.includes(w)); });
      at = Math.max(0, shown.findIndex((o) => o.value === sel.value));
      list.innerHTML = ""; if (!shown.length) list.appendChild(el("div", "none", "nothing matches"));
      shown.forEach((o, i) => { const d = el("div", "it" + (o.value === sel.value ? " cur" : "")); d.textContent = o.text;
        d.onpointerdown = (e) => { e.preventDefault(); e.stopPropagation(); pick(o); }; d.onmousemove = () => { if (at !== i) { at = i; mark(); } }; list.appendChild(d); });
      mark();
    };
    const close = () => { pop.remove(); document.removeEventListener("pointerdown", away, true); window.removeEventListener("resize", close); sel.focus(); };
    const away = (e) => { if (!pop.contains(e.target)) close(); };
    const pick = (o) => { close(); if (sel.value !== o.value) { sel.value = o.value; sel.dispatchEvent(new Event("change", { bubbles: true })); } };
    q.oninput = fill;
    q.onkeydown = (e) => {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); if (shown.length) { at = (at + (e.key === "ArrowDown" ? 1 : shown.length - 1)) % shown.length; mark(); } }
      else if (e.key === "Enter") { e.preventDefault(); if (shown[at]) pick(shown[at]); }
      else if (e.key === "Escape" || e.key === "Tab") { e.preventDefault(); close(); }
    };
    for (const ev of ["keydown", "keyup", "keypress", "pointerdown", "mousedown", "wheel", "contextmenu", "paste", "copy", "cut"]) pop.addEventListener(ev, (e) => e.stopPropagation());
    pop.append(q, list); document.body.appendChild(pop); fill(); q.focus();
    setTimeout(() => { document.addEventListener("pointerdown", away, true); window.addEventListener("resize", close); });
  };
  sel.addEventListener("mousedown", (e) => { if (e.button === 0) { e.preventDefault(); open(); } });
  sel.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " " || e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); open(); }
    else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); open(e.key); }
  });
  return sel;
}

// ---------------------------------------------------------------- asking and telling, in Comfy's own dialogs
const dlg = () => app.extensionManager?.dialog;
export const ask = async (title, message, def) => dlg()?.prompt ? await dlg().prompt({ title, message, defaultValue: def || "" }) : window.prompt(message, def || "");
export const sure = async (title, message) => dlg()?.confirm ? !!(await dlg().confirm({ title, message })) : window.confirm(message);
export const say = (detail, severity = "info") => { const t = app.extensionManager?.toast; t?.add ? t.add({ severity, summary: "H3 Royale", detail, life: 12000 }) : console.log("H3 Royale:", detail); };
// the same object whatever order its keys were written in
const stable = (o) => JSON.stringify(o, (k, v) => v && typeof v === "object" && !Array.isArray(v) ? Object.fromEntries(Object.entries(v).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))) : v);

// ---------------------------------------------------------------- the whole node at once: settings, prompt, storyboard
// The prompt and the storyboard live in the H3 Royale Words box wired into the node, so reading and writing
// "everything" goes through the wires. Templates and opening a run (h3_royale_open.js) both use these two.
const wordsNode = (node, key) => { const i = (node.inputs || []).findIndex((x) => x.name === key); const n = i >= 0 ? node.getInputNode?.(i) : null; return n?.h3words ? n : null; };
export function readRoyale(node) {
  const out = { settings: node.h3royale.get() };
  for (const k of ["prompt", "storyboard"]) { const w = wordsNode(node, k); out[k] = w ? String(w.h3words.get()[k] ?? "") : null; }
  return out;
}
// -> what could not be put, as sentences (empty = everything went on)
export function putRoyale(node, v) {
  const notes = [];
  for (const k of ["prompt", "storyboard"]) {
    if (v[k] == null) continue;
    const w = wordsNode(node, k);
    if (!w) { if (String(v[k]).trim()) notes.push(`The ${k} was not filled in: the node's ${k} input isn't wired from an H3 Royale Words box.`); continue; }
    w.h3words.set({ ...w.h3words.get(), [k]: String(v[k]) });
  }
  if (v.settings) node.h3royale.set(v.settings); else node.h3royale.mark();
  node.graph?.setDirtyCanvas?.(true, true);
  return notes;
}
const wordsTyped = new Set();   // panels listening for a key in any Words box (the template's "changed" mark)

// ---------------------------------------------------------------- templates: one file in Comfy's user folder
const TPL_FILE = "h3_royale_templates.json";
const tpl = { all: null, reading: null, subs: new Set() };
function tplRead() {
  tpl.reading = (async () => {
    try { const r = await api.fetchApi(`/userdata/${TPL_FILE}`); if (r.ok) tpl.all = (await r.json()).templates || {}; else if (r.status === 404) tpl.all = {}; } catch {}
    tpl.subs.forEach((f) => f()); return tpl.all;
  })();
  return tpl.reading;
}
// read, change, write: another browser tab may have saved a template since this one read the file
async function tplChange(fn) {
  if ((await tplRead()) == null) throw new Error("couldn't read the templates file");
  fn(tpl.all);
  const r = await api.fetchApi(`/userdata/${TPL_FILE}?overwrite=true`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ templates: tpl.all }, null, 1) });
  if (!r.ok) throw new Error(`couldn't save the templates file (${r.status})`);
  tpl.subs.forEach((f) => f());
}

// ---------------------------------------------------------------- arms: text <-> table
const ARM_SETTINGS = ["steps", "shift", "audio shift", "sampler", "scheduler", "eta", "s noise", "model", "mp", "aspect", "size",
  "shot seconds", "bridge seconds", "hold", "keystone", "same seed", "lead in", "bridge colour", "bridge method", "upscale", "upscale mp", "upscale steps", "upscale denoise",
  "upscaler", "pictures", "attention", "sparse attention", "pin hold", "pin hold sound", "audio", "audio 2", "sound", "volume", "source",
  "lock", "model kind", "encoder", "refmod pictures", "refmod 1", "refmod 1 look", "refmod 1 voice", "loras sound", "seeds",
  "a", "b", "c", "control"];
function armsRows(text) {
  const lines = String(text || "").split("\n").map((s) => s.trim()).filter(Boolean);
  const one = (part) => { if (part.toLowerCase() === "control") return { setting: "control", vals: "" };
    const i = part.indexOf("="); if (i < 0) return null; return { setting: part.slice(0, i).trim().toLowerCase().replace(/\s+/g, " "), vals: part.slice(i + 1).trim() }; };
  if (lines.length === 1 && /^cross:/i.test(lines[0])) {
    const rows = lines[0].slice(6).split(";").map((p) => p.trim()).filter(Boolean).map(one);
    return rows.some((r) => !r) ? null : { rows, cross: true };
  }
  const rows = [];
  for (const ln of lines) { if (ln.startsWith("#") || ln.includes(";") || /^cross:/i.test(ln)) return null; const r = one(ln); if (!r) return null; rows.push(r); }
  return { rows, cross: false };
}
const armLine = (a) => a.setting === "control" ? "control" : `${a.setting} = ${a.vals}`;
const armReal = (a) => a.setting === "control" || (a.setting && a.vals.trim());
const armsText = (rows, cross) => { const r = rows.filter(armReal); return cross && r.length ? "cross: " + r.map(armLine).join("; ") : r.map(armLine).join("\n"); };
function armsCount(text) {
  let n = 0;
  for (const raw of String(text || "").split("\n")) {
    let ln = raw.trim(); if (!ln || ln.startsWith("#")) continue;
    const cross = /^cross:/i.test(ln); if (cross) ln = ln.slice(6);
    const sweeps = ln.split(";").map((p) => p.trim()).filter(Boolean).map((p) => p.toLowerCase() === "control" ? 1 : p.slice(p.indexOf("=") + 1).split("|").length);
    n += cross ? sweeps.reduce((a, b) => a * b, 1) : Math.max(1, ...sweeps);
  }
  return n;
}

// ---------------------------------------------------------------- source and lock: words <-> boxes
function sourceParts(text) { const t = String(text || "").trim().split(/\s+/).filter(Boolean); const mode = (t.shift() || "auto").toLowerCase(); return { mode, rest: t.join(" ") }; }
const sourceText = (p) => p.mode === "auto" ? "" : (p.mode + " " + (p.mode === "continue" || p.mode === "edit" ? p.rest : "")).trim();
const LOCK_KEYS = ["strength", "start", "end", "grow", "people"];
function lockParts(text) {
  let rest = String(text || "").trim(); const p = { mode: "auto", track: "" };
  const m = rest.match(/\btrack\s+("[^"]*"|'[^']*'|\S+)/i); if (m) { p.track = m[1].replace(/^["']|["']$/g, ""); rest = rest.replace(m[0], " "); }
  for (const k of LOCK_KEYS) { const mm = rest.match(new RegExp("\\b" + k + "\\s+(\\S+)", "i")); p[k] = mm ? mm[1] : ""; if (mm) rest = rest.replace(mm[0], " "); }
  const w = rest.trim().toLowerCase().split(/\s+/)[0]; if (w === "on" || w === "off") p.mode = w;
  return p;
}
function lockText(p) {
  if (p.mode === "off") return "off";
  const parts = LOCK_KEYS.filter((k) => String(p[k] ?? "").trim() !== "").map((k) => `${k} ${String(p[k]).trim()}`);
  if (p.track.trim()) parts.push(`track "${p.track.trim().replace(/"/g, "")}"`);
  return ((p.mode === "on" ? "on " : "") + parts.join(" ")).trim();
}

// ---------------------------------------------------------------- the panel
function makePanel(node, panel) {
  css();
  const F = {}; panel.fields.forEach((f) => (F[f.key] = f));
  const defaults = () => { const d = {}; panel.fields.forEach((f) => (d[f.key] = clone(f.default))); d._arms_view = "table"; d._seed_after = "fixed"; return d; };
  const norm = (v) => {
    const s = Object.assign(defaults(), v && typeof v === "object" && !Array.isArray(v) ? clone(v) : {});
    s.loras = (s.loras || []).map((l) => Object.assign(clone(panel.lora_row), typeof l === "string" ? { file: l } : l));
    s.more_places = (Array.isArray(s.more_places) ? s.more_places : []).map((p) => Object.assign(clone(panel.place_row || { words: "", seed: -1 }), typeof p === "string" ? { words: p } : p));
    if (typeof s.pins === "string") { try { s.pins = JSON.parse(s.pins || "[]"); } catch { s.pins = []; } }
    s.pins = (s.pins || []).map((p) => Object.assign({}, p, { where: p.where === "first frame" ? "first" : p.where === "last frame" ? "last" : p.where }));
    return s;
  };
  let S = defaults(), armRows = [], armCross = false, openLoras = new Set();
  const root = el("div", "h3r"); quiet(root);
  const watchers = [];
  const changed = () => { watchers.forEach((f) => f()); fit(); node.graph?.setDirtyCanvas?.(true, true); };
  let fitting = 0;
  // The node is as tall as what is in its panel. When a row is added (an arm, a pin, a place, a LoRA) or taken
  // away, a box right under the node moves down or back up by as much, so it keeps its distance.
  const fit = () => { if (fitting) return; fitting = requestAnimationFrame(() => { fitting = 0;
    try { const s = node.computeSize?.(); if (!s || Math.abs(node.size[1] - s[1]) <= 2) return;
      const d = s[1] - node.size[1], left = node.pos[0], right = node.pos[0] + node.size[0], bottom = node.pos[1] + node.size[1];
      const under = (node.graph?._nodes || []).filter((m) => m !== node && m.pos[1] >= bottom - 4 && m.pos[0] < right && m.pos[0] + m.size[0] > left);
      node.setSize([node.size[0], s[1]]);
      if (node.h3fitted) for (const m of under) m.pos = [m.pos[0], m.pos[1] + d];   // not the first fit: a workflow opens as it was saved
      node.h3fitted = true; node.graph?.setDirtyCanvas?.(true, true);
    } catch {} }); };
  const has = panel.has || {};
  const need = (f) => f.key.startsWith("upscale") && f.key !== "upscale_pass" && !has.upscaler ? "needs the Minimax H3 Latent Upscaler pack" :
    f.key === "upscale_pass" && !has.upscaler ? "needs the Minimax H3 Latent Upscaler pack" : "";

  function numBox(get, set, f, cls) {
    const i = el("input", cls); i.type = "number"; if (f.step) i.step = f.step; i.value = get(); if (f.ph) i.placeholder = f.ph;
    const read = () => { if (i.value === "") return f.t === "optnum" ? set("") : null; let n = +i.value; if (Number.isNaN(n)) return;
      if (f.t === "int") n = Math.round(n); if (f.min != null) n = Math.max(f.min, n); if (f.max != null) n = Math.min(f.max, n); set(n); };
    i.oninput = () => { read(); changed(); }; i.onchange = () => { read(); const v = get(); i.value = v === "" || v == null ? "" : v; changed(); };
    return i;
  }

  function row(key) {
    const f = F[key];
    if (f.t === "area") {
      const a = el("div", "area", `<div class="lab">${esc(f.lab)}</div>`), ta = el("textarea");
      ta.rows = f.rows || 3; ta.value = S[key]; ta.placeholder = f.ph || ""; ta.spellcheck = false; ta.title = f.tip || "";
      ta.oninput = () => { S[key] = ta.value; changed(); }; a.appendChild(ta); new ResizeObserver(fit).observe(ta); return a;
    }
    const r = el("div", "row", `<span class="lab">${esc(f.lab)}</span><span class="val"></span>`), v = r.querySelector(".val");
    r.title = f.tip || ""; r.dataset.key = key;
    const why = need(f); if (why) { r.classList.add("off"); r.title = why + ". " + r.title; }
    if (f.t === "bool") { const t = el("span", "tog" + (S[key] ? " on" : "")); t.onclick = () => { S[key] = !S[key]; t.classList.toggle("on", S[key]); changed(); }; v.appendChild(t); }
    else if (f.t === "combo") { const s = key === "model" || key === "sampler_name" ? searchable(el("select")) : el("select"); const list = f.opts.includes(S[key]) || S[key] === "" ? f.opts : [S[key], ...f.opts];
      s.innerHTML = opts(list, S[key], key === "model" ? short : null); s.onchange = () => { S[key] = s.value; gone(); changed(); }; v.appendChild(s);
      const tip = r.title, gone = () => { const g = key === "model" && S[key] !== "" && !f.opts.includes(S[key]); r.classList.toggle("missing", g); r.title = g ? `This model file isn't on this Comfy: ${S[key]}. Pick another, or the run won't start.` : tip; }; gone(); }
    else if (f.t === "text") { const i = el("input"); i.type = "text"; i.value = S[key]; i.placeholder = f.ph || ""; i.oninput = () => { S[key] = i.value; changed(); }; v.appendChild(i); }
    else { const i = numBox(() => S[key], (n) => (S[key] = n), f);
      const nudge = (dir) => { const st = f.step || 1, cur = i.value === "" ? +(f.ph && !Number.isNaN(+f.ph) ? f.ph : 0) : +i.value; i.value = +(Math.round((cur + dir * st) / st) * st).toFixed(4); i.onchange(); };
      const a = el("span", "step", "&#9664;"), b = el("span", "step", "&#9654;"); a.onclick = () => nudge(-1); b.onclick = () => nudge(1); v.append(a, i, b);
      if (key === "seed") { const s = el("select", "after"); s.title = "what the seed does after each queue"; s.innerHTML = opts(["fixed", "increment", "randomize"], S._seed_after);
        s.onchange = () => { S._seed_after = s.value; changed(); }; v.appendChild(s); r.seedBox = i; } }
    watchers.push(() => r.classList.toggle("changed", JSON.stringify(S[key]) !== JSON.stringify(f.default)));
    return r;
  }

  // Custom Resolution: a width and a height in one row, where megapixels is for the other shapes
  function size(key) {
    const f = F[key], r = el("div", "row", `<span class="lab">${esc(f.lab)}</span><span class="val"></span>`), v = r.querySelector(".val");
    r.title = f.tip || ""; r.dataset.key = key;
    const box = (k) => numBox(() => (S[key] || f.default)[k], (n) => { const a = [...(S[key] || f.default)]; a[k] = n; S[key] = a; }, { ...f, t: "int" });
    const x = el("span", "", "&times;"); x.style.padding = "0 6px";
    v.append(box(0), x, box(1));
    watchers.push(() => r.classList.toggle("changed", JSON.stringify(S[key]) !== JSON.stringify(f.default)));
    return r;
  }

  function loras() {
    const box = el("div", "list"); box.title = F.loras.tip;
    const draw = () => {
      box.innerHTML = `<div class="cap">LoRAs<span class="count">${S.loras.filter((l) => l.on && l.file !== "none").length} on of ${S.loras.length}</span></div>`;
      S.loras.forEach((l, i) => {
        const li = el("div", "li"), nofile = !l.file || l.file === "none";
        if (nofile) { li.classList.add("nofile"); li.title = "no file picked: this row isn't used"; }
        else if (!panel.loras.includes(l.file)) { li.classList.add("missing"); li.title = `This LoRA file isn't on this Comfy: ${l.file}`; }
        const t = el("span", "tog" + (l.on ? " on" : "")); t.title = "off = in the list but not used by the baseline; an arm can turn it on"; t.onclick = () => { l.on = !l.on; draw(); changed(); };
        const n = el("span", "num", String(i + 1));
        const f = searchable(el("select", "file")); f.innerHTML = opts(panel.loras.includes(l.file) ? panel.loras : [l.file, ...panel.loras], l.file, (o) => o === "none" ? "no file" : short(o)); f.title = nofile ? "no file picked: this row isn't used" : l.file; f.onchange = () => { l.file = f.value; draw(); changed(); };
        const s = numBox(() => l.strength, (x) => (l.strength = x === "" ? 1 : x), { t: "num", step: 0.05, min: -4, max: 4 }, "n"); s.title = "strength";
        const m = el("span", "more", openLoras.has(l) ? "&#9662;" : "&#9656;"); m.title = "picture / sound / words, and which blocks"; m.onclick = () => { openLoras.has(l) ? openLoras.delete(l) : openLoras.add(l); draw(); fit(); };
        if ([l.picture, l.sound, l.words].some((x) => +x !== 1) || l.blocks) m.classList.add("set");
        const x = el("span", "x", "&times;"); x.title = "remove"; x.onclick = () => { S.loras.splice(i, 1); draw(); changed(); };
        li.append(n, t, f, s, m, x); box.appendChild(li);
        if (openLoras.has(l)) {
          const sub = el("div", "sub");
          if (!has.modality) sub.title = "picture / sound / words need the H3 Modality LoRA Loader pack";
          for (const k of ["picture", "sound", "words"]) { const b = numBox(() => l[k], (x) => (l[k] = x === "" ? 1 : x), { t: "num", step: 0.05, min: 0, max: 2 }); b.dataset.side = k; b.disabled = !has.modality;
            b.title = `how much of this LoRA reaches the ${k === "words" ? "text" : k} rows; 1 = left alone. An arm that has one of these off 1 puts the LoRA on through the H3 Modality LoRA Loader's node, not Comfy's loader`; sub.append(k + " ", b); }
          const bl = el("input"); bl.type = "text"; bl.value = l.blocks || ""; bl.placeholder = "all"; bl.className = "blocks"; bl.title = "which of H3's 50 blocks: 0-24, or 0-9,40-49; empty = all";
          bl.oninput = () => { l.blocks = bl.value.trim(); changed(); }; sub.append("blocks ", bl);
          box.appendChild(sub);
        }
      });
      const add = el("span", "add", "+ add a LoRA"); add.onclick = () => { S.loras.push(clone(panel.lora_row)); draw(); changed(); };
      box.appendChild(add);
    };
    box.redraw = draw; draw(); return box;
  }

  function pins() {
    const box = el("div", "list"); box.title = F.pins.tip;
    const WHAT = ["picture 1", "picture 2", "picture 3", "picture 4", "picture 5", "picture 6", "picture 7", "picture 8", "picture 9", "source", "audio", "audio 2"];
    const whatLab = (o) => o === "source" ? "a clip of the source video" : o === "audio" ? "the sound in ref_audio" : o === "audio 2" ? "the sound in ref_audio_2" : o;
    const kind = (p) => typeof p.where === "number" ? "frame" : p.where === "last" ? "last frame" : "first frame";
    const spot = (p) => typeof p.where === "number" ? "frame " + p.where : kind(p);
    const pic = (p) => /^picture/.test(p.what);
    const takenBy = (where, me) => S.pins.find((q) => q !== me && pic(q) && kind(q) === where && where !== "frame");
    const draw = () => {
      const pics = S.pins.filter(pic), clash = pics.filter((p) => pics.some((q) => q !== p && spot(q) === spot(p)));
      box.innerHTML = `<div class="cap">Pins<span class="count">${S.pins.length ? S.pins.length + " locked" : "nothing locked"}</span></div>`;
      S.pins.forEach((p, i) => {
        const li = el("div", "li");
        const w = el("select"); w.innerHTML = opts(WHAT, p.what, whatLab); w.onchange = () => { p.what = w.value; if (p.what === "source") { p.start = p.start ?? 0; p.frames = p.frames ?? 22; } else { delete p.start; delete p.frames; } draw(); changed(); };
        li.append(w);
        if (p.what === "source") {
          const a = numBox(() => p.start ?? 0, (x) => (p.start = x === "" ? 0 : x), { t: "int", min: 0 }, "n"); a.title = "the clip's first frame in the source video";
          const b = numBox(() => p.frames ?? "", (x) => (p.frames = x === "" ? null : x), { t: "optnum", min: 1, ph: "all" }, "n"); b.title = "how many frames of it; empty = all of it from there";
          li.append(el("span", "dim", "from"), a, el("span", "dim", "for"), b);
        }
        li.append(el("span", "dim", pic(p) ? "at" : p.what === "source" ? "onto" : "from"));
        const wh = el("select"); wh.innerHTML = ["first frame", "last frame", "frame"].map((o) => { const t = pic(p) && takenBy(o, p);
          return `<option value="${o}"${o === kind(p) ? " selected" : ""}${t ? " disabled" : ""}>${o}${t ? " (" + t.what + " is there)" : ""}</option>`; }).join("");
        wh.onchange = () => { p.where = wh.value === "frame" ? 48 : wh.value.split(" ")[0]; draw(); changed(); };
        li.append(wh);
        if (kind(p) === "frame") { const n = numBox(() => p.where, (x) => (p.where = x === "" ? 0 : x), { t: "int" }, "n"); n.title = "frame number; negative counts from the end"; n.onchange = () => { p.where = Math.round(+n.value || 0); draw(); changed(); }; li.appendChild(n); }
        const sp = el("span"); sp.style.flex = "1"; const x = el("span", "x", "&times;"); x.onclick = () => { S.pins.splice(i, 1); draw(); changed(); };
        li.append(sp, x); box.appendChild(li);
        if (clash.includes(p)) { li.classList.add("clash"); box.appendChild(el("div", "sub bad", `two pins on ${spot(p)}: a frame holds one picture. Move one, or the run won't start.`)); }
      });
      const add = el("span", "add", "+ lock a frame"); add.onclick = () => {
        const free = ["first", "last"].find((o) => !takenBy(o + " frame", null)); let n = 48; while (S.pins.some((q) => q.where === n)) n += 24;
        const used = S.pins.filter(pic).map((q) => +q.what.split(" ")[1]); let k = 1; while (used.includes(k) && k < 9) k++;
        S.pins.push({ what: "picture " + k, where: free || n }); draw(); changed(); };
      box.appendChild(add);
    };
    box.redraw = draw; draw(); return box;
  }

  // the places after the first: words and a seed each, {place 2}, {place 3} ... in the words
  function places() {
    const box = el("div", "list"); box.title = F.more_places.tip;
    const draw = () => {
      box.innerHTML = `<div class="cap">More places<span class="count">${S.more_places.length ? S.more_places.length + 1 + " places" : "one place"}</span></div>`;
      S.more_places.forEach((p, i) => {
        const a = el("div", "area", `<div class="lab">place ${i + 2}<span class="hint">{place ${i + 2}} in the words</span></div>`), ta = el("textarea");
        ta.rows = 2; ta.value = p.words; ta.placeholder = F.place_prompt?.ph || ""; ta.spellcheck = false; ta.dataset.place = i + 2;
        ta.oninput = () => { p.words = ta.value; changed(); }; a.appendChild(ta); new ResizeObserver(fit).observe(ta);
        const li = el("div", "li");
        const s = numBox(() => p.seed, (x) => (p.seed = x === "" ? -1 : x), { t: "int", min: -1 }, "n seed"); s.title = "the seed this place is drawn on; -1 = the run's seed";
        const sp = el("span"); sp.style.flex = "1"; const x = el("span", "x", "&times;"); x.title = "remove this place"; x.onclick = () => { S.more_places.splice(i, 1); draw(); changed(); };
        li.append(el("span", "dim", "seed"), s, sp, x); box.append(a, li);
      });
      const add = el("span", "add", "+ add a place"); add.onclick = () => { S.more_places.push(clone(panel.place_row || { words: "", seed: -1 })); draw(); changed(); };
      box.appendChild(add);
    };
    box.redraw = draw; draw(); return box;
  }

  function arms() {
    const box = el("div", "list");
    const count = () => { const n = armsCount(S.arms), seeds = S.seeds_per_arm; return `baseline + ${n} = ${n + 1} arms x ${seeds} seed${seeds > 1 ? "s" : ""} = ${(n + 1) * seeds} takes`; };
    const sync = () => { S.arms = armsText(armRows, armCross); const c = box.querySelector(".count"); if (c) c.textContent = count(); changed(); };
    const draw = () => {
      let view = S._arms_view === "text" ? "text" : "table";
      const parsed = view === "table" && !armRows.length ? armsRows(S.arms) : null;
      if (view === "table" && S.arms.trim() && armsText(armRows, armCross) !== S.arms) { const p = armsRows(S.arms); if (p) { armRows = p.rows; armCross = p.cross; } else view = "text*"; }
      else if (parsed) { armRows = parsed.rows; armCross = parsed.cross; }
      box.innerHTML = `<div class="cap">Arms<span class="seg"><span data-v="table" class="${view === "table" ? "on" : ""}">table</span><span data-v="text" class="${view !== "table" ? "on" : ""}">text</span></span><span class="count">${count()}</span></div>`;
      box.querySelectorAll(".seg span").forEach((s) => (s.onclick = () => { S._arms_view = s.dataset.v; if (s.dataset.v === "table") armRows = []; draw(); changed(); }));
      if (view !== "table") {
        const ta = el("textarea", "armstext"); ta.rows = Math.max(4, S.arms.split("\n").length + 1); ta.value = S.arms; ta.spellcheck = false; ta.title = panel.arms_tip || "";
        ta.placeholder = "steps = 6 | 8\nlora 2 = on; shift = 6\ncross: steps = 4 | 6; shift = 6 | 12\ncontrol";
        ta.oninput = () => { S.arms = ta.value; box.querySelector(".count").textContent = count(); changed(); }; box.appendChild(ta); new ResizeObserver(fit).observe(ta);
        if (view === "text*") box.appendChild(el("div", "sub", "These arms have a line the table can't show (several changes on one line, or a note), so they stay as text."));
        return;
      }
      box.appendChild(el("div", "head", `<span style="width:150px">setting</span><span>values, one arm each, split with |</span>`));
      const names = [...ARM_SETTINGS.slice(0, -4), ...S.loras.flatMap((_, i) => [`lora ${i + 1}`, `lora ${i + 1} strength`, `lora ${i + 1} file`, `lora ${i + 1} picture`, `lora ${i + 1} sound`, `lora ${i + 1} words`, `lora ${i + 1} blocks`]),
        ...S.pins.map((_, i) => `pin ${i + 1}`), ...ARM_SETTINGS.slice(-4)];
      armRows.forEach((a, i) => {
        const li = el("div", "li"); let s;
        if (a.free || (a.setting && !names.includes(a.setting))) { s = el("input", "setting"); s.type = "text"; s.value = a.setting; s.placeholder = "a setting, or a slot letter"; s.oninput = () => { a.setting = s.value.trim().toLowerCase(); sync(); }; }
        else { s = searchable(el("select", "setting")); s.innerHTML = opts(names, a.setting, (o) => o.length === 1 ? `slot {${o}}` : o) + `<option value="\u0000">(type it)</option>`;
          s.onchange = () => { if (s.value === "\u0000") { a.free = true; a.setting = ""; } else a.setting = s.value; sync(); draw(); }; }
        const v = el("input", "vals"); v.type = "text"; v.value = a.vals; v.disabled = a.setting === "control"; v.title = panel.arms_tip || "";
        v.placeholder = a.setting === "control" ? "the baseline again, cache off" : "6 | 9 | 12"; v.oninput = () => { a.vals = v.value; sync(); };
        const x = el("span", "x", "&times;"); x.onclick = () => { armRows.splice(i, 1); sync(); draw(); };
        li.append(s, v, x); box.appendChild(li);
      });
      const add = el("span", "add", "+ add an arm"); add.onclick = () => { armRows.push({ setting: "steps", vals: "" }); draw(); fit(); };
      const cr = el("label", "cross", `<input type="checkbox" ${armCross ? "checked" : ""}> every combination (cross)`);
      cr.querySelector("input").onchange = (e) => { armCross = e.target.checked; sync(); };
      const foot = el("div"); foot.append(add, cr); box.appendChild(foot);
    };
    watchers.push(() => { const c = box.querySelector(".count"); if (c) c.textContent = count(); });
    box.redraw = () => { armRows = []; draw(); }; draw(); return box;
  }

  function source() {
    const wrap = el("div"); wrap.title = F.source.tip;
    const draw = () => {
      const p = sourceParts(S.source); wrap.innerHTML = "";
      const r = el("div", "row", `<span class="lab">source video</span><span class="val"></span>`); r.dataset.key = "source";
      const s = el("select"); s.innerHTML = opts(["auto", "off", "pins", "continue", "edit"], p.mode, (o) => ({ auto: "auto (from what is wired)", off: "not used", pins: "only where a pin names it", continue: "continue from its last frames", edit: "edit: make the mask's white again" }[o]));
      s.onchange = () => { p.mode = s.value; p.rest = ""; S.source = sourceText(p); draw(); changed(); }; r.querySelector(".val").appendChild(s); wrap.appendChild(r);
      if (p.mode === "continue") { const r2 = el("div", "row", `<span class="lab">frames carried over</span><span class="val"></span>`); const c = el("select"); c.innerHTML = opts(["5", "22", "39", "56"], p.rest || "22");
        c.onchange = () => { p.rest = c.value; S.source = sourceText(p); changed(); }; r2.querySelector(".val").appendChild(c); wrap.appendChild(r2); }
      if (p.mode === "edit") { const r2 = el("div", "row", `<span class="lab">edit</span><span class="val"></span>`); const i = el("input"); i.type = "text"; i.value = p.rest; i.placeholder = "grow 16 feather 8 invert no paste";
        i.oninput = () => { p.rest = i.value.trim(); S.source = sourceText(p); changed(); }; r2.querySelector(".val").appendChild(i); wrap.appendChild(r2); }
      r.classList.toggle("changed", !!S.source);
    };
    wrap.redraw = draw; draw(); return wrap;
  }

  // the window a picked video is cut in: a player to scrub, and the playhead sets its start and end
  function cutWindow(pick, title, done) {
    const i = pick.file.lastIndexOf("/"), name = i >= 0 ? pick.file.slice(i + 1) : pick.file, sub = i >= 0 ? pick.file.slice(0, i) : "";
    const back = el("div", "h3r-cut"), box = el("div", "box"), v = el("video"), bar = el("div", "bar"), read = el("div", "read");
    v.controls = true; v.preload = "metadata"; v.src = api.apiURL(`/view?filename=${encodeURIComponent(name)}&type=input&subfolder=${encodeURIComponent(sub)}`);
    const r2d = (t) => Math.round(t * 100) / 100, len = () => (Number.isFinite(v.duration) ? v.duration : 0);
    let ranging = false;
    const show = () => { const end = pick.end > 0 ? pick.end : len();
      read.textContent = `in ${(+pick.start).toFixed(2)}s   out ${pick.end > 0 ? (+pick.end).toFixed(2) + "s" : "the end"}   length ${Math.max(0, end - pick.start).toFixed(2)}s   playhead ${v.currentTime.toFixed(2)}s`; };
    const set = (k, t) => { pick[k] = t; if (pick.end > 0 && pick.end <= pick.start) pick.end = 0; show(); done(); };
    const close = () => { v.pause(); v.removeAttribute("src"); v.load(); back.remove(); };
    const btn = (label, tip, fn) => { const b = el("button", "", label); b.title = tip; b.onclick = (e) => { e.preventDefault(); fn(); }; bar.appendChild(b); return b; };
    btn("⇤ Set in", "The clip starts where the playhead is", () => set("start", r2d(v.currentTime)));
    btn("Set out ⇥", "The clip ends where the playhead is", () => set("end", r2d(v.currentTime)));
    btn("▶ Play in to out", "Play the stretch between in and out", () => { v.currentTime = pick.start || 0; ranging = true; v.play(); });
    btn("Whole video", "In at the start, out at the end", () => { pick.start = 0; set("end", 0); });
    btn("Done", "Close this window (Esc)", close).classList.add("done");
    v.addEventListener("timeupdate", () => { if (ranging && pick.end > 0 && v.currentTime >= pick.end) { v.pause(); ranging = false; } show(); });
    for (const ev of ["loadedmetadata", "seeked"]) v.addEventListener(ev, show);
    v.addEventListener("pause", () => { ranging = false; });
    box.append(el("div", "head", `${esc(title)}: ${esc(pick.file)}`), v, bar, read); back.appendChild(box);
    back.addEventListener("pointerdown", (e) => { if (e.target === back) close(); });
    for (const ev of ["keydown", "keyup", "keypress", "wheel", "pointerdown", "mousedown", "dblclick", "contextmenu"]) box.addEventListener(ev, (e) => {
      if (ev === "keydown" && e.key === "Escape") close(); e.stopPropagation(); });
    document.body.appendChild(back); box.tabIndex = -1; box.focus(); show();
  }

  // a video picked here instead of wired: file (from the input folder, or uploaded), start and end in seconds
  function video(key) {
    const f = F[key], wrap = el("div"); wrap.title = f.tip;
    const put = () => { r.classList.toggle("changed", !!S[key].file); changed(); };
    S[key] = Object.assign({ file: "", start: 0, end: 0 }, typeof S[key] === "string" ? { file: S[key] } : S[key] || {});
    const r = el("div", "row", `<span class="lab">${esc(f.lab)}</span><span class="val"></span>`); r.dataset.key = key;
    const s = searchable(el("select")), list = () => (S[key].file && !f.opts.includes(S[key].file) ? [S[key].file, ...f.opts] : f.opts);
    const fill = () => { s.innerHTML = `<option value="">none (or wired)</option>` + opts(list(), S[key].file); };
    fill(); s.onchange = () => { S[key].file = s.value; draw2(); put(); };
    const up = el("button", "after", "Upload…"), pick = el("input"); pick.type = "file"; pick.accept = "video/*"; pick.style.display = "none";
    up.onclick = (e) => { e.preventDefault(); pick.click(); };
    pick.onchange = async () => {
      const file = pick.files?.[0]; pick.value = ""; if (!file) return;
      const body = new FormData(); body.append("image", file); body.append("type", "input"); body.append("overwrite", "true");
      up.textContent = "uploading…";
      try {
        const resp = await api.fetchApi("/upload/image", { method: "POST", body });
        if (resp.status !== 200) throw new Error(`${resp.status} ${resp.statusText}`);
        const d = await resp.json(), name = d.subfolder ? `${d.subfolder}/${d.name}` : d.name;
        for (const g of panel.fields) if (g.t === "video" && !g.opts.includes(name)) { g.opts.push(name); g.opts.sort(); }
        S[key].file = name; fill(); draw2(); put(); up.textContent = "Upload…";
      } catch (err) { up.textContent = "Upload…"; up.title = `upload failed: ${err.message}`; }
    };
    r.querySelector(".val").append(s, up, pick); wrap.appendChild(r);
    const r2 = el("div", "row lockrow"); wrap.appendChild(r2);
    const draw2 = () => {
      r2.innerHTML = ""; r2.style.display = S[key].file ? "" : "none";
      for (const [k, ph, tip] of [["start", "0", "seconds into the file it starts at"], ["end", "0", "seconds into the file it ends at; 0 is the file's end"]]) {
        const b = numBox(() => S[key][k], (x) => (S[key][k] = x === "" ? 0 : x), { t: "optnum", step: 0.1, min: 0, ph }); b.title = tip; b.addEventListener("input", put);
        r2.append(el("span", "lab", k), b); }
      const cut = el("button", "after", "Set in / out…"); cut.title = "Open the video in a window: scrub it and set where it starts and ends";
      cut.onclick = (e) => { e.preventDefault(); cutWindow(S[key], f.lab, () => { draw2(); put(); }); }; r2.append(cut);
    };
    draw2(); r.classList.toggle("changed", !!S[key].file);
    return wrap;
  }

  function lock() {
    const wrap = el("div"); wrap.title = F.lock.tip;
    const draw = () => {
      const p = lockParts(S.lock); wrap.innerHTML = "";
      const put = () => { S.lock = lockText(p); r.classList.toggle("changed", !!S.lock); changed(); };
      const r = el("div", "row", `<span class="lab">structure lock</span><span class="val"></span>`); r.dataset.key = "lock";
      const s = el("select"); s.innerHTML = opts(["auto", "off", "on"], p.mode, (o) => ({ auto: "auto (on when a control video is wired)", off: "off", on: "on" }[o]));
      s.onchange = () => { p.mode = s.value; put(); draw(); }; r.querySelector(".val").appendChild(s); wrap.appendChild(r);
      if (p.mode !== "off") {
        const li = el("div", "row lockrow");
        for (const [k, ph, tip] of [["strength", "1", "0 to 10"], ["start", "0", "the share of the steps it comes on at"], ["end", "1", "the share of the steps it goes off at"]]) {
          const b = numBox(() => p[k], (x) => (p[k] = x), { t: "optnum", step: 0.05, min: 0, ph }); b.title = tip; b.dataset.lock = k; b.addEventListener("input", put); li.append(el("span", "lab", k), b); }
        wrap.appendChild(li);
        const l2 = el("div", "row lockrow"); l2.title = "For a lock drawn from the source video (no control video wired): who is tracked and blanked out of the drawing, how far the blank is widened, how many people.";
        const t = el("input"); t.type = "text"; t.value = p.track; t.placeholder = "person"; t.dataset.lock = "track"; t.oninput = () => { p.track = t.value; put(); }; l2.append(el("span", "lab", "track"), t);
        for (const [k, ph] of [["grow", "40"], ["people", "2"]]) { const b = numBox(() => p[k], (x) => (p[k] = x), { t: "optnum", min: 0, ph }); b.dataset.lock = k; b.addEventListener("input", put); l2.append(el("span", "lab", k), b); }
        wrap.appendChild(l2);
      }
      r.classList.toggle("changed", !!S.lock);
    };
    wrap.redraw = draw; draw(); return wrap;
  }

  // the template bar: a template is everything on the node plus the prompt and storyboard wired into it
  const snapshot = () => { const v = readRoyale(node); delete v.settings._template; return v; };
  const same = (t) => { const now = snapshot(), was = { settings: norm(t.settings), prompt: t.prompt ?? null, storyboard: t.storyboard ?? null }; delete was.settings._template;
    for (const k of ["prompt", "storyboard"]) if (now[k] == null || was[k] == null) now[k] = was[k] = null;   // a box that isn't wired can't differ
    return stable(now) === stable(was); };
  let bar = null;
  function templates() {
    bar = el("div", "tpl"); bar.title = "A template keeps everything on this node (every setting, the arms, the seed, the run name) and the prompt and storyboard wired into it. Templates are kept in Comfy's user folder and are the same in every workflow.";
    const fail = (e) => say(String(e?.message || e), "error");
    const draw = () => {
      const all = tpl.all || {}, names = Object.keys(all).sort((a, b) => a.localeCompare(b)), cur = S._template && S._template in all ? S._template : "";
      bar.innerHTML = `<span class="lab">template</span><select>${`<option value="">none</option>` + opts(names, cur)}</select><span class="mark"></span><span class="sp"></span>` +
        `<span class="btn${cur ? "" : " off"}" data-a="save" title="${cur ? "write what is on the node now over this template" : "no template is loaded: use Save as new"}">Save</span>` +
        `<span class="btn" data-a="new" title="keep what is on the node now as a new template">Save as new</span>` +
        `<span class="btn${cur ? "" : " off"}" data-a="del" title="remove this template from the list; the node stays as it is">Delete</span>`;
      const mark = bar.querySelector(".mark"); mark.textContent = cur && !same(all[cur]) ? "changed since it was loaded" : "";
      bar.querySelector("select").onchange = async (e) => {
        const name = e.target.value;
        if (!name) { S._template = ""; draw(); changed(); return; }
        if (!(await sure("Load template", `Load "${name}"? It replaces every setting on this node, and the prompt and storyboard in the Words box wired to it.`))) return draw();
        const t = all[name], notes = putRoyale(node, { settings: { ...t.settings, _template: name }, prompt: t.prompt, storyboard: t.storyboard });
        if (notes.length) say(notes.join(" "), "warn");
      };
      const act = { save: async () => { if (cur) { const v = snapshot(); await tplChange((a) => (a[cur] = v)); } },
        new: async () => { const name = String((await ask("Save as a new template", "A name for it", cur ? cur + " 2" : S.name || "")) ?? "").trim(); if (!name) return;
          await tplRead(); if (tpl.all && name in tpl.all) return say(`There is already a template called "${name}". Pick it and press Save to write over it, or use another name.`, "warn");
          const v = snapshot(); await tplChange((a) => (a[name] = v)); S._template = name; draw(); changed(); },
        del: async () => { if (!cur || !(await sure("Delete template", `Delete the template "${cur}"? The node stays as it is.`))) return; await tplChange((a) => delete a[cur]); S._template = ""; draw(); changed(); } };
      bar.querySelectorAll(".btn").forEach((b) => (b.onclick = () => { if (!b.classList.contains("off")) act[b.dataset.a]().catch(fail); }));
    };
    bar.mark = () => { const m = bar.querySelector(".mark"), all = tpl.all || {}; if (m) m.textContent = S._template && S._template in all && !same(all[S._template]) ? "changed since it was loaded" : ""; };
    bar.redraw = draw; draw(); return bar;
  }
  const onTpl = () => bar?.redraw(), onWords = () => bar?.mark();
  tpl.subs.add(onTpl); wordsTyped.add(onWords);
  if (tpl.all == null && !tpl.reading) tplRead();

  const special = { loras, pins, arms, source, lock, places, video, size };
  const parts = [];
  function build() {
    root.innerHTML = ""; watchers.length = 0; parts.length = 0;
    const L = el("div", "col"), R = el("div", "col");
    for (const [id, title, side] of panel.groups) {
      const col = side === "left" ? L : R; col.appendChild(el("div", "sec", esc(title)));
      for (const f of panel.fields.filter((x) => x.group === id)) { const p = special[f.t] ? special[f.t](f.key) : row(f.key); parts.push(p); col.appendChild(p);
        const cond = f.when || f.unless;   // a row shown only while (or except while) another setting has a value
        if (cond) watchers.push(() => { const hit = Object.entries(cond).every(([k, val]) => S[k] === val); p.style.display = (f.when ? hit : !hit) ? "" : "none"; }); }
    }
    const t = templates(); watchers.push(t.mark);
    root.append(t, L, R); watchers.forEach((f) => f()); fit();
  }
  build();

  return {
    root,
    get: () => clone(S),
    set(v) {
      if (typeof v === "string") { try { v = JSON.parse(v); } catch { v = {}; } }
      S = norm(v);
      armRows = []; armCross = false; openLoras = new Set(); build();
    },
    mark: () => bar?.mark(),
    gone() { tpl.subs.delete(onTpl); wordsTyped.delete(onWords); },
    afterQueued() {
      if (S._seed_after === "randomize") S.seed = Math.floor(Math.random() * 0xffffffffffff);
      else if (S._seed_after === "increment") S.seed = +S.seed + 1; else return;
      const box = root.querySelector('.row[data-key="seed"] input[type=number]'); if (box) box.value = S.seed;
      bar?.mark();
    },
  };
}

// ---------------------------------------------------------------- the words node
function makeWords(node, o) {
  css();
  let W = { prompt: "", storyboard: "", _split: 0.5 };
  const root = el("div", "h3r h3w"); quiet(root);
  const area = (key, hint, tip) => { const a = el("div", "area", `<div class="lab">${key}<span class="hint">${hint}</span></div>`), ta = el("textarea"); ta.spellcheck = false; ta.title = tip || ""; ta.dataset.key = key;
    ta.oninput = () => { W[key] = ta.value; node.graph?.setDirtyCanvas?.(true, true); wordsTyped.forEach((f) => f()); }; a.appendChild(ta); return a; };
  const pa = area("prompt", "{a: words} is a slot an arm can fill", o.prompt_tip), sa = area("storyboard", "empty = one shot from the prompt", o.storyboard_tip);
  sa.querySelector("textarea").placeholder = ">  a shot      ~  a bridge\n> 5s\nShe walks down the pier.\n~ 3s\nShe slows and looks at the water.";
  const split = el("div", "split"); split.title = "drag to give one box more room";
  const lay = () => { const s = Math.min(0.9, Math.max(0.1, +W._split || 0.5)); pa.style.flex = `${s} 1 0`; sa.style.flex = `${1 - s} 1 0`; };
  split.onpointerdown = (e) => { e.preventDefault(); e.stopPropagation(); split.setPointerCapture(e.pointerId);
    const y0 = e.clientY, a0 = pa.getBoundingClientRect().height, b0 = sa.getBoundingClientRect().height;
    split.onpointermove = (m) => { const d = Math.max(60 - a0, Math.min(b0 - 60, m.clientY - y0)); W._split = (a0 + d) / (a0 + b0); lay(); };
    split.onpointerup = () => { split.onpointermove = split.onpointerup = null; node.graph?.setDirtyCanvas?.(true, true); }; };
  root.append(pa, split, sa); lay();
  return { root, get: () => clone(W), set(v) { if (typeof v === "string") { try { v = JSON.parse(v); } catch { v = { prompt: v }; } }
    W = Object.assign({ prompt: "", storyboard: "", _split: 0.5 }, v && typeof v === "object" ? v : {});
    pa.querySelector("textarea").value = W.prompt; sa.querySelector("textarea").value = W.storyboard; lay(); } };
}

// ---------------------------------------------------------------- the picture sockets grow as they are used
// A workflow saved before 12-12 has the node's old picture sockets, picture_1 to picture_9, and they still work.
// Shown on such a node: every one up to the highest that is wired, and one free socket after it. A node without
// them (every new one: pictures come from the media loader) is left alone.
const PIC = /^picture_(\d)$/;
function syncPictures(node) {
  if (!node.inputs || node.h3syncing || !node.inputs.some((i) => PIC.test(i.name))) return;
  node.h3syncing = true;
  try {
    const pics = () => node.inputs.map((inp, i) => ({ i, n: +(inp.name.match(PIC) || [])[1], wired: inp.link != null })).filter((p) => p.n);
    const want = Math.min(9, Math.max(0, ...pics().filter((p) => p.wired).map((p) => p.n)) + 1);
    for (const p of pics().sort((a, b) => b.i - a.i)) if (p.n > want && !p.wired) node.removeInput(p.i);
    const have = new Set(pics().map((p) => p.n));
    for (let n = 1; n <= want; n++) if (!have.has(n)) node.addInput(`picture_${n}`, "IMAGE", { shape: 7, tooltip: `image ${n} in the storyboard, <Picture ${n}> in the prompt` });
    node.graph?.setDirtyCanvas?.(true, true);
  } finally { node.h3syncing = false; }
}
// in the Vue renderer the sockets and the panel are two blocks in a column: the panel goes first, the sockets under it
function panelFirst(root) {
  const grid = root.closest(".lg-node-widgets");
  if (grid && grid.style.order !== "-1") grid.style.order = "-1";
}

app.registerExtension({
  name: "H3Royale.Node",
  getCustomWidgets() {
    return {
      H3_ROYALE_SETTINGS(node, inputName, inputData) {
        const p = makePanel(node, (inputData[1] || {}).panel);
        const w = node.addDOMWidget(inputName, "H3_ROYALE_SETTINGS", p.root, {
          getValue: p.get, setValue: p.set, hideOnZoom: false,
          getMinHeight: () => { const bar = p.root.querySelector(".tpl"); return Math.max(...[...p.root.children].filter((c) => c !== bar).map((c) => c.scrollHeight), 200) + (bar ? bar.offsetHeight : 0) + 8; },
        });
        w.afterQueued = p.afterQueued; node.h3royale = p;
        const was = node.onRemoved; node.onRemoved = function () { p.gone(); return was?.apply(this, arguments); };
        new ResizeObserver(() => panelFirst(p.root)).observe(p.root);
        return { widget: w };
      },
      H3_ROYALE_WORDS(node, inputName, inputData) {
        const p = makeWords(node, inputData[1] || {});
        const w = node.addDOMWidget(inputName, "H3_ROYALE_WORDS", p.root, { getValue: p.get, setValue: p.set, hideOnZoom: false, getMinHeight: () => 300 });
        node.h3words = p;
        return { widget: w };
      },
    };
  },
  loadedGraphNode(node) { if ((node.comfyClass || node.type) === "H3RollingRoyale") requestAnimationFrame(() => syncPictures(node)); },
  nodeCreated(node) {
    const t = node.comfyClass || node.type;
    if (t === "H3RollingRoyale") {
      const was = node.onConnectionsChange;
      node.onConnectionsChange = function () { const r = was?.apply(this, arguments); if (!this.h3syncing) requestAnimationFrame(() => syncPictures(this)); return r; };
      requestAnimationFrame(() => syncPictures(node));
    }
    if (t === "H3RollingRoyale") { node.size[0] = Math.max(node.size[0], 900); requestAnimationFrame(() => { try { const s = node.computeSize(); node.setSize([Math.max(node.size[0], 900), Math.max(node.size[1], s[1])]); } catch {} }); }
    if (t === "H3RoyaleWords") node.setSize?.([Math.max(node.size[0], 560), Math.max(node.size[1], 560)]);
  },
});
