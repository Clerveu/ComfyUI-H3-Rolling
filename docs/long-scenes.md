# Long scenes and storyboards

[Back to the front page](../README.md) · [Install](../README.md#install) · [The Royale box](royale.md) · [The results page](results-page.md) · [Storyboard cheat sheet](../STORYBOARD_GUIDE.md) · [A full storyboard, explained](../STORYBOARD_EXAMPLE.md)

> This page is about one thing: making an H3 video that is longer than one clip, without it wearing down as it goes. It is done on the same box as everything else, [H3 Royale](royale.md): a take there is one shot, or a storyboard of many.

## What it's for

One H3 render is a single clip. The usual way to go longer is to chain: each new clip continues from the end of the one before. Every link in that chain is rendered from a render, so the errors add up as it goes: colour drifts, detail softens, the subject and the place wander. This is degradation, and the longer the chain, the worse the end looks compared with the start.

This pack exists to avoid that. You write the video down as a list of moments, press Run once, and get one continuous video back. Nothing in it is chained: every frame is at most one step away from a fresh render, so a long video does not degrade as it goes, whatever its length.

What you can do with it:

- **Make a video of any length without degradation**, from pictures and words: one repeating action held for minutes, or a scene with twenty different moments.
- **Write a scene as a storyboard**, one line per moment, each with its own length, and get it back with no cuts, or with hard cuts where you ask for them.
- **Change one moment and re-run.** Only that piece and the two joins touching it render again. Everything else comes back from the cache.
- **Change what is in the scene partway through**: a prop appears, an outfit changes, writing arrives on a board. Pictures are switched on and off per line.
- **Keep one place across every shot**, with a picture of the place, without one, or with one H3 draws for you.
- **Mix quick transitions and long continuous movement** in the same video.
- **Upscale the whole thing** in a second pass that reuses the pieces already rendered at preview size.

- **Compare any of it.** The settings on this page can each be an arm, so two ways of joining a scene render on the same seeds side by side.

What it does not do: no timeline to drag things on, no trimming, no loops, no stopping to approve a clip before the next one renders.

## What it looks like

**A storyboard: writing on a chalkboard** (3 shots, 2 bridges, 35 seconds, upscaled). The room's reference picture changes twice, each time through a bridge.

https://github.com/user-attachments/assets/0ee637ae-1e98-4204-a992-8fc59c5cca1a

**No wear over a long run** (16 shots and 15 bridges of 5 seconds each, one prompt, 2 minutes 34 seconds). The picture at the end looks like the picture at the start, which is what this one is here to show. It was made before the 22-frame holds existed, so her pace wanders from piece to piece. What fixed that is under [Misc development notes](#misc-development-notes).

[![The 16-shot run through the upscale pass, with a label on every piece](https://img.youtube.com/vi/zM0mxxwC2h8/hqdefault.jpg)](https://youtube.com/shorts/zM0mxxwC2h8)

Through the upscale pass, with a label on every piece. Opens on YouTube.

Everything on this page was made with `Minimax-h3_Singularity_ref2va_Pruned_v1.3_int8` and the 4-step turbo LoRA at strength 1: er_sde, beta, 6 steps, 864x480 or 480x864 for the first pass, and the 3D latent upscaler to 1.5 MP with 2 steps at 0.4 denoise where a clip says upscaled. On an RTX 5090 the 35-second chalkboard scene took about 7 minutes, and about 12 more for the upscale pass.

## How it works

The video is a list of pieces: shots, with a bridge between two of them wherever one should flow into the next.
A shot straight after a shot (`>` then `>`) is a hard cut, in picture and sound.

- A **shot** is an ordinary H3 render from your pictures and its own words. It knows nothing about the pieces around it.
- A **bridge** is rendered afterwards, between two finished shots. Its first frames are the real last frames of the shot before it and its last frames are real frames of the shot after it, locked in place. H3 fills in everything between. So it leaves one shot and arrives in the next without a cut.
- **A bridge is only rendered once both of its shots exist, and nothing is ever rendered from a bridge.** That is what stops degradation: no render is ever copied forward a second time, so nothing builds up. The order is shot 1, shot 2, bridge 1, shot 3, bridge 2 and so on, so the finished video fills in from the front.
- Both kinds are real stretches of video with their own action. In the chalkboard clip the writing happens in the bridges.
- **How a bridge holds a shot's frames.** With `bridge method` on `mask`, the shot's own latent frames, and the matching stretch of its sound, are written straight into the bridge's starting latent and masked off, so the sampler leaves them alone. They decode as very nearly the same frames (within a couple of brightness levels in my test), which is why the joins can be plain cuts. On `keyframe` they are handed to H3 as guides instead, and each join is a 5-frame crossfade.
- **Hard cuts.** Two shots in a row share nothing: the second starts on the frame after the first ends, and the sound cuts with the picture. A bridge can also hold one of its shots only (`hold start`, `hold end` on its line): the other side is a hard cut, with no shared frames, no crossfade and no colour easing at that end, and that shot plays to its last frame.
- **Lengths come in H3's steps**: 17 frames at a time plus 5, at 24 frames a second. So a piece is 22, 39, 56 frames and so on, and 22 is the shortest. A length you type is moved onto one of those, and the plan says so when it does.

Two things H3 does at a join, and what the pack does about each:

- **A bridge arrives 17 frames into the next shot, not on its first frame.** H3 does not always start a clip in motion: the first few frames of a fresh render can hesitate. Nobody sees that at the head of a clip watched by itself, but a bridge that has to arrive on those frames slows into them and then jumps. So every shot after the first renders 17 extra frames at its start that are never shown, and the bridge arrives on the frames after them, where the shot is in full motion (`lead-in on later shots`, on by default). The number behind it: across the 15 joins of one run, the first frame-to-frame step of a freshly rendered shot was often a held frame, moving as little as 0.08 of the normal amount, sometimes with a second one at frames 5 to 6.
- **A bridge's colours are eased onto its two shots** (`bridge colour easing`, on by default). Inside a bridge, where the frames H3 drew meet the frames locked in from a shot, there is a small step in brightness: 2.95 levels out of 255 at the arriving end, measured on one join. The easing fits a colour curve at each end of the bridge and blends between them, which took that step to 0.6. If one end of a bridge shows a clearly different picture from its shot, that end is left alone.

## The simplest use

No storyboard at all. Type a prompt into the **H3 Royale Words** box, wire your pictures into the Royale box, and set **shots** to 3 under "Long scenes". The prompt goes to three shots as typed, with a bridge between each pair.

**A long video, re-made piece by piece.** Pick the video on the Royale box as the `reference video file` (the `Set in / out…` button opens it in a window to scrub and set where it starts and ends), point at it in the prompt as `<Video 1>`, and leave **shots** at 0. The box makes as many shots as it takes to fill the video from its in to its out, `shot_seconds` each with a bridge between each pair, and cuts the last shot to fit. Every shot and bridge is handed its own stretch of the video, and of its sound with `audio = source`. Set `aspect_ratio` to `Same as the video` for the video's own shape.

`<Picture 1>` in the prompt is the first picture in the media loader. A run can have any number of pictures, and of videos and sounds from the loader; each shot and bridge is handed up to nine pictures, three videos and three sounds. A loader video or sound is handed to H3 whole, and the prompt says what it is for. That is a different thing from the long video above, which is cut into a stretch for each piece.

## Writing a storyboard

The Words box has two areas. The **prompt** holds what is true for the whole video: who is in it, where, how the camera sees them, the style. The **storyboard** holds what happens, one line per piece. Put `{beat}` in the prompt where "what happens" belongs.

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

`>` starts a shot and `~` starts a bridge. A bridge goes between two shots and the list starts and ends on a shot; anything else is refused with the piece named. What comes back is one video of about 15 seconds with no cut in it. A shot straight after a shot is a hard cut.

What each kind is given:

- A shot gets the prompt, its own line and its pictures. It is not shown the pieces before or after it.
- A bridge gets the same, plus the end of the shot before it and the start of the shot after it, which it has to leave from and arrive at.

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
hold start                on a bridge: it holds the shot before only, and ends on a hard cut to the next shot
hold end                  on a bridge: a hard cut in from the shot before; it holds the shot after only
image 2                   start handing picture 2 over, from this piece on
-image 1                  stop handing picture 1 over, from this piece on
video 2 / -video 2        the same for a video in the media loader (it brings its paired soundtrack)
audio 4 / -audio 4        the same for a sound in the media loader, by the loader's number
pin audio 4 frame 48      on a shot: the loader's sound 4 anchored from that frame on
copy audio 4              on a shot: sound 4 is that shot's sound, the recording itself (above the first shot: the whole take's)
keystone on / off         on a shot: open the way shot 1 opened, or not
pin image 3 first         on a shot: lock picture 3 onto its first frame (also last, or frame 48)
```

A length a line doesn't give comes from `shot_seconds` and `bridge_seconds` on the box.

The full list, with the lines for describing your pictures once so the box writes the matching prompt lines per piece, is in the [storyboard cheat sheet](../STORYBOARD_GUIDE.md). One scene of nineteen pieces with every setting in use and the reason for each is in [STORYBOARD_EXAMPLE.md](../STORYBOARD_EXAMPLE.md); that page is also the one to hand an agent that will write storyboards for you.

## Things you can do with it

### Change one piece without rendering the rest

Every piece is kept in a cache. A shot depends on its own words, length, pictures and seed, and on the model and settings it was rendered with; a bridge on those plus the shots it holds (both, unless its line says `hold start` or `hold end`). Change one shot and run again: that shot and the bridges that hold it render, the rest comes back at once. The box's report says, for each take, how many pieces were rendered and how many came from the cache; the results page shows the same on the take.

The same cache serves every arm: a piece two arms share renders once.

Shot 1 is the exception when `{still}` or `keystone` is in use: every later piece was handed something taken from shot 1, so changing shot 1 renders all of them again.

To try a moment by itself, put `solo` on its line, then `take 2`, `take 3` until you like it. Take `solo` off and the full run picks that take up without rendering it again. A solo piece renders without the `{still}`, and without the keystone unless it is run together with shot 1; the plan says so.

The cache is in Comfy's user folder (`h3_royale_cache`), capped at 8 GB, oldest out first. Where it lives and how big it gets are set in `h3_royale.json` in the same folder.

### Change the scene through a bridge

Pictures stay in play from piece to piece until a line says otherwise. To change a picture through a bridge, the switch goes on the shot after the bridge:

```
> She stands at the counter in her dressing gown.
~ She pulls on the coat from the hook by the door.
> image 2 -image 1 She stands at the counter in the coat.
```

The bridge still has the old picture, but it ends locked to a shot made from the new one, so it has to get there. The chalkboard clip is made this way.

### Keep the place the same

Not chaining has a cost: every shot is drawn fresh from its pictures and words and has never seen the others, so a place that only exists in words is drawn again each time and does not match. Four ways to give every shot the same place:

- **A picture of the place.** Wire it in and say what it is in the prompt. Every piece gets it.
- **A place H3 draws for itself.** No picture needed: the box draws the empty place from your words before any take and hands that picture to every piece of every arm. Described in full below.
- **`{still}`.** Write a line like `{still} shows the place and how the camera frames <Subject 1> in it.` in the prompt. Shot 1 renders without that line, a frame is cut from its middle, and every later piece is handed that frame as one more picture. `{still 2}` does the same starting from a photo: `picture 2` goes to shot 1 only, and after that the frame of shot 1 stands in under the same tag. That is the one to use when you have a picture of the place but don't want every shot copying the picture's framing: the picture shapes shot 1, and the later shots follow shot 1, camera and all.
- **`keystone`** (Geiru Keystone, from roycho87's Geiru Context Suite). Shot 1's first frame is locked into the hidden start of every later shot, so each shot opens the way shot 1 did. One shot can say `keystone on` or `keystone off` on its line. It relies on `lead-in on later shots` being on: with that off, the locked frame is in view.

The still counts as one of H3's nine pictures, and so does a place. On the results page, the per-piece view shows which pictures each piece was handed, the still and the place included.

### A place H3 draws for itself

Turn on `place` and describe an empty location in `place_prompt`. Before any take, the box renders one 3-second clip from those words alone, with the baseline's settings and the scene's pictures, and hands its middle frame to every take of every arm as one more picture. `{place}` in the prompt or storyboard becomes that picture's tag.

```
place = on
place_prompt        the room, the light, where the camera sits, and that no people are visible
{place}             in the prompt: <Subject 2> is the den in {place}.
place_seed = -1     the run's seed; any other number is that seed
+ add a place       a second or third place with its own words and seed: {place 2}, {place 3}
```

- Because it is drawn once, ahead of the takes, every shot of every arm is handed the identical picture.
- The place takes the picture number after the last picture in the loader. It is drawn with every loaded picture, so with a place on a run can have nine pictures at most.
- **Choosing one.** `mode = places only` draws four candidates, on `place_seed` and the next three seeds, and stops. On the [results page](results-page.md#a-places-run), **Use this place** starts the run in one of them and **Four more** draws the next four.
- **Several places.** Each further place is a picture like any other: a storyboard line hands it over or not with `image 4` / `-image 4`, by its number. The plan says which number each place took.
- With the switch off, `{place}` is sent as typed and the plan says so.

### Choose how hard a bridge grips: 5 frames or 22

`bridge_hold` on the box, or `hold 5` / `hold 22` on one bridge's line, or `hold = 5 | 22` as an arm to see both.

- **5 frames**: the bridge holds the last 5 frames of the shot before it and 5 frames of the shot after it. That fixes where things are at the join, but 5 frames is too little for H3 to read how fast they are moving, so the pace can change from one piece to the next.
- **22 frames**: it holds 22 at each end, enough for H3 to pick up the motion and carry the same pace across the join. It also starts 17 frames before the shot's end and draws that ending itself, because the last frames of a clip tend to be stiff.

Held frames come out of what a piece adds to the video. With 22, a 5 second bridge adds about 3.3 seconds of its own, and no shot or bridge can be much shorter than 3 seconds; the box stops with a message naming the piece if one is.

### Upscale afterwards

`upscale_pass` runs a latent upscale and a short polish on each piece. Pieces you already rendered at preview size are reused, and the `{still}` is the same frame with the upscale on or off. Needs the Minimax H3 Latent Upscaler pack.

### Check before you render, and check afterwards

- `mode = plan only` lists every arm and its pieces, the exact words shot 1 is sent, and any warnings, such as a line that mentions a picture it isn't being handed. Nothing renders.
- `frame_labels` burns the piece name and frame number into every frame, with the frames a bridge shares with a shot in yellow and a bridge's own frames in orange.
- On the results page, `[` and `]` jump to each join, and the per-piece view shows every join as a pair of frames and what each piece was sent.

## Settings on the box

Under "Long scenes" in the Royale panel, with the line an arm uses to change each.

```
shots                     how many shots, when the storyboard has no pieces (0: one shot, or with a reference video as many as fill it)
bridge_seconds            a bridge's length when its line doesn't give one (5)       arm: bridge seconds = 3 | 5
bridge_hold               5 frames / 22 frames                                       arm: hold = 5 | 22
keystone                  off / on                                                   arm: keystone = on | off
same_seed                 off: shot N uses seed + N - 1 and bridges count up from seed + 50000
                          on: every shot and bridge renders on the take's seed       arm: same seed = on | off
lead-in on later shots    on: 17 hidden frames ahead of every later shot             arm: lead in = on | off
bridge colour easing      on: a bridge's colours are eased onto its two shots        arm: bridge colour = on | off
bridge method             mask: the shots' own frames, plain cuts
                          keyframe: guides, and a 5-frame crossfade at each join     arm: bridge method = mask | keyframe
```

Elsewhere in the panel:

```
shot_seconds              under "Size and length": a shot's length when its line doesn't give one (5)
upscale_pass              under "Upscale"
frame_labels              under "For review"
place, place_prompt, place_seed, more places      under "The place"
```

## Misc development notes

- **Longer pieces tend to be paced better.** As a rule of thumb, the longer the clip, the more likely H3 paces the movement correctly. That is how H3 times things, not something this pack does. Very short pieces spend most of their length getting into and out of their neighbours.
- **Size each piece by what happens in it.** Two big chalk words took about 11 seconds. Asked to do it in less, the letters appeared faster than the hand moved.
- **A place picture carries the room, not the camera.** Without a framing sentence that every piece shares, four shots gave four camera positions.
- **An odd shot can be the seed, not the words.** Every shot is a fresh render, so now and then one opens on a bad frame or picks its own tempo. Re-roll that one shot (`take 2` on its line, with `solo` to render only it) before rewriting anything.
- **Dialogue inside a shot works**, with `<d>[English] ...</d>` in the piece's text.

**How much a bridge holds: 5 frames, then 22.** The same four shots of a run. First clip: bridges holding 5 frames. Second clip: only the bridges rendered again, each holding 22. Shots 1, 2 and 4 are the same footage in both; shot 3 was re-rolled for the second, because the original ran slow on its own from its first frame. For continuous movement like this, 22 is the one to use.

https://github.com/user-attachments/assets/62d54fe1-e925-4860-9c72-f95f684e1957

https://github.com/user-attachments/assets/850a3040-8ac4-43b3-b3c5-6fea8c98048a

**Where a bridge lands in the next shot.** One join, side by side: on the left the bridge arrives on the next shot's first frame, on the right it arrives 17 frames in. Normal speed, then quarter speed. This was the main thing that broke. Arriving on the first frame jumped on about a third of joins with a moving subject, and only ever where a bridge arrived, never where it left. My first fix was rendering the bridge again on new seeds until one landed well, which was a lottery. Arriving 17 frames in ended it with no re-rolling, and the pack now always does that.

https://github.com/user-attachments/assets/406c9ef6-9f9d-4e9b-b216-98f544d8d3b2

**A motion reference, with 5-frame holds** (5 pieces, 25 seconds). Before the 22-frame holds, the way to steady the pace was a short looping clip of a plain mannequin running, given to every piece as `<Video 1>`. It took most of the pace change out, not all of it, and a reference video makes every piece slower to render. The 22-frame holds do more of this job for less.

https://github.com/user-attachments/assets/47e4372d-9444-4cbc-a911-220240a6fd14

**A motion reference on top of the 22-frame holds** (4 shots, 3 bridges, 28 seconds). The two stacked: the holds carry the pace across each join, and the reference gives every piece the same stride to follow.

https://github.com/user-attachments/assets/0f1075dc-0db4-4c43-9941-6660f2996585
