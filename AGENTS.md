# For agents: driving H3 Royale

This file is for an AI agent (or a script) working with this pack on someone's ComfyUI. It covers how to queue a
Royale run through Comfy's API, how to read what came out, and what the results page's server offers. For what a
person types, read `ROYALE_CHEATSHEET.md` (every setting an arm line can change) and `STORYBOARD_GUIDE.md` (the
storyboard box: takes made of several shots), one item per row; this file does not repeat them. The three files together
are the whole reference; the README is an overview for people.

`<comfy>` below is the address of the Comfy you are driving, for example `http://127.0.0.1:8188`.

## What the pack is
- **H3 Royale** (`H3RollingRoyale`): renders one scene several ways on the same seeds. The node's own settings are the
  baseline (arm 0); each line of its `arms` text is one more arm that says only what differs. Every take is written to a
  run folder, and a results page compares them.
- **H3 Royale Words** (`H3RoyaleWords`): the prompt and the storyboard, wired into the Royale.
- **H3 Timeline** (`H3RollingTimeline`): RETIRED (12-07-2026). The node is still registered and still runs, but it is not
  maintained, its starter workflow (`workflows/H3_Rolling_Timeline.json`) is out of date, and nothing is documented for
  it. There is one workflow, the Royale: a long scene or storyboard is a Royale take. Do not present this node as a
  current tool, name its settings in docs, or point anyone to it.
- `H3RollingRef2VA` / `H3RollingSource`: an older video-to-video pair. Not covered here.

## Before you render anything
- One GPU, one job at a time. `GET <comfy>/queue` and look at `queue_running` and `queue_pending` before you queue;
  the machine's owner may be rendering.
- **Plan first.** `"mode": "plan only"` runs the whole check (every arm, every tag, the words shot 1 is sent, a time
  estimate) and renders nothing. A run that would be refused is refused here, with the reason in plain words.
- An arm that asks for something an optional pack provides (the upscale pass, a LoRA's picture / sound / words numbers)
  is refused before rendering if that pack is missing, with the pack named.
- Renders cost the owner time and electricity. Short clips and few arms while you are finding out whether something
  works; the cache makes it cheap to add arms to a run later (queue again with the extra line).

## Queueing a run
`POST <comfy>/prompt` with an ordinary Comfy API graph. A minimal one:

```json
{
  "prompt": {
    "3":  {"class_type": "CLIPLoader", "inputs": {"clip_name": "<H3 text encoder file>", "type": "minimax", "device": "default"}},
    "4":  {"class_type": "VAELoader",  "inputs": {"vae_name": "<H3 video VAE file>"}},
    "5":  {"class_type": "VAELoader",  "inputs": {"vae_name": "<H3 audio VAE file>"}},
    "10": {"class_type": "H3RoyaleWords", "inputs": {"words": {"prompt": "…", "storyboard": ""}}},
    "20": {"class_type": "LoadImage", "inputs": {"image": "subject.png"}},
    "50": {"class_type": "H3RollingRoyale", "inputs": {
      "clip": ["3", 0], "vae": ["4", 0], "audio_vae": ["5", 0],
      "prompt": ["10", 0], "storyboard": ["10", 1],
      "picture_1": ["20", 0],
      "settings": {
        "name": "steps sweep",
        "model": "<diffusion model file>",
        "loras": [{"file": "<lora file>", "on": true, "strength": 1}],
        "steps": 6, "megapixels": 0.4, "shot_seconds": 5,
        "seed": 1234, "seeds_per_arm": 2,
        "arms": "steps = 8 | 12\ncontrol",
        "mode": "plan only"
      }}}
  }
}
```

- **`settings`** is one object. Any key left out takes the node's default. The full list of keys, their defaults and
  their choices is in what Comfy says about the node: `GET <comfy>/api/object_info/H3RollingRoyale`, under
  `input.required.settings[1].panel` (`fields`, and `loras` for the LoRA files that are installed). Read it rather than
  guessing a key or a file name.
- The keys most runs touch: `name`, `model`, `model_kind`, `loras`, `seed`, `aspect_ratio`, `megapixels`,
  `shot_seconds`, `steps`, `sampler_name`, `scheduler`, `shift`, `audio_shift`, `upscale_pass`, `arms`,
  `seeds_per_arm`, `mode` (`run`, `plan only`, `places only`).
- **`loras`** is a list of rows: `{"file", "on", "strength", "picture", "sound", "words", "blocks"}`; only `file` is
  needed. A row with `"on": false` is in the list for an arm to switch on.
- **`arms`** is text, one arm per line, in the cheat sheet's grammar. A file name may be any unique part of the name.
- **Other inputs** on the Royale node, all optional wires: `picture_1` to `picture_9` (IMAGE), `ref_video` (IMAGE),
  `ref_audio`, `ref_audio_2` (AUDIO), `source_video` (IMAGE), `source_mask` (MASK), `control_video` (IMAGE), `mods` (a
  Fantastic H3 RefMod Stack). `prompt` and `storyboard` may also be plain strings.
- Take k of an arm renders on `seed + 1000 × k`.
- To let the page open the run in Comfy later, send the canvas with the job:
  `"extra_data": {"extra_pnginfo": {"workflow": <the UI workflow>}}`. Without it the run still works.

## Reading the answer
- The Royale is an output node. When the job finishes, `GET <comfy>/history/<prompt_id>` has its report at
  `outputs["<the Royale's node id>"].text[0]`: the plan, and for a real run the lines
  `page: /h3royale?run=<run id> …` and `folder: <path>`. The run id is a timestamp, `YYYYmmdd_HHMMSS`.
- A refusal comes back as a failed job: `status.status_str == "error"`, with the reason in the `execution_error`
  message. The reasons are written to be read by the person, so pass them on as they are.
- While it renders, the run already exists: `GET <comfy>/h3royale/runs` lists it with status `running`.

## A run on disk
`<Comfy output>/h3_royale/<run id>/`

```
royale.json          everything about the run (below); rewritten after every take
job.json             the job as it was queued
canvas.json          the workflow as it was queued, if one was sent
armNN_seedK.mp4      one file per take (x264 + aac), and armNN_seedK.proxy.mp4, a small copy for the grid
picture_<slot>.jpg   small copies of the pictures the run was handed
place_<seed>.png     a place the model drew, if the place switch was on
ratings.json         thumbs, scores and notes made on the page
page.json            the run's name and note as edited on the page
control.json         what the page asked of the run while it rendered
```

`royale.json`, the parts worth reading:
```
status               running | done | stopped | failed
name, started, finished, seed, fps, mode
prompt, storyboard, arms_box, plan        empty when words are not kept (see Privacy)
arms[]               n (0 = baseline), label, diff[] (what differs, in words), control, settings{…}, takes[]
arms[].takes[]       seed, status (waiting | rendering | done | failed | stopped), file, seconds, frames, width, height,
                     rendered / cached (how many pieces were rendered and how many came from the cache), error
arms[].takes[].pieces[]    name, kind (shot | bridge), start, frames, and sent{words, pictures[], …}: what that piece
                           was handed
origin               set when the run was started from another run's take or place
```
Compare arms by `arms[].diff` and `arms[].settings`, not by parsing `label`.

## The results page's server
The page is `<comfy>/h3royale` (`?run=<run id>` opens one run). It is plain HTTP on the Comfy port, with no login, and
everything it does goes through these routes, which you may call yourself:

```
GET  /h3royale/runs                       every run, newest first: id, name, status, arms, seeds, takes, done, failed, mode
GET  /h3royale/search?q=<words>           runs whose name, words, arm labels or notes hold the words
GET  /h3royale/run/<id>/royale.json       the manifest as the page gets it (ETag / If-None-Match work)
GET  /h3royale/run/<id>/<file>            a take's mp4 (byte ranges work; ?dl=1 downloads), its .jpg still, ratings.json
GET  /h3royale/run/<id>/frame/<take file>/<n>    frame n of a take as a small jpg
POST /h3royale/run/<id>/meta              {"name": "…", "notes": "…"}
POST /h3royale/run/<id>/rate              {"key": "<arm>-<take>", "patch": {"up": {"overall": 1}, "score": 7, "note": "…"}}
POST /h3royale/run/<id>/control           {"stop_after": true}   end the run when the take that is rendering finishes
                                          {"order": ["2-0", "1-1"]}   which waiting takes render next
POST /h3royale/run/<id>/queue             {"what": "continue"}   queue the rest of a stopped run (a new run; finished work comes from the cache)
                                          {"what": "upscale", "arm": 1, "take": 0}   that take again with the upscale pass
                                          {"what": "place", "seed": 78}   start a places-only run in the place drawn on that seed
                                          {"what": "places"}   four more candidate places
POST /h3royale/run/<id>/export            several takes side by side as one mp4
POST /h3royale/run/<id>/delete            removes the run folder (refused while it renders)
GET  /h3royale/status                     {"keep_words", "cache": {"files", "bytes"}}
POST /h3royale/cache/clear                empties the caches
GET  /h3royale/where                      {"root", "sep"}: the folder the runs are in, on the Comfy machine
```
- A take is addressed as `<arm n>-<take index from 0>`, for example `2-0`.
- `ratings.json` is `{"<arm>-<take>": {"up": {"<thumb name>": 1 | -1}, "score": 0-10 or null, "note": "…"}, "_": {…}}`.
  `"_"` holds the page's own settings for the run (the thumb names, whether the 0-10 score is on).
- Stopping a run now is Comfy's own `POST <comfy>/interrupt`. It stops whatever Comfy is rendering.
- `<comfy>/?h3royale_open=<run id>` opens Comfy's page with that run as a new unsaved workflow;
  add `&arm=<n>&take=<k>` to open one take as the baseline of a new workflow. Nothing is saved or queued by either.

## Rolling: a take made of several pieces
A single render is one shot. A take can also be several pieces, and everything above still applies to it: arms,
seeds, the run folder, the page.

- **Layout.** A take goes shot, bridge, shot, bridge, shot. Each shot is rendered by itself from the pictures and its
  own words. Each bridge is rendered afterwards between two finished shots: it holds the last frames of the shot
  before it and the first frames of the shot after it, and draws what happens between. Nothing is rendered from a
  bridge.
- **Two ways to ask for it.** With an empty storyboard, `"shots": N` in `settings` sends the prompt to N shots with a
  bridge between each pair. With a storyboard (the `storyboard` string of `H3RoyaleWords`), each `>` starts a shot and
  each `~` starts a bridge, and the text up to the next marker is that piece's words. They are put where `{beat}` is in
  the prompt, or on the end of the prompt if it has no `{beat}`.
- **Per-piece settings** are bare lowercase words right after the marker: a length (`7s`, `158f`), `image N` /
  `-image N` (start / stop handing over `picture_N`, from this piece on), `take N`, `seed N`, `solo`, `hold 5` /
  `hold 22` on a bridge, `keystone on` / `keystone off` on a shot, and pins (`pin image 3 first`, `pin source first`,
  `pin audio frame 48`). Optional `image N: …` descriptions above the first piece let the node write each piece's
  subject and retention lines from the pictures that piece has. `STORYBOARD_GUIDE.md` lists every one;
  `storyboard.py`'s docstring is the grammar itself; `STORYBOARD_EXAMPLE.md` and `examples/` are a full worked scene.
- **Lengths.** H3 makes lengths of 17k + 5 frames at 24 fps (22, 39, 56 …). Every length that is asked for snaps to the
  nearest. `shot_seconds` and `bridge_seconds` are the defaults for pieces that don't give one.
- **Joins.** `bridge_hold`: `"5 frames"` or `"22 frames"` of each neighbour held by a bridge; 22 also redraws the last
  17 frames of the shot before it, which carries pace through the join. `lead_in` (on by default): every shot after the
  first renders 17 extra frames at its start that are never shown, and the bridge lands after them. `bridge_method`:
  `mask` (the shots' own frames are held; plain cuts) or `keyframe` (the shots are guides; crossfades).
  `bridge_color` eases a bridge's colours onto its two shots.
- **Tags per piece.** `<Picture N>` typed by socket number is rewritten, per piece, to the number H3 knows that
  picture by in that piece; nothing else in the words is changed. What each piece was actually sent is in
  `royale.json` under `arms[].takes[].pieces[].sent`, and a plan-only run prints shot 1's exact words.
- **Holding a place across shots.** `keystone` locks shot 1's first frame into the hidden start of every later shot.
  `{still}` / `{still N}` in the prompt hands a frame from the middle of shot 1 to every later piece. The `place`
  switch has the model draw the place once, before any take, as one more picture.
- **Seeds.** Pieces of a take count up from the take's seed unless `same_seed` is on. `take N` on a storyboard line is
  that piece's seed + 7919 × (N − 1).
- **The cache is per piece.** A shot is found again when its own inputs are the same; a bridge when its inputs and its
  two shots are. Changing one line of a storyboard and queueing again renders that piece and the bridges touching it.
- `H3RollingTimeline` is this engine as a node of its own. Retired, see above: use the Royale.

## Caches, and why a rerun is cheap
Rendered pieces are cached by everything that went into them. Queueing the same run again, or the same run with one
more arm, renders only what is new; a take whose pieces are all cached is not rendered again. The `control`
arm is the baseline with the cache off, and should come out as the same file as the baseline: if it does not, something
in the run changed a take it should not have.

The caches and the one config file live in Comfy's user folder, outside the pack:
```
<Comfy user folder>/h3_royale.json        keep_words, cache_dir, cache_gb, mask_cache_gb, places_keep_days
<Comfy user folder>/h3_royale_cache/      pieces, places, masks, transcripts
<Comfy user folder>/h3_royale_templates.json     settings templates saved from the node
```

## Privacy
`keep_words: false` in `h3_royale.json` means nothing typed is written down or served: the prompt, storyboard, arms
text, slot words, who a structure lock tracks, the copies of the pictures. Runs made while it was on are served
without them too. Then `royale.json` has `"words": false`, slot values read `(words 1)`, `(words 2)`, and nothing can be
queued from a run's saved job. Do not work around it: if the words are not there, the owner chose that.

## Working on the code
- `rolling_royale.py`, `rolling_timeline.py`, `storyboard.py`, `royale_fields.py`, `royale_config.py`, `royale_jobs.py`
  are reloaded on every run. `royale_page/` is read on every request. `web/` needs a browser reload. `__init__.py`,
  `royale_server.py` and `royale_proxy.py` need a Comfy restart.
- `royale_fields.py` is the one list of the node's settings: the panel, the defaults and the API all come from it.
- After changing the node's inputs, `python workflows/make.py <comfy>` writes the shipped workflow again from what
  Comfy says about the node.
- `ROYALE_CHEATSHEET.md` and `STORYBOARD_GUIDE.md` are shown inside Comfy by the two How To boxes, read from disk each
  time. Keep them to what a person types; a list item that opens with `code` is drawn as a two-column row.
