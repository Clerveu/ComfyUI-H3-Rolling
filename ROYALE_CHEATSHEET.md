# H3 Royale: cheat sheet

One scene rendered several ways on the same seeds, compared on the results page: **/h3royale** on your Comfy's address.

The node's own settings are the **baseline** (arm 0). Each line in **arms** is one more arm and says only what is different. Everything in `this type` is something you can type.

## How a line works
- `steps = 8` one arm
- `steps = 8; shift = 6` one arm, two changes
- `steps = 6 | 10 | 16` three arms
- `cross: steps = 6 | 10; mp = 0.5 | 0.8` four arms, every combination
- `steps = 8; seeds = 3` this arm's own number of seeds
- `control` the baseline again with the cache off: shows whether anything in the run moved it
- `# a note` ignored
- An arm that comes out the same as the baseline or another arm is left out, and the plan says so.

## Words (slots)
- `{a: handheld, slight sway}` in the prompt: a slot called a, holding the baseline's words
- `a = locked-off tripod | (empty)` in arms: other words for it, or none

## Model and LoRAs
Any unique part of a file name works.
- `model = singularity`
- `lora 2 = on` / `lora 2 = off`
- `lora 2 = 0.6` on, at 0.6. At 0 it is off
- `lora 1 strength = 0.2 | 0.5 | 0.8` strength only
- `lora 3 file = detailer` another file in that row
- `lora 2 blocks = 0-24 | 25-49` which of H3's 50 blocks (0 to 49) it goes onto. A list works (0-9,40-49); all = every block
- On the node, a LoRA row that is switched off is still in the list, for an arm to turn on. A row with no file is greyed and not used.

## A LoRA's picture, sound and words
Needs the H3 Modality LoRA Loader pack.
- `lora 2 sound = 0` that LoRA shapes the picture and stays off the sound, so each seed keeps its own voice
- `lora 2 picture = 0.5` how much of it reaches the picture
- `lora 2 words = 0` how much of it reaches the text
- `loras sound = 0` the sound number of every row at once
- Each goes from 0 to 2, and 1 leaves it alone (a turbo or a sound LoRA wants 1). On the node they are behind the arrow on a LoRA row.
- An arm that sets one loads that LoRA through the Modality pack's loader; every other arm uses Comfy's. The two loaders don't make the same picture on one seed, so that arm differs by the loader as well as by the number. Its label says so.
- Not together with blocks on the same LoRA.

## Sampling
- `steps = 6 | 10 | 16` with a turbo, 8 to 12; without, about 18
- `sampler = euler | er_sde`
  - `euler` adds no noise: clean and steady, more steps refine the same take
  - `er_sde` adds fresh noise every step: more texture and variety, needs more steps
  - `seeds_2` two passes per step, so twice the time
- `scheduler = simple | beta`
  - `simple` steps spaced evenly
  - `beta` more steps at the very start and end, fewer in the middle
- `shift = 6 | 9 | 12` higher puts more of the steps on layout and motion, lower on fine detail. 12 is H3's own
- `audio shift = 3 | 6` the same idea for the sound. 3 is H3's own
- `eta = 0 | 0.5 | 1` on er_sde, how much fresh noise each step adds. 1 is its own, 0 is none
- `s noise = 0.8 | 1` how strong that noise is. 1 is its own
- A sampler that has no eta or s noise (euler) refuses them.

## Size and length
- `mp = 0.5 | 0.8` megapixels
- `aspect = 9:16`
- `size = 1024x576` an exact size, in place of mp and aspect
- `shot seconds = 5 | 10` snaps to the nearest length H3 can make

## Upscale
Needs the Minimax H3 Latent Upscaler pack.
- `upscale = on`
- `upscale mp = 1.0 | 1.5`
- `upscale steps = 2 | 4`
- `upscale denoise = 0.3 | 0.5`
- `upscaler = 3d | 2d | tiled`
  - `3d` the 3D latent upscaler, then the polish steps on the whole take. What you get if nothing is said
  - `2d` the 2D upscaler and its own model file, then the same polish
  - `tiled` the 3D upscaler, then the polish in 512 px tiles, for sizes the card can't polish whole. Single shots only, and not an edit
- The model files go in models/latent_upscale_models: one with 3d in its name, one with 2d.

## Speed
- `attention = kitchen | default` kitchen is faster, and a slightly different take on the same seed
- `sparse attention = off | sla 10 | sol-attn 1.3 | vsa 10` Comfy's Model Sparse Attention: faster on long takes
  - `sol-attn 1.3` needs no training; higher is sparser. Plain on means this
  - `sla 10` keeps 10% of the key blocks; wants weights or a LoRA trained for it
  - `vsa 10` FastH3 checkpoints only
  - `sla 10 start 0.2` options go after it: start, end, sink, dense, extra, min
  - `min 12288` shorter sequences stay dense, so a short test may not use it at all. min 0 forces it
- Sparse attention is not repeatable: the same seed twice gives two slightly different takes.

## The reader and the model family
- `encoder = nvfp4 | int8` the text encoder: it reads the prompt and looks at the references. nvfp4 is 4-bit, the usual one; int8 is 8-bit and slower to load
- `model kind = reference | image` which family the checkpoint is. Reference if nothing is said
  - `reference` ref2va: the prompt points at pictures, a video and sounds by tag
  - `image` fl2va: text or image to video. A picture pinned on the first or last frame is that frame. Reference pictures, videos, sounds and RefMods are left out, and a Picture tag in the words is refused

## Pictures and RefMods
- `picture_1` the sockets, up to nine: picture_1 is `<Picture 1>`. A new socket shows when the last one is wired. Any node that outputs an image works
- `pictures = match | max` how big reference pictures are handed over: match scales them down to the take's size, max leaves them large
- `refmod 1 look = 0.6 | 1.0` needs a Fantastic H3 RefMod Stack wired into mods. By place in the stack, or by name
- `refmod 1 voice = 1 | 2 | 3` above 1 means copies
- `refmod 1 = 0.8` look and voice together
- `refmod anna = off`
- `refmod pictures = every 4th | all` how many of a RefMod's pictures the reader is shown
- Keep encoder arms and refmod pictures arms in separate runs: the take after the two has come out as a different roll of its seed, cause not known. A control line at the end shows whether anything moved.

## Sound
- `audio = generate | copy | reference | source` what the sound wired into ref_audio is for
  - `generate` H3 makes the sound. The wired one isn't used
  - `copy` the wired sound is the take's sound, from the first frame, and the picture is drawn to fit it. If it is shorter than the video, H3 makes the rest
  - `reference` a voice to imitate. Not copied
  - `source` a video's own soundtrack: it goes with the source video if one is wired, otherwise with the reference video
- `audio 2 = off | copy | reference | source` the same for ref_audio_2. One copy and one source at most between the two
- `sound = on | off` whether the file gets sound. Off renders nothing new
- Audio tags count in this order: the video's own sound, then reference and copied sounds (ref_audio before ref_audio_2), then RefMod voices. The plan says which is which.

## A source video: carry on from it, or edit it
- `source = off | pins | continue | edit` what the video wired into source_video is for. (ref_video is something else: a video the prompt points at.)
  - `continue` the take carries on from it: its last 22 frames are held at the start
  - `continue 5` that many frames instead: 5, 22, 39, 56
  - `edit` video to video. Needs source_mask: white is made again, the rest is held
  - `edit grow 24` widen the mask by 24 pixels (16 if not said)
  - `edit feather 8` a soft edge
  - `edit invert` make everything again except the masked thing
  - `edit no paste` leave the held area as H3 decoded it (otherwise it is put back from the source's own frames)
  - `pins` used only where a pin names it
- With nothing said: edit when a mask is wired, else pins when a pin names it, else continue.
- An edit takes the source video's shape at the node's megapixels and can't be longer than it. For its sound, wire it into ref_audio and set audio = source.

## Structure lock
Comfy's H3 Fun ControlNet: a control video steers the take, and the prompt and references draw it.
- `lock = off | on | strength 0.6`
  - `control_video` wired (edges, a pose, depth, from any node): the lock is on unless lock = off
  - `lock = on` with none wired: the node draws one from the source video, an edge drawing with one person tracked and blanked out. Scene and camera follow the source; the person is drawn freely
  - `strength 0.8` how hard it steers. 1 if not said
  - `start 0.1 end 0.7` which part of the steps it is on for
  - `track "woman in red"` a drawn lock: who is tracked, in plain words. A person if not said
  - `grow 40` a drawn lock: pixels of slack around them
  - `people 2` a drawn lock: how many matches are kept
- A drawn lock writes a preview before anything renders, in plan only too: the tracked person in red beside the drawing.
- Needs the Fun ControlNet Union patch in models/model_patches; a drawn lock also needs SAM3 in checkpoints. Not with upscaler = tiled.

## Pins
A pin is a row on the node: a picture, a stretch of the source video or a sound, held at a frame.
- `pin 1 = off | on | first frame | last frame | frame 48` an arm switches a pin off or moves it
- `pin hold = 0.9 | 0.999` how hard pictures hold. 0.999 is H3's own; lower mixes that much noise in. One number for pinned and reference pictures alike
- `pin hold sound = 0.9 | 1` the same for sounds. 1 is H3's own
- A pinned clip is 1 frame, or 5, 22, 39 ... frames; anything else is cut down to the next of those.

## A place H3 draws for itself
- `place = on` the place switch on the node. Before any take, H3 draws the place with nobody in it, and every take of every arm gets that picture
- `place_prompt` the room, the light, where the camera sits, and "No people are visible in the scene."
- `{place}` in the prompt: turns into that picture's tag. For example: `<Subject 2> is the den in {place}.`
- `place_seed = -1` the run's seed. Any other number is that seed
- `mode = places only` draws four candidates and stops. On the page, Use this place starts the run in one, and Four more draws the next four
- `+ add a place` a second or third place with its own words and seed, written `{place 2}`, `{place 3}`
- Good for a scene where people move and change: it holds the room and says nothing about them. With the switch off, `{place}` is sent as typed.

## On the node
- `mode = plan only` lists every arm, the tags and the exact words that are sent. Renders nothing
- `seeds_per_arm = 2` every arm on the seed and on seed + 1000
- `template` Save, Save as new, Delete: keeps everything on the node, plus the prompt and storyboard
- `H3 Royale Words` the box that holds the prompt and the storyboard
- `h3_royale.json` in Comfy's user folder: where the caches are and how big, and keep_words (false = nothing typed is saved or shown)

## Keys on the results page
- `Space` play / pause
- `, .` one frame back / forward
- `[ ]` jump to a join
- `arrows` move through the grid
- `Enter` compare the picked takes. Esc goes back
- `S` side by side / flip in place
- `F` show the other side
- `L` swap which side stays
- `G` swap the grid's rows and columns
- `I` what the take ran on
- `M` the map, in compare (hold to peek)
- `/` search the runs
- `0-9` score the take
- `+ -` its first thumb up / down
- `left right` in a bracket: pick the winner

# Rolling: several shots in one take

Everything above works on a single render. This part is only for a take built from several pieces, written in the storyboard box. Most Royale use never touches it.

## How it works
- A take goes shot, bridge, shot, bridge, shot.
- A **shot** is rendered by itself, from the pictures and its own words.
- A **bridge** is rendered afterwards, between two finished shots. It holds the last frames of the shot before it and the first frames of the shot after it, and fills in what happens between.
- Nothing is ever rendered from a bridge, so a long take doesn't wear down as it goes.
- Pieces are cached. Change one piece and only it, and the bridges touching it, render again.

## The simplest version
- `shots` on the node: with an empty storyboard, the prompt is sent to that many shots, with a bridge between each pair

## Writing a storyboard
In the storyboard box of H3 Royale Words. A marker starts a piece; everything up to the next marker is that piece's words.
- `> She picks up the chalk.` a shot
- `~ She writes on the board.` a bridge
- `{beat}` in the prompt: where each piece's words go. Without it they go on the end of the prompt

```
> 6s She turns to the chalkboard and picks up the chalk.
~ 11s She writes the first line on the board.
> image 3 -image 2 She steps back and reads it.
```

## Settings on a line
Lowercase, right after the marker, before the words.
- `7s` / `158f` this piece's length. Seconds snap to the nearest length H3 can make
- `image 3` hand picture_3 to this piece and every piece after it
- `-image 2` stop handing picture_2 over, from this piece on
- `take 2` another roll of this piece only
- `seed 5001` this exact seed for this piece
- `solo` render only this piece. A bridge brings its two shots
- `hold 5` / `hold 22` on a bridge: how many frames of each neighbour it holds
- `keystone on` / `keystone off` on a shot: whether this shot gets the keystone
- `pin image 3 first` on a shot: lock picture_3 onto its first frame. Also last, or frame 48
- `pin source first` on a shot: the source video, starting on its first frame
- `pin audio frame 48` on a shot: the sound in ref_audio, from that frame on

## Describing the pictures once
Optional, above the first piece. The node then writes each piece's subject and retention lines from the pictures that piece has.

```
image 1: <Subject 1> is the woman from the sheet <Picture>.
  keep: her appearance and clothing from <Picture>
image 2, 3: <Subject 2> is the lecture room in <Picture>.
start: image 1, image 2
```
- `start:` which pictures the first piece has. Left off, every wired picture
- A picture with no description is just handed over.

## Lengths and joins
- `shot seconds = 5` a shot's length when its line doesn't give one
- `bridge seconds = 3` the same for a bridge
- `hold = 5 | 22` how many frames of each shot a bridge holds. 5 for short transitions; 22 for continuous movement that has to keep its pace
- `same seed = on` every shot and bridge renders on the take's seed (off: each piece counts up from it)
- `lead in = off` later shots render from their first shown frame (on: 17 hidden frames ahead of it)
- `bridge colour = off` a bridge's colours aren't eased onto its two shots
- `bridge method = keyframe` a bridge gets its shots as guides and each join is a crossfade (mask: their own frames, plain cuts)

## Keeping the place from shot to shot
- `keystone = on` shot 1's first frame is locked into the hidden start of every later shot, so every shot opens the way shot 1 did. For one act in one spot. Off when people move or change and stay changed
- `{still 2} is a bedroom, used as the environment.` a place from picture_2: the photo goes to shot 1 only, and every later piece gets a frame of shot 1 under the same tag
- `{still} shows the place and how the camera frames <Subject 1> in it.` a place only in words: a frame of shot 1 goes to every later piece. On a line of its own
- The frame comes from the middle of shot 1, so it also shows where the subject was and what they had on.

## What tends to work
- Give each piece one action, and size it by how long that action takes. Too short and it is rushed; too long and it gets padded.
- A change to the scene goes in a bridge: the bridge keeps the old picture and ends on a shot made from the new one.
- One piece came out wrong: put `take 2` on its line. To try it alone first, add `solo`.
- A full worked scene, every setting in use: `STORYBOARD_EXAMPLE.md` in the pack.
