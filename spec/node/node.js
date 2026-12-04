// The H3 Royale node as it would be after the rebuild: every input, once. The four layout pages draw from this.
// N.row(key), N.loras(), N.pins(), N.arms(), N.fold(title, [parts], groupId), N.sec(title), N.wires(), N.group(id)
(function () {
  const MODELS = ["h3_ref2va_fp8.safetensors", "h3_fl2va_fp8.safetensors", "community_merge_v3.safetensors"];
  const LORAS = ["h3_turbo_v2.safetensors", "film_grain.safetensors", "detailer.safetensors", "handheld_camera.safetensors"];
  const ASPECTS = ["16:9 (Widescreen)", "9:16 (Vertical)", "4:3 (Standard)", "3:4 (Portrait Standard)", "1:1 (Square)", "21:9 (Cinema)"];

  const D = {
    name: { t: "text", lab: "name", def: "", ph: "how this run is listed on the page", isNew: 1 },
    model: { t: "combo", lab: "model", opts: MODELS, def: MODELS[0] },
    family: { t: "combo", lab: "model kind", opts: ["auto (from the file)", "reference", "first / last frame"], def: "auto (from the file)", isNew: 1 },
    prompt: { t: "area", lab: "prompt", rows: 5, def: "<Subject 1> is the woman in <Picture 1>. She makes tea in a small round kitchen. {a: Locked-off tripod shot.}", hint: "{a: words} is a slot an arm can fill" },
    aspect: { t: "combo", lab: "aspect_ratio", opts: ASPECTS, def: ASPECTS[0] },
    mp: { t: "num", lab: "megapixels", def: 0.4, step: 0.1 },
    seconds: { t: "num", lab: "seconds", def: 5, step: 0.1 },
    seed: { t: "num", lab: "seed", def: 4120403, step: 1 },
    steps: { t: "num", lab: "steps", def: 8, step: 1 },
    sampler: { t: "combo", lab: "sampler", opts: ["er_sde", "euler", "seeds_2", "dpmpp_2m"], def: "er_sde" },
    scheduler: { t: "combo", lab: "scheduler", opts: ["beta", "simple", "normal"], def: "beta" },
    shift: { t: "num", lab: "shift", def: 6, step: 0.5 },
    audio_shift: { t: "num", lab: "audio_shift", def: 3, step: 0.5 },
    eta: { t: "num", lab: "eta", def: 1, step: 0.05, isNew: 1 },
    s_noise: { t: "num", lab: "s_noise", def: 1, step: 0.05, isNew: 1 },
    attention: { t: "combo", lab: "attention", opts: ["default", "comfy kitchen"], def: "default" },
    sparse: { t: "combo", lab: "sparse attention", opts: ["off", "on"], def: "off", isNew: 1 },
    ref_image_size: { t: "combo", lab: "picture size", opts: ["max", "match"], def: "max" },
    refmod_pictures: { t: "combo", lab: "refmod_pictures", opts: ["every 4th", "all"], def: "every 4th" },
    pin_hold: { t: "num", lab: "how hard a pin holds (picture)", def: 0.999, step: 0.001, isNew: 1 },
    pin_hold_audio: { t: "num", lab: "how hard a pin holds (sound)", def: 1, step: 0.01, isNew: 1 },
    audio: { t: "combo", lab: "audio", opts: ["generate", "copy (the sound is kept, the picture fits it)", "reference (a voice to imitate)", "from the source video", "silent"], def: "generate", isNew: 1 },
    source: { t: "combo", lab: "source video", opts: ["not used", "regenerate the masked area", "continue from its last frames"], def: "not used", isNew: 1 },
    source_frames: { t: "combo", lab: "frames carried over", opts: ["5", "22", "39", "56"], def: "22", isNew: 1 },
    upscale: { t: "bool", lab: "upscale_pass", def: false },
    upscaler: { t: "combo", lab: "upscaler", opts: ["3D", "2D", "tiled (big sizes)"], def: "3D", isNew: 1 },
    upscale_mp: { t: "num", lab: "upscale_megapixels", def: 1.5, step: 0.1 },
    upscale_steps: { t: "num", lab: "upscale_steps", def: 2, step: 1 },
    upscale_denoise: { t: "num", lab: "upscale_denoise", def: 0.4, step: 0.05 },
    frame_labels: { t: "bool", lab: "frame_labels", def: false },
    seeds_per_arm: { t: "num", lab: "seeds_per_arm", def: 1, step: 1 },
    mode: { t: "combo", lab: "mode", opts: ["run", "plan only", "places only"], def: "run" },
    storyboard: { t: "area", lab: "storyboard", rows: 6, def: "", ph: ">  a shot      ~  a bridge\n> 5s\nShe walks down the pier.\n~ 3s\nShe slows and looks at the water.", hint: "empty = one shot from the prompt" },
    shots: { t: "num", lab: "shots", def: 1, step: 1 },
    bridge_seconds: { t: "num", lab: "bridge_seconds", def: 3, step: 0.25 },
    bridge_hold: { t: "combo", lab: "bridge_hold", opts: ["5 frames", "22 frames"], def: "5 frames" },
    keystone: { t: "bool", lab: "keystone", def: false },
    same_seed: { t: "bool", lab: "same_seed", def: false },
    place: { t: "bool", lab: "place (H3 draws it)", def: false },
    place_prompt: { t: "area", lab: "place_prompt", rows: 3, def: "", ph: "the room, the light, where the camera sits. No people are visible." },
    place_seed: { t: "num", lab: "place_seed", def: -1, step: 1 },
  };

  const S = {};
  for (const k in D) S[k] = D[k].def;
  S.loras = [{ file: LORAS[0], on: true, strength: 1, open: false, picture: 1, sound: 1, words: 1, blocks: "all" }, { file: LORAS[1], on: false, strength: 0.6, open: false, picture: 1, sound: 0, words: 1, blocks: "all" }];
  S.pins = [];
  S.arms = [{ setting: "shift", vals: "9 | 12" }, { setting: "lora 2", vals: "on" }];
  S.cross = false; S.armsView = "table";

  const GROUPS = {
    sampling: { title: "Sampling", keys: ["steps", "sampler", "scheduler", "shift", "audio_shift", "eta", "s_noise", "attention", "sparse"],
      sum: () => `${S.steps} steps, ${S.sampler}, ${S.scheduler}, shift ${S.shift}` },
    size: { title: "Size and length", keys: ["aspect", "mp", "seconds"], sum: () => `${S.aspect.split(" ")[0]}, ${S.mp} MP, ${S.seconds}s` },
    pins: { title: "Pins: lock a frame", keys: ["@pins", "pin_hold", "pin_hold_audio"], isNew: 1,
      sum: () => S.pins.length ? S.pins.map((p) => `${p.what} at ${p.where === "frame" ? "frame " + p.n : p.where}`).join(", ") : "none" },
    refs: { title: "Reference pictures", keys: ["ref_image_size", "refmod_pictures"], sum: () => `${S.ref_image_size}, RefMod pictures ${S.refmod_pictures}` },
    audio: { title: "Audio", keys: ["audio"], isNew: 1, sum: () => S.audio.split(" (")[0] },
    source: { title: "Source video", keys: ["source", "source_frames"], isNew: 1, sum: () => S.source },
    upscale: { title: "Upscale", keys: ["upscale", "upscaler", "upscale_mp", "upscale_steps", "upscale_denoise"], sum: () => S.upscale ? `${S.upscaler}, ${S.upscale_mp} MP, ${S.upscale_steps} steps @ ${S.upscale_denoise}` : "off" },
    long: { title: "Storyboard and bridges", keys: ["storyboard", "shots", "bridge_seconds", "bridge_hold", "keystone", "same_seed"],
      sum: () => S.storyboard.trim() ? `${(S.storyboard.match(/^[>~]/gm) || []).length} pieces, hold ${S.bridge_hold.split(" ")[0]}${S.keystone ? ", keystone" : ""}` : S.shots > 1 ? `${S.shots} shots` : "one shot" },
    place: { title: "The place", keys: ["place", "place_prompt", "place_seed"], sum: () => S.place ? "H3 draws it" + (S.place_seed >= 0 ? `, seed ${S.place_seed}` : "") : "off" },
    review: { title: "For review", keys: ["frame_labels"], sum: () => S.frame_labels ? "frame labels on" : "frame labels off" },
  };

  const el = (tag, cls, html) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; };
  const dot = (d) => d && d.isNew ? '<span class="newdot" title="new in the rebuild"></span>' : "";
  const watchers = [];
  function refresh() { watchers.forEach((f) => f()); }
  const changedKey = (k) => k[0] === "@" ? S[k.slice(1)].length > 0 : String(S[k]) !== String(D[k].def);
  const changedGroup = (id) => GROUPS[id].keys.some(changedKey);

  function row(key) {
    const d = D[key];
    if (d.t === "area") {
      const a = el("div", "area", `<div class="lab">${dot(d)}${d.lab}${d.hint ? `<span class="hint">${d.hint}</span>` : ""}</div>`);
      const ta = el("textarea"); ta.rows = d.rows; ta.value = S[key]; ta.placeholder = d.ph || ""; ta.spellcheck = false;
      ta.oninput = () => { S[key] = ta.value; refresh(); }; a.appendChild(ta); return a;
    }
    const r = el("div", "row", `<span class="lab">${dot(d)}${d.lab}</span><span class="val"></span>`), v = r.querySelector(".val");
    if (d.t === "bool") { const t = el("span", "tog" + (S[key] ? " on" : "")); t.onclick = () => { S[key] = !S[key]; t.classList.toggle("on", S[key]); refresh(); }; v.appendChild(t); }
    else if (d.t === "combo") { const s = el("select"); s.innerHTML = d.opts.map((o) => `<option${o === S[key] ? " selected" : ""}>${o}</option>`).join(""); s.onchange = () => { S[key] = s.value; refresh(); }; v.appendChild(s); }
    else { const i = el("input"); i.type = d.t === "num" ? "number" : "text"; if (d.step) i.step = d.step; i.value = S[key]; i.placeholder = d.ph || ""; i.oninput = () => { S[key] = d.t === "num" ? +i.value : i.value; refresh(); };
      if (d.t === "num") { const nudge = (dir) => { const st = d.step || 1, n = Math.round((+i.value + dir * st) / st) * st; i.value = +n.toFixed(4); i.oninput(); };
        const a = el("span", "step", "&#9664;"), b = el("span", "step", "&#9654;"); a.onclick = () => nudge(-1); b.onclick = () => nudge(1); v.append(a, i, b); }
      else v.appendChild(i); }
    watchers.push(() => r.classList.toggle("changed", changedKey(key)));
    return r;
  }

  function loras() {
    const box = el("div", "list");
    const draw = () => {
      box.innerHTML = `<div class="cap">LoRAs<span class="count">${S.loras.filter((l) => l.on).length} on of ${S.loras.length}</span></div>`;
      S.loras.forEach((l, i) => {
        const li = el("div", "li");
        const t = el("span", "tog" + (l.on ? " on" : "")); t.title = "off = in the list but not used by the baseline; an arm can turn it on"; t.onclick = () => { l.on = !l.on; draw(); refresh(); };
        const n = el("span", null, String(i + 1)); n.style.cssText = "color:#777;width:10px";
        const f = el("select", "file"); f.innerHTML = LORAS.map((o) => `<option${o === l.file ? " selected" : ""}>${o}</option>`).join(""); f.onchange = () => { l.file = f.value; };
        const s = el("input", "n"); s.type = "number"; s.step = 0.05; s.value = l.strength; s.title = "strength"; s.oninput = () => { l.strength = +s.value; };
        const m = el("span", "more", l.open ? "&#9662;" : "&#9656;"); m.title = "picture / sound / words, and which blocks"; m.onclick = () => { l.open = !l.open; draw(); };
        const x = el("span", "x", "&times;"); x.title = "remove"; x.onclick = () => { S.loras.splice(i, 1); draw(); refresh(); };
        li.append(n, t, f, s, m, x); box.appendChild(li);
        if (l.open) {
          const sub = el("div", "sub", `<span class="newdot"></span>picture <input type="number" step="0.05" value="${l.picture}"> sound <input type="number" step="0.05" value="${l.sound}"> words <input type="number" step="0.05" value="${l.words}"> blocks <input type="text" value="${l.blocks}" style="width:64px" title="all, or a range like 0-24">`);
          const ins = sub.querySelectorAll("input"); ["picture", "sound", "words", "blocks"].forEach((k, j) => ins[j].oninput = () => { l[k] = ins[j].value; });
          box.appendChild(sub);
        }
      });
      const add = el("span", "add", "+ add a LoRA"); add.onclick = () => { S.loras.push({ file: LORAS[S.loras.length % LORAS.length], on: false, strength: 1, open: false, picture: 1, sound: 1, words: 1, blocks: "all" }); draw(); refresh(); };
      box.appendChild(add);
    };
    draw(); return box;
  }

  function pins() {
    const box = el("div", "list");
    // one picture per frame: a spot another pin already has can't be picked, and two pins typed onto one frame number are flagged
    const spot = (p) => p.where === "frame" ? "frame " + p.n : p.where;
    const takenBy = (where, me) => S.pins.find((q) => q !== me && q.where === where && where !== "frame");
    const draw = () => {
      const clash = S.pins.filter((p) => S.pins.some((q) => q !== p && spot(q) === spot(p)));
      box.innerHTML = `<div class="cap"><span class="newdot"></span>Pins<span class="count">${S.pins.length ? S.pins.length + " locked" : "nothing locked"}</span></div>`;
      S.pins.forEach((p, i) => {
        const li = el("div", "li");
        const w = el("select"); w.innerHTML = ["picture 1", "picture 2", "picture 3", "the source video", "ref_video"].map((o) => `<option${o === p.what ? " selected" : ""}>${o}</option>`).join(""); w.onchange = () => { p.what = w.value; refresh(); };
        const at = el("span", null, "at"); at.style.color = "#777";
        const wh = el("select"); wh.innerHTML = ["first frame", "last frame", "frame"].map((o) => { const t = takenBy(o, p); return `<option value="${o}"${o === p.where ? " selected" : ""}${t ? " disabled" : ""}>${o}${t ? " (" + t.what + " is there)" : ""}</option>`; }).join("");
        wh.onchange = () => { p.where = wh.value; draw(); refresh(); };
        li.append(w, at, wh);
        if (p.where === "frame") { const n = el("input", "n"); n.type = "number"; n.value = p.n; n.title = "frame number; negative counts from the end"; n.onchange = () => { p.n = +n.value; draw(); refresh(); }; li.appendChild(n); }
        const sp = el("span"); sp.style.flex = "1"; const x = el("span", "x", "&times;"); x.onclick = () => { S.pins.splice(i, 1); draw(); refresh(); };
        li.append(sp, x); box.appendChild(li);
        if (clash.includes(p)) { li.style.outline = "1px solid #ef6b6b"; li.style.borderRadius = "5px"; const m = el("div", "sub", `two pins on ${spot(p)}: a frame holds one picture. Move one, or the run won't start.`); m.style.color = "#ef6b6b"; m.style.paddingLeft = "4px"; box.appendChild(m); }
      });
      const free = ["first frame", "last frame"].find((o) => !takenBy(o, null));
      const add = el("span", "add", "+ lock a frame"); add.onclick = () => { let n = 48; while (S.pins.some((q) => q.where === "frame" && q.n === n)) n += 24;
        S.pins.push({ what: "picture " + Math.min(3, S.pins.length + 1), where: free || "frame", n }); draw(); refresh(); };
      box.appendChild(add);
    };
    draw(); return box;
  }

  const SETTINGS = ["steps", "shift", "audio shift", "sampler", "scheduler", "eta", "model", "lora 1", "lora 1 strength", "lora 2", "lora 2 strength", "lora 2 sound", "mp", "aspect", "seconds", "hold", "keystone", "upscale", "upscale mp", "audio", "pin hold", "encoder", "slot a", "swap words", "whole prompt", "control"];
  const armCount = () => { const n = S.arms.filter((a) => a.setting === "control" || a.vals.trim()).map((a) => a.setting === "control" ? 1 : a.vals.split("|").length); return !n.length ? 0 : S.cross ? n.reduce((x, y) => x * y, 1) : n.reduce((x, y) => x + y, 0); };
  const armLine = (a) => a.setting === "control" ? "control" : a.setting === "slot a" ? `a = ${a.vals}` : a.setting === "swap words" ? `swap: ${a.vals}` : a.setting === "whole prompt" ? `prompt = ${a.vals}` : `${a.setting} = ${a.vals}`;
  const armsText = () => S.cross ? "cross: " + S.arms.map(armLine).join("; ") : S.arms.map(armLine).join("\n");
  function arms() {
    const box = el("div", "list");
    const draw = () => {
      const n = armCount(), takes = (n + 1) * S.seeds_per_arm;
      box.innerHTML = `<div class="cap">Arms<span class="seg"><span data-v="table" class="${S.armsView === "table" ? "on" : ""}"><i class="newdot"></i>table</span><span data-v="text" class="${S.armsView === "text" ? "on" : ""}">text</span></span>` +
        `<span class="count">baseline + ${n} = ${n + 1} arms x ${S.seeds_per_arm} seed${S.seeds_per_arm > 1 ? "s" : ""} = ${takes} takes</span></div>`;
      box.querySelectorAll(".seg span").forEach((s) => s.onclick = () => { S.armsView = s.dataset.v; draw(); });
      if (S.armsView === "text") {
        const ta = el("textarea"); ta.rows = Math.max(4, S.arms.length + 1); ta.value = armsText(); ta.spellcheck = false;
        ta.style.cssText = "width:100%;background:#2c2c2c;border:0;border-radius:6px;color:#ddd;font:12px/1.35 Consolas,monospace;padding:6px 8px;outline:0;resize:vertical";
        ta.title = "the same arms as typed lines; the table and the text are two views of one list"; box.appendChild(ta); return;
      }
      box.appendChild(el("div", "head", `<span style="width:150px">setting</span><span>values, one arm each, split with |</span>`));
      S.arms.forEach((a, i) => {
        const li = el("div", "li");
        const s = el("select"); s.style.width = "150px"; s.innerHTML = SETTINGS.map((o) => `<option${o === a.setting ? " selected" : ""}>${o}</option>`).join(""); s.onchange = () => { a.setting = s.value; draw(); };
        const v = el("input", "vals"); v.type = "text"; v.value = a.vals; v.disabled = a.setting === "control";
        v.title = "one arm per value"; v.placeholder = a.setting === "swap words" ? "tripod shot -> handheld | drone shot" : a.setting === "whole prompt" ? "a second full prompt" : a.setting === "control" ? "the baseline again, cache off" : "6 | 9 | 12";
        v.oninput = () => { a.vals = v.value; const c = box.querySelector(".count"), n2 = armCount(); c.textContent = `baseline + ${n2} = ${n2 + 1} arms x ${S.seeds_per_arm} seed${S.seeds_per_arm > 1 ? "s" : ""} = ${(n2 + 1) * S.seeds_per_arm} takes`; };
        const x = el("span", "x", "&times;"); x.onclick = () => { S.arms.splice(i, 1); draw(); };
        li.append(s, v, x); box.appendChild(li);
      });
      const add = el("span", "add", "+ add an arm"); add.onclick = () => { S.arms.push({ setting: "steps", vals: "" }); draw(); };
      const cr = el("label", null, ` <input type="checkbox" ${S.cross ? "checked" : ""}> every combination (cross)`); cr.style.cssText = "margin-left:14px;color:#9a9a9a;cursor:pointer";
      cr.querySelector("input").onchange = (e) => { S.cross = e.target.checked; draw(); };
      const foot = el("div"); foot.append(add, cr); box.appendChild(foot);
    };
    watchers.push(draw); draw(); return box;
  }

  const part = (k) => k === "@pins" ? pins() : k === "@loras" ? loras() : k === "@arms" ? arms() : typeof k === "string" ? row(k) : k;
  function fold(title, parts, groupId, open) {
    const g = GROUPS[groupId] || {};
    const d = el("details", "fold"); d.open = !!open;
    d.appendChild(el("summary", null, `<span class="nm">${g.isNew ? '<span class="newdot"></span>' : ""}${title}</span><span class="sum"></span>`));
    const inn = el("div", "in"); parts.forEach((p) => inn.appendChild(part(p))); d.appendChild(inn);
    if (groupId) watchers.push(() => { d.querySelector(".sum").textContent = g.sum(); d.classList.toggle("changed", changedGroup(groupId)); });
    return d;
  }
  const group = (id, open) => fold(GROUPS[id].title, GROUPS[id].keys, id, open);
  const flat = (id) => { const f = el("div", "grp"); f.appendChild(sec(GROUPS[id].title, GROUPS[id].isNew)); GROUPS[id].keys.forEach((k) => f.appendChild(part(k))); return f; };
  function sec(title, isNew) { return el("div", "sec", (isNew ? '<span class="newdot"></span>' : "") + title); }

  const WIRES = { clip: ["clip"], vae: ["vae"], audio_vae: ["audio_vae"], picture_1: ["picture_1", "--wire-img"], picture_2: ["picture_2", "--wire-img"], pictures: ["picture_3 ... 9", "--wire-img"],
    ref_video: ["ref_video", "--wire-vid"], ref_audio: ["ref_audio", "--wire-aud"], mods: ["mods (RefMod stack)", "--wire-mod"], source_video: ["source_video", "--wire-vid", 1], source_mask: ["source_mask", "--wire-misc", 1] };
  function wires(ins, outs) {
    const w = el("div", "wires"), i = el("div", "in"), o = el("div", "out");
    (ins || Object.keys(WIRES)).forEach((k) => { const d = WIRES[k] || [k]; const s = el("span", "wire", (d[2] ? '<span class="newdot"></span>' : "") + d[0]); if (d[1]) s.style.setProperty("--c", `var(${d[1]})`); i.appendChild(s); });
    (outs || ["report", "folder"]).forEach((k) => o.appendChild(el("span", "wire", k)));
    w.append(i, o); return w;
  }
  function node(title, tag, cls) { const n = el("div", "node" + (cls ? " " + cls : ""), `<div class="title">${title}<span class="tag">${tag || ""}</span></div><div class="body"></div>`); n.add = (...p) => { p.forEach((x) => n.querySelector(".body").appendChild(part(x))); return n; }; return n; }

  window.N = { S, D, GROUPS, el, row, loras, pins, arms, fold, group, flat, sec, wires, node, part, refresh, changedGroup,
    top(title, bet) {
      const t = el("div", null, `<a href="../index.html">&larr; all mock-ups</a><b>${title}</b><span class="bet">${bet}</span><span class="legend"><i></i>new in the rebuild<i class="ch"></i>changed from its default</span>`);
      t.id = "top"; document.body.prepend(t);
    } };
})();
