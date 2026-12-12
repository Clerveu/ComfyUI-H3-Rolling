# For agents: driving this pack

This file is for an AI agent (or a script) working with this pack on someone's ComfyUI. It has two parts that can be
read separately:

- **Part 1, the Royale**: queue a run through Comfy's API, read what came out, and use the results page's server.
- **Part 2, long scenes**: a take made of several shots and bridges, from a storyboard. It is queued the same way as
  Part 1; this part covers only what is different.

What a person types is in the sheets, one item per row, and is not repeated here: `ROYALE_CHEATSHEET.md` (every
setting an arm line can change) and `STORYBOARD_GUIDE.md` (the storyboard). The pages under `docs/` explain the same
things for people.

Installing the pack and proving it works is in `AGENTSinstall.md`; this file assumes that is done.

`<comfy>` below is the address of the Comfy you are driving, for example `http://127.0.0.1:8188`.

## What the pack is
- **H3 Royale** (`H3RollingRoyale`): renders one scene several ways on the same seeds. The node's own settings are the
  baseline (arm 0); each line of its `arms` text is one more arm that says only what differs. Every take is written to a
  run folder, and a results page compares them. A take is one shot, or a storyboard of many (Part 2).
- **H3 Royale Words** (`H3RoyaleWords`): the prompt and the storyboard, wired into the Royale.
- **H3 Royale How To** and **H3 Storyboard How To** (`H3RoyaleHowTo`, `H3StoryboardHowTo`): show the two sheets on the
  canvas. They do nothing when a job runs and can be left out of an API graph.

## Before you render anything
- One GPU, one job at a time. `GET <comfy>/queue` and look at `queue_running` and `queue_pending` before you queue;
  the machine's owner may be rendering.
- **Plan first.** `"mode": "plan only"` runs the whole check (every arm, every tag, the words shot 1 is sent, a time
  estimate) and renders nothing. A run that would be refused is refused here, with the reason in plain words.
- An arm that asks for something an optional pack provides (the upscale pass, a LoRA's picture / sound / words numbers)
  is refused before rendering if that pack is missing, with the pack named. A run is also refused if ffmpeg is not on
  the machine's PATH: every take is written with it.
- Renders cost the owner time and electricity. Short clips and few arms while you are finding out whether something
  works; the cache makes it cheap to add arms to a run later (queue again with the extra line).

---

# Part 1: the Royale

## Queueing a run
`POST <comfy>/prompt` with an ordinary Comfy API graph. A minimal one:

```json
{
  "prompt": {
    "10": {"class_type": "H3RoyaleWords", "inputs": {"words": {"prompt": "…", "storyboard": ""}}},
    "20": {"class_type": "MiniMaxH3MediaLoader", "inputs": {"media_state":
           "[{\"kind\": \"picture\", \"file\": \"subject.png\", \"name\": \"subject.png\"}]"}},
    "50": {"class_type": "H3RollingRoyale", "inputs": {
      "prompt": ["10", 0], "storyboard": ["10", 1],
      "references": ["20", 0],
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

- **`settings`** is one object. Any key left out takes the node's default; a key the node doesn't have is refused. The
  full list of keys, their defaults and their choices is in what Comfy says about the node:
  `GET <comfy>/api/object_info/H3RollingRoyale`, under `input.required.settings[1].panel` (`fields`, and `loras` for
  the LoRA files that are installed). Read it rather than guessing a key or a file name.
- The keys most runs touch: `name`, `model`, `model_kind`, `loras`, `seed`, `aspect_ratio`, `megapixels`,
  `shot_seconds`, `steps`, `sampler_name`, `scheduler`, `shift`, `audio_shift`, `upscale_pass`, `volume` (`off`,
  `level`, `match`: the saved file's loudness only, nothing rendered changes), `arms`, `seeds_per_arm`, `mode` (`run`,
  `plan only`, `places only`).
- **`loras`** is a list of rows: `{"file", "on", "strength", "picture", "sound", "words", "blocks"}`; only `file` is
  needed. A row with `"on": false` is in the list for an arm to switch on.
- **`arms`** is text, one arm per line, in the cheat sheet's grammar. A file name may be any unique part of the name.
  An arm that comes out the same as the baseline or an earlier arm is left out, and the plan says so.
- **Slots.** `{a: some words}` in the prompt or storyboard is a spot an arm can fill (`a = other words`).
- **The node's inputs** are four wires and its settings: `prompt` and `storyboard` (strings, from `H3RoyaleWords`
  or given as plain strings), `references` (H3_REFS, the Fantastic pack's media loader) and `mods` (a Fantastic H3
  RefMod Stack). Everything else is in `settings`. Nothing else is wired.
- **Model files** are settings: `"model"`, `"encoder"`, `"video_vae"`, `"audio_vae"`. The last three default to
  `"auto"`: H3's own file in `models/text_encoders` and `models/vae` (with several, the nvfp4 encoder, the int8 video
  VAE). The node loads them; an arm line swaps one (`encoder = h3_int8`, `video vae = fp16`, `audio vae = fp32`). The
  plan names the three it will use.
- **Pictures, videos and sounds** all come from the media loader (`MiniMaxH3MediaLoader` wired into `references`):
  any number of each.
  - As a job node: `{"class_type": "MiniMaxH3MediaLoader", "inputs": {"media_state": "<JSON text>"}}`, the JSON a
    list of `{"kind": "picture" | "video" | "audio", "file": "<name in Comfy's input folder>", "name": "…",
    "has_audio": true, "audio_mode": "paired" | "standalone" | "off", "enabled": true}` (`audio_mode` and `has_audio`
    matter on a video: paired = its soundtrack goes with it, standalone = its sound is a sound on its own). The
    loader's own options (`trim`, `crop`, `mirror`, `rotate`, `resize`) ride along in the same entries.
  - Each video and sound is handed to H3 **whole**, as its own Reference to Video node takes it (`ref_video_N`, the
    paired `ref_video_audio_N`, `ref_audio_N`), and the prompt says what it is for. Each piece is handed at most 9
    pictures, 3 videos and 3 sounds on their own; the storyboard says which (Part 2). With nothing said every piece
    gets everything, and a piece over the limit is refused before rendering.
  - **Numbers.** `<Picture N>`, `<Video N>`, `<Audio N>` are typed as the loader numbers them: pictures, videos and
    sounds each from 1 in the loader's order; for sounds, the soundtracks of paired videos first (in the videos'
    order), then the sounds on their own. A picked reference video is the next `<Video>`, a picked video's own sound
    the next `<Audio>`, RefMods after those. For each piece every tag is rewritten to what H3 calls that thing among
    what the piece is handed; the plan lists the loader's numbering and the pieces' `sent.words` show the result.
  - **A sound pinned or copied** (storyboard, Part 2): `pin audio N frame F` anchors the loader's sound N from frame
    F of a shot (Comfy's Add Guide; H3 still makes the sound). `copy audio N` on a shot's line writes the recording
    into that shot's audio latent from the shot's first frame and locks it; on a line of its own above the first
    piece, it runs along the whole take, each piece holding its stretch.
  - **An edit** is the clip the loader has marked for editing (`"edit": true` and `"mask": "<mask file> [input]"` on
    the video's entry, as its mask window writes them; also `mask_grow`, `mask_feather`, `mask_invert`, `keep_audio`,
    `mask_hide`). It is the take's source video with `source = edit`, read a stretch at a time, each piece with its
    stretch of the mask. `mask_crop` (crop to mask) and `mask_ref_strength` below 1 are refused with a message.
  - **The structure lock's control video** is a loader video: `"lock": "video 3"` (then any of `strength 0.8`,
    `start 0.1`, `end 0.7`). That video is left out of the references unless the storyboard names it.
  - The loader is the Fantastic pack's, untouched on disk: `royale_loader.py` wraps its `load` and its check when
    Comfy runs, and `web/h3_royale_loader.js` lifts the panel's limits for a loader wired into a Royale node.
    `GET /h3royale/loader` answers `{"ok", "why", "version", "checked", "told"}`: whether that took, the pack's
    version, the last version it was checked with, and the words a user is shown when it didn't. When it didn't, the
    loader is at 9 / 3 / 3 and a job that needs more is refused with those words.
- **Videos picked on the box.** `ref_file` and `source_file` in `settings`:
  `{"file": "<a video in Comfy's input folder>", "start": 0, "end": 0}` (seconds; end 0 = to its end). `ref_file` is
  a long video re-made piece by piece: each piece is handed its own stretch as a reference video. `source_file` is a
  video the take carries on from or whose frames are pinned. Each piece reads only its own stretch, so a long video
  doesn't fill the RAM. Each has its own sound setting: `"audio"` for the reference video's (`source`, the default:
  with the video; `copy`: the take's sound; `reference`; `generate`: not used) and `"audio_2"` for the source
  video's (`source` or `off`).
- **Jobs from before 12-12-2026** wired a text encoder, two VAEs, pictures, videos, sounds, a mask and a control
  video into sockets the node no longer shows (`clip`, `vae`, `audio_vae`, `picture_1` … `picture_9`, `ref_video`,
  `ref_audio`, `ref_audio_2`, `source_video`, `source_mask`, `control_video`). A job that still names them is run as
  it was wired, so a run from then can be continued, upscaled and opened. New jobs don't use them.
- Take k of an arm (k from 0) renders on `seed + 1000 × k`.
- The node runs on every queue; Comfy never answers it from its own node cache. What is already rendered comes back
  from the pack's caches.
- To let the page open the run in Comfy later, send the canvas with the job:
  `"extra_data": {"extra_pnginfo": {"workflow": <the UI workflow>}}`. Without it the run still works.

## Reading the answer
- The Royale is an output node. When the job finishes, `GET <comfy>/history/<prompt_id>` has its report at
  `outputs["<the Royale's node id>"].text[0]`: the plan, and for a real run one line per take, then
  `page: /h3royale?run=<run id> …` and `folder: <path>`. The run id is a timestamp, `YYYYmmdd_HHMMSS`.
- A refusal comes back as a failed job: `status.status_str == "error"`, with the reason in the `execution_error`
  message. The reasons are written to be read by the person, so pass them on as they are.
- **A take that fails does not fail the job.** The run goes on to the next take and the job ends normally. Read each
  take's `status` and `error` in `royale.json`; do not take a finished job to mean every take rendered.
- While it renders, the run already exists: `GET <comfy>/h3royale/runs` lists it with status `running`.

## A run on disk
`<runs folder>/<run id>/`. The runs folder is `<Comfy output>/h3_royale` unless `runs_dir` in the config says
otherwise; `GET /h3royale/where` gives it.

```
royale.json          everything about the run (below); rewritten after every take
job.json             the job as it was queued
canvas.json          the workflow as it was queued, if one was sent
armNN_seedK.mp4      one file per take (x264 + aac); armNN_seedK.proxy.mp4, a small copy for the grid;
                     armNN_seedK.jpg, its middle frame
picture_<slot>.jpg   small copies of the pictures the run was handed (any number of them)
lock_preview_N.mp4   the structure lock's tracking preview, if a lock was drawn
place_<seed>.png     a place the model drew (Part 2); place2_<seed>.png … for a second place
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
                     rendered / upscaled / cached (how many pieces were rendered, upscaled from a cached first stage,
                     or came whole from the cache), error
arms[].takes[].pieces[]    name, kind (shot | bridge), start, frames, and sent{words, pictures[], …}: what that piece
                           was handed
order                the arms in the order they render
origin               set when the run was started from another run's take or place
```
Compare arms by `arms[].diff` and `arms[].settings`, not by parsing `label`. Read through the server
(`/h3royale/run/<id>/royale.json`) the manifest also has `words` (false when words are not kept) and `paused`.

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
                                          {"prefs": {…}}   merged into the run's "_" (below)
POST /h3royale/run/<id>/control           {"stop_after": true}   end the run when the take that is rendering finishes
                                          {"order": ["2-0", "1-1"]}   which waiting takes render next
POST /h3royale/run/<id>/queue             {"what": "continue"}   queue the rest of a stopped run (a new run; finished work comes from the cache)
                                          {"what": "upscale", "arm": 1, "take": 0}   a new run of two rows: that take, and that take with the upscale pass
                                          {"what": "place", "seed": 78}   from a places-only run: queue the full run in the place drawn on that seed
                                          {"what": "places"}   from a places-only run: four more candidate places, as a new run
POST /h3royale/run/<id>/export            {"takes": ["0-0", "1-0"], "labels": [<png data per take>], "w", "h", "label_h",
                                          "cols" or "pos": [[col, row], …], "canvas": [w, h] or null, "sound": true}:
                                          those takes (12 at most) laid out as one mp4; answers {"file"}
POST /h3royale/run/<id>/delete            removes the run folder (refused while it renders)
GET  /h3royale/status                     {"keep_words", "cache": {"files", "bytes"}}
GET  /h3royale/loader                     {"ok", "why", "version", "checked", "told"}: can the media loader hand over more
                                          than 9 pictures, 3 videos and 3 sounds
POST /h3royale/cache/clear                empties the caches
GET  /h3royale/where                      {"root", "sep"}: the folder the runs are in, on the Comfy machine
GET  /h3royale/settings                   {"settings", "defaults", "cache_path", "runs_path"}: the config file (below)
POST /h3royale/settings                   {<config key>: value, …}: only known keys are written; a bad value is
                                          refused with the reason
GET  /h3royale/run/<id>/open              what Comfy's page needs to open the run (?arm=<n>&take=<k>: one take) as
                                          a new workflow: its canvas, its settings as queued, what a take lays over them
GET  /h3royale/howto                      the cheat sheet as it is on disk; ?sheet=storyboard for the storyboard guide
```
- A take is addressed as `<arm n>-<take index from 0>`, for example `2-0`.
- `ratings.json` is `{"<arm>-<take>": {"up": {"<thumb name>": 1 | -1}, "score": 0-10 or null, "note": "…"}, "_": {…}}`.
  `"_"` holds the page's own settings for the run (the thumb names, a bracket's ranking; the 0-10 score is always on).
- Stopping a run now is Comfy's own `POST <comfy>/interrupt`. It stops whatever Comfy is rendering.
- Everything under `queue` needs the run's saved job and is refused for a run whose words were not kept.
- `<comfy>/?h3royale_open=<run id>` opens Comfy's page with that run as a new unsaved workflow;
  add `&arm=<n>&take=<k>` to open one take as the baseline of a new workflow. Nothing is saved or queued by either.

## Caches, and why a rerun is cheap
Rendered pieces are cached by everything that went into them. Queueing the same run again, or the same run with one
more arm, renders only what is new; a take whose pieces are all cached is not rendered again. The `control` arm is the
baseline rendered again with the cache off: it shows how far two identical renders are apart on this setup.

The caches and the one config file live in Comfy's user folder, outside the pack:
```
<Comfy user folder>/h3_royale.json        keep_words, cache_dir, cache_gb, mask_cache_gb, places_keep_days,
                                          runs_dir, default_thumbs, blind_new
<Comfy user folder>/h3_royale_cache/      pieces, places, masks (cache_dir moves it)
<Comfy user folder>/h3_royale_templates.json     settings templates saved from the node
```
A size of 0 (`cache_gb`, `mask_cache_gb`, `places_keep_days`) turns that cache off. `runs_dir` is where new runs are
made; runs already in the output folder stay listed. `default_thumbs` (up to four names, comma-separated) and
`blind_new` are how the results page opens a new run. The page's Settings panel writes these through
`POST /h3royale/settings`.

## Privacy
`keep_words: false` in `h3_royale.json` means nothing typed is written down or served: the prompt, storyboard, arms
text, slot words, who a structure lock tracks, the copies of the pictures. Runs made while it was on are served
without them too. Then `royale.json` has `"words": false`, slot values read `(words 1)`, `(words 2)`, and nothing can be
queued from a run's saved job. Do not work around it: if the words are not there, the owner chose that.

---

# Part 2: long scenes

A single render is one shot. A take can also be several pieces joined into one continuous video. It is queued, read,
cached and reviewed exactly as in Part 1; this part is what is added.

## Layout
- A take goes shot, bridge, shot, bridge, shot; a shot straight after a shot is a hard cut (picture and sound). Each shot is rendered by itself from the pictures and its own words.
  Each bridge is rendered once both of its shots exist: it holds the last frames of the shot before it and frames of
  the shot after it, and draws what happens between. Nothing is rendered from a bridge.
- Pieces render in this order: shot 1, shot 2, bridge 1, shot 3, bridge 2 …
- A bridge sits between two shots, and the list starts and ends on a shot; anything else is refused with the piece named.
  Two shots in a row are a hard cut, and the plan's row for the second says so.

## Asking for it
- **No storyboard.** `"shots": N` in `settings` sends the prompt to N shots with a bridge between each pair.
  `"shots": 0` (the default) makes as many as it takes to fill the reference video (with none, under an edit, the
  source video) at `shot_seconds` each, the last shot made shorter or longer to fit. The take is never longer than
  the video; the plan says how many shots and any frames left out. With no video it is one shot. `"aspect_ratio": "Same as the video"`
  gives the take that video's shape at `megapixels`.
- **A storyboard** (the `storyboard` string of `H3RoyaleWords`). Each `>` starts a shot and each `~` starts a bridge;
  the text up to the next marker is that piece's words. They are put where `{beat}` is in the prompt, or on the end of
  the prompt if it has no `{beat}`.
- **Per-piece settings** are bare lowercase words right after the marker: a length (`7s`, `158f`), `image N` /
  `-image N` (start / stop handing over `picture_N`, from this piece on), `video N` / `-video N` and `audio N` /
  `-audio N` (the same for the media loader's videos and sounds, by its numbers; a video brings its paired
  soundtrack, and `-audio N` on a paired soundtrack drops only the sound), `take N`, `seed N`, `solo`, `hold 5` /
  `hold 22` and `hold start` / `hold end` (hold one shot only, a hard cut on the other side) on a bridge, `keystone on` / `keystone off` on a shot after the first, and on a shot, pins
  (`pin image 3 first`, `pin source first`, `pin audio 4 frame 48`) and `copy audio 4`. Optional `image N: …` descriptions above the first
  piece let the node write each piece's subject and retention lines from the pictures that piece has; `video N: …`
  and `audio N: …` do the same for the loader's videos and sounds (`<Video>` / `<Audio>` stand for the tag; a
  retention line is written only from a `keep:` typed under one). `start: image 1, video 1, audio 2` says what the
  first piece has; left off, everything loaded.
- **A storyboard as data** (a JSON list of pieces): a piece's `media` may name `picture_N`, `video`, `audio`,
  `audio_2`, and for the loader's `clip_N` (video N), `track_N` (video N's paired soundtrack, only with `clip_N`)
  and `sound_N` (the Nth sound on its own). Left out or `"all"`: everything.
  `STORYBOARD_GUIDE.md` lists every one; `storyboard.py`'s docstring is the grammar itself; `STORYBOARD_EXAMPLE.md` and
  `examples/` are a full worked scene.

## Lengths
H3 makes lengths of 17k + 5 frames at 24 fps (22, 39, 56 …). A length in seconds snaps to the nearest; a length in
frames rounds up to the next. `shot_seconds` and `bridge_seconds` are the defaults for pieces that don't give one. A
piece too short for the frames its bridges hold is refused with the piece named.

## Joins
These are keys in `settings`. Each can also be an arm line, to compare two ways of joining on the same seeds.
```
bridge_hold     "5 frames" | "22 frames"   how much of each neighbour a bridge holds; 22 also redraws the last 17
                                           frames of the shot before it                    arm: hold = 5 | 22
lead_in         true                       every shot after the first renders 17 extra frames at its start that
                                           are never shown; the bridge lands after them    arm: lead in = on | off
bridge_method   "mask" | "keyframe"        mask: the shots' own frames are held, plain cuts; keyframe: the shots
                                           are guides, 5-frame crossfades                  arm: bridge method = …
bridge_color    true                       a bridge's colours are eased onto its two shots  arm: bridge colour = on | off
```

## What each piece is sent
- `<Picture N>` typed by socket number is rewritten, per piece, to the number H3 knows that picture by in that piece.
  `<Video N>` and `<Audio N>` likewise, from the media loader's numbers (Part 1, "Pictures, videos and sounds").
- Slots are filled, `{place}` becomes its picture's tag, and `image N:` descriptions add their lines.
- Any line with `{still}` in it is left out of shot 1's words (the still doesn't exist yet).
- What each piece was actually sent is in `royale.json` under `arms[].takes[].pieces[].sent` (`words`, `pictures`,
  `loader_videos` and `loader_sounds` by the loader's numbers, `video`, `sounds`), and a plan-only run prints
  shot 1's exact words. A tag for a picture a piece isn't handed is left as typed and named in the plan.

## Holding a place across shots
Each shot is drawn fresh and has not seen the others, so a place that only exists in words is drawn again each time.
- A picture of the place, in the media loader and named in the prompt.
- `{still}` in the words: the middle frame of shot 1 is handed, as one more picture, to every later piece whose words
  say `{still}`.
  `{still N}`: `picture_N` stands in for it in shot 1 and is not handed over after that.
- `keystone` (`settings`, or `keystone on` / `off` on one shot's line): shot 1's first frame is locked into the hidden
  start of every later shot. It needs `lead_in` on to stay hidden.
- **A place the model draws.** `"place": true` with `place_prompt` (and `place_seed`, `more_places`): before any take,
  the place is drawn from those words alone and handed to every piece of every arm as one more picture, under
  the picture number after the last picture (a place is drawn with every loaded picture, so a run with a
  place has nine pictures at most). `{place}`, `{place 2}` … in the words are its tag. `"mode": "places only"` draws four candidates
  on `place_seed` and the next three seeds and stops; they are in `royale.json` under `places[]`
  (`seed`, `file`). Then `POST /h3royale/run/<id>/queue {"what": "place", "seed": <one of them>}` queues the full run
  in that place, and `{"what": "places"}` draws four more.

## Seeds
Shot N renders on the take's seed + N − 1. A bridge renders on the take's seed + 50000 + M − 1, where shot M is the
shot before it, so turning a bridge into a hard cut (or back) leaves every other piece on its seed. `same_seed` on
puts every piece on the take's seed. `take N` on a storyboard line is that piece's seed + 7919 × (N − 1); `seed N` is
that exact seed.

## The cache is per piece
- A shot is found again when its own inputs are the same; a bridge when its inputs and its two shots are. Changing one
  line of a storyboard and queueing again renders that piece and the bridges touching it.
- With `{still}` or the keystone in use, every later piece depends on shot 1: changing shot 1 renders them all again.
- `solo` on a line renders only that piece (a bridge brings its two shots). A solo piece is rendered without the
  still, and without the keystone unless shot 1 is part of it; apart from that it renders what the full run would,
  so the full run finds it in the cache.

---

# Working on the code
- `rolling_royale.py`, `rolling_timeline.py`, `rolling_core.py`, `rolling_refmods.py`, `storyboard.py`,
  `royale_fields.py`, `royale_config.py`, `royale_jobs.py` are reloaded on every run. `royale_page/` is read on every
  request. `web/` needs a browser reload. `__init__.py`, `royale_server.py` and `royale_proxy.py` need a Comfy restart.
- `royale_fields.py` is the one list of the node's settings: the panel, the defaults and the API all come from it.
- After changing the node's inputs, `python workflows/make.py <comfy>` writes the shipped workflow again from what
  Comfy says about the node.
