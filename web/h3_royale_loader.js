// Any number of pictures, videos and sounds in the Fantastic pack's media loader, when it is wired into an H3
// Royale box.
//
// That loader stops at nine pictures, three videos and three sounds because H3 takes that many at a time. A Royale
// run hands each shot and bridge its own, so the loader can hold as many as the run needs. Nothing of the loader
// is copied or changed on disk: this reaches into it as it runs. It leans on three things in the loader's panel
// (medialoader.js):
//   MAX              the object its limits are read from, every time they are needed
//   the draw loops   empty slots are drawn from the number of pictures (videos, sounds) up to MAX's
//   the three grids  .mml-pics, three across and three down; .mml-vids and .mml-auds, three down
// With a loader wired into a Royale box, each limit reads as more than the loader holds, every empty slot but
// the first of its kind is hidden, and a grid and the box grow a row at a time; a box right under the loader
// moves down and back up with it. Any other loader is as its author made it. When one of the three isn't found,
// the loader stays as it was and the user is told what happened and what to do (royale_loader.py does the same
// for the half that runs with the job).
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const LOADER = "MiniMaxH3MediaLoader", ROYALE = "H3RollingRoyale";
const KINDS = ["picture", "video", "audio"];
const GRID = { picture: ".mml-pics", video: ".mml-vids", audio: ".mml-auds" };
let MAX = null, was = null;          // the loader's limits, and what they were
let broke = "";                      // why the panel's half isn't on ("" = it is)
let server = null;                   // GET /h3royale/loader
let shown = false, lastOpen = null, sweeping = false;

const graph = () => app.canvas?.graph || app.graph;
const all = () => graph()?._nodes || [];
const kind = (n) => n?.comfyClass || n?.type;
const link = (g, id) => (g.links?.get ? g.links.get(id) : g.links?.[id]) || null;

// is a media loader wired into a Royale box's references input, in the graph on screen
function open() {
  const g = graph();
  if (!g) return false;
  for (const n of all()) {
    if (kind(n) !== ROYALE) continue;
    const id = n.inputs?.find((i) => i.name === "references")?.link;
    const l = id != null ? link(g, id) : null;
    if (l && kind(g.getNodeById?.(l.origin_id)) === LOADER) return true;
  }
  return false;
}
const panels = (n) => [...new Set([n._mmlPanel, ...(n._mmlPanels || [])].filter((p) => p && p.root))];
const loaders = () => all().filter((n) => kind(n) === LOADER);
// the most a loader panel holds, of everything: a limit one above it is above every count the panel makes
function most() {
  let m = 0;
  for (const n of loaders()) {
    const ps = panels(n);
    for (const p of ps) if (Array.isArray(p.items)) m = Math.max(m, p.items.length);
    if (!ps.length) { try { m = Math.max(m, JSON.parse(n.widgets?.find((w) => w.name === "media_state")?.value || "[]").length); } catch {} }
  }
  return m;
}
// a number where the panel counts and compares, and "∞" where it writes its limit out
const limit = (n) => ({ [Symbol.toPrimitive]: (hint) => (hint === "string" ? "∞" : n) });

const CSS = KINDS.map((k) => `.h3r-open ${GRID[k]} > .mml-slot:not(.filled) ~ .mml-slot:not(.filled){display:none;}`).join("\n") + `
.mml-modal .h3r-open .mml-pics,.mml-modal .h3r-open .mml-vids,.mml-modal .h3r-open .mml-auds{overflow-y:auto;}
`;

// after the loader has drawn itself: one free slot of each kind, a row more where the last is full, the box that
// much taller
function sweep() {
  sweeping = false;
  if (!MAX || broke) return;
  const on = open();
  for (const n of loaders()) for (const p of panels(n)) {
    const root = p.root;
    root.classList.toggle("h3r-open", on);
    const grids = {}, rows = {};
    for (const k of KINDS) {
      const g = grids[k] = root.querySelector?.(GRID[k]);
      if (!g) { if (on && root.children.length) fail(`the loader's ${k} slots aren't where they were`); break; }
      const filled = g.querySelectorAll(":scope > .mml-slot.filled").length;
      if (on && filled >= was[k] && !g.querySelector(":scope > .mml-slot:not(.filled)")) { fail(`the loader no longer draws a free ${k} slot after the last one`); return; }
      rows[k] = !on ? 3 : k === "picture" ? Math.max(3, Math.ceil((filled + 1) / 3)) : Math.max(3, filled + 1);
    }
    if (KINDS.some((k) => !grids[k])) continue;
    for (const s of root.querySelectorAll(".mml-sec > span, .mml-count")) if (s.textContent.includes("∞")) s.textContent = s.textContent.replace(/\s*\/\s*∞/, "");
    if (p === n._mmlPanel) grow(n, root, grids, rows);
    else for (const k of KINDS) grids[k].style.gridTemplateRows = rows[k] > 3 ? `repeat(${rows[k]}, minmax(${k === "picture" ? 110 : 44}px, 1fr))` : "";
  }
}
function grow(n, root, grids, rows) {
  const w = n._mmlWidget;
  if (!w || typeof w.computeSize !== "function") return;
  try {
    const base = w.computeSize.h3base || w.computeSize;      // the loader's own size, at the user's scale
    const [bw, bh] = base();
    const gap = parseFloat(getComputedStyle(grids.picture).rowGap) || 0;
    // How tall a row of each kind is at the loader's own height. Pictures: their grid fills what the rest of
    // the panel leaves, whatever the panel's height is just now (the grid is made again with every draw, so
    // nothing of ours is on it yet). Videos and sounds: read off the panel when it is at its own height with no
    // more than its own three rows of each; until that has been seen, their share of a picture row as the loader
    // lays them out (56 and 43 to 107).
    const around = root.clientHeight && grids.picture.clientHeight ? root.clientHeight - grids.picture.clientHeight : n._h3around;
    if (around == null) return;
    n._h3around = around;
    const up = (bh - around + gap) / 3;
    const count = (k) => grids[k].querySelectorAll(":scope > .mml-slot").length;
    if (Math.abs(root.clientHeight - bh) <= 4 && count("video") <= 3 && count("audio") <= 3
        && grids.video.clientHeight && grids.audio.clientHeight) {
      n._h3side = { video: (grids.video.clientHeight + gap) / 3 / up, audio: (grids.audio.clientHeight + gap) / 3 / up };
    }
    const side = n._h3side || { video: 56 / 107.3, audio: 43 / 107.3 };
    const u = { picture: up, video: up * side.video, audio: up * side.audio };
    const tall = (k) => (rows[k] - 3) * u[k];
    const extra = Math.round(Math.max(tall("picture"), tall("video") + tall("audio")));
    const h = bh + extra;
    for (const k of KINDS) {   // the grids are made again with every draw: each keeps its rows at their own height
      grids[k].style.gridTemplateRows = extra ? `repeat(${rows[k]}, minmax(0, 1fr))` : "";
      grids[k].style.flex = extra ? `0 0 ${Math.round(rows[k] * u[k] - gap)}px` : "";
    }
    const now = w.computeSize.h3base ? w.computeSize()[1] : bh;
    if (h !== now || (h === bh) === !!w.computeSize.h3base) {
      if (h === bh) w.computeSize = base;
      else { w.computeSize = () => [bw, h]; w.computeSize.h3base = base; }
      w.computedHeight = h;
      const e = w.element || w.inputEl;
      if (e?.style) { e.style.height = `${h}px`; e.style.minHeight = `${h}px`; }
    }
    root.style.height = `${h}px`;
    // the box itself, and the boxes under it: by how much the box has already been made taller, which is kept in
    // the workflow, so a workflow saved grown opens as it was saved and isn't grown again
    n.properties = n.properties || {};
    const had = +n.properties.h3r_extra || (n.properties.h3r_rows > 3 ? Math.round((n.properties.h3r_rows - 3) * u.picture) : 0);
    delete n.properties.h3r_rows;
    if (extra) n.properties.h3r_extra = extra; else delete n.properties.h3r_extra;
    const d = extra - had;
    if (!d) return;
    const left = n.pos[0], right = n.pos[0] + n.size[0], bottom = n.pos[1] + n.size[1];
    const under = (n.graph?._nodes || []).filter((m) => m !== n && m.pos[1] >= bottom - 4 && m.pos[0] < right && m.pos[0] + m.size[0] > left);
    const size = [n.size[0], Math.max(0, n.size[1] + d)];
    if (typeof n.setSize === "function") n.setSize(size); else { n.size[1] = size[1]; }
    for (const m of under) m.pos = [m.pos[0], m.pos[1] + d];   // a box right under the loader keeps its distance
    n.setDirtyCanvas?.(true, true);
    n.graph?.setDirtyCanvas?.(true, true);
  } catch (e) { console.warn("H3 Royale: the media loader's box couldn't be made taller", e); }
}
const later = () => { if (!sweeping) { sweeping = true; requestAnimationFrame(sweep); } };
const redraw = () => { for (const n of loaders()) for (const p of panels(n)) { try { p.render?.(); } catch {} } later(); };

function fail(why) {
  if (broke) return;
  broke = why;
  console.warn("H3 Royale: more pictures, videos and sounds than H3 takes at once is off:", why);
  if (MAX && was) for (const k of Object.keys(was)) { try { Object.defineProperty(MAX, k, { value: was[k], writable: true, configurable: true, enumerable: true }); } catch {} }
  redraw();
  tell();
}

// the popup: once per page, and only with a Royale box and a media loader on screen
function tell() {
  if (shown || !(broke || (server && !server.ok))) return;
  const ks = all().map(kind);
  if (!ks.includes(ROYALE) || !ks.includes(LOADER)) return;
  shown = true;
  const v = server?.version, checked = server?.checked || "";
  const found = broke || server?.why || "";
  const title = "H3 Royale: the media loader is back to 9 pictures, 3 videos and 3 sounds";
  const lines = [
    `The Fantastic H3 pack${v ? ` (version ${v})` : ""} has changed in a way H3 Royale doesn't know, so its media loader can't hold more than H3 takes at once.`,
    "Nothing else is affected: up to 9 pictures, 3 videos and 3 sounds, everything works as before.",
    "To get more back, do one of these and restart Comfy:",
    "1. Update H3 Royale (ComfyUI-H3-Royale) in the Manager. A newer Royale may already work with this version.",
    `2. Or, in the Manager, switch the Fantastic pack to ${checked ? `version ${checked}, the last one Royale was checked with` : "the version you had before"}.`,
    found ? `What was found: ${found}.` : "",
  ].filter(Boolean);
  const d = document.createElement("div");
  d.style.cssText = "position:fixed;inset:0;z-index:10100;background:rgba(0,0,0,.55);display:flex;align-items:center;justify-content:center;";
  const box = document.createElement("div");
  box.style.cssText = "max-width:560px;background:#1b1f27;color:#d7dbe2;border:1px solid #e0a94c;border-radius:10px;padding:18px 20px;font:14px/1.5 system-ui,sans-serif;box-shadow:0 10px 40px rgba(0,0,0,.6);";
  const h = document.createElement("div"); h.textContent = title; h.style.cssText = "font-weight:600;font-size:16px;color:#e0a94c;margin-bottom:10px;";
  box.appendChild(h);
  for (const t of lines) { const p = document.createElement("div"); p.textContent = t; p.style.margin = "0 0 8px"; box.appendChild(p); }
  const b = document.createElement("button"); b.textContent = "OK";
  b.style.cssText = "margin-top:6px;padding:6px 18px;border-radius:6px;border:1px solid #59637a;background:#2a3040;color:#fff;cursor:pointer;float:right;";
  b.onclick = () => d.remove();
  box.appendChild(b); d.appendChild(box); document.body.appendChild(d);
}

async function start() {
  try { server = await (await api.fetchApi("/h3royale/loader", { cache: "no-store" })).json(); } catch { server = null; }
  if (!window.LiteGraph?.registered_node_types?.[LOADER]) return;   // the Fantastic pack isn't here: nothing to open
  try {
    // the loader's panel as this page loaded it: the same address gives the same module, so the same MAX
    const mine = (u) => /\/medialoader\.js(\?|$)/.test(u);
    let url = performance.getEntriesByType("resource").map((r) => r.name).find(mine);
    if (!url) { const path = (await (await api.fetchApi("/extensions", { cache: "no-store" })).json()).find(mine); url = path && api.fileURL(path); }
    if (!url) throw new Error("the loader's panel file wasn't found");
    const mod = await import(/* @vite-ignore */ url);
    const m = mod.MAX;
    if (!m || [...KINDS, "total"].some((k) => typeof m[k] !== "number")) throw new Error("the loader's limits aren't where they were");
    was = Object.fromEntries([...KINDS, "total"].map((k) => [k, m[k]]));
    for (const k of KINDS) Object.defineProperty(m, k, { configurable: true, enumerable: true, get: () => { later(); return open() ? limit(most() + 1) : was[k]; } });
    Object.defineProperty(m, "total", { configurable: true, enumerable: true, get: () => (open() ? limit(Infinity) : was.total) });
    MAX = m;
    // the loader also warns when its videos or its sounds add up to more seconds than H3 takes in one go; in a
    // Royale run that is per shot too. Left as it is when it isn't where it was: it is only a warning.
    const c = mod.CLIP;
    if (c && typeof c.totalPerType === "number") { const t = c.totalPerType; try { Object.defineProperty(c, "totalPerType", { configurable: true, enumerable: true, get: () => (open() ? Infinity : t) }); } catch {} }
    const st = document.createElement("style"); st.textContent = CSS; document.head.appendChild(st);
  } catch (e) { broke = String(e?.message || e); console.warn("H3 Royale: more pictures, videos and sounds than H3 takes at once is off:", broke); }
  // a wire made or taken away, a workflow opened: the loader is drawn again for what it is wired into now
  setInterval(() => {
    const on = !!MAX && !broke && open();
    if (on !== lastOpen) { lastOpen = on; if (MAX && !broke) redraw(); }
    tell();
  }, 700);
}

app.registerExtension({ name: "H3Royale.Loader", setup() { start(); } });
