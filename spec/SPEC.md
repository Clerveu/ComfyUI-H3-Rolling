# H3 Royale v2: the spec

What every later window builds against. The reference mock-ups are beside this file: `node/a_dense.html` (the node) and `page/4_modes.html` (the results page); open `index.html`. Where this file and a mock-up disagree, this file wins and the mock-up gets fixed.

## 0. Status
Signed 12-04-2026. Sections 1, 2, 3 and 5 were decided with the person who uses it; sections 4 and 6 are plumbing.

**v2 starts clean.** No compatibility with anything before it: no translator for old jobs or workflows, no old manifests on the new page, no old cache keys kept valid. Code that would run for a week and never again is not written. The piece and mask caches are emptied when v2 lands. Old run folders stay on disk untouched and are simply not listed.

## 1. The node

**Layout: A, everything showing.** No folds, no tabs. Things stay where they are: a layout is read as shapes before it is read as labels.
```
two fixed columns         each section has a side and stays on it; a column only gets longer
left: "Every render"      name, model, model kind, LoRAs, seed / Size and length / Sampling / Upscale / Reference pictures / For review
right                     What to compare (arms, seeds_per_arm, mode) / Pins / Audio / Source video (with the structure lock) / Long scenes / The place
order rule                what every render uses comes first; what authors this one clip comes after
arrows                    the node's own chevrons and steppers, never the browser's
```
**The Words node.** The prompt and the storyboard are not boxes on the main node. They live in a second node, "H3 Royale Words", with two outputs wired into the main node's `prompt` and `storyboard` inputs.
```
resize                    the node's corner grows both boxes, wider and taller
the bar between them      drags to give one box more of the height
placement                 in the shipped workflow it sits where nothing is under it
main node                 prompt and storyboard are text inputs that take a wire; any node that outputs text works
saved jobs                job.json keeps the text itself, so Load into workflow / Upscale / Royale from a take don't depend on the Words node being there
place_prompt              stays a small box on the main node
```
**Arms.** The box opens on the table (one row per arm: setting from a dropdown, values typed, live count of arms and takes). A switch shows the same list as text. The choice saves with the workflow.

**LoRA rows.** Any number of rows. A row is on/off, file, strength. Picture / sound / words / blocks are behind the arrow at the row's end, sound included.

**Pins.** A row reads `picture N` at `first frame | last frame | frame N`. A row can also be a clip of the source video (`source`, from its frame, how many frames, at a frame) or a wired sound (`audio` / `audio 2`, from a frame on).
```
one picture per frame     a spot another pin holds is greyed out in the other rows' dropdowns and names who has it
new row                   gets the next free spot: first frame, last frame, then a free frame number
two rows typed onto one frame number     both rows red, one line saying why; the run does not start
the same picture at several frames       allowed; the node sorts pins by frame
```
**The Timeline node stays**, as a second node for a long video inside someone's own graph (it hands out frames and audio). Same engine. Its inputs are generated from the same list as the Royale node's, minus arms, so the two can't drift. Nobody should have to work around it.

## 2. The results page

**Layout: 4, two full windows.** A run has two views and each gets the whole window; never both at once.
```
the grid                  default. Fills everything right of the run list. Cells sized to fit; a size slider overrides
play                      every take on screen plays in sync. No cap on how many (optimise if it is ever a problem)
stills                    every finished take shows a still until it plays or is hovered
pick                      click = A, second click = B
a cell's rating card      one fixed size with the same contents at every cell size (all thumbs, 0-10, note). Hangs below its cell, never on the cell's picture, which stays clickable. Shows while the mouse is on the cell or the card, or its note box has focus. Never sticks
no size-dependent UI      a control never appears or disappears because of how wide something is
compare                   Enter with one or two picked, or double-click one. The players take the entire browser window
```
**Nothing is ever drawn over the video.** Captions sit in a strip above each picture; the position hint is in the top bar; the map and the info panel dock beside the picture and shrink it while open. A menu may cover the picture only while it is open and closes on any click elsewhere.

**The rating row is the workflow.** Under the picture, for the side that moves, left to right in the order the work happens:
```
[prev]  [up] [down]   thumbs (+ / -)   0-10   note ...............   [ next ]
                                                                     to arm 3 . seed 1
next                      the biggest button in the row, straight after the note. Walks the run in reading order and stops at the end ("end of the run")
Enter in the note         saves the note and does what next does
the side that stays       its own row above, dimmer, no prev / next, a "step this side instead" button
hotkeys                   may exist; nothing depends on one and none is advertised beyond a button's tooltip
```
**The map** opens as a dock under the picture: the run as stills, A and B marked; click one to send it to the side that moves.

**The run list** is a column on the left, open when the page loads, foldable. Rows: a still, the name (first words when unnamed), a readable date, arms x seeds, status. It updates by itself; a new run is marked and announced, never switched to. Search on `/` or by clicking the box: name, the whole prompt and storyboard, date words, arm labels, notes. Rename in place. Delete with a confirm.

**Carried over from today's page, each with a home in the mock-up:** the whole-run progress bar and per-take piece strip, places strip and the places-only run, origin link, Load into workflow, Upscale, Royale from this take, Download, Copy path, Copy ratings, named thumbs (up to four), the 0-10 row, notes, speed, frame step, join jump, volume, the scrub bar with shots / bridges / held frames, same-seed stepping, side by side / flip in place, the words-not-kept run.

**The grid is arranged by any two settings.** Two dropdowns, across and down, with a swap between them: arms, seeds, or any setting that differs in the run. A cell holds every take with that pair of values, side by side when there are several; a combination the run lacks is a dashed empty cell. The default is arms and seeds, flipped when there are more seeds than arms. For a run that is a full cross of two settings the page offers to arrange it that way; it never does it by itself. Compare-view stepping and the map follow the arrangement. Remembered per run.

## 3. Arm grammar v2

The rule: **an arm setting is called what its widget is called, with spaces for underscores.** Anything else that works is in the "also" column and in the cheat sheet. Anything not listed stops working.

**Lines** (unchanged)
```
steps = 8                                one arm
steps = 8; bridge hold = 22              one arm, two changes
steps = 6 | 10 | 16                      three arms
cross: steps = 6 | 10; mp = 0.5 | 0.8    every combination
control                                  the baseline again, cache off
# a note
```

**Names**
```
setting                  also            gone
model
model kind                                                       NEW   reference | image      (also as values: ref2va, fl2va)
steps
sampler                                  sampler name
scheduler
shift                                    video shift
audio shift
eta                                                              NEW   the sampler's own, where it has one
s noise                                                          NEW   the same
attention                                attention backend
sparse attention                                                 NEW   off | on | sol-attn 1.3 | sla 10 | vsa 10, then start / end / sink / dense / extra / min
megapixels               mp
aspect ratio             aspect
size                                     resolution
seconds                  shot seconds    shot
bridge seconds                           bridge
bridge hold              hold
upscale pass             upscale
upscaler                                                         NEW   3d | 2d | tiled
upscale megapixels       upscale mp
upscale steps
upscale denoise
picture size             pictures        ref image size
refmod pictures                          refmod stack pictures, stack pictures
refmod N / refmod N look / refmod N voice
encoder                                  text encoder
keystone
same seed
seeds
audio                                                            NEW   generate | copy | reference | source      (silent still works: generate, sound off)
audio 2                                                          NEW   off | copy | reference | source: what the second sound (ref_audio_2) is for. One copy and one source at most between the two
sound                                                            NEW   on | off: whether the file gets sound. Changes no piece
pin hold                                                         NEW   0 to 1: how clean H3 is shown pinned AND reference pictures (0.999)
pin hold sound                                                   NEW   0 to 1: the same for pinned and reference sounds (1)
lock                                                             NEW   off | on, then strength / start / end, and for a drawn lock track / grow / people
a ... z                                                          a slot's words
```

**LoRAs** (rows of any number in place of four slots)
```
lora 2 = on                    row 2 at its own strength
lora 2 = off
lora 2 = 0.6                   on, at 0.6
lora 2 = 0                     off  (CHANGED: was "loaded at strength 0"; the same picture, without the load)
lora grain = 0.6               by any unique part of the file name                                   NEW
lora 2 strength = 0.2 | 0.5
lora 2 file = detailer
lora 2 picture = 0.5           how much reaches the picture                                          NEW
lora 2 sound = 0               how much reaches the sound       also: lora 2 audio
lora 2 words = 0.5             how much reaches the text side                                        NEW
lora 2 blocks = 0-24           which of the 50 blocks; all = every block                             NEW
loras sound = 0                every row                        also: lora audio, lora sound         gone: loras audio
```

**The dials** (built in 3e; each is nothing said at its default: no new piece, no new cache name, and an arm that only says a default is left out as the baseline)
```
eta, s noise              on er_sde through Comfy's ER-SDE sampler node (eta 1, s noise 1 are its own; eta 0 is a plain ODE).
                          On another sampler, handed to it by name; a sampler that has no such number is refused in the plan.
                          The Timeline node refuses them when a sampler is wired in (they belong on that node)
pin hold                  the conditioning value minimax_visual_cond_noise_aug. H3 keeps ONE number for every picture in the
                          conditioning, so it covers pins (Add Guide's and Image to Video's), a bridge held as keyframe guides,
                          and reference pictures and videos. Set once on every piece's conditioning as it goes to the sampler.
                          It does not touch what a mask holds: a bridge's shared frames, the keystone, an edit
pin hold sound            minimax_audio_cond_noise_aug: a pinned sound and reference sounds. A copied sound is held by a mask
upscaler = 3d             the pack's 3D latent upscaler, then the polish steps on the whole piece
upscaler = 2d             its 2D upscaler node (the rewritten one; megapixels mode), then the same polish
upscaler = tiled          the 3D upscaler, then the pack's Split Upscale does the polish steps in tiles (512 px, 73-frame
                          stretches, its two param nodes' defaults). It makes its own masks and keeps the sound it is given:
                          a single shot only, and not an edit (refused in the plan)
its model file            by name: 2d needs a file with 2d in it, 3d and tiled one with 3d (or at least not 2d). A file of the
                          other build loads without a word and gives noise, so it is refused
sparse attention          Comfy's Model Sparse Attention node on the model, its own defaults for whatever isn't said. Not
                          repeatable on one seed (the node's own doing); the plan says so
```

**A LoRA by side** (built in 3e)
```
lora N picture / sound / words     0 to 2; how much of that LoRA reaches the picture rows (video, pinned frames, reference
                          pictures), the sound rows, the text rows. The H3 Modality LoRA Loader pack's layout code says which rows are which
live                      a LoRA with any of the three off 1, in the baseline or any arm, is added live in the arms that say so, and only those (changed 12-05: every arm made a baseline differ from run to run)
                          that has it on: its attention and MLP layers (qkv_proj, out_proj, fc1, fc2 of the 50 blocks) stay out
                          of the weights, and each side's rows get strength x that side's number of it as it renders
why not patch and take back     on an int8 checkpoint Comfy re-quantizes a patched weight, and the patched layer is not the base
                          layer plus the LoRA (measured: the patch moved a layer's output by about 300 where the LoRA's own part
                          was about 2, not lined up). The sound number was done by taking the LoRA back off from 11-28 to 12-05
exact                     0 on every side is the model without the LoRA; 0.5 on every side is the LoRA live at half strength
the baseline              is live too, so it is not the take the same settings give in a run without the dial. The plan says so
stays whole               a LoRA's parts outside those layers (the token refiner, patch and output layers) are patched in as always
refused                   a LoKr file; sparse attention = vsa with a live LoRA (it hands the attention its rows in another order)
fc2                       Comfy runs a block's MLP as one fused step that never calls fc2's forward on a quantized weight; a live
                          LoRA sets Comfy's own comfy_force_forward on it. A take says so if a wrapped kind of layer never ran
lora N blocks             0-24, or 0-9,40-49, or all: only that LoRA's tensors in those blocks go on. What isn't in a block
                          (the token refiner) always goes on
fingerprint               cond_tag ["lora sides", every on-LoRA as (file, strength, sound, picture, words, blocks, live), "live 2"],
                          whenever one is live or cut by blocks
manifest                  settings.loras[]: audio (the sound number; `sound` once Phase 4's rows rename it), picture, words, blocks, live
a run from a take         carries the take's live LoRAs (extra_pnginfo.h3royale_base.lora_live), so its baseline is the same piece
```

**Words** (two new kinds beside slots)
```
a = handheld | (empty)                   a slot, as today
swap: tripod shot -> handheld | drone    the same prompt with one phrase replaced                    NEW
prompt = <a whole second prompt>         two full prompts as two arms (in the arm table: its own big box)   NEW
```

**Pins and source** (set on the node; an arm can switch them)
```
pin 1 = off                              leave pin 1 out for this arm                                NEW
pin 1 = last frame                       move it: first frame | last frame | frame 48                NEW
source = off                             this arm ignores the source video                           NEW
source = continue 5                      or any of what `source` takes, below                        NEW
```

**The model kind** (built in 3d: the setting `model_kind`)
```
model kind = reference    ref2va checkpoints. Every piece is built by Comfy's Reference to Video: the prompt points at pictures,
                          a video and sounds by tag; pins go on through Add Guide. What nothing said means
model kind = image        fl2va checkpoints: text to video and image to video. Every piece is built by Comfy's Image to Video
    first / last frame    a picture pinned on the very first or very last frame a piece renders goes in as that node's own
                          first_frame (stretched to the size) or last_frame (cropped to fit); the text encoder is shown both
    a later shot          renders its run-up before the frames that are shown, so its first shown frame is not the render's
                          first: a pin there goes on through Add Guide. Its last frame is the render's last
    every other pin       another frame, a clip of the source video, a sound: through Add Guide, as for reference
    no references         wired pictures that aren't pinned, the reference video, a sound that is a reference or that video's
                          own, RefMods and {still} are left out. The plan lists them
    a tag in the words    <Picture n>, <Video n> or <Audio n> is refused in the plan
    works as for reference    audio = copy, the source video (pins, continue, edit), bridges, the keystone, the upscale pass
not read off the model    the two families' checkpoints have the same weights by name and shape. When the model's file name
                          says fl2va and the kind is reference (or the other way round) the plan has a note; nothing is changed
an arm                    model kind = image | reference
fingerprint               an image piece carries the kind and which pins went in as first / last. Reference pieces keep their names
```

**The source video** (built in 3c: `source_video`, `source_mask`, and the setting `source`)
```
source = off              not used. Pins that name it are left out; a sound that belongs to it isn't used
source = pins             used only where a pin names it
source = continue [N]     the take carries on from it: its last N frames (22; or 5, 39, 56 ...) pinned from shot 1's first frame
source = edit             video to video; needs source_mask (white = made again). Then any of: grow 16, feather 8, invert, no paste
nothing said              edit when a mask is wired; else pins when a pin names it; else continue
a pin of it               {"what": "source", "start": 10, "frames": 22, "where": 48}; on a storyboard line: > pin source first
a pin of a sound          {"what": "audio", "where": 48} (or "audio 2"): that wired sound, from its start, from frame 48 on; line: > pin audio frame 48
an edit's size            the source video's shape at the node's pixel count, never enlarged; every piece is its own stretch of the source
an edit's length          no longer than the source video (refused in the plan, with the length that fits)
paste                     after decoding, everything outside the mask is the source's own frames again. On unless "no paste". Changes no piece
keystone                  left off in an edit (every shot is already held to the source)
```
**The structure lock** (built in 3f: `control_video`, and the setting `lock`)
```
what it is                Comfy's Apply MiniMax H3 Fun ControlNet: a model patch shown a control video (edges, a pose, depth).
                          The control video steers the take; the prompt and the references draw it
control_video             a socket: frames made anywhere. Wired = the lock is on at strength 1 unless lock = off
lock = on, none wired     the node draws the control video from the source video (the old Ref2VA node's lock): SAM3 tracks who is
                          being replaced, the rest of the frame becomes a Canny edge drawing, the tracked person's grown
                          silhouette is blanked out of it. Needs source_video; a reference video alone is refused
both                      a wired control video is the one used, and nothing is drawn. track / grow / people said with one
                          wired is refused in the plan
lock = ...                one setting with words, like source: off | on, then any of
    strength 0.8          the control net's own strength (0 to 10; 1; 0 is off)
    start 0.1, end 0.7    its own start_percent / end_percent. They are the control net's, so they live here and not with the dials
    track "woman in red"  a drawn lock: who SAM3 tracks (person)
    grow 40, people 2     a drawn lock: slack around them in source pixels; how many matches are kept
as JSON                   {"mode": "on", "strength": 0.8, "track": "woman in red"}
along the take            the control video runs along the timeline from frame 0, a later shot's run-up included, as an edit's
                          source does. Every piece is sampled on its own patched copy of the model with its own stretch.
                          Past the control video's end its last frame is held (a plan note)
its size                  Comfy's node fits the stretch to the latent it is asked about (resized, cropped about the centre),
                          so the upscale pass is steered by the same stretch at its own size
the preview               a drawn lock is drawn once per run for the arms that share it, before the first take, and in a
                          plan only run too. Its preview (tracked person in red | the drawing; flagged frames bordered) and
                          the tracking's check list go in the plan; copies are in the run folder, manifest `lock_previews`.
                          The Timeline node writes it to output/h3_rolling
works with                source = edit / continue / pins, model kind = image, the keystone, bridges, copy
refused                   upscaler = tiled under a lock (each tile would be shown the whole control video)
an arm                    lock = off | strength 0.5 | 1 | track "man" grow 80
fingerprint               per piece: ["control", the patch file, the id of the piece's own stretch of control frames, strength,
                          start, end]. A drawn control video is named by its frames, so track / grow / people are in it
manifest                  settings.lock (the words as said; "" when nothing was); lock_previews[] at the top
```

`audio = source` with a source video wired means that video's own soundtrack (with only a reference video wired it is that one's, as before). It goes where the source video goes: pinned with each clip of it, from the clip's first frame; held under an edit the way a copied sound is, without being an `<Audio n>`. It is never a reference, so it takes no tag.

**Which `<Audio n>` a sound is**
```
the reference video's own sound     first, always (Comfy labels it ahead of its video)
reference and copied sounds        next, ref_audio before ref_audio_2
RefMod voices                      last
a piece without one of them        its other tags are renumbered. A copied sound that has ended before a piece: its tag is left pointing at nothing
```

**Three that change what you type**
```
lora 2 = 0               now means off
take 2 (storyboard)      rolls on its own spacing (seed + 7919), so it no longer lands on the royale's seed 2
soundtrack               gone; it's  audio = generate | copy | reference | source,  audio 2 for the second sound,  and  sound = on | off
```

**Ranges**: a widget and its arm accept the same range. `lora N sound` is 0 to 2 in both.

**Word arms** follow `seeds_per_arm` like every other arm. The automatic 3 seeds is gone; the plan prints one line when a word arm runs on one seed: "one seed compares luck as much as words".

## 4. Manifest v2 (`royale.json`)

The page reads v2 manifests only.
```
v                2
name             "Shift sweep, kitchen"       from the node's name box; the page can rename
privacy          "everything" | "no words"
finished         epoch seconds, or null while running
lock_previews    ["lock_preview_1.mp4"]       only when a lock was drawn from the source video
notes            a line about the whole run, typed on the page
arms[].takes[]:
  still          "arm00_seed1.jpg"            made on the server when the take finishes
  proxy          "arm00_seed1.proxy.mp4"      said outright instead of guessed from the name
  pieces[]       + "sent": what this piece was sent (words, pictures, what was locked)   only when words are kept
settings:
  loras          [{file, on, strength, picture, sound, words, blocks, live}]   any length (the sound number's key is `audio` until Phase 4's rows)
  audio, audio_2, sound, eta, s_noise, sparse, upscaler, pin_hold, pin_hold_sound, pins[], source, lock, model_kind, encoder
  model_kind       "reference" | "image" (one name for the node's box, the arm and the manifest; this list said `family` before 3d)
  source           the setting as words ("continue 22", "edit grow 24"); "" when nothing was said
  pieces[].pins[]  {frame, picture} for a picture, {frame, source: [first frame in the source video, frames]} for a clip, {frame, sound: "ref_audio"} for a sound
  lab            whatever lab.json overrode, written down
```
Run list (`/h3royale/runs`): kept in an index the server updates when a run changes, not rebuilt from every manifest per call. Each row: `id, name, started, finished, status, arms, seeds, takes, done, failed, mode, still, what, notes`. `?q=` searches name, what, notes, arm labels and take notes. `?since=` returns only what changed, for the live list.

## 5. The privacy switch

What it is for: keeping every technical detail of a run without keeping a log of what was typed. One line in the config file. Two positions.
```
keep words = yes      everything as today
keep words = no       kept:  every setting, the videos, stills, timings, the run's name, ratings and notes, and the saved job WITH ITS WORDS BLANKED
                      not kept:  prompt, storyboard, the words in the arms box, place words, the plan text
                      slot arms are listed as  a = (words 1), a = (words 2)
                      the console prints arm numbers and settings, never text
```
With words off:
```
Load into workflow        works. Every setting comes back; the prompt and storyboard boxes come back empty
Upscale / Royale from a take     greyed out, with the reason: they would need the words to render again
"settings and prompt"     shows the settings; where the prompt would be it says words not kept
```
A job with blanked words is never queued as it is: the server refuses with plain words (an empty prompt would render nonsense).
Delete a run: a button on the page, with a confirm; removes the folder. Delete all runs: beside it, with a confirm that makes you type the number of runs.

## 6. The config file

`h3_royale.json` in Comfy's user folder. Made with defaults the first time.
```
keep_words        true
cache_dir         ""          empty = Comfy's user folder / h3_royale_cache  (not the temp folder: Comfy empties that at every start)
cache_gb          8           pieces; oldest out first
mask_cache_gb     4
places_keep_days  30
```
