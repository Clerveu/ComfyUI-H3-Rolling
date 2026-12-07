# Storyboards: several shots in one take

A single render needs none of this. It is for a take built from several pieces, written in the storyboard box. Everything in `this type` is something you can type.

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
Settings on the node. Each is also something an arm line can change.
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
