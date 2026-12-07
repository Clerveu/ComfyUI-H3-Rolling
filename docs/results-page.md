# The Royale results page

[Back to the front page](../README.md) · [The Royale box](royale.md) · [Long scenes and storyboards](long-scenes.md)

> Draft. This page is about watching, comparing and rating what a Royale run made. Setting a run up is on [the Royale page](royale.md).

## What it's for

A Royale run makes many takes of one scene: every arm, on every seed. Which setting did what across all of them is more than anyone holds in their head. The results page is built around one way of working that out:

1. **Watch and judge each take** as you go, on the things you care about: thumbs you name yourself, a 0-10 score, a note.
2. **Lay the grid out by the settings** the run changed.
3. **Colour the grid by a judgement.** Each take's frame takes the colour of what you gave it.

What comes back is a picture, not a pile of numbers. A setting that behaves the same way every time shows as a solid row or column, or as a gradient along a sweep. A setting that doesn't shows as a patchwork, which is an answer too.

The page is served by Comfy itself, so there is nothing else to install or start.

Open `/h3royale` on your Comfy's address, for example `http://127.0.0.1:8188/h3royale`. Each run's report on the box ends with the address of its own page.

What you can do with it:

- **Watch a run fill in** while it renders, and pause, stop, reorder or continue it.
- **Rate every take** with your own thumbs, a 0-10 score and a note, blind if you want, or rank them in a bracket.
- **Read the ratings as colour**: the grid laid out by any setting that differs between the arms, coloured by any one of your judgements.
- **Compare two takes** side by side or flipped in place, frame by frame, with jumps to the joins.
- **See what a take ran on**: its settings against the baseline, the prompt, and what each piece of it was sent.
- **Start something from a take**: upscale it, or open it in Comfy as the baseline of a new run.
- **Export** several takes as one side-by-side video.

## The run list

Down the left: every run, newest first, with a still, its name, when it started, its arms and seeds, and its state (done, running with a count, paused, stopped, failed).

- **Search** (`/`) looks at names, prompts, storyboards, dates, arm settings, statuses and notes.
- A run with no name is listed by its first words. Double-click a name, or use the pencil, to rename it. A run whose name is already taken gets a number added.
- A new run shows up by itself, marked NEW.

## The top of a run

```
Compare (Enter)         open the picked takes full window
Settings and prompt     the panel described below (I)
Copy ratings            every rated take's arm, seed, thumbs, score and note, as plain text
Export                  one video of several takes side by side
Load into workflow      open this run in Comfy as a new unsaved workflow
Delete run              the run and its takes; not while it is rendering
```

**Load into workflow** opens Comfy in a new browser tab with the run's workflow as a new, unsaved tab: its layout, every setting, the arms, the prompt and the storyboard. Nothing is saved or queued, and none of your saved workflows is touched.

## While a run is going

A progress strip shows how many takes are done, rendering and failed, and about how long is left.

```
Pause run        finish the take that is rendering, then stop and free Comfy; click again to undo
Stop now         stop at once; the take that is rendering is lost, its finished pieces stay in the cache
Render order     the waiting takes in the order they will render; drag one, or use its arrows
Continue         on a paused or stopped run: queue the rest as a new run with the same name
```

- **Render order** marks a take that needs a different model or LoRA set from the one before it, since that costs a reload. "The run's own order" forgets the changes.
- **Continue** makes a new run. What already finished comes back from the cache, so only the rest renders.

## The grid

One cell per take, with a still. A cell under the mouse plays; **Play all** plays every take on screen together on one clock.

- **Picking.** Click a take to pick it as A, the next as B. Shift-click picks B. Double-click opens one take alone. Only the take picked as A is heard in the grid.
- **Transport.** Play all, one frame back and forward, speed (1x, 1/2, 1/4), mute, and a scrub bar that moves every take.
- **Cell size.** `fit` makes the cells as large as fit in the window; the `size` slider sets it by hand, down to small enough to see a large run at once.
- **A take still waiting, rendering or failed** is shown as such in its cell. A rendering take shows a strip with one segment per piece; a failed one carries its error.

## From ratings to a picture of the run

This is the part of the page the rest serves. It has four steps, and each is one control in the grid's toolbar.

### 1. Name what you are judging

```
thumbs        up to four names, separated by commas: overall, hands, follows prompt
0-10 score    tick it to get a score row on every take
```

A thumb is a yes / no on one thing: up, down, or not rated. Name one for each thing you want to track separately. With no names typed there is one thumb, "overall". The score is one number per take, for when yes / no is too coarse. The names and the score switch are kept with the run.

### 2. Rate the takes

Hover a finished take in the grid (or tap it on a phone) and a card hangs below the cell:

- a `+` and a `−` for each of your thumbs; click the same one again to clear it;
- the 0-10 row, if the score is on; click the same number again to clear it;
- a note on the take.

In compare, the keys rate the side that moves, so you can rate while stepping through the run:

```
0-9      score the take
+ -      the first thumb up / down
```

Every rating is saved as you make it, in the run's folder (`ratings.json`). A take can be rated while the rest of the run is still rendering.

Two ways to keep your own expectations out of it:

- **Blind** puts the finished takes in a shuffled order that stays put, numbers them, and hides which arm each one is everywhere on the page, the settings panel included. Rate them, then untick blind: the grid goes back to its layout with the ratings in place.
- **Bracket** shuffles the finished takes and shows two at a time. Pick the better one (left / right arrow) and it goes on to the next round, until one is left. The result is a ranking of every take, kept with the run, which can be copied as text. It needs at least two finished takes.

### 3. Lay the grid out by what the run changed

```
across / down     what the columns and rows are: arms, seeds, or any setting that differs between the arms
swap (G)          swap across and down
```

By default the grid is arms across and seeds down. `across` and `down` each offer every setting that differs between this run's arms (steps, a LoRA's strength, the words in a slot, and so on). Pick one and the takes are grouped by its values, in order.

- A run that crosses two settings (`cross: steps = 6 | 10; shift = 6 | 12`) is offered as a table of one against the other: "Arrange it by steps and shift".
- When several takes land in one cell (two seeds of the same combination, or a third setting that isn't on the grid), they sit side by side inside it.
- The line under the toolbar says what is across, what is down, and what else differs that isn't on the grid.
- The layout is remembered for the run, in this browser.

### 4. Colour by a judgement

```
colour by     marks only / thumb: <each of your names> / score 0-10
```

The frame around every take takes the colour of the rating you picked.

```
a thumb       green: up        red: down        no colour: not rated
the score     a scale from red at 0, through orange, yellow and green, to blue at 10; no colour: not scored
```

Switch `colour by` from one thumb to the next to look at the same grid through each of your judgements in turn.

Some marks are on every cell whatever `colour by` is set to: a corner in green or red for your **first** thumb, the score as a small coloured number, and a dot when the take has a note.

### Reading it

With a setting across and seeds down, each column is one value of that setting on every seed:

- **A column all one colour**: that value did the same thing on every seed.
- **A gradient along a row**: the judgement moves with the setting.
- **A patchwork**: the judgement follows the seed, or something that isn't on the grid, more than it follows that setting.

Shrink the cells with the `size` slider to see the whole run as colour.

### Taking it with you

- **Copy ratings** (top of the run) copies every rated take as plain text: its arm and what the arm changes, its seed, its thumbs, score and note.
- **Export** makes one video of chosen takes side by side, each under its settings.
- In compare, the **map** (M) shows the whole run as small stills in the grid's layout, with A and B marked and the first thumb's corner on each. Click a still to put that take on screen. The map carries the first thumb's mark only; the `colour by` frames are on the grid.

## Compare

Enter, or the Compare button, opens the picked takes full window. One take alone, or two.

```
side by side / flip in place (S)     two pictures next to each other, or one place you flip between
show the other side (F)              in flip mode
prev / next, arrows                  step one side through the run while the other stays put
step this side instead (L)           swap which side stays
same seed                            left and right step through the arms on the seed of the side that stays
map (M)                              the whole run as stills under the picture; click one to put it on screen
info (I)                             settings and prompt, beside the picture
```

- Both sides run on one playhead: play, one frame back and forward (`,` `.`), speed, volume and a scrub bar.
- **Joins.** For a take made of several pieces, `[` and `]` jump to where the pieces join, and the scrub bar shows each piece and the frames a bridge holds from the shot on each side.
- In side by side, click a picture to hear that side.
- Number keys score the side that moves and `+` / `-` set its first thumb (see "Rate the takes" above).

Each side has a `...` menu:

```
Download                 the take's video file
Copy path                where the file is on the Comfy machine
Upscale                  a new run of two rows: this take, and this take with the upscale pass
Royale from this take    open Comfy with this take as the baseline of a new unsaved workflow; nothing is queued
Take off the screen      unpick it
```

- **Upscale** goes into Comfy's queue and appears in the run list by itself. The take's own pieces come from the cache, so only the upscale renders. Not offered on a take that was already upscaled.
- **Royale from this take** opens a new unsaved workflow in a new browser tab with the take's settings and seed as the baseline and no arms yet. A slot keeps the take's words as its default.

## Settings and prompt

The panel (I) shows, for the picked takes:

- **Picked takes**: each side's arm and seed, what it differs from the baseline in, every setting with the differing ones marked, how long it took and how many of its pieces came from the cache.
- **Pieces**: for each piece of the take, the exact words it was sent, small copies of the pictures it was handed under the tag its words call them by (a place or the still included), whether it got the reference video and sounds, how many frames it was rendered as and how many of those are a hidden lead-in, and what was locked into it. Above them, each join as a pair of frames: the last frame of one piece and the first shown frame of the next. Click one to go there.
- **Prompt** and **Storyboard**, with the slots marked and the words each picked arm uses for them.
- **The plan** as the box printed it.
- **Place**: the picture every take of the run happens in, when the place is on.
- **Structure lock**: the preview of who was tracked beside the drawing H3 was steered by.
- **Run note**: a line about the whole run; the search finds it.
- **Came from**: the run and take this run was started from, if it was.
- **Every arm**: the list.

## A places run

A run made with `mode = places only` has no takes (see [a place H3 draws for itself](long-scenes.md#a-place-h3-draws-for-itself)). Its page shows the four candidate places with their seeds.

```
Use this place     start the full run in that place
Four more          draw four more candidates on the next four seeds, as a new places run
```

Both go into Comfy's queue and show up in the run list by themselves.

## Export

**Export** makes one video of several takes side by side on one playhead, each under a label with what its arm changes, its arm number and its seed. The sound is the first take's.

```
A and B                         the picked takes
every arm on seed N             one seed across all arms
every finished take of the run
```

An export holds 12 takes at most. The video is downloaded and also kept in the run's folder.

## The foot of the page

- Whether words are kept with each run (`keep_words` in `h3_royale.json`).
- The size of the cache, with **clear**: empties the cache of rendered pieces, masks and places, so every piece renders again the next time it is needed.
- **old page**: the page as it was before this version, at `/h3royale/old`.

A run made with words not kept shows its settings and takes but not its prompt, storyboard or what its pieces were sent, and cannot be upscaled, continued or re-run from the page. Load into workflow still opens it, with the prompt and storyboard empty.

## Keys

```
Space        play / pause
, .          one frame back / forward
[ ]          jump to a join
arrows       move through the grid; in compare, step the side that moves
Enter        compare the picked takes
Esc          back
S            side by side / flip in place
F            show the other side
L            swap which side stays
G            swap the grid's rows and columns
I            settings and prompt
M            the map, in compare (hold to peek)
/            search the runs
0-9          score the take
+ -          its first thumb up / down
left right   in a bracket: pick the winner
```

## On a phone

The same page in a narrow window. A tap on a cell opens the rating card and the moving preview that hover opens with a mouse. Reordering the render order by dragging is mouse only; its arrow buttons work by touch.
