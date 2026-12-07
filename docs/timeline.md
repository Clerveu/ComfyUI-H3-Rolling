# Long videos and storyboards

[Back to the front page](../README.md) · [Install](../README.md#install) · [Storyboard cheat sheet](../STORYBOARD_GUIDE.md) · [A full storyboard, explained](../STORYBOARD_EXAMPLE.md)

> Draft. This page is about one thing: making an H3 video that is longer than one clip, without it wearing down as it goes.

## What it's for

H3 makes clips of up to 15 seconds. The usual way to go longer is to continue each clip from the end of the one before, and every step of that copies a render of a render: colour drifts, detail goes soft, faces wander. The longer the video, the worse the end looks.

This does it another way. You write the video down as a list of moments, press Run once, and get one continuous video back. No frame in it is more than one step away from a fresh render, so minute three looks like second one.

What you can do with it:

- **Make a video of any length** from pictures and words: one repeating action held for minutes, or a scene with twenty different moments.
- **Write a scene as a storyboard**, one line per moment, each with its own length, and get it back with no cuts.
- **Change one moment and re-run.** Only that piece and the two joins touching it render again. Everything else comes back from the cache.
- **Change what is in the scene partway through**: a prop appears, an outfit changes, writing arrives on a board. Pictures are switched on and off per line.
- **Keep one place across every shot**, with or without a picture of that place.
- **Mix quick transitions and long continuous movement** in the same video.
- **Upscale the whole thing** in a second pass that reuses what you already approved at preview size.

What it does not do: no timeline to drag things on, no trimming, no loops, no stopping to approve a clip before the next one renders. It is a script you run, not an editor you sit in. The [front page](../README.md) points to two other projects that are better at those.

## What it looks like

**A storyboard: writing on a chalkboard** (3 shots, 2 bridges, 35 seconds, upscaled). The room's reference picture changes twice, each time through a bridge.

https://github.com/user-attachments/assets/971a092f-26b7-40ec-8fc7-7471c91a90d3

**Continuous movement: a run, 10 seconds per piece** (4 shots, 3 bridges, 63 seconds, one prompt, one character sheet).

[![10 second pieces with 22-frame holds](https://img.youtube.com/vi/tmJ6Kr12E8k/hqdefault.jpg)](https://youtube.com/shorts/tmJ6Kr12E8k)

## How it works

The video is a list of pieces that alternate: shot, bridge, shot, bridge, shot.

- A **shot** is an ordinary H3 render from your pictures and its own words. It knows nothing about the pieces around it.
- A **bridge** is rendered afterwards, between two finished shots. Its first frames are the real last frames of the shot before it and its last frames are real frames of the shot after it, locked in place. H3 fills in everything between. So it leaves one shot and arrives in the next without a cut.
- **A bridge is only rendered once both of its shots exist, and nothing is ever rendered from a bridge.** That is the whole trick: nothing is copied forward twice, so nothing builds up. The order is shot 1, shot 2, bridge 1, shot 3, bridge 2 and so on, so the finished video fills in from the front.
- Both kinds are real stretches of video with their own action. A bridge is not a quick transition; in the chalkboard clip the writing happens in the bridges.

Two details that make the joins hold:

- **A bridge arrives 17 frames into the next shot, not on its first frame.** The first frames of a fresh render are often stiff, and a bridge landing on them slows down and then jumps. Every shot after the first renders 17 extra frames at its start that are never shown (`lead_in`, on by default).
- **A bridge's colours are eased onto its two shots** (`bridge_color`, on by default), which takes out a small brightness step at the joins. If one end of a bridge shows a clearly different picture from its shot, that end is left alone.

## Two boxes that do this

Both run the same engine and read the same storyboard.

- **H3 Rolling Timeline**: one box for your own workflow. It takes your model, your pictures, a prompt and a storyboard, and hands back frames and audio like any other box. You load the model and LoRAs yourself and wire them in. Needs no other pack.
- **H3 Rolling Royale**: the same thing rendered several ways at once for comparing settings, with a results page. A storyboard typed into its Words box works exactly as described here. See [the Royale page](royale.md).

## The simplest use

No storyboard at all. Put a prompt in **prompt**, wire in your pictures, set **shots** to 3. The prompt goes to three shots as typed, with a bridge between each pair. Good for one action held for a long time (walking, running, dancing).

`<Picture 1>` in the prompt is whatever is wired into `picture_1`, up to nine pictures.

## Writing a storyboard

The **prompt** holds what is true for the whole video: who is in it, where, how the camera sees them, the style. The **storyboard** holds what happens, one line per piece. Put `{beat}` in the prompt where "what happens" belongs.

Prompt:

```
<Subject 1> is the 30 year old woman in <Picture 1>.
A static, locked-off view of a small kitchen in morning light. <Subject 1> stands at the counter. {beat}
```

Storyboard:

```
> She fills the kettle at the tap and sets it on the stove.
~ She takes a mug down from the shelf and spoons coffee into it.
> She pours the hot water into the mug and stirs it.
```

`>` starts a shot and `~` starts a bridge. They alternate, and the list starts and ends on a shot; anything else is refused with the piece named. What comes back is one video of about 15 seconds with no cut in it.

How to split a scene between the two:

- A shot starts fresh, so say where the person is and what they are doing, even if the line before already did.
- A bridge knows where it has to end up. Put the action that changes the scene (writing on the board, putting on a coat) in a bridge, and the small actions around it in the shots on either side.
- One action per piece, and a length that fits it. Too short and it is rushed; too long and H3 pads it.

### Settings on a line

Bare lowercase words right after the marker, before the text.

```
> 7s She fills the kettle at the tap and sets it on the stove.
~ 11s hold 22 She walks across the kitchen to the shelf and takes a mug down.
> take 2 She pours the hot water into the mug and stirs it.
```

```
7s                        this piece's length in seconds; snaps to the nearest length H3 can make
158f                      the same in frames; rounds up to the next length H3 can make
take 2                    another roll of this piece only (a shot or a bridge)
seed 5001                 this exact seed for this piece
solo                      render only this piece (a bridge brings its two shots)
hold 5 / hold 22          on a bridge: how much of its two shots it holds
image 2                   start handing picture_2 over, from this piece on
-image 1                  stop handing picture_1 over, from this piece on
keystone on / off         on a shot: open the way shot 1 opened, or not
pin image 3 first         on a shot: lock picture_3 onto its first frame (also last, or frame 48)
```

The full list, with the lines for describing your pictures once so the box writes the matching prompt lines per piece, is in the [storyboard cheat sheet](../STORYBOARD_GUIDE.md). One scene of nineteen pieces with every setting in use and the reason for each is in [STORYBOARD_EXAMPLE.md](../STORYBOARD_EXAMPLE.md); that page is also the one to hand an agent that will write storyboards for you.

## Things you can do with it

### Change one piece without rendering the rest

Every piece is kept in a cache. A shot depends on its own words, length, pictures and seed, and on the model and settings it was rendered with; a bridge on those plus its two shots. Change one shot and run again: that shot and its two bridges render, the rest comes back at once. The last line of the **plan** output says what rendered and what was reused.

Shot 1 is the exception when `{still}` or `keystone` is in use: every later piece was handed something taken from shot 1, so changing shot 1 renders all of them again.

To try a moment by itself, put `solo` on its line, then `take 2`, `take 3` until you like it. Take `solo` off and the full run picks that take up without rendering it again. A solo piece renders without the `{still}`, and without the keystone unless it is run together with shot 1; the plan says so.

The cache is in Comfy's user folder (`h3_royale_cache`), capped at 8 GB, oldest out first. Where it lives and how big it gets are set in `h3_royale.json` in the same folder.

### Change the scene through a bridge

Pictures stay in play from piece to piece until a line says otherwise. Put the switch on the shot *after* the change:

```
> She stands at the counter in her dressing gown.
~ She pulls on the coat from the hook by the door.
> image 2 -image 1 She stands at the counter in the coat.
```

The bridge still has the old picture, but it ends locked to a shot made from the new one, so it has to get there. In the chalkboard clip that is how the writing arrives in the handwriting of the next shot's reference picture.

### Keep the place the same

Every shot is drawn fresh, so a place that only exists in your words comes out a little different each time. Three ways to hold it:

- **A picture of the place.** Wire it in and say what it is in the prompt. Every piece gets it.
- **`{still}`.** Write a line like `{still} shows the place and how the camera frames <Subject 1> in it.` in the prompt. Shot 1 renders without that line, a frame is cut from its middle, and every later piece is handed that frame as one more picture. `{still 2}` does the same starting from a photo: `picture_2` goes to shot 1 only, and after that the frame of shot 1 stands in under the same tag.
- **`keystone`.** Shot 1's first frame is locked into the hidden start of every later shot, so each shot opens the way shot 1 did. For one act in one spot; off when people are meant to move and stay moved. One shot can say `keystone on` or `keystone off` on its line. It relies on `lead_in` being on: with that off, the locked frame is in view.

The still counts as one of H3's nine pictures. The plan says which frame was used and where the picture was saved (`output/h3_rolling/`).

Describe the still as the place and the framing, never as the person. It also shows where she was standing in the middle of shot 1, and pieces drift toward that pose if the prompt lets them.

### Choose how hard a bridge grips: 5 frames or 22

`bridge_hold` on the box, or `hold 5` / `hold 22` on one bridge's line.

- **5 frames** for storyboard transitions: short actions with a clear start and stop.
- **22 frames** for continuous movement that has to keep its pace from one piece into the next (a walk, a run). With 5, the speed can change at a join.

Held frames come out of what a piece adds to the video. With 22, a 5 second bridge adds about 3.3 seconds of its own, and no shot or bridge can be much shorter than 3 seconds; the box stops with a message naming the piece if one is.

### Upscale afterwards

`upscale_pass` runs a latent upscale and a short polish on each piece. Pieces you already rendered at preview size are reused, and the `{still}` is the same frame, so you approve the video small and then turn the upscale on. Needs the Minimax H3 Latent Upscaler pack.

### Check before you render, and check afterwards

- The **plan** output lists every piece with its length, its pictures and any warnings, such as a line that mentions a picture it isn't being handed.
- `frame_labels` burns the piece name and frame number into every frame, with the frames a bridge shares with a shot in yellow and a bridge's own frames in orange. It makes a bad join easy to find and name.

### Very long videos

When the finished video would not fit in memory as one batch of frames, it is written straight to a file in `output/h3_rolling/` as it goes, and the box's `frames` output is a small 240p copy. The plan output gives the file's name.

## Settings on the box

```
width, height             the size of the first stage (864 x 480)
seed                      shot N uses seed + N - 1; bridges count up from seed + 50000
shots                     how many shots, when the storyboard has no pieces (1)
shot_seconds              a shot's length when its line doesn't give one (5)
bridge_seconds            the same for a bridge (5)
bridge_hold               5 frames / 22 frames
keystone                  off / on
lead_in                   on: 17 hidden frames ahead of every later shot
bridge_color              on: a bridge's colours are eased onto its two shots
bridge_method             mask: the shots' own frames, plain cuts / keyframe: guides, and a 5-frame crossfade at each join
upscale_pass              off / on, with upscaler, upscale_model, upscale_megapixels (1.5), upscale_steps (2), upscale_denoise (0.4)
ref_image_size            max / matched to the video's size: how big reference pictures are handed over
frame_labels              off / on
sound                     on / off: whether the finished video gets sound
sampler, sigmas           optional wires; not wired = er_sde, beta, 6 steps (for the 4-step turbo LoRA)
ref_video                 optional, <Video 1>; a short one is looped along the whole video
ref_audio, ref_audio_2    optional sounds, with audio and audio_2 saying what each is for
```

The box also has `model_kind`, `eta`, `s_noise`, `pins`, `pin_hold`, `pin_hold_sound`, `source` and `lock`, and wires for a source video, its mask, a control video and RefMods. Those are described on [the Royale page](royale.md), where they are used most.

## What I learned using it

- **Where a bridge lands in the next shot was the main thing that broke.** With a subject in continuous motion, about a third of joins jumped where a bridge reached the next shot's first frame. Landing 17 frames in fixed it, and the box now always does that.
- **Longer pieces are paced better.** Very short pieces spend most of their length getting into and out of their neighbours.
- **Size each piece by what happens in it.** Two big chalk words took about 11 seconds. Asked to do it in less, the letters appeared faster than the hand moved.
- **A place picture carries the room, not the camera.** Without a framing sentence that every piece shares, four shots gave four camera positions.
- **Say "static, locked-off"** if you don't want a long bridge to push in and pull back out.
- **A bad first frame can be the seed, not the words.** Re-roll that one shot with `solo`.
- **Dialogue inside a shot works** with `<d>[English] ...</d>` in the piece's text. I have not tested a line that crosses a join.

## Where it's weak

- **Pace between pieces with 5-frame holds.** A walk or a run can change speed from one piece to the next. Holding 22 fixed this in my tests. One shot can still pick an odd tempo on its own, since every shot is a fresh render: re-roll it, or give every piece a short looping motion reference as `<Video 1>`.
- **It was only ever run with the turbo LoRA.** A different turbo, or none, may behave differently at the joins. What it was tested with is on the [front page](../README.md#what-it-was-tested-with).
