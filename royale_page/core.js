// The data layer of the H3 Royale results page: everything the page knows comes through here, from royale_server.py.
// Nothing in this file touches the DOM. The page (index.html) only draws what RY hands it.
//
//   RY.runs()                 -> run rows, newest first: {id, name, started, status, arms, seeds, takes, done, failed, mode, still, what, notes, origin, words}
//   RY.onRuns(fn)             -> fn(runs, newRun|null) every time the list changes (a run appears, a count moves)
//   RY.search(q)              -> the runs matching q (name, prompt, storyboard, date words, arm labels, notes, status)
//   RY.open(id)               -> a promise of the run's manifest, shaped for the page (see shape() below); it is then kept fresh
//   RY.onRun(fn)              -> fn(manifest) when the open run changes (a take finishes, progress moves)
//   RY.onTrouble(fn)          -> fn(message|null): the server can't be reached / a save didn't land / all is well again
//   RY.grid(man, flipped), RY.takes(man), RY.settingsLines(arm), RY.left(man)
//   RY.votes(id), RY.vote(id, key, patch)   -> ratings, kept in the run folder: {up:{name:1|-1}, score, note}
//   RY.pref(k), RY.pref(k, v) -> small settings: thumbs.<run>, score.<run> and bracket.<run> are kept with the run, the rest in this browser
//   RY.control(id, {stop_after, order}), RY.stopNow(), RY.frame(id, file, n), RY.file(id, name), RY.exportVideo(id, body)
//   RY.rename(id, name), RY.note(id, text), RY.remove(id), RY.queue(id, body), RY.status(), RY.clearCache(), RY.settings([values])
(function () {
  const H = 3600, D = 86400, API = "/h3royale";
  let rows = [], known = null, rev = 0, boot = null, openId = null, openMan = null, openTag = null, openSeq = 0;
  const runFns = [], manFns = [], troubleFns = [];
  const rates = {};            // run id -> ratings as the server has them
  const found = {};            // search text -> {words, hits} from the server
  let trouble = null;

  function setTrouble(msg) { if (msg === trouble) return; trouble = msg; troubleFns.forEach((f) => f(msg)); }
  async function getJSON(url, opts) {
    const r = await fetch(url, Object.assign({ cache: "no-store" }, opts));
    if (!r.ok) { let msg = `${r.status}`; try { msg = (await r.json()).error || msg; } catch (e) {} const err = new Error(msg); err.status = r.status; throw err; }
    return r.json();
  }
  const post = (url, body, keepalive) => getJSON(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}), keepalive: !!keepalive });
  const file = (id, name) => name ? `${API}/run/${id}/${encodeURIComponent(name)}` : null;
  const rowOut = (r) => Object.assign({}, r, { still: file(r.id, r.still), what: r.words ? r.what : "(words not kept)" });

  // ---- a manifest as the page reads it: addresses for every file, pieces for every take, nothing missing
  function shape(m) {
    m.mode = m.mode || "run"; m.origin = m.origin || null; m.places = m.places || []; m.notes = m.notes || "";
    for (const p of m.places) p.src = file(m.id, p.file);
    m.lock_previews = (m.lock_previews || []).map((f) => file(m.id, f));
    for (const a of m.arms) {
      a.diff = a.diff || []; a.settings = a.settings || {};
      const model = a.takes.find((t) => t.pieces && t.pieces.length);
      for (const t of a.takes) {
        if (t.status === "done") { t.video = file(m.id, t.file); t.small = file(m.id, t.proxy || t.file); t.still = file(m.id, t.still); }
        if (!t.pieces || !t.pieces.length) {
          let at = 0;
          t.pieces = t.progress && t.progress.pieces.length ? t.progress.pieces.map((p) => { const q = { name: p.name, kind: p.kind, start: at, frames: p.frames, hold: null }; at += p.frames; return q; })
            : model ? model.pieces : [{ name: "shot 1", kind: "shot", start: 0, frames: 1, hold: null }];
        }
        if (t.status === "rendering" && !t.progress) t.progress = { upscale: false, pieces: [] };
      }
    }
    return m;
  }

  // ---- the run list: asked for every few seconds, only what changed comes back; a failed ask is asked again
  async function pollRuns() {
    try {
      const a = await getJSON(`${API}/runs?since=${boot === null ? 0 : rev}`);
      if (boot !== null && a.boot !== boot) { boot = null; rev = 0; return; }          // Comfy restarted: ask for everything
      boot = a.boot; rev = a.rev;
      const by = new Map(rows.map((r) => [r.id, r]));
      for (const r of a.runs) by.set(r.id, r);
      const next = a.ids.map((id) => by.get(id)).filter(Boolean);
      const newRun = known ? next.find((r) => !known.has(r.id)) : null;
      const changed = a.runs.length || next.length !== rows.length || !known;
      rows = next; known = new Set([...(known || []), ...a.ids]);
      setTrouble(null);
      if (changed) tell(newRun ? rowOut(newRun) : null);
    } catch (e) { setTrouble("The page can't reach Comfy right now. It keeps trying."); }
  }
  function tell(newRun) { const r = RY.runs(); runFns.forEach((f) => f(r, newRun)); }

  // ---- the open run: its manifest and its ratings, asked for again while it renders (and now and then after)
  let skew = 0;   // Comfy's clock less this one's, from its replies: a run's times are Comfy's
  async function pollRun() {
    const id = openId, seq = openSeq; if (!id) return;
    try {
      const r = await fetch(`${API}/run/${id}/royale.json`, { headers: openTag ? { "If-None-Match": openTag } : {} });
      const said = Date.parse(r.headers.get("Date") || ""); if (said) skew = said / 1000 + 0.5 - Date.now() / 1000;
      if (seq !== openSeq) return;
      if (r.status === 200) { openTag = r.headers.get("ETag"); openMan = shape(await r.json()); if (seq === openSeq) manFns.forEach((f) => f(openMan)); }
      if (!sending[id]) { const v = await getJSON(`${API}/run/${id}/ratings.json`); if (seq === openSeq && !sending[id] && JSON.stringify(v) !== JSON.stringify(rates[id])) { rates[id] = v; manFns.forEach((f) => f(openMan, true)); } }
    } catch (e) { /* asked again at the next turn */ }
  }
  (function loop() { setTimeout(async () => { await pollRuns(); loop(); }, 3000); })();
  let tick = 0;
  (function loop() { setTimeout(async () => { tick++; if (openMan && (openMan.status === "running" || tick % 5 === 0)) await pollRun(); loop(); }, 2000); })();

  // ---- ratings: every change is sent on its own, in order; one that doesn't land is sent again
  const queue = {}, sending = {};
  async function drain(id) {
    if (sending[id]) return; sending[id] = true;
    let fails = 0;
    while (queue[id] && queue[id].length) {
      try { const got = await post(`${API}/run/${id}/rate`, queue[id][0], true); queue[id].shift(); fails = 0; if (!queue[id].length) rates[id] = got; setTrouble(null); }
      catch (e) {
        if (e.status === 404) { queue[id] = []; break; }
        if (++fails >= 2) setTrouble("A rating hasn't been saved yet. The page keeps trying; don't close it.");
        await new Promise((ok) => setTimeout(ok, 1500));
      }
    }
    sending[id] = false;
  }
  function send(id, body) { (queue[id] = queue[id] || []).push(body); drain(id); }
  const local = (k, v) => { try { if (v === undefined) return JSON.parse(localStorage.getItem("ry.pref." + k)); localStorage.setItem("ry.pref." + k, JSON.stringify(v)); } catch (e) {} return v === undefined ? null : v; };

  const lora = (x) => `${String(x.file || "").replace(/\.safetensors$/, "")} @ ${x.strength}` + ["picture", "sound", "words"].filter((k) => x[k] != null && x[k] !== 1).map((k) => `, ${k} ${x[k]}`).join("") + (x.blocks ? `, blocks ${x.blocks}` : "");
  const RY = {
    runs: () => rows.map(rowOut),
    onRuns: (fn) => runFns.push(fn), onRun: (fn) => manFns.push(fn), onTrouble: (fn) => troubleFns.push(fn),
    start: () => pollRuns(),
    async open(id) {
      const seq = ++openSeq;
      const [m, v] = await Promise.all([fetch(`${API}/run/${id}/royale.json`).then(async (r) => { if (!r.ok) throw new Error(r.status === 404 ? "This run isn't there any more." : "Comfy didn't answer."); return [shape(await r.json()), r.headers.get("ETag")]; }),
        getJSON(`${API}/run/${id}/ratings.json`)]);
      if (seq !== openSeq) return null;          // another run was opened meanwhile
      openId = id; openMan = m[0]; openTag = m[1]; rates[id] = v;
      return openMan;
    },
    title: (r) => r.name || (r.words === false ? "" : (r.what || "").split(/[.,]/)[0].slice(0, 44)) || RY.when(r.started),
    now: () => Date.now() / 1000 + skew,   // in Comfy's time
    // a waiting or rendering take's pieces: its own progress once that has come in, else what the run expects of it
    pieces: (t) => (t.status === "rendering" && t.progress && t.progress.pieces && t.progress.pieces.length ? t.progress.pieces : t.expect && t.expect.pieces) || null,
    fmt: (s) => { s = Math.round(s); return s >= 3600 ? `${Math.floor(s / 3600)}h ${String(Math.floor(s % 3600 / 60)).padStart(2, "0")}m` : s >= 60 ? `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, "0")}s` : `${s}s`; },
    when(t) {
      const d = new Date(t * 1000), n = new Date(), day = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
      const gap = Math.round((day(n) - day(d)) / 864e5);
      const time = d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }).toLowerCase();
      if (gap === 0) return `Today ${time}`;
      if (gap === 1) return `Yesterday ${time}`;
      if (gap < 7) return `${d.toLocaleDateString([], { weekday: "long" })} ${time}`;
      return `${d.toLocaleDateString([], { weekday: "short", month: "short", day: "numeric" })}, ${time}`;
    },
    ago(t) { const s = Date.now() / 1000 - t; return s < 90 ? "just now" : s < H ? `${Math.round(s / 60)} min ago` : s < D ? `${Math.round(s / H)} h ago` : `${Math.round(s / D)} d ago`; },
    // every word has to be somewhere: in what the server searched (names, prompts, storyboards, arm labels, notes) or in the date and status shown here
    search(q) {
      const text = String(q || "").toLowerCase().trim(), words = text.split(/\s+/).filter(Boolean).slice(0, 12);
      if (!words.length) return RY.runs();
      const f = found[text];
      if (!f) {
        found[text] = { hits: {}, pending: true };
        getJSON(`${API}/search?q=${encodeURIComponent(text)}`).then((a) => { found[text] = a; tell(null); }, () => { delete found[text]; });
      }
      const hits = (found[text] || {}).hits || {};
      return RY.runs().filter((r) => {
        const here = [r.name, r.what, r.notes, r.status, RY.when(r.started)].join(" ").toLowerCase(), h = hits[r.id] || [];
        return words.every((w, i) => h[i] || here.includes(w));
      });
    },
    takes(man) { return man.arms.flatMap((a) => a.takes.map((t, r) => Object.assign({ key: `${a.n}-${r}`, arm: a, armN: a.n, r }, t))); },
    grid(man, flipped) {
      const nSeeds = Math.max(0, ...man.arms.map((a) => a.takes.length));
      const armHead = (a) => ({ head: a.n === 0 ? "baseline" : a.diff.join("; "), sub: `arm ${a.n}`, arm: a });
      const seedHead = (r) => { const t = man.arms.map((a) => a.takes[r]).find(Boolean); return { head: `seed ${r + 1}`, sub: t ? String(t.seed) : "", r }; };
      const seeds = Array.from({ length: nSeeds }, (_, r) => seedHead(r)), arms = man.arms.map(armHead);
      const take = (a, r) => { const t = a.takes[r]; return t ? Object.assign({ key: `${a.n}-${r}`, arm: a, armN: a.n, r }, t) : null; };
      return flipped ? { cols: seeds, rows: arms, at: (r, c) => take(man.arms[r], c) } : { cols: arms, rows: seeds, at: (r, c) => take(man.arms[c], r) };
    },
    votes(id) { const v = rates[id] || {}; return v; },
    vote(id, key, patch) {
      const v = rates[id] = rates[id] || {};
      v[key] = Object.assign({ up: {}, score: null, note: "" }, v[key], patch);
      send(id, { key, patch });
      return v[key];
    },
    pref(k, v) {
      const m = /^(thumbs|score|bracket)\.(.+)$/.exec(k);
      if (!m) return local(k, v);
      const id = m[2], r = rates[id] = rates[id] || {};
      if (v === undefined) return (r._ || {})[m[1]] ?? null;
      r._ = Object.assign({}, r._, { [m[1]]: v }); send(id, { prefs: { [m[1]]: v } });
      return v;
    },
    async rename(id, name) { const r = rows.find((x) => x.id === id); if (r) r.name = name; if (openMan && openMan.id === id) openMan.name = name; tell(null); const a = await post(`${API}/run/${id}/meta`, { name }); return a; },
    async note(id, notes) { const r = rows.find((x) => x.id === id); if (r) r.notes = notes; if (openMan && openMan.id === id) openMan.notes = notes; return post(`${API}/run/${id}/meta`, { notes }); },
    async usePlace(id, seed) { return post(`${API}/run/${id}/meta`, { place: seed }); },
    async remove(id) { await post(`${API}/run/${id}/delete`); rows = rows.filter((r) => r.id !== id); if (openId === id) { openId = openMan = null; openSeq++; } tell(null); },
    queue: (id, body) => post(`${API}/run/${id}/queue`, body),
    status: () => getJSON(`${API}/status`),
    settings: (body) => body ? post(`${API}/settings`, body) : getJSON(`${API}/settings`),
    clearCache: () => post(`${API}/cache/clear`),
    control: (id, body) => post(`${API}/run/${id}/control`, body),
    stopNow: () => fetch("/interrupt", { method: "POST" }).then((r) => { if (!r.ok) throw new Error("Comfy didn't take the stop"); }),
    file,
    frame: (id, name, n) => `${API}/run/${id}/frame/${encodeURIComponent(name)}/${Math.max(0, n)}`,
    exportVideo: (id, body) => post(`${API}/run/${id}/export`, body),
    // how long the rest of a run will take: {run: seconds, takes: {"arm-take": seconds}}, or null when nothing says.
    // Only the pieces that will render count. Seconds per unit of work, and per piece for the rest (decode, encode),
    // from this run's own rendered pieces from its first one; before that, from this machine's earlier runs.
    left(man) {
      const now = RY.now(), ST = ["lo", "hi"];
      let s = 0, u = 0, gap = 0, ng = 0;
      for (const a of man.arms) for (const t of a.takes) {
        const ev = [];
        for (const p of (t.progress && t.progress.pieces) || []) for (const k of ST)
          if (p[k] === "done" && p[k + "_at"] != null && p[k + "_s"] != null && p["u_" + k]) ev.push({ at: p[k + "_at"], s: p[k + "_s"], u: p["u_" + k] });
        ev.sort((x, y) => x.at - y.at);
        ev.forEach((e, i) => { s += e.s; u += e.u; if (i) { gap += Math.max(0, e.at - ev[i - 1].at - e.s); ng++; } });  // a take's first piece carries the model load: no gap
      }
      const r = man.rate || {}, rate = u ? s / u : r.k, over = ng ? gap / ng : r.overhead || 0;
      if (rate == null) return null;
      const stage = (st, uu, t0) => st === "waiting" || st === "render" ? uu * rate + over : st === "rendering" ? Math.max(0, uu * rate - (now - (t0 || now))) + over : 0;
      const takes = {}; let run = 0;
      man.arms.forEach((a) => a.takes.forEach((t, i) => {
        if (t.status !== "rendering" && t.status !== "waiting") return;
        const P = RY.pieces(t);
        let x = 0;
        if (P && P.length) { for (const p of P) for (const k of ST) if (p[k] != null) x += stage(p[k], p["u_" + k] || 0, p[k + "_t0"]); }
        else x = (a.units || 0) * rate + (a.n_pieces || 0) * over;   // not named yet: every piece counted as a render
        takes[`${a.n}-${i}`] = x; run += x;
      }));
      return { run, takes };
    },
    settingsLines(arm) {
      const s = arm.settings, l = (s.loras || []).filter((x) => x.on).map(lora), opt = (k, name) => s[k] != null && s[k] !== "" ? `, ${name} ${s[k]}` : "";
      return [`model: ${s.model} (${s.model_kind})`, `encoder: ${s.encoder}`, `loras: ${l.join("; ") || "none"}`,
        `${s.steps} steps, ${s.sampler}, ${s.scheduler}, shift ${s.shift}, audio shift ${s.audio_shift}${opt("eta", "eta")}${opt("s_noise", "s noise")}`,
        `${s.width}x${s.height}, ${s.exact ? "exact size" : `${s.mp} MP, ${s.aspect}`}`,
        `shots ${s.shot_seconds}s, bridges ${s.bridge_seconds}s, hold ${s.hold}`,
        `upscale: ${s.upscale ? `${s.upscale_mp} MP, ${s.upscale_steps} steps, denoise ${s.upscale_denoise}, ${s.upscaler}${s.upscale_model ? ", " + s.upscale_model : ""}` : "off"}`,
        `audio: ${s.audio}${s.audio_2 && s.audio_2 !== "off" ? `, second ${s.audio_2}` : ""}, sound ${s.sound === false ? "off" : "on"}${s.volume && s.volume !== "off" ? `, volume ${s.volume}` : ""}`,
        `attention ${s.attention}${s.sparse ? `, sparse ${s.sparse}` : ""}, reference pictures ${s.ref_image_size}, RefMod pictures ${s.refmod_pictures}`,
        `keystone ${s.keystone ? "on" : "off"}, same seed ${s.same_seed ? "on" : "off"}${s.source ? `, source ${s.source}` : ""}${s.lock ? `, lock ${s.lock}` : ""}${(s.pins || []).length ? `, ${s.pins.length} pinned` : ""}`];
    },
  };
  // a note being typed when the page is closed: whatever is still waiting goes out with the page
  addEventListener("pagehide", () => { for (const id in queue) for (const b of queue[id].slice(sending[id] ? 1 : 0)) { try { navigator.sendBeacon(`${API}/run/${id}/rate`, new Blob([JSON.stringify(b)], { type: "application/json" })); } catch (e) {} } });
  window.RY = RY;
})();
