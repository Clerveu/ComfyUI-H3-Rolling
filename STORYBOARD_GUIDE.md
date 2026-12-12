# Storyboards: one video from several shots

A single render needs none of this. Use it when you want one continuous video that is longer than a single H3 clip, or one where different things happen in different stretches.

## What you can do with it
- Write a scene as a list of moments, one line each, and get them back as one video with no cuts.
- Cut hard from one moment to the next where you want a cut, and flow everywhere else.
- Give each moment its own length, its own pictures and its own seed.
- Re-roll one moment without rendering the rest again.
- Change what is in the scene partway through, such as a prop, an outfit or the room.

## The idea: two boxes that work together
The H3 Royale Words box has a **prompt** and a **storyboard**.
- **The prompt** holds what is true for the whole video: who is in it, where they are, how the camera sees them, the style. You write it once.
- **The storyboard** holds what happens, one line per piece of the video.
- Put `{beat}` in the prompt at the spot where "what happens" belongs. For each piece, the node sends H3 the whole prompt with that piece's line dropped in where `{beat}` is.

So every piece gets the same who, where and camera, and its own action. If something changes during the video, it belongs in a storyboard line and not in the prompt.

## A complete example
One picture is in the media loader: a photo of the woman.

The prompt:
```
<Subject 1> is the 30 year old woman in <Picture 1>.
A static, locked-off view of a small kitchen in morning light. <Subject 1> stands at the counter. {beat}
```

The storyboard:
```
> She fills the kettle at the tap and sets it on the stove.
~ She takes a mug down from the shelf and spoons coffee into it.
> She pours the hot water into the mug and stirs it.
```

Each line starts with a marker: `>` is a **shot** and `~` is a **bridge**. A bridge goes between two shots, and the list starts and ends on a shot. A shot straight after a shot is a hard cut.

What H3 is sent for the first piece:
```
<Subject 1> is the 30 year old woman in <Picture 1>.
A static, locked-off view of a small kitchen in morning light. <Subject 1> stands at the counter. She fills the kettle at the tap and sets it on the stove.
```

What comes back is one video of about 15 seconds: she fills the kettle, gets the mug and the coffee, pours and stirs, with no cut between them. Set mode to plan only to see the pieces and the exact words before anything renders.

## Shots and bridges: what the two markers mean
- A **shot** is rendered by itself, from the pictures and its own words. It knows nothing about the pieces around it.
- A **bridge** is rendered afterwards, between two finished shots. It starts on the last frames of the shot before it and has to arrive at the first frames of the shot after it, so it joins them without a cut.
- Both are real stretches of video with their own action. A bridge is not a quick transition.
- Two shots in a row, with no bridge between them, are a **hard cut**: the picture and the sound change on one frame.
- Nothing is ever made from a bridge, so a long video doesn't wear down as it goes.

What that means when you write:
- A shot starts fresh, so say where the person is and what they are doing, even if the line before already did.
- A bridge knows where it has to end up. Anything that changes the scene, such as writing on a board or putting on a coat, goes in a bridge, and the shot after it carries on with the change in place.
- Give each piece one action, and a length that fits it. Too short and the action is rushed; too long and H3 pads it.

## Without a storyboard
- `shots` on the node: at 0 with a reference video picked, as many shots as it takes to fill that video, the last one cut to fit. Or leave the storyboard empty and set this to 3, and the prompt is sent as it is to three shots with a bridge between each pair. Good for one repeating action held for a long time

## Tuning one piece
Settings go right after the marker, in lowercase, before the words.

```
> 7s She fills the kettle at the tap and sets it on the stove.
~ 11s hold 22 She walks across the kitchen to the shelf and takes a mug down.
> take 2 She pours the hot water into the mug and stirs it.
```
- `7s` / `158f` this piece's length, in seconds or frames. It snaps to the nearest length H3 can make
- `take 2` another roll of this piece only. The rest comes back from the cache
- `seed 5001` this exact seed for this piece
- `solo` render only this piece, to try it by itself. A bridge brings its two shots
- `hold 5` / `hold 22` on a bridge: how much of its two shots it holds on to. 22 when a movement has to keep its pace across the join

## Hard cuts
A bridge flows one shot into the next. Where you want a cut instead, leave the bridge out, or let it hold one side only.

```
> She fills the kettle at the tap and sets it on the stove.
> A close view of the kettle on the stove as it starts to steam.
~ hold end She takes a mug down from the shelf and spoons coffee into it.
> She pours the hot water into the mug and stirs it.
```
- `>` straight after `>` a hard cut between the two shots, in picture and sound
- `hold start` on a bridge: it flows out of the shot before it and ends on a hard cut to the next shot
- `hold end` on a bridge: a hard cut in from the shot before it, then it flows into the next shot
- `hold 22 hold end` either one goes with `hold 5` / `hold 22`
- A side that is cut shares no frames: the pieces follow each other, and changing the shot on that side doesn't render the bridge again.
- A bridge that is cut into (`hold end`) starts fresh, as a shot does: say where the person is and what they are doing.

## Changing pictures along the way
Pictures stay in play from piece to piece until you say otherwise.

```
> She stands at the counter in her dressing gown.
~ She pulls on the coat from the hook by the door.
> image 2 -image 1 She stands at the counter in the coat.
```
- `image 2` hand picture 2 to this piece and every piece after it
- `-image 1` stop handing picture 1 over, from this piece on
- The switch goes on the shot after the change. The bridge before it keeps the old picture and arrives at a shot made from the new one.
- `video 2` / `-video 2` and `audio 4` / `-audio 4` do the same for the media loader's videos and sounds, by the numbers the loader shows. A video brings its paired soundtrack with it; `-audio 1` drops just the soundtrack. Each is handed to H3 whole, and the prompt says what it is for (edit, continue, structure; `fully_copy`, `reference`). H3 takes 3 videos and 3 sounds on their own in a piece
- `pin image 3 first` on a shot: lock picture 3 onto that shot's first frame. Also last, or a frame number
- `pin source first` on a shot: the source video, starting on that shot's first frame
- `pin audio 4 frame 48` on a shot: the media loader's sound 4, from its start, anchored from that frame on. H3 is steered to it there
- `copy audio 4` on a shot: sound 4 is that shot's sound, the recording itself, from the shot's first frame

## Describing the pictures once
Optional, above the first line of the storyboard. Say what each picture is, and the node writes the matching lines into every piece's prompt for the pictures that piece has. It saves rewriting them when pictures come and go.

```
image 1: <Subject 1> is the woman from the sheet <Picture>.
  keep: her appearance and clothing from <Picture>
image 2, 3: <Subject 2> is the kitchen in <Picture>.
start: image 1, image 2
```
- `start:` which pictures the first piece has. Left off, every picture loaded. Videos and sounds from the loader go in the same line: `start: image 1, video 1, audio 2`
- `video 1:` and `audio 2:` lines describe a loader video or sound the same way, with `<Video>` / `<Audio>` for its tag. A `keep:` under one is written into retention_analysis as typed (`keep: fully_copy - reused 1:1 as the complete audio track`); without one, no retention line is written for it
- A picture with no description is just handed over.

## Videos and sounds from the media loader
The loader's videos and sounds work the way its pictures do: any number loaded, each shot handed the ones it needs, by the numbers the loader shows on its slots. Each is handed to H3 whole, and the prompt says what it is for.

```
video 1: <Video> is the source video for the target video edit.
audio 1: <Audio> is the synchronized audio track of <Video 1>.
  keep: fully_copy - <Audio> is reused 1:1 as the complete final audio track
audio 3: <Audio> is the voice-timbre reference for <Subject 1> (S1).
  keep: reference - its timbre guides the delivery without copying the signal
start: image 1, video 1, audio 3

> 8s
The target video is an edited version of <Video 1>. She turns to the window.
> 8s -video 1 video 2 audio 4
She walks out, paced like <Video 2>, over the music of <Audio 4>.
```
- `video 2` hand video 2 to this piece and every piece after it, with its paired soundtrack if it has one. `-video 2` stop
- `audio 4` the same for a sound. `-audio 1` on a paired soundtrack drops the sound and keeps the video
- `<Video 2>`, `<Audio 4>` typed as the loader numbers them. Each piece gets them rewritten to what H3 calls them there
- The loader counts sounds in this order: the soundtracks of videos set to `paired`, then the sounds on their own (a video set to `alone` gives one)
- H3 takes 3 videos and 3 sounds on their own in a piece. More is refused, with the lines to type
- No `keep:` under a video or a sound, no retention line: copy or reference, edit or structure are yours to say
- `copy audio 4` on a shot's line puts the recording itself into that shot from its first frame, and the picture is drawn to fit it (lip-sync to a line, a music bed that must not change). Longer than the shot, it is cut at the shot's end; shorter, H3 makes the rest. On a line of its own above the first shot it is the whole take's sound, running along every shot and bridge
- `pin audio 4 frame 48` on a shot's line anchors the sound from that frame of the shot on: H3 is steered to it there and still makes the sound itself
- Nothing is fitted to the shot: make a clip the length the shot needs

## Lengths and joins
Settings on the node. Each is also something an arm line can change.
- `shot seconds = 5` a shot's length when its line doesn't give one
- `bridge seconds = 3` the same for a bridge
- `hold = 5 | 22` how much of each shot a bridge holds. 5 for short transitions; 22 for continuous movement that has to keep its pace
- `same seed = on` every shot and bridge renders on the take's seed (off: each piece counts up from it)
- `lead in = off` later shots render from their first shown frame (on: 17 hidden frames ahead of it)
- `bridge colour = off` a bridge's colours aren't eased onto its two shots
- `bridge method = keyframe` a bridge gets its shots as guides and each join is a crossfade (mask: their own frames, plain cuts)

## Keeping the place the same from shot to shot
Each shot is drawn fresh, so a room that is only described in words can come out different each time. Three ways to hold it:
- A picture of the place: wire one in and say so in the prompt. Every piece gets it.
- `keystone = on` on the node (Geiru Keystone, from roycho87's Geiru Context Suite): shot 1's first frame is locked into the hidden start of every later shot, so every shot opens the way shot 1 did. For one act in one spot. Off when people move or change and stay changed
- `{still} shows the place and how the camera frames <Subject 1> in it.` a line of its own in the prompt: a frame from the middle of shot 1 is handed to every later piece
- `{still 2} is a bedroom, used as the environment.` the same, starting from a photo: picture 2 goes to shot 1 only, and every later piece gets a frame of shot 1 under the same tag
- `keystone on` / `keystone off` on a storyboard line: for that shot only

## When a piece comes out wrong
- Put `take 2` on its line and queue again. Only that piece and the bridges that hold it render.
- To look at it alone first, add `solo`.
- If a bridge jumps into the next shot, check that its words end where that shot's words begin.
- A full scene with every setting in use and the reason for each: `STORYBOARD_EXAMPLE.md` in the pack.
