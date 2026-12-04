// Fixture data and the data layer for the H3 Royale page mock-ups. No server: everything is made up here.
// Every layout mock-up loads this file and only draws. Nothing in here touches the DOM.
//
//   RY.runs()                 -> run summaries, newest first: {id, name, started, status, arms, takes, done, what, origin, words}
//   RY.onRuns(fn)             -> fn(runs, newRun|null) every time the list changes (a run appears, a count moves)
//   RY.search(q)              -> the runs matching q (name, first words, date words, notes, status)
//   RY.when(epochSeconds)     -> "Today 10:22 am", "Yesterday 4:15 pm", "Tue Dec 1, 9:03 am"
//   RY.title(run)             -> the run's name, or its first words when it has none
//   RY.open(id)               -> the manifest (see makeRun below for its shape)
//   RY.onRun(fn)              -> fn(manifest) when the open run changes (a take finishes, progress moves)
//   RY.grid(man, flipped)     -> {cols:[{head, sub}], rows:[{head, sub}], at(r, c) -> take|null}
//                                not flipped: arms across, seeds down (today's page). flipped: seeds across, arms down
//   RY.takes(man)             -> every take, flat: {key, arm, armN, r, seed, status, still, video, seconds, pieces, ...}
//   RY.votes(id), RY.vote(id, key, patch)   -> ratings kept in localStorage: {up:{name:1|-1}, score, note}
//   RY.pref(k), RY.pref(k, v) -> small settings kept in localStorage (flip, cell size ...)
//   RY.fmt(seconds)           -> "1m 05s"
//   RY.settingsLines(arm)     -> the arm's settings as short lines
(function () {
  const NOW = Date.now() / 1000;
  const H = 3600, D = 86400;
  let seedBase = 4120403;

  const BASE = {
    model: "h3_ref2va_fp8.safetensors", encoder: "h3_text_nvfp4.safetensors",
    loras: [{ file: "h3_turbo_v2.safetensors", strength: 1, on: true, audio: 1 }, { file: "film_grain.safetensors", strength: 0.6, on: false, audio: 0 }],
    steps: 8, sampler: "er_sde", scheduler: "beta", shift: 6, audio_shift: 3, aspect: "16:9 (Widescreen)", mp: 0.4, width: 864, height: 480,
    shot_seconds: 5, bridge_seconds: 3, hold: 5, upscale: false, upscale_mp: 1.5, upscale_steps: 2, upscale_denoise: 0.4,
    ref_image_size: "max", keystone: false, same_seed: false, attention: "default", audio: "generate", pins: [], slots: {},
  };

  const WORDS = {
    kitchen: { prompt: "A lighthouse keeper in a yellow raincoat makes tea in a small round kitchen. {a: Locked-off tripod shot.} Rain on the window, a kettle starting to whistle.", storyboard: "" },
    pier: { prompt: "<Subject 1> is the woman in <Picture 1>. {beat}", storyboard: "> 5s\nShe walks down the pier toward the camera, coat pulled tight.\n~ 3s\nShe slows and looks out at the water.\n> 5s\nShe sits on a bollard and opens a thermos." },
    market: { prompt: "A night market in the rain, neon signs reflected in puddles, a slow dolly forward between the stalls.", storyboard: "" },
    owl: { prompt: "A barn owl turns its head toward the camera and blinks, shallow depth of field, early morning light.", storyboard: "" },
  };

  function pieces(kind) {
    if (kind !== "story") return [{ name: "shot 1", kind: "shot", start: 0, frames: 124, hold: null }];
    return [{ name: "shot 1", kind: "shot", start: 0, frames: 119, hold: null }, { name: "bridge 1", kind: "bridge", start: 119, frames: 62, hold: 5 },
      { name: "shot 2", kind: "shot", start: 181, frames: 119, hold: null }];
  }

  // arms: [{label, diff:[...], set:{...}}]; statusOf(armIndex, seedIndex) -> "done" | "rendering" | "waiting" | "failed"
  function makeRun(o) {
    const base = Object.assign({}, BASE, o.base || {}, { seeds: o.seeds });
    const P = pieces(o.kind);
    const frames = P.reduce((s, p) => s + p.frames, 0) - (o.kind === "story" ? 10 : 0);
    const arms = o.arms.map((a, n) => {
      const settings = Object.assign({}, base, a.set || {});
      const takes = [];
      for (let r = 0; r < (a.seeds || o.seeds); r++) {
        const status = o.statusOf ? o.statusOf(n, r) : "done";
        const c = (n * 3 + r * 5 + o.tint) % 8;
        const t = { seed: o.seed + r * 1000, status, file: `arm${String(n).padStart(2, "0")}_seed${r + 1}.mp4`,
          still: `clips/c${c}.jpg`, video: `clips/c${c}.mp4`, frames, width: settings.width, height: settings.height, pieces: P };
        if (status === "done") Object.assign(t, { seconds: Math.round(38 + ((n * 7 + r * 11) % 23) + (settings.steps || 8) * 2.5), rendered: P.length, upscaled: 0, cached: n === 0 && o.origin ? P.length : 0 });
        if (status === "failed") t.error = "CUDA out of memory at shot 2 (upscale). The pieces before it are in the cache.";
        if (status === "rendering") { t.started = NOW - 31; t.progress = { upscale: !!settings.upscale, pieces: P.map((p, i) => ({ name: p.name, kind: p.kind, frames: p.frames, lo: i === 0 ? "done" : i === 1 ? "rendering" : "waiting", hi: settings.upscale ? "waiting" : null })) }; }
        takes.push(t);
      }
      return { n, label: n === 0 ? "baseline" : a.label, diff: n === 0 ? [] : a.diff || [a.label], control: !!a.control, settings, takes, n_pieces: P.length };
    });
    const all = arms.flatMap((a) => a.takes);
    const words = o.private ? null : WORDS[o.words];
    return { v: 2, id: o.id, name: o.name || "", started: o.started, finished: o.status === "running" ? null : o.started + 60 * all.length, status: o.status || "done", fps: 24,
      seed: o.seed, mode: o.mode || "run", origin: o.origin || null, privacy: o.private ? "words not kept" : "everything kept",
      prompt: words ? words.prompt : null, storyboard: words ? words.storyboard : null, arms_box: words ? o.arms.slice(1).map((a) => a.label).join("\n") : null,
      baseline: base, arms, places: o.places || [], place: o.place || null, notes: o.notes || "" };
  }

  const stamp = (t) => { const d = new Date(t * 1000), p = (n) => String(n).padStart(2, "0"); return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}_${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`; };
  const sweep = (name, vals, key) => vals.map((v) => ({ label: `${name} = ${v}`, diff: [`${name} = ${v}`], set: { [key]: v } }));
  const at = (ago) => NOW - ago;

  const defs = [
    { started: at(11 * 60), name: "Shift sweep, kitchen", words: "kitchen", seeds: 3, seed: seedBase, tint: 0, status: "running",
      arms: [{}, ...sweep("shift", [9, 12], "shift"), { label: "sampler = euler; scheduler = simple", diff: ["sampler = euler", "scheduler = simple"], set: { sampler: "euler", scheduler: "simple" } }],
      statusOf: (n, r) => (r * 4 + n < 7 ? "done" : r * 4 + n === 7 ? "rendering" : "waiting") },
    { started: at(2 * H + 40 * 60), name: "", words: "owl", seeds: 8, seed: 77, tint: 2, arms: [{}, { label: "lora 2 = on", diff: ["lora 2 = on"], set: {} }] },
    { started: at(4 * H), name: "Pier walk, hold 5 vs 22", words: "pier", kind: "story", seeds: 2, seed: 5150, tint: 4,
      arms: [{}, { label: "hold = 22", diff: ["hold = 22"], set: { hold: 22 } }, { label: "keystone = on", diff: ["keystone = on"], set: { keystone: true } }],
      statusOf: (n, r) => (n === 2 && r === 1 ? "failed" : "done"), notes: "22 is smoother at the second join" },
    { started: at(D + 3 * H), name: "Steps x megapixels", words: "market", seeds: 1, seed: 420, tint: 1,
      arms: [{}].concat([6, 8, 10, 12, 16, 20].flatMap((s) => [0.4, 0.5, 0.6, 0.8, 1.0, 1.2].map((m) => ({ label: `steps = ${s}; mp = ${m}`, diff: [`steps = ${s}`, `mp = ${m}`], set: { steps: s, mp: m } })))).slice(0, 36) },
    { started: at(D + 5 * H), name: "", words: "kitchen", seeds: 3, seed: 9001, tint: 6, origin: { run: "", arm: 2, take: 0, what: "royale", label: "shift = 9", seed: 9001 },
      arms: [{}, { label: "a = handheld, slight sway", diff: ["a = handheld, slight sway"], set: { slots: { a: "handheld, slight sway" } } }, { label: "a = (empty)", diff: ["a = (empty)"], set: { slots: { a: "" } } }] },
    { started: at(2 * D + 2 * H), name: "Client test (words off)", private: true, seeds: 2, seed: 31337, tint: 3, arms: [{}, ...sweep("lora 1 strength", [0.6, 0.8], "x")] },
    { started: at(2 * D + 6 * H), name: "Places for the den", words: "pier", seeds: 1, seed: 808, tint: 5, mode: "places only", arms: [{}],
      statusOf: () => "waiting", places: [0, 1, 2, 3].map((i) => ({ seed: 808 + i, file: `clips/c${i + 2}.jpg`, used: false, seconds: 41 })) },
    { started: at(3 * D + 1 * H), name: "Turbo strength", words: "owl", seeds: 2, seed: 12, tint: 7, arms: [{}, ...sweep("lora 1 strength", [0.5, 0.7, 0.85], "x")] },
    { started: at(4 * D + 4 * H), name: "", words: "market", seeds: 1, seed: 64, tint: 0, arms: [{}, ...sweep("upscale mp", [1.0, 1.5], "upscale_mp"), { label: "control", diff: ["control"], control: true }] },
    { started: at(6 * D), name: "Encoder: nvfp4 vs int8", words: "kitchen", seeds: 4, seed: 2026, tint: 2, arms: [{}, { label: "encoder = int8", diff: ["encoder = int8"], set: { encoder: "h3_text_int8.safetensors" } }] },
    { started: at(8 * D + 2 * H), name: "Sampler bake-off", words: "market", seeds: 2, seed: 1986, tint: 5, arms: [{}, ...sweep("sampler", ["euler", "seeds_2", "dpmpp_2m"], "sampler")], notes: "euler cleaner, er_sde more texture" },
    { started: at(12 * D), name: "", words: "owl", seeds: 1, seed: 3, tint: 1, arms: [{}, ...sweep("steps", [4, 6, 12], "steps")] },
    { started: at(13 * D + 5 * H), name: "First run after install", words: "kitchen", seeds: 1, seed: 1, tint: 4, arms: [{}] },
  ];
  const mans = {};
  let order = [];
  for (const d of defs) { d.id = stamp(d.started); mans[d.id] = makeRun(d); order.push(d.id); }
  const shiftRun = order[0];
  mans[order[4]].origin.run = shiftRun;

  function summary(m) {
    const takes = m.arms.flatMap((a) => a.takes);
    return { id: m.id, name: m.name, started: m.started, status: m.status, arms: m.arms.length, takes: takes.length, done: takes.filter((t) => t.status === "done").length,
      failed: takes.filter((t) => t.status === "failed").length, what: m.prompt ? m.prompt.replace(/[{}<>]/g, "").slice(0, 70) : "(words not kept)", origin: m.origin, notes: m.notes, mode: m.mode, still: (takes.find((t) => t.status === "done") || {}).still || null };
  }

  const runFns = [], manFns = [];
  let openId = null;
  const RY = {
    runs: () => order.map((id) => summary(mans[id])),
    onRuns: (fn) => runFns.push(fn),
    onRun: (fn) => manFns.push(fn),
    open: (id) => { openId = id; return mans[id]; },
    title: (r) => r.name || (r.what || "").split(/[.,]/)[0].slice(0, 44) || r.id,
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
    search(q) {
      const words = String(q || "").toLowerCase().split(/\s+/).filter(Boolean);
      return RY.runs().filter((r) => {
        const m = mans[r.id];
        const hay = [r.name, r.what, m.prompt, m.storyboard, r.notes, r.status, RY.when(r.started), m.arms.map((a) => a.label).join(" "), Object.values(RY.votes(r.id)).map((v) => v.note || "").join(" ")].join(" ").toLowerCase();
        return words.every((w) => hay.includes(w));
      });
    },
    takes(man) { return man.arms.flatMap((a) => a.takes.map((t, r) => Object.assign({ key: `${a.n}-${r}`, arm: a, armN: a.n, r }, t))); },
    grid(man, flipped) {
      const nSeeds = Math.max(...man.arms.map((a) => a.takes.length));
      const armHead = (a) => ({ head: a.n === 0 ? "baseline" : a.diff.join("; "), sub: `arm ${a.n}`, arm: a });
      const seedHead = (r) => { const t = man.arms.map((a) => a.takes[r]).find(Boolean); return { head: `seed ${r + 1}`, sub: t ? String(t.seed) : "", r }; };
      const seeds = Array.from({ length: nSeeds }, (_, r) => seedHead(r)), arms = man.arms.map(armHead);
      const take = (a, r) => { const t = a.takes[r]; return t ? Object.assign({ key: `${a.n}-${r}`, arm: a, armN: a.n, r }, t) : null; };
      return flipped ? { cols: seeds, rows: arms, at: (r, c) => take(man.arms[r], c) } : { cols: arms, rows: seeds, at: (r, c) => take(man.arms[c], r) };
    },
    votes(id) { try { return JSON.parse(localStorage.getItem("ry.votes." + id) || "{}"); } catch (e) { return {}; } },
    vote(id, key, patch) { const v = RY.votes(id); v[key] = Object.assign({ up: {}, score: null, note: "" }, v[key], patch); try { localStorage.setItem("ry.votes." + id, JSON.stringify(v)); } catch (e) {} return v[key]; },
    pref(k, v) { try { if (v === undefined) return JSON.parse(localStorage.getItem("ry.pref." + k)); localStorage.setItem("ry.pref." + k, JSON.stringify(v)); } catch (e) {} return v === undefined ? null : v; },
    rename(id, name) { mans[id].name = name; tell(null); },
    remove(id) { order = order.filter((x) => x !== id); delete mans[id]; tell(null); },
    settingsLines(arm) {
      const s = arm.settings, l = (s.loras || []).filter((x) => x.on).map((x) => `${x.file.replace(".safetensors", "")} @ ${x.strength}`);
      return [`model: ${s.model}`, `loras: ${l.join(", ") || "none"}`, `${s.steps} steps, ${s.sampler}, ${s.scheduler}, shift ${s.shift}`, `${s.width}x${s.height}, ${s.mp} MP`,
        `shots ${s.shot_seconds}s, bridges ${s.bridge_seconds}s, hold ${s.hold}`, `upscale: ${s.upscale ? s.upscale_mp + " MP" : "off"}`, `audio: ${s.audio}`, `keystone ${s.keystone ? "on" : "off"}, same seed ${s.same_seed ? "on" : "off"}`];
    },
  };
  function tell(newRun) { const r = RY.runs(); runFns.forEach((f) => f(r, newRun)); }

  // ---- the made-up "live" part: the running run finishes a take every few seconds, and a brand new run turns up after 20 s
  setInterval(() => {
    const m = mans[shiftRun]; if (!m || m.status !== "running") return;
    const all = m.arms.flatMap((a) => a.takes), cur = all.find((t) => t.status === "rendering");
    if (cur) {
      const p = cur.progress.pieces, w = p.find((x) => x.lo !== "done");
      if (w && w.lo === "waiting") w.lo = "rendering"; else if (w) w.lo = "done";
      if (p.every((x) => x.lo === "done")) { cur.status = "done"; cur.seconds = 52; cur.rendered = 1; cur.cached = 0; delete cur.progress; }
    } else {
      // seeds render in order across arms, the way the node does it: seed 1 of every arm, then seed 2 ...
      let next = null;
      for (let r = 0; r < 3 && !next; r++) for (const a of m.arms) if (a.takes[r] && a.takes[r].status === "waiting") { next = a.takes[r]; break; }
      if (next) { next.status = "rendering"; next.started = Date.now() / 1000; next.progress = { upscale: false, pieces: [{ name: "shot 1", kind: "shot", frames: 124, lo: "rendering", hi: null }] }; }
      else { m.status = "done"; m.finished = Date.now() / 1000; }
    }
    if (openId === shiftRun) manFns.forEach((f) => f(m));
    tell(null);
  }, 4000);
  setTimeout(() => {
    const d = { started: Date.now() / 1000, name: "Audio: copy vs generate", words: "pier", kind: "story", seeds: 2, seed: 2112, tint: 3, status: "running",
      arms: [{}, { label: "audio = copy", diff: ["audio = copy"], set: { audio: "copy" } }], statusOf: () => "waiting" };
    d.id = stamp(d.started); mans[d.id] = makeRun(d); order.unshift(d.id);
    tell(summary(mans[d.id]));
  }, 20000);

  window.RY = RY;
})();
