// Opens a Royale run, or one take of it, in this Comfy page as a new unsaved workflow tab. The results page
// links here:
//     /?h3royale_open=<run>                    the run as it was queued
//     /?h3royale_open=<run>&arm=<n>&take=<i>   that take as the baseline: its settings and seed, arms empty,
//                                              each slot the arm filled keeping the arm's words as its default
// Nothing is saved and nothing is queued. The tab is an ordinary unsaved workflow: saving it is Comfy's own
// Save, which asks for a name. A run that kept its canvas opens on it; a run from before runs kept one opens
// on a workflow picked from the saved list, which is only read.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { putRoyale, say } from "./h3_royale_node.js";

const Q = new URLSearchParams(location.search);   // read at once: the address is tidied after the run is open
const LAST = "h3royale.layout";                   // the workflow last picked as a layout, kept in this browser
const store = () => app.extensionManager?.workflow;
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

// a tab name no open or saved workflow has, so nothing is ever written over
function tabName(name) {
  const clean = String(name).replace(/[\\/:*?"<>|]+/g, " ").replace(/\s+/g, " ").trim() || "Royale run";
  const taken = new Set([...(store()?.workflows || []), ...(store()?.openWorkflows || [])].map((w) => String(w.path || "").toLowerCase()));
  let n = 1, out = clean;
  while (taken.has(`workflows/${out}.json`.toLowerCase())) out = `${clean} (${++n})`;
  return out;
}

// the saved workflows, in a small box: pick one to use as the layout
async function pickLayout(runName) {
  let list = [];
  try { const r = await api.fetchApi("/userdata?dir=workflows&recurse=true&split=false&full_info=false"); if (r.ok) list = (await r.json()).filter((p) => /\.json$/i.test(p)).sort((a, b) => a.localeCompare(b)); } catch {}
  if (!list.length) { say("This run has no canvas of its own and there is no saved workflow to open it on. Save a workflow with the H3 Royale node in it, then open the run again.", "warn"); return null; }
  const path = await new Promise((done) => {
    const last = localStorage.getItem(LAST), esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
    const back = document.createElement("div");
    back.style.cssText = "position:fixed;inset:0;z-index:10000;background:rgba(0,0,0,.55);display:flex;align-items:center;justify-content:center;font:13px/1.45 Arial,Helvetica,sans-serif";
    back.innerHTML = `<div class="h3open" style="background:#2a2a2a;color:#ddd;border-radius:10px;padding:18px 20px;width:520px;max-width:92vw;box-shadow:0 8px 40px #000">
      <div style="font-size:15px;margin-bottom:8px">Open "${esc(runName)}"</div>
      <div style="color:#aaa;margin-bottom:12px">This run was made before runs kept their own canvas. Pick one of your workflows to use as the layout. It is only read: the run opens as a new unsaved tab, and the workflow you pick is not changed.</div>
      <select style="width:100%;background:#1c1c1c;color:#ddd;border:1px solid #555;border-radius:6px;padding:5px 8px;font:inherit">${list.map((p) => `<option value="${esc(p)}"${p === last ? " selected" : ""}>${esc(p.replace(/\.json$/i, ""))}</option>`).join("")}</select>
      <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:16px">
        <button data-a="no" style="background:#444;color:#ddd;border:0;border-radius:6px;padding:6px 14px;cursor:pointer;font:inherit">Cancel</button>
        <button data-a="yes" style="background:#3d6b4c;color:#fff;border:0;border-radius:6px;padding:6px 14px;cursor:pointer;font:inherit">Open</button></div></div>`;
    const end = (v) => { back.remove(); done(v); };
    back.querySelector('[data-a="no"]').onclick = () => end(null);
    back.querySelector('[data-a="yes"]').onclick = () => end(back.querySelector("select").value);
    document.body.appendChild(back);
  });
  if (!path) return null;
  localStorage.setItem(LAST, path);
  try { const r = await api.fetchApi(`/userdata/${encodeURIComponent("workflows/" + path)}`); if (!r.ok) throw new Error(r.status); return await r.json(); }
  catch (e) { say(`Couldn't read the workflow "${path}" (${e.message}).`, "error"); return null; }
}

export async function openRun(run, arm, take) {
  const ofTake = arm != null && arm !== "";
  let d;
  try {
    const r = await api.fetchApi(`/h3royale/run/${encodeURIComponent(run)}/open` + (ofTake ? `?arm=${encodeURIComponent(arm)}&take=${encodeURIComponent(take || 0)}` : ""));
    d = await r.json(); if (!r.ok) throw new Error(d.error || r.status);
  } catch (e) { say(`Couldn't open run ${run}: ${e.message}`, "error"); return false; }
  const flow = d.canvas || (await pickLayout(d.name));
  if (!flow) return false;
  if (!(flow.nodes || []).some((n) => n.type === "H3RollingRoyale")) { say("That workflow has no H3 Royale node in it, so the run can't be shown on it.", "warn"); return false; }
  await app.loadGraphData(flow, true, true, tabName(ofTake ? `${d.name}, from a take` : d.name));
  await wait(50);
  const node = (app.graph?._nodes || []).find((n) => n.type === "H3RollingRoyale" && n.h3royale);
  if (!node) { say("The workflow opened, but its H3 Royale node didn't come up, so nothing was put on it.", "error"); return false; }
  const notes = [], t = d.take;
  if (!d.canvas || t) {
    // the settings to start from: the run's canvas already holds them; a picked layout gets the run's as queued
    const base = d.canvas ? node.h3royale.get() : { ...node.h3royale.get(), ...(d.settings || {}) };
    if (!d.canvas && !d.settings) notes.push("This run's settings as queued weren't kept, so the node shows the picked workflow's own" + (ofTake ? " under what the take changed." : "."));
    notes.push(...putRoyale(node, { settings: { ...base, ...(t?.patch || {}) }, prompt: t?.prompt, storyboard: t?.storyboard }));
    notes.push(...(t?.notes || []));
    const i = node.inputs.findIndex((x) => x.name === "clip");
    if (t?.encoder && i >= 0) {   // a workflow from before 12-12: the take's text encoder goes into the loader wired to the node
      const w = node.getInputNode?.(i)?.widgets?.find((x) => x.name === "clip_name");
      if (w && (w.options?.values || []).includes(t.encoder)) w.value = t.encoder;
      else notes.push(`This take used the text encoder ${t.encoder}; it couldn't be set on the loader wired to the node.`);
    }   // otherwise it is one of the node's own settings, and came with them
  }
  app.graph.setDirtyCanvas(true, true);
  if (notes.length) say(notes.join(" "), "warn");
  return true;
}

app.registerExtension({
  name: "H3Royale.Open",
  async setup() {
    const run = Q.get("h3royale_open");
    if (!run) return;
    // Comfy first brings back the tabs that were open; the run goes in after that has settled
    (async () => {
      let n = -1, still = 0;
      for (let i = 0; i < 150 && still < 4; i++) { await wait(200); const s = store(), now = s?.activeWorkflow ? s.openWorkflows.length : -1; still = now >= 0 && now === n ? still + 1 : 0; n = now; }
      history.replaceState(history.state, "", location.pathname);   // a reload of this tab doesn't open the run again
      await openRun(run, Q.get("arm"), Q.get("take"));
    })();
  },
});
