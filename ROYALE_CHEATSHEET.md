# H3 Rolling Royale: cheat sheet

One scene rendered several ways on the same seed. Results page: **/h3royale** on your Comfy's address.

Every line below is something you can type. The left side is the example, the right side is what it does.

The node's own settings are the **baseline** (arm 0). Each line in **arms** is one more arm and says only what's different.

**How lines work**
```
steps = 8                                one arm
steps = 8; hold = 22                     one arm, two changes
steps = 6 | 10 | 16                      three arms
cross: steps = 6 | 10; mp = 0.5 | 0.8    four arms, every combination
control                                  baseline again, cache off
# a note                                 ignored
```

**Model and LoRAs** (any unique part of a file name)
```
model = singularity
lora 2 = on
lora 2 = off
lora 2 = 0.6                             on, at 0.6
lora 2 = 0                               off: not loaded, the same take as lora 2 = off
lora 1 strength = 0.2 | 0.5 | 0.8        strength only
lora 3 file = detailer
lora 2 blocks = 0-24 | 25-49             which of H3's 50 blocks (0 to 49) that LoRA goes onto
lora 2 blocks = 0-9,40-49                a list works; all = every block
```

**A LoRA by side** (needs the H3 Modality LoRA Loader pack)
```
lora 2 sound = 0                         that LoRA shapes the picture and stays off the sound: each seed keeps its own voice
lora 2 sound = 0 | 0.3 | 1               1 = left alone (a turbo or a sound LoRA wants 1)
lora 2 picture = 0.5                     how much of it reaches the picture rows: the video, pinned frames, reference pictures
lora 2 words = 0                         how much of it reaches the text rows
loras sound = 0                          the sound number of every row at once
    0 to 2                                each of the three
    lora 2 audio                          the same as lora 2 sound
    on the node                           behind the arrow on a LoRA row: picture, sound, words, blocks
    how                                   an arm that gives a LoRA one of the three off 1 puts it on through the H3 Modality LoRA Loader's own node
                                          (audio / video / text), exactly as that node does in any graph. Every other arm uses Comfy's loader
    why it matters                        the two loaders are not the same picture on the same seed, so such an arm differs from the rest by the
                                          loader as well as by the number. The arm's label says so
    not with                              blocks on the same LoRA (refused)
```

**RefMods** (needs a Fantastic H3 RefMod Stack wired into `mods`; by place in the stack, or by name)
```
refmod 1 look = 0.6 | 1.0
refmod 1 voice = 1 | 2 | 3               above 1 = copies
refmod 1 = 0.8                           look and voice
refmod anna = off
refmod pictures = every 4th | all        how many of a RefMod's pictures the reader is shown
    not in one run with                   an encoder = arm: the take after the two has come out as a different roll of its seed (cause not
                                          known). Separate runs, or a control line at the end to see that nothing moved
```

**Sampling**
```
sampler = euler | er_sde
    euler        adds no noise. Clean and steady; more steps refine the same take. What the LoRA authors use.
    er_sde       adds fresh noise every step. More texture and variety; needs more steps to settle it.
    seeds_2      two passes per step, so twice the time.

scheduler = simple | beta
    simple       steps spaced evenly. What the LoRA authors use.
    beta         more steps at the very start and very end, fewer in the middle.

shift = 6 | 9 | 12
    higher       more of the steps go to layout and motion.    12: about 18 steps, no turbo
    lower        more of the steps go to fine detail.          6: 8 to 12 steps, with turbo
    12 = H3's own

audio shift = 3 | 6
    the same idea, for the sound. 3 = H3's own. Not tested here yet.

eta = 0 | 0.5 | 1
    the sampler's own. On er_sde: how much fresh noise each step adds. 1 = its own, 0 = none (a plain ODE)
s noise = 0.8 | 1
    how strong that noise is. 1 = its own
    another sampler        its own eta / s noise if it has them (euler_ancestral, dpmpp_sde ...); refused if it doesn't (euler)
    said at its default    nothing changes, and the arm is left out as the baseline

audio = generate | copy | reference | source
    what the sound wired into ref_audio is for
    generate     H3 makes the sound. The wired sound isn't used.
    copy         the wired sound IS the take's sound, from the first frame. It is held and the picture is drawn to fit it.
                 A sound shorter than the video: H3 makes the rest.
    reference    the wired sound is a voice to imitate. Not copied.
    source       the wired sound is a video's own soundtrack.
                 a source video is wired: it is that video's, and goes where the video goes (see source, below)
                 only a reference video: it is that one's, handed over with it

audio 2 = off | copy | reference | source
    the same, for the sound wired into ref_audio_2. One copy and one source at most between the two.
    example      audio = reference; audio 2 = copy        a voice to imitate, and a sound that is the take's sound

which <Audio n> a sound is
    the video's own sound     first, always
    then                      reference and copied sounds, ref_audio before ref_audio_2
    then                      RefMod voices
    the plan says it          "sound (baseline): ref_audio is <Audio 2>, a voice to imitate; ..."
    a piece without one       its other tags are renumbered. A copied sound that has ended: its tag is left pointing at nothing

sound = on | off
    whether the file gets sound. Off renders nothing new: the same pieces, no sound stream.
    audio = silent            still works: generate, sound off

model kind = reference | image
    which family of checkpoint the model is. It can't be read off the file; if not said, reference
    reference    ref2va: the prompt points at pictures, a video and sounds by tag
    image        fl2va: text to video and image to video. A picture pinned on the first or last frame is the first or last
                 frame; other pins work as always. Reference pictures, the reference video, reference sounds and RefMods
                 are left out (the plan lists them), and a <Picture 1> in the words is refused

source = off | pins | continue 22 | edit
    what the video wired into source_video is for (ref_video is something else: a video the prompt points at)
    off                       not used, and neither are pins that name it or its sound
    pins                      used only where a pin names it
    continue                  the take carries on from it: its last 22 frames are pinned from the first frame
    continue 5 | 39 | 56      the same with that many frames (5, 22, 39, 56 ...)
    edit                      video to video: needs source_mask. White is made again, the rest is held
    edit grow 24              widen the mask by 24 source pixels (16 if not said)
    edit feather 8            a soft edge
    edit invert               make everything again except the masked thing
    edit no paste             leave the held area as H3 decoded it (if not said, it is put back from the source's own frames)
    nothing said              edit when a mask is wired; else pins when a pin names it; else continue
    an edit's size            the source video's shape at the node's megapixels. An edit can't be longer than its source
    its sound                 wire it into ref_audio, audio = source: pinned with each clip; held under an edit

lock = off | on | strength 0.6 | strength 1 start 0 end 0.6
    the structure lock: Comfy's H3 Fun ControlNet. A control video steers the take; the prompt and references draw it
    a control video wired     (control_video: edges, a pose, depth, made by any node) on unless lock = off
    none wired, lock = on     the node draws one from the source video: an edge drawing of it with one person tracked and blanked out,
                              so the scene, framing and camera follow the source and the person is drawn freely
    strength 0.8              how hard it steers (1 if not said; 0 is off)
    start 0.1 / end 0.7       which part of the steps it is on for (0 = the first step, 1 = the last)
    track "woman in red"      a drawn lock: who is tracked, in plain words (person if not said)
    grow 40 / people 2        a drawn lock: pixels of slack around them; how many matches are kept
    along the take            the control video runs from the take's first frame; every piece gets its own stretch. Shorter than the
                              take: its last frame is held. Another shape: resized and cropped about the centre
    the preview               a drawn lock writes one before anything renders (plan only too): the tracked person in red beside
                              the drawing, and a list of spots worth a look. A copy is in the run's folder
    needs                     the Fun ControlNet Union patch in models/model_patches; a drawn lock also SAM3 (sam3.1_multiplex_fp16) in checkpoints
    not with                  upscaler = tiled
    on the node               structure lock, beside source video; and the control_video socket

pin 1 = off | on | first frame | last frame | frame 48
    pins are rows on the node (Pins); an arm switches one off or moves it
pin hold = 0.9 | 0.999
    how clean H3 is shown the pictures it is handed. 0.999 = H3's own; lower mixes that much noise in, so they hold less hard
    one number for all       pinned pictures and clips AND reference pictures and videos: H3 has no separate one for pins
    not touched              what a mask holds: a bridge's shared frames, the keystone, an edit
pin hold sound = 0.9 | 1
    the same for sounds: a pinned sound, reference sounds. 1 = H3's own. A copied sound isn't touched
    a pin of the source video     {"what": "source", "start": 10, "frames": 22, "where": 48}     frames 10-31 of it, from frame 48
    on a storyboard line          > pin source first        > pin source frame 48        (the whole source video, as a clip)
    a clip is                     1 frame, or 5, 22, 39 ... frames; anything else is cut down to the next of those
    a pin of a sound              {"what": "audio", "where": 48}     the sound in ref_audio, from its start, from frame 48 on
                                  "audio 2" is the one in ref_audio_2.     storyboard line: > pin audio frame 48

steps = 6 | 10 | 16
    with turbo   8 to 12 (authors turn the turbo down to 0.5 - 0.85)
    no turbo     about 18

attention = kitchen | default
    kitchen      faster, a slightly different take on the same seed
sparse attention = off | sla 10 | sol-attn 1.3 | vsa 10
    Comfy's Model Sparse Attention: faster on long pieces. on = sol-attn 1.3
    sol-attn 1.3           no training needed; higher is sparser
    sla 10                 keeps 10% of the key blocks; wants weights or a LoRA trained for it (Seed Hunter runs sla 10)
    vsa 10                 FastH3 checkpoints only
    then any of            start 0.2    end 1    sink exact_kv    dense 0,1,47-49    extra 256    min 12288
    example                sparse attention = sla 10 start 0.2
    min 12288              shorter sequences stay dense: a short test take may not use it at all (min 0 forces it)
    not repeatable         the same seed twice gives two slightly different takes (Comfy's own node, run twice: about
                           half as far apart as sparse is from dense). A cached take stays as it is
encoder = nvfp4 | int8
    the reader: reads the prompt, looks at the references, works out who is who
    nvfp4        4-bit, the usual one        int8    8-bit, less squeezed, slower to load
```

**Size and length**
```
mp = 0.5 | 0.8
aspect = 9:16
size = 1024x576                          exact, instead of mp + aspect
shot seconds = 5 | 10                    a length snaps to the nearest H3 can make (17k+5 frames: 4 s = 90 frames)
bridge seconds = 3
hold = 5 | 22
```

**Upscale**
```
upscale = on
upscale mp = 1.0 | 1.5
upscale steps = 2 | 4
upscale denoise = 0.3 | 0.5
upscaler = 3d | 2d | tiled
    3d           the pack's 3D latent upscaler, then the polish steps on the whole piece. What not said means
    2d           its 2D upscaler (and that upscaler's own model file), then the same polish
    tiled        the 3D upscaler, then the polish in 512 px tiles (the pack's Split Upscale), for sizes the card can't polish whole
                 a single shot only (a storyboard is refused: the tiles would lose the frames a bridge holds), and not an edit
                 the sound stays the first stage's
    model files  models/latent_upscale_models: one with 3d in its name, one with 2d. A file of the other kind is refused
```

**Other**
```
pictures = match | max
keystone = on
same seed = on                           every shot and bridge renders on the take's seed (off: each piece counts up from it)
lead in = off                            later shots render from their first shown frame (on: 17 hidden frames ahead of it)
bridge colour = off                      a bridge's colours aren't eased onto its two shots (changes nothing that is rendered)
bridge method = keyframe                 a bridge gets its shots as guides and each join is a crossfade (mask: their own frames, plain cuts)
seeds = 3                                this arm's own number of seeds
```

**Words (slots)**
```
in the prompt:    {a: handheld, slight sway}
in arms:          a = locked-off tripod | (empty)
```
A slot arm runs on the node's seeds like any other arm, or on its own `seeds = N`.

**Pictures and references**
```
picture_1 to 9    picture_1 = <Picture 1>, up to nine; ref_audio = <Audio 1>. Any node that outputs an image works
RefMod Stack      wired into mods; its tags come after the pictures
mode = plan only  lists every arm and the exact tags, prints the exact words shot 1 is sent, renders nothing
```

**The place: H3 draws it** (the `place` switch on the node)
```
place = on                               before any take, H3 draws the place by itself and every take of every arm gets that picture
place_prompt                             the room, the light, where the camera sits, and "No people are visible in the scene."
<Subject 2> is the den in {place}, a dim basement den with a brown leather couch.     in the prompt: {place} turns into that picture's tag
<Subject 2>: fully_preserved - the couch, the carpet, the television and the camera angle.     in retention
place_seed = -1                          the run's seed. Any other number = that seed
mode = places only                       draws 4 candidates (place_seed and the next 3), shows them on the page, stops
    then     type the seed you like into place_seed, set mode = run, queue again. It comes from the cache
    what it is     one 3 s clip from place_prompt, with the scene's pictures and RefMods attached and the baseline's settings. Its middle frame is the picture
    good for     a scene where people move and change: it holds the room and says nothing about them
    switch off   {place} is sent as typed; nothing is taken out of the prompt
+ add a place                            a second, third ... place: its own words and seed, drawn into the next free picture slot
{place 2}, {place 3}                     in the prompt or storyboard: that place's tag ({place 1} is {place})
> -image 4                               a storyboard line stops handing a place over like any picture, by its slot (the plan says which)
    places only  draws candidates of the first place
```

**The place: from a photo, or from shot 1** (in the prompt)
```
{still 2} is a bedroom, used as the environment.     place from picture_2: the photo goes to shot 1 only, every piece after gets a frame of shot 1 in its place
{still 2}: reference - the bedroom                   same tag in retention. The number is the place picture's slot
{still} shows the place and how the camera frames <Subject 1> in it.     place only in words: a frame of shot 1 goes to every later piece. On a line of its own
    the frame     comes from the middle of shot 1, so it also shows where the subject was and what they had on then
```

**Keystone**
```
keystone = on                            shot 1's first frame locked into the hidden start of every later shot, so every shot opens the way shot 1 did
    good for     one act in one spot, held for a long video
    turn it off  when people move or change clothes and stay changed: every shot gets pulled toward how shot 1 opened
> keystone off                           on a storyboard line: this shot doesn't get it (keystone on: this shot does); the node's switch is for the rest
```

**On the node**
```
seeds_per_arm = 2     every arm on seed and seed + 1000
a LoRA row switched off     in the list, not in the baseline; an arm can turn it on
a LoRA row with no file     greyed, not used
prompt, storyboard    in the H3 Royale Words node
pictures              picture_1 to picture_9: a new socket shows when the last one is wired
h3_royale.json        in Comfy's user folder: where the caches are and how big, and keep_words (false = nothing typed is written anywhere)
```

**Page keys**
```
Space     play / pause          , .    one frame        [ ]    jump to a join
arrows    move through the grid: left / right, up / down
Enter     compare the picked takes     Esc    back
S         side by side / flip          F    show the other side        L    swap which side stays
G         swap the grid's rows and columns        I    what the take ran on
M         the map (in compare; hold to peek)      /    search the runs
0-9       score the take               + -    its first thumb up / down
in a bracket        left / right arrow picks the winner
```
