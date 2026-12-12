// Any number of pictures in the Fantastic pack's media loader, when it is wired into an H3 Royale box.
//
// That loader stops at nine pictures because H3 takes nine at a time. A Royale run hands each shot and bridge its
// own pictures, so the loader can hold as many as the run needs. Nothing of the loader is copied or changed on
// disk: this reaches into it as it runs. It leans on three things in the loader's panel (medialoader.js):
//   MAX            the object its limits are read from, every time they are needed
//   the draw loop  empty slots are drawn from the number of pictures up to MAX.picture
//   .mml-pics      the pictures' grid, three across and three down
// With a loader wired into a Royale box, MAX.picture reads as "the pictures loaded, and one more", so there is
// always one free slot after the last picture, and the grid and the box grow a row at a time; a box right under
// the loader moves down and back up with it. Any other loader is
// as its author made it. When one of the three isn't found, the loader stays at nine and the user is told what
// happened and what to do (royale_loader.py does the same for the half that runs with the job).
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const LOADER = "MiniMaxH3MediaLoader", ROYALE = "H3RollingRoyale";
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
// the most pictures any loader panel holds
function most() {
  let m = 0;
  for (const n of loaders()) {
    const ps = panels(n);
    for (const p of ps) if (Array.isArray(p.items)) m = Math.max(m, p.items.filter((i) => i && i.kind === "picture").length);
    if (!ps.length) { try { m = Math.max(m, JSON.parse(n.widgets?.find((w) => w.name === "media_state")?.value || "[]").filter((i) => i && i.kind === "picture").length); } catch {} }
  }
  return m;
}
// a number where the panel counts and compares, and "∞" where it writes its limit out
const limit = (n) => ({ [Symbol.toPrimitive]: (hint) => (hint === "string" ? "∞" : n) });

const CSS = `
.h3r-open .mml-pics > .mml-slot:not(.filled) ~ .mml-slot:not(.filled){display:none;}
.mml-modal .h3r-open .mml-pics{overflow-y:auto;}
`;

// after the loader has drawn itself: one free slot, a row more when the last row is full, the box that much taller
function sweep() {
  sweeping = false;
  if (!MAX || broke) return;
  const on = open();
  for (const n of loaders()) for (const p of panels(n)) {
    const root = p.root, grid = root.querySelector?.(".mml-pics");
    root.classList.toggle("h3r-open", on);
    if (!grid) { if (on && root.children.length) fail("the loader's picture grid isn't where it was"); continue; }
    const filled = grid.querySelectorAll(":scope > .mml-slot.filled").length;
    if (on && filled >= was.picture && !grid.querySelector(":scope > .mml-slot:not(.filled)")) { fail("the loader no longer draws a free slot after the last picture"); return; }
    const rows = on ? Math.max(3, Math.ceil((filled + 1) / 3)) : 3;
    const main = p === n._mmlPanel;
    grid.style.gridTemplateRows = rows > 3 ? `repeat(${rows}, minmax(${main ? "0" : "110px"}, 1fr))` : "";
    for (const s of root.querySelectorAll(".mml-sec > span, .mml-count")) if (s.textContent.includes("∞")) s.textContent = s.textContent.replace(/\s*\/\s*∞/, "");
    if (main) grow(n, root, grid, rows);
  }
}
function grow(n, root, grid, rows) {
  const w = n._mmlWidget;
  if (!w || typeof w.computeSize !== "function") return;
  try {
    const base = w.computeSize.h3base || w.computeSize;      // the loader's own size, at the user's scale
    const [bw, bh] = base();
    const gap = parseFloat(getComputedStyle(grid).rowGap) || 0;
    // what is around the grid doesn't change with the rows; the grid's three rows share what the base height leaves
    const around = root.clientHeight && grid.clientHeight ? root.clientHeight - grid.clientHeight : n._h3around;
    if (around == null) return;
    n._h3around = around;
    const extra = (r) => Math.round((r - 3) * (bh - around + gap) / 3);
    const h = bh + extra(rows);
    const now = w.computeSize.h3base ? w.computeSize()[1] : bh;
    if (h !== now || (h === bh) === !!w.computeSize.h3base) {
      if (h === bh) w.computeSize = base;
      else { w.computeSize = () => [bw, h]; w.computeSize.h3base = base; }
      w.computedHeight = h;
      const e = w.element || w.inputEl;
      if (e?.style) { e.style.height = `${h}px`; e.style.minHeight = `${h}px`; }
      root.style.height = `${h}px`;
    }
    // the box itself, and the boxes under it: by how many rows the box has already been made taller, which is
    // kept in the workflow, so a workflow saved with five rows opens as it was saved and isn't grown again
    n.properties = n.properties || {};
    const had = Math.max(3, +n.properties.h3r_rows || 3);
    const d = extra(rows) - extra(had);
    if (rows === 3) delete n.properties.h3r_rows; else n.properties.h3r_rows = rows;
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
  console.warn("H3 Royale: more than nine pictures is off:", why);
  if (MAX && was) { try { Object.defineProperty(MAX, "picture", { value: was.picture, writable: true, configurable: true, enumerable: true }); Object.defineProperty(MAX, "total", { value: was.total, writable: true, configurable: true, enumerable: true }); } catch {} }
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
  const title = "H3 Royale: more than 9 pictures is switched off";
  const lines = [
    `The Fantastic H3 pack${v ? ` (version ${v})` : ""} has changed in a way H3 Royale doesn't know, so its media loader is back to 9 pictures.`,
    "Nothing else is affected: up to 9 pictures, everything works as before.",
    "To get more than 9 back, do one of these and restart Comfy:",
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
    if (!m || typeof m.picture !== "number" || typeof m.total !== "number") throw new Error("the loader's limits aren't where they were");
    was = { picture: m.picture, total: m.total };
    Object.defineProperty(m, "picture", { configurable: true, enumerable: true, get: () => { later(); return open() ? limit(most() + 1) : was.picture; } });
    Object.defineProperty(m, "total", { configurable: true, enumerable: true, get: () => (open() ? limit(Infinity) : was.total) });
    if (typeof m.picture !== "number" && +m.picture !== +m.picture) throw new Error("the loader's limits can't be read");
    MAX = m;
    const st = document.createElement("style"); st.textContent = CSS; document.head.appendChild(st);
  } catch (e) { broke = String(e?.message || e); console.warn("H3 Royale: more than nine pictures is off:", broke); }
  // a wire made or taken away, a workflow opened: the loader is drawn again for what it is wired into now
  setInterval(() => {
    const on = !!MAX && !broke && open();
    if (on !== lastOpen) { lastOpen = on; if (MAX && !broke) redraw(); }
    tell();
  }, 700);
}

app.registerExtension({ name: "H3Royale.Loader", setup() { start(); } });
