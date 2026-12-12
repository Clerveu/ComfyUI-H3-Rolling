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
- `aspect = video` the shape of the reference video (the source video if there is no reference video). On the node: Same as the video
- `size = 1024x576` an exact size, in place of mp and aspect. On the node: aspect_ratio on Custom Resolution, then a width and a height where megapixels was
- `shot seconds = 5 | 10` snaps to the nearest length H3 can make
- `shots = 0` on the node: as many shots as it takes to fill the reference video from its in to its out, shot seconds each, a bridge between each pair. The last shot is cut to fit. Any other number is that many shots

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

## The model's own files, and its family
Picked on the box beside the model (`text encoder`, `video VAE`, `audio VAE`); left on auto, the H3 file in ComfyUI's folder is used. Nothing is wired.
- `encoder = nvfp4 | h3_int8` the text encoder: it reads the prompt and looks at the references. nvfp4 is 4-bit, the usual one; int8 is 8-bit and slower to load. Any part of the file's name that only one file has
- `video vae = int8 | fp16` the video VAE: it turns what the model makes into frames. int8 is the usual one and decodes faster; fp16 is the full-size file
- `audio vae = fp32` the audio VAE, the same for sound
- `model kind = reference | image` which family the checkpoint is. Reference if nothing is said
  - `reference` ref2va: the prompt points at pictures, a video and sounds by tag
  - `image` fl2va: text or image to video. A picture pinned on the first or last frame is that frame. Reference pictures, videos, sounds and RefMods are left out, and a Picture tag in the words is refused

## Pictures, videos and sounds: the media loader
- `references` the loader's one wire into the Royale box: everything switched on in the loader, any number of each. Wired in, the loader shows one free slot of each kind and grows as you fill it
- `<Picture 3>` `<Video 2>` `<Audio 4>` typed as the loader numbers them on its slots. For each shot they are rewritten to what H3 calls them there
- Videos and sounds are handed to H3 whole, the way its own box takes them. What H3 does with one is the prompt's business:
  - `The target video is an edited version of <Video 1>.` an edit; `<Video 1> (cut and pacing structure): weak_reference - ...` its rhythm only
  - `<Audio 2>: fully_copy - <Audio 2> is reused 1:1 as the complete final audio track.` the sound itself
  - `<Audio 3>: reference - its timbre guides the delivery without copying the signal.` a voice to imitate
- A video's switch in the loader: `paired` its soundtrack goes with it, as an `<Audio N>` of its own; `alone` its sound is a sound on its own; `off` no sound
- H3 takes 9 pictures, 3 videos and 3 sounds on their own in one shot or bridge. More is refused before rendering, with what to type
- With nothing said in the storyboard, every piece gets everything loaded. `start: image 1, video 1, audio 2`, then `image 12`, `-video 1`, `audio 4` on a shot's line, say which (see the storyboard cheat sheet)
- `pin audio 4 frame 48` on a shot's line: sound 4, from its start, is anchored from that frame of the shot on. H3 is steered to it there and still makes the sound itself (`pin hold sound` is how firmly)
- `copy audio 4` on a shot's line: sound 4 is that shot's sound, the recording itself, from the shot's first frame, and the picture is drawn to fit it. Longer than the shot, it is cut at the shot's end; shorter, H3 makes the rest. On a line of its own above the first shot: it is the whole take's sound, running along every shot and bridge
- A clip marked for editing in the loader, with the mask drawn in its mask window, is the take's edit (below). Grow, feather, invert, keep audio and hide come across; crop to mask and a reference strength below 1 are refused with a message
- A long video to be re-made piece by piece is something else: `reference video file` on the box, below
- If the loader pack changes and this stops working, the loader goes back to 9, 3 and 3 and a popup says what to do

## Pictures and RefMods
- `pictures = match | max` how big reference pictures are handed over: match scales them down to the take's size, max leaves them large
- `refmod 1 look = 0.6 | 1.0` needs a Fantastic H3 RefMod Stack wired into mods. By place in the stack, or by name
- `refmod 1 voice = 1 | 2 | 3` above 1 means copies
- `refmod 1 = 0.8` look and voice together
- `refmod anna = off`
- `refmod pictures = every 4th | all` how many of a RefMod's pictures the reader is shown
- Keep encoder arms and refmod pictures arms in separate runs: the take after the two has come out as a different roll of its seed, cause not known. A control line at the end shows whether anything moved.

## Sound
- A sound in the media loader is handed over (`audio 4`), pinned (`pin audio 4 frame 48`) or copied (`copy audio 4`) from the storyboard: see the loader section above
- `sound = on | off` whether the file gets sound. Off renders nothing new
- `volume = off | level | match` the saved file's volume. Renders nothing new
  - `level` rides the volume so every shot sits at one level, like a livestream, then sets the file to online loudness (-14). Applause comes up to the voice's level
  - `match` one gain for the whole file to -14. Loud and quiet parts keep their distance
- Audio tags count in this order: the media loader's sounds as it numbers them, then a picked video's own sound, then RefMod voices. The plan says which is which.

## A long video, or a video to carry on from
Two videos can be picked on the box. Each is read a stretch at a time, so its length doesn't matter, and each has `its sound` beside it.
- `reference video file` a long video to re-make piece by piece: every shot and bridge is handed its own stretch of it as a reference video. `shots = 0` makes as many shots as fill it
  - its sound: `audio = source | copy | reference | generate`. source (auto): it goes with the video, stretch for stretch. copy: it is the take's sound, the recording itself. reference: a voice to imitate. generate: not used
- `source video file` a video the take carries on from, or whose frames are pinned
  - its sound: `audio 2 = source | off`. source (auto): it goes where the source video goes
- `Set in / out…` beside start and end: opens the video in a window. Scrub it, then Set in and Set out put the playhead's time into start and end
- `source = off | pins | continue | edit` what the source video is for
  - `continue` the take carries on from it: its last 22 frames are held at the start
  - `continue 5` that many frames instead: 5, 22, 39, 56
  - `pins` used only where a pin names it
  - `edit` video to video: white in the mask is made again, the rest is held. The clip and its mask come from the media loader: mark the clip for editing there and draw the mask in its mask window. Any length; each shot reads its own stretch of both
  - `edit grow 24` widen the mask by 24 pixels; `edit feather 8` a soft edge; `edit invert` make everything again except the masked thing. Left unsaid, the loader's mask window's own
  - `edit no paste` leave the held area as H3 decoded it (otherwise it is put back from the source's own frames)
- With nothing said: edit when the loader has a clip marked for editing, else pins when a pin names it, else continue.
- An edit takes the clip's shape at the node's megapixels and can't be longer than it. Its sound is kept when the loader's mask window says keep audio.

## Structure lock
Comfy's H3 Fun ControlNet: a control video steers the take, and the prompt and references draw it.
- `lock = off | on | strength 0.6`
  - `lock = video 3` the media loader's third video is the control video (edges, a pose, depth). It is then not handed to H3 as a reference unless the storyboard names it
  - `lock = on` with no video named: the node draws one from the source video, an edge drawing with one person tracked and blanked out. Scene and camera follow the source; the person is drawn freely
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
- `h3_royale.json` in Comfy's user folder: where runs and the caches are saved and how big the caches get, the thumbs a run starts with, whether new runs start blind, and keep_words (false = nothing typed is saved or shown). Set from **Settings** at the foot of the results page

## Keys on the results page
- `Space` play / pause
- `, .` one frame back / forward
- `[ ]` jump to a join
- `arrows` move through the grid
- `Enter` compare the picked takes. Esc goes back
- `S` side by side / overlay (drag the line on the picture to wipe)
- `F` show the other side
- `L` swap which side stays
- `G` swap across and down (when down is a setting)
- `I` what the take ran on
- `M` the map, in compare (hold to peek)
- `/` search the runs
- `0-9` score the take
- `+ -` its first thumb up / down
- `left right` in a bracket: pick the winner

## Several shots in one take
Storyboards, bridges, hold, keystone and `{still}` have their own sheet: the H3 Storyboard How To box, `STORYBOARD_GUIDE.md` in the pack.
