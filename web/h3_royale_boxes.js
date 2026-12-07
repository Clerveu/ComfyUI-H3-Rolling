// The Notes node's text box gets a drag handle at its bottom right corner.
// The node grows and shrinks with it, and the box's height is saved in the workflow with the node.
// For the Vue node renderer (Comfy.VueNodes.Enabled), where a node is page layout and sizes to what is in it.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const TYPES = new Set(["H3Notes"]);
const KEY = "h3_box_heights";   // node.properties[KEY] = [prompt px, storyboard px, arms px]
const MIN = 64;

function nodeOf(el) {
  const holder = el.closest("[data-node-id]");
  if (!holder) return null;
  const node = app.graph?.getNodeById?.(Number(holder.dataset.nodeId)) ?? app.graph?.getNodeById?.(holder.dataset.nodeId);
  return node && TYPES.has(node.type) ? { node, holder } : null;
}

function dress(ta) {
  const hit = nodeOf(ta);
  if (!hit) return;
  const boxes = [...hit.holder.querySelectorAll("textarea")];
  const i = boxes.indexOf(ta);
  ta.style.resize = "vertical";
  ta.style.minHeight = MIN + "px";
  ta.style.maxHeight = "none";
  const saved = (hit.node.properties?.[KEY] || [])[i];
  if (saved && ta.dataset.h3Box !== "1") ta.style.height = saved + "px";
  ta.dataset.h3Box = "1";
}

function remember(ta) {
  const hit = nodeOf(ta);
  if (!hit || !ta.style.height) return;
  const boxes = [...hit.holder.querySelectorAll("textarea")];
  const heights = [...(hit.node.properties?.[KEY] || [])];
  const h = Math.round(parseFloat(ta.style.height));
  const i = boxes.indexOf(ta);
  if (!(h >= MIN) || heights[i] === h) return;
  heights[i] = h;
  hit.node.properties = hit.node.properties || {};
  hit.node.properties[KEY] = heights;
  app.graph?.setDirtyCanvas?.(true, true);
}

function sweep(root) {
  if (root.nodeType !== 1) return;
  if (root.tagName === "TEXTAREA") dress(root);
  else root.querySelectorAll?.("textarea").forEach(dress);
}

// ---------------------------------------------------------------- the How To box
// Shows one of the pack's sheets (ROYALE_CHEATSHEET.md, or STORYBOARD_GUIDE.md in the storyboard box) as it is on disk, read again every time a workflow with the
// box in it opens. Nothing of it is saved in the workflow.
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
function sheetHtml(text) {
  // headings, paragraphs, code blocks, and lists: a list is a block of rows, and a row that opens with `code` is
  // drawn in two columns (what is typed | what it does) that wrap inside the box at whatever width it has
  const out = []; let code = null, para = [], rows = null;
  const inline = (s) => esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/[*][*]([^*]+)[*][*]/g, "<b>$1</b>");
  const flush = () => {
    if (para.length) out.push("<p>" + para.map(inline).join("<br>") + "</p>"); para = [];
    if (rows) out.push('<div class="blk">' + rows.join("") + "</div>"); rows = null;
  };
  for (const ln of String(text).split(/\r?\n/)) {
    if (/^```/.test(ln)) { if (code) { out.push("<pre>" + esc(code.join("\n")) + "</pre>"); code = null; } else { flush(); code = []; } continue; }
    if (code) { code.push(ln); continue; }
    const h = ln.match(/^(#{1,4})\s+(.*)/);
    if (h) { flush(); out.push(`<h${h[1].length}>${inline(h[2])}</h${h[1].length}>`); continue; }
    if (!ln.trim()) { flush(); continue; }
    const li = ln.match(/^(\s*)- (.*)/);
    if (li) {
      if (para.length) flush();
      rows = rows || [];
      const sub = li[1].length >= 2 ? " sub" : "", m = li[2].match(/^(`[^`]+`(?:\s+\/\s+`[^`]+`)*)(?:\s+(.*))?$/);
      rows.push(m ? `<div class="row${sub}${m[2] ? "" : " solo"}"><div class="k">${inline(m[1])}</div>${m[2] ? `<div class="v">${inline(m[2])}</div>` : ""}</div>`
        : `<div class="row note${sub}">${inline(li[2])}</div>`);
      continue;
    }
    if (rows) flush();
    para.push(ln);
  }
  if (code) out.push("<pre>" + esc(code.join("\n")) + "</pre>");
  flush(); return out.join("");
}
function howTo(node, sheet) {
  const root = document.createElement("div"); root.className = "h3howto";
  for (const ev of ["pointerdown", "mousedown", "dblclick", "wheel", "contextmenu", "keydown", "copy"]) root.addEventListener(ev, (e) => e.stopPropagation());
  const read = async () => {
    try { const r = await api.fetchApi("/h3royale/howto" + (sheet ? "?sheet=" + encodeURIComponent(sheet) : ""), { cache: "no-store" }); if (!r.ok) throw new Error(r.status); root.innerHTML = sheetHtml(await r.text()); }
    catch (e) { root.innerHTML = `<p>The cheat sheet couldn't be read from the pack's folder (${esc(e.message)}).</p>`; }
  };
  read(); return { root, read };
}

app.registerExtension({
  name: "H3Rolling.RoyaleBoxes",
  getCustomWidgets() {
    return { H3_ROYALE_HOWTO(node, inputName, inputData) {
      const h = howTo(node, inputData?.[1]?.sheet);
      const w = node.addDOMWidget(inputName, "H3_ROYALE_HOWTO", h.root, { getValue: () => "", setValue: () => {}, hideOnZoom: false, getMinHeight: () => 200 });
      w.serialize = false; node.h3howto = h; node.setSize?.([Math.max(node.size[0], 640), Math.max(node.size[1], 700)]);
      return { widget: w };
    } };
  },
  setup() {
    const how = document.createElement("style");
    how.textContent = ".h3howto { height:100%; width:100%; min-width:300px; overflow:auto; box-sizing:border-box; padding:4px 12px 10px; color:#ddd; font:13px/1.45 Arial, Helvetica, sans-serif; text-align:left; user-select:text; cursor:auto; }" +
      " .h3howto h1 { font-size:17px; margin:8px 0; } .h3howto h2, .h3howto h3, .h3howto h4 { font-size:14px; margin:12px 0 4px; } .h3howto p { margin:8px 0 4px; }" +
      " .h3howto pre { background:#222; border-radius:6px; padding:7px 9px; margin:4px 0 10px; font:12px/1.4 Consolas, ui-monospace, monospace; white-space:pre-wrap; overflow-wrap:anywhere; }" +
      " .h3howto code { background:#222; border-radius:3px; padding:0 3px; font-family:Consolas, ui-monospace, monospace; }" +
      " .h3howto { container-type:inline-size; } .h3howto h1:not(:first-child) { margin-top:28px; padding-top:14px; border-top:2px solid #555; }" +
      " .h3howto .blk { background:#222; border-radius:6px; padding:5px 0; margin:4px 0 10px; }" +
      " .h3howto .row { display:grid; grid-template-columns:minmax(0, 40%) minmax(0, 1fr); column-gap:14px; padding:2px 10px; align-items:baseline; }" +
      " .h3howto .row .k { font:12px/1.5 Consolas, ui-monospace, monospace; color:#eee; overflow-wrap:anywhere; } .h3howto .row .k code { background:none; padding:0; white-space:pre-wrap; }" +
      " .h3howto .row .v { color:#aaa; overflow-wrap:anywhere; } .h3howto .row .v code, .h3howto .row.note code { background:#333; }" +
      " .h3howto .row.solo .k { grid-column:1 / 3; } .h3howto .row.sub .k { padding-left:18px; color:#ccc; }" +
      " .h3howto .row.note { display:block; color:#aaa; } .h3howto .row.note.sub { padding-left:28px; }" +
      " @container (max-width: 470px) { .h3howto .row { grid-template-columns:minmax(0, 1fr); } .h3howto .row .v { padding-left:18px; } .h3howto .row.sub .v { padding-left:36px; } }";
    document.head.appendChild(how);
    // code blocks in Markdown notes (the How To) wrap instead of scrolling sideways
    const css = document.createElement("style");
    css.textContent = ".comfy-markdown-content pre, .comfy-markdown-content pre code { white-space: pre-wrap; overflow-wrap: anywhere; }";
    document.head.appendChild(css);
    new MutationObserver((muts) => { for (const m of muts) m.addedNodes.forEach(sweep); })
      .observe(document.body, { childList: true, subtree: true });
    sweep(document.body);
    // a drag on a box's corner ends with the pointer coming up, wherever it is by then
    let held = null;
    document.addEventListener("pointerdown", (e) => { held = e.target?.tagName === "TEXTAREA" && e.target.dataset.h3Box ? e.target : null; }, true);
    document.addEventListener("pointerup", () => { if (held) remember(held); held = null; }, true);
  },
  // a workflow loaded into nodes that are already on screen: put its heights on them
  loadedGraphNode(node) {
    if (node.h3howto) node.h3howto.read();
    if (!TYPES.has(node.type)) return;
    requestAnimationFrame(() => {
      const holder = document.querySelector(`[data-node-id="${node.id}"]`);
      holder?.querySelectorAll("textarea").forEach((ta) => { delete ta.dataset.h3Box; dress(ta); });
    });
  },
});
