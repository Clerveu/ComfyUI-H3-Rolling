# H3 Royale: one scene, rendered several ways

[Back to the front page](../README.md) · [Install](../README.md#install) · [The results page](results-page.md) · [Long scenes and storyboards](long-scenes.md) · [Cheat sheet](../ROYALE_CHEATSHEET.md)

> This page is about the box you set a comparison up on. Watching and rating what it made is on [the results page](results-page.md).

## What it's for

Two renders of one prompt differ for two reasons at once: what you changed, and the seed. Changing a setting and rendering again does not tell you which of the two you are looking at.

The Royale renders one scene several ways **on the same seeds**. You set the scene up once; that is the **baseline**. Then you list the other versions, one line each, and each line says only what is different. Every version (an **arm**) renders on the same seed or seeds, so two takes side by side differ only in the thing that line changed.

What you can do with it:

- **Compare any setting**: steps, sampler, shift, size, a LoRA on or off or at several strengths, one model against another, one text encoder against another.
- **Compare words**: mark a spot in the prompt and give each arm its own words for it.
- **Sweep a value** (`steps = 6 | 10 | 16`) or **cross two sweeps** to get every combination.
- **Run each arm on several seeds**, to see what is the setting and what is the roll.
- **See the plan before anything renders**: every arm, the number of takes, a time estimate, and the exact words shot 1 is sent.
- **Render anything H3 does** as the scene: a single clip, a continuation of a video, an edit of a video, with reference pictures, video and sound.
- **Make a long scene.** A take can be one shot or a storyboard of many, joined without the wear that chaining clips causes. That has its own page: [Long scenes and storyboards](long-scenes.md).
- **Keep the whole setup as a template** and load it into any workflow.

Some of what an arm can change takes extra boxes and careful wiring in a plain H3 workflow. Here each is one line, so it can be tried against the baseline like anything else:

- **A LoRA on only some of H3's 50 blocks** (`lora 2 blocks = 0-24 | 25-49`), to find which part of the model it does its work in.
- **A LoRA's picture, sound and words apart** (`lora 2 sound = 0`). A style LoRA can change the picture and leave every seed its own voice.
- **RefMods**: characters saved in the Fantastic H3 pack as a set of pictures and a voice. An arm sets one's look and voice separately (`refmod 1 look = 0.6 | 1.0`, `refmod 1 voice = 0`) or switches it off by name (`refmod anna = off`).
- **Pins**: a picture, a stretch of video or a sound held at a frame you choose, first, last or any in between, and how hard it holds.
- **Structure lock**: a control video steers the take while the prompt and pictures draw it. It is a video in the media loader (`lock = video 3`); with none named, the box can draw one from the source video and leave one tracked person free.
- **A source video**, carried on from its last frames, or edited under a mask.
- **The upscale pass**, on or off, and its size, steps and denoise.

Each take is saved as its own video, and the [results page](results-page.md) shows them in a grid as they finish.

## The boxes

- **H3 Royale**: the box with every setting in one panel. It loads the model, its LoRAs, its text encoder and its two VAEs itself, from the files picked on the panel, so an arm can swap any of them. Four wires go in: the prompt, the storyboard, the media loader and the RefMod stack.
- **H3 Royale Words**: two text areas, the prompt and the storyboard, wired into the Royale box. The storyboard is optional: empty, a take is one shot (or `shots` of them). Any box that outputs text can be wired there instead.
- **H3 Royale How To** and **H3 Storyboard How To**: boxes that show the two cheat sheets inside the workflow.

<img src="media/royale-box.png" alt="The H3 Royale box with its panel open: every setting for the render on the left, what to compare on the right" width="720">

The starter workflow is `workflows/H3_Rolling_Royale.json`. It loads its pictures, videos and sounds through the Fantastic H3 Prompt Builder pack's media loader, which has to be installed for that workflow; the loader's one wire, `references`, goes into the Royale box.

### Pictures, videos and sounds

Pictures, videos and sounds come from the media loader on one wire, `references`: everything switched on in the loader, any number of each, numbered as the loader shows them (`<Picture 1>`, `<Video 1>`, `<Audio 1>`). Videos and sounds are handed to H3 whole, the way its own box takes them, and the prompt says what each is for. H3 takes 9 pictures, 3 videos and 3 sounds at a time, so with more loaded the storyboard says which each shot gets. Wired into a Royale box, the loader always shows one free slot of each kind and grows as you fill it.

```
<Picture 3>  <Video 2>  <Audio 4>          typed as the loader numbers them; rewritten per shot to what H3 calls them there
paired / alone / off                       a video's switch in the loader: its soundtrack with it, as a sound of its own, or none
start: image 1, video 1, audio 2           in the storyboard: what the take starts with
image 12   -video 1   audio 4              on a shot's line: hand over / stop, from that shot on
```

What H3 does with a video or a sound is said in the prompt, in H3's own wording: `The target video is an edited version of <Video 1>`, `<Audio 2>: fully_copy`, `<Audio 3>: reference`. Nothing is fitted for you: a sound to be copied onto a shot should be as long as the shot.

Three more things come from the loader, said in the storyboard or the settings:

```
pin audio 4 frame 48      on a shot's line: sound 4 is anchored from that frame on; H3 is steered to it there
copy audio 4              on a shot's line: sound 4 is that shot's sound, the recording itself; above the first shot, the whole take's
lock = video 3            the loader's third video is the structure lock's control video, and not a reference
```

A clip marked for editing in the loader, with the mask drawn in its mask window, is the take's edit: each shot reads its own stretch of the clip and of the mask, so the clip can be any length.

Two videos are picked on the box itself, because they are read a stretch at a time: `reference video file`, a [long video re-made piece by piece](long-scenes.md), and `source video file`, a video the take carries on from. Each has `its sound` beside it.

The box has four sockets: `prompt`, `storyboard`, `references` and `mods`. The model, its text encoder and its two VAEs are picked on the panel. A workflow saved before 12-12-2026 still has the older sockets on its box, and they still work as they were wired.

The loader is the Fantastic pack's own, unchanged on disk; the Royale lifts its limits while Comfy runs. If an update of that pack changes how the loader works, it goes back to 9 pictures, 3 videos and 3 sounds, and a popup says what happened and how to get more back.


## The baseline and the arms

Whatever the box is set to is the baseline, arm 0. The **Arms** section lists the others. It can be typed as text or filled in as a table; the two are the same thing, and switching from one to the other carries over what is there.

<table><tr><td><img src="media/arms-table.png" alt="Two arms as table rows: steps 6 | 10 and mp 0.5 | 0.8"></td><td><img src="media/arms-text.png" alt="The same two arms as typed lines"></td></tr></table>

As text:

```
steps = 8                               one arm
steps = 8; shift = 6                    one arm, two changes
steps = 6 | 10 | 16                     three arms, one per value
cross: steps = 6 | 10; mp = 0.5 | 0.8   four arms, every combination
steps = 8; seeds = 3                    this arm on its own number of seeds
control                                 the baseline again with the cache off
# a note                                ignored
```

- Two sweeps on one line need `cross:` in front. Without it the line is refused.
- An arm that comes out the same as the baseline or as an earlier arm is left out, and the plan says so.
- `control` renders the baseline a second time from scratch, to show how far two identical renders are apart.

### Seeds

`seed` is the seed every arm uses. `seeds_per_arm` renders every arm on that many seeds: take 2 is seed + 1000, take 3 is seed + 2000. One arm can ask for its own number with `seeds = 3`.

### Words: slots

A slot is a marked spot in the prompt or storyboard that an arm can fill.

```
{a: handheld, slight sway}              in the prompt: a slot called a, holding the baseline's words
a = locked-off tripod | (empty)         in arms: other words for it, or none
```

Slots are single letters, `{a}` to `{z}`.

### What a line can change

Model and LoRAs. Any unique part of a file name works.

```
model = singularity
lora 2 = on | off
lora 2 = 0.6                            on, at 0.6; at 0 it is off
lora 1 strength = 0.2 | 0.5 | 0.8
lora 3 file = detailer                  another file in that row
lora grain = 0.6                        a row by part of its file name
lora 2 blocks = 0-24 | 25-49            which of H3's 50 blocks it goes onto
lora 2 picture = 0.5                    how much of it reaches the picture; also sound, words
loras sound = 0                         the sound number of every row at once
encoder = nvfp4 | h3_int8               the text encoder file
video vae = int8 | fp16                 the video VAE file; audio vae = fp32 the audio VAE
model kind = reference | image
```

Sampling.

```
steps = 6 | 10 | 16
sampler = euler | er_sde
scheduler = simple | beta
shift = 6 | 9 | 12
audio shift = 3 | 6
eta = 0 | 0.5 | 1
s noise = 0.8 | 1
attention = kitchen | default
sparse attention = off | sla 10 | sol-attn 1.3
```

Size and length.

```
mp = 0.5 | 0.8                          megapixels
aspect = 9:16 | video                   video: the reference video's own shape (else the source video's)
size = 1024x576                         an exact size, in place of mp and aspect
shot seconds = 5 | 10
bridge seconds = 3 | 5
```

Upscale.

```
upscale = on | off
upscale mp = 1.0 | 1.5
upscale steps = 2 | 4
upscale denoise = 0.3 | 0.5
upscaler = 3d | 2d | tiled
```

Long scenes (see [Long scenes and storyboards](long-scenes.md)).

```
hold = 5 | 22
keystone = on | off
same seed = on | off
lead in = on | off
bridge colour = on | off
bridge method = mask | keyframe
```

Pictures, pins, sound, source video, structure lock, RefMods.

```
pictures = match | max
pin 1 = off | on | first frame | last frame | frame 48
pin hold = 0.9 | 0.999
pin hold sound = 0.9 | 1
audio = source | copy | reference | generate    the reference video file's own sound
audio 2 = source | off                           the source video file's own sound
sound = on | off
volume = off | level | match
source = off | pins | continue 22 | edit
lock = off | on | video 3 | strength 0.6
refmod 1 look = 0.6 | 1.0
refmod 1 voice = 0
refmod anna = off
refmod pictures = every 4th | all
```

What each of these does, with an example for every one, is in the [cheat sheet](../ROYALE_CHEATSHEET.md).

## The panel

Every setting is on the box, in two columns.

```
Run and model         name, model, text encoder, video VAE, audio VAE, model kind
LoRAs                 the LoRA rows
Size and length       aspect_ratio, megapixels (or, with Custom Resolution, width x height), shot_seconds
Sampling              seed, steps, sampler, scheduler, shift, audio_shift, eta, s_noise, attention, sparse attention
Upscale               upscale_pass, upscaler, upscale model, megapixels, steps, denoise
Reference pictures    picture size, refmod_pictures
For review            frame_labels
What to compare       Arms, seeds_per_arm, mode
Pins: lock a frame    pin rows, how hard a pin holds (picture / sound)
Audio                 the file gets sound, volume
Storyboard Scenes     shots, bridge_seconds, bridge_hold, keystone, same_seed, lead-in, bridge colour easing, bridge method
Places                place, place_prompt, place_seed, more places
Long rolling reference video / continuation
                      reference video file and its sound, source video file and its sound, source video, structure lock
```

- **LoRAs** are rows: a file, an on/off switch and a strength. A row that is switched off stays in the list so an arm can turn it on. Behind the arrow on a row: how much of it reaches the picture, the sound and the words, and which blocks it goes onto.
- **Pins** are rows: a picture, a stretch of the source video or a sound, locked onto the first frame, the last frame or a frame number.
- A model or LoRA file that is not on this Comfy is flagged on its row.
- The seed has the usual choice of what it does after each queue: fixed, increment or randomize.

### mode

```
run            render every take
plan only      list the arms, count the takes, estimate the time; render nothing
places only    draw four candidate places and stop (see "A place H3 draws for itself" below)
```

### Templates

The template bar at the top of the panel has a dropdown with **Save**, **Save as new** and **Delete**. A template keeps everything on the box (every setting, the arms, the seed, the run name) plus the prompt and storyboard in the Words box wired to it. Templates are kept in Comfy's user folder and are shared by every workflow. A mark shows when the box has changed since the template was loaded.

## Before it renders: the plan

Every run prints its plan first, and `mode = plan only` stops there. The plan lists:

- the baseline's size, the number of arms and takes, and a rough ceiling on the time. The estimate is taken from earlier takes on this machine once there are some;
- one line per arm with what it changes, its seeds and its number of pieces;
- arms that were left out as duplicates;
- which tag each picture, sound and RefMod gets;
- the slots and the baseline's words for each;
- the exact words shot 1 is sent, for the baseline and for any arm whose words differ.

A line that cannot be run is refused here, before anything renders, with the arm named: a name that matches no file or more than one, a setting an arm cannot change, a slot the prompt does not have, a setting that needs a pack that is not installed, a piece too short for its holds.

## How a run renders

- **Order.** The baseline first, then the other arms grouped so that each combination of model and LoRAs loads once. The order can be changed from the results page while the run is going.
- **Shared work renders once.** Every finished piece of video is kept in a cache under everything that went into it. Two arms that share a piece (the same shot with the same settings) render it once. Queueing the same run again with one more arm line renders only what is new.
- **A take that fails does not stop the run.** It is marked failed with its error and the run goes on.
- **Every queue runs.** The box is never skipped as "unchanged" by Comfy; a queue with nothing new comes back from the cache quickly.
- **Stopping and continuing** are done from the results page: Pause run, Stop now, and Continue.

Each run gets a folder, `output/h3_royale/<time>/`:

```
arm00_seed1.mp4 ...    one video per take
royale.json            what ran: the arms, their settings, each take and its pieces
job.json               the job as queued, so the page can start new runs from this one
canvas.json            the workflow as it was, so the page can open the run in Comfy again
picture_N.jpg          small copies of the pictures the run was handed
place_<seed>.png       the place pictures, when the place is on
ratings.json           your thumbs, scores and notes from the page
```

The box's `report` output is the plan followed by one line per take (how long it took, how many pieces were rendered and how many came from the cache) and the address of its page.

## A place H3 draws for itself

With `place` on, the box draws an empty location from `place_prompt` before any take and hands that picture to every take of every arm; `{place}` in the prompt is its tag. It is one of the ways to keep a place the same across shots, and is described with the others on [Long scenes and storyboards](long-scenes.md#a-place-h3-draws-for-itself).

## Caches and privacy

The first time Run is pressed with the box in the workflow, a note says what is kept and where before anything is queued; OK queues the run and the note isn't shown again on that Comfy.

One file, `h3_royale.json` in Comfy's user folder, made with its defaults the first time the pack loads (the results page's **settings** edit it):

```
keep_words        true     false: no prompt, storyboard, arm words, place words or plan text is written anywhere; every setting still is
cache_dir         ""       where rendered pieces, masks and places are kept; empty = <user folder>/h3_royale_cache
cache_gb          8        rendered pieces; the oldest go first; 0 = off, every piece renders fresh
mask_cache_gb     4        0 = off
places_keep_days  30       0 = a place is kept only in its run folder
```

A run writes nothing outside its own folder and the cache: deleting it on the results page removes everything it made.

With `keep_words` off, a run's page shows its settings and takes but not its words, slot words are shown as `(words 1)`, `(words 2)`, and the run cannot be upscaled or continued from the page.

## What it needs

- ffmpeg on PATH: every take is written with it. A run is refused with a message if it is missing.
- The Fantastic H3 Prompt Builder pack for the starter workflow (its media loader) and for RefMods. Any number of pictures, videos and sounds was last checked with its version 1.8.3.
- Optional: the Minimax H3 Latent Upscaler pack for the upscale pass, and the H3 Modality LoRA Loader pack for a LoRA's picture / sound / words numbers. Without one, a run that asks for it is refused before anything renders, with the pack named.
