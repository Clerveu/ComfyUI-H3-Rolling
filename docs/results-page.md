# The Royale results page

[Back to the front page](../README.md) · [The Royale box](royale.md) · [Long scenes and storyboards](long-scenes.md)

> This page is about watching, comparing and rating what a Royale run made. Setting a run up is on [the Royale page](royale.md).

## What it's for

A Royale run makes many takes of one scene: every arm, on every seed. Which setting did what across all of them is more than anyone holds in their head. The results page is built around one way of working that out:

1. **Watch and judge each take** as you go, on the things you care about: thumbs you name yourself, a 0-10 score, a note.
2. **Lay the grid out by the settings** the run changed.
3. **Colour the grid by a judgement.** Each take's frame takes the colour of what you gave it.

What comes back is a picture, not a pile of numbers. A setting that behaves the same way every time shows as a solid row or column, or as a gradient along a sweep. A setting that doesn't shows as a patchwork, which is an answer too.

The page is served by Comfy itself, so there is nothing else to install or start.

Open `/h3royale` on your Comfy's address, for example `http://127.0.0.1:8188/h3royale`. Each run's report on the box ends with the address of its own page.


![The results page on one run: the runs list on the left, the toolbar and the grid of takes](media/results-page.png)

What you can do with it:

- **Watch a run fill in** while it renders, and pause, stop, reorder or continue it.
- **Rate every take** with your own thumbs, a 0-10 score and a note, blind if you want, or rank them in a bracket.
- **Read the ratings as colour**: the grid laid out by any setting that differs between the arms, coloured by any one of your judgements.
- **Compare two takes** side by side or flipped in place, frame by frame, with jumps to the joins.
- **See what a take ran on**: its settings against the baseline, the prompt, and what each piece of it was sent.
- **Start something from a take**: upscale it, or open it in Comfy as the baseline of a new run.
- **Export** several takes as one video, or several, in the layout and size you choose.

## The run list

Down the left: every run, newest first, with a still, its name, when it started, its arms and seeds, and its state (done, running with a count, paused, stopped, failed).

- **Search** (`/`) looks at names, prompts, storyboards, dates, arm settings, statuses and notes.
- A run with no name is listed by its first words. Double-click a name to rename it. A run whose name is already taken gets a number added.
- A new run shows up by itself, marked NEW.
- After a click in the run list, the up and down arrows browse the runs; after a click in the grid they move through the grid again.

## Where a run's buttons are

There is no bar across the top. The toolbar folds away to a thin strip marked Controls (the small arrow at its left), as the run list and Info do at the sides. It has three blocks: Layout at the left, Heatmap (with the map) in the middle, Rating at the right. The run's name and the buttons that act on the run are in the bar at the bottom.

```
A/B Compare             in Rating: open the picked takes full window (Enter)
Info (I)                the strip at the right edge: opens the settings and prompt panel described below, beside the grid
Export                  several takes as one video, or several
Load into Workflow      open this run in Comfy as a new unsaved workflow
Delete Run              the run and its takes; not while it is rendering
```

**Load into workflow** opens Comfy in a new browser tab with the run's workflow as a new, unsaved tab: its layout, every setting, the arms, the prompt and the storyboard. Nothing is saved or queued, and none of your saved workflows is touched.

## While a run is going

A progress strip shows how many takes are done, rendering and failed, how long the run has been going and about how long is left. The time left counts only the pieces that will actually render. Before the run has rendered a piece it goes by this machine's earlier runs, and from its first piece on by this run's own speed.

https://github.com/user-attachments/assets/e111bee1-0181-4967-970f-2596fbe4a603


```
Pause run        finish the take that is rendering, then stop and free Comfy; click again to undo
Stop now         stop at once; the take that is rendering is lost, its finished pieces stay in the cache
Render order     the waiting takes in the order they will render; drag one, or use its arrows
Continue         on a paused or stopped run: queue the rest as a new run with the same name
```

- **Render order** marks a take that needs a different model or LoRA set from the one before it, since that costs a reload. "The run's own order" forgets the changes.
- **Continue** makes a new run. What already finished comes back from the cache, so only the rest renders.

## The grid

One cell per take, always, with a still. A cell under the mouse plays; **Play all** plays every take on screen together on one clock. The column and row heads say what each take is, so the cell itself carries no arm or seed: under the still is a strip that holds the take's note (with **display notes** on, one line) and its score.

- **Picking.** Click a take to pick it as A, the next as B; with both picked, a click replaces the side that moves. Click a picked take to unpick it: the other keeps its letter, and the next click fills the empty one. Shift-click picks B. Double-click opens one take alone. With one take picked, it is the one heard in the grid, moved by the arrows and rated by the keys.
- **Headers.** The ▸ in the grid's top-left corner opens the column and row heads to their full text, for when the cells are too small to show a setting in full; ▾ cuts them back.
- **Transport.** Play All, one frame back and forward, speed (1x, 1/2, 1/4), mute, and a scrub bar that moves every take.
- **Cell size.** `Auto-Fit` makes the cells as large as fit in the window; the `Size` slider sets it by hand, down to small enough to see a large run at once. The mouse wheel on the slider, or Ctrl and the wheel over the grid, changes it too.
- **A take still waiting, rendering or failed** is shown as such in its cell. A waiting or rendering take shows a strip with one segment per piece: grey to render, orange rendering, green rendered, blue already in the cache, faded blue rendered by an earlier take of this run. A rendering take also says about how long it has left. A waiting take gets its strip once the run has loaded its model file and text encoder (at the start of its first take for most runs); a failed one carries its error.

## From ratings to a picture of the run

This is the part of the page the rest serves. It has four steps, and each is one control in the grid's toolbar.

### 1. Name what you are judging

```
0-10              a score row on every take, always there
Custom Thumbs     up to four names, separated by commas: overall, hands, follows prompt
```

The score is one number per take. A thumb is a yes / no on one thing: up, down, or not rated; name one for each thing you want to track separately. With no names typed there are no thumbs. The names are kept with the run.

### 2. Rate the takes

Hover a finished take in the grid (or tap it on a phone) and a card hangs below the cell, with how long the take took at the bottom:

- the 0-10 row; click the same number again to clear it;
- a `+` and a `−` for each of your thumbs; click the same one again to clear it;
- a note on the take.

https://github.com/user-attachments/assets/97b21125-9320-42f2-a75e-b17b140d0799

In compare, the keys rate the side that moves, so you can rate while stepping through the run:

```
0-9      score the take
+ -      the first thumb up / down
```

Every rating is saved as you make it, in the run's folder (`ratings.json`). A take can be rated while the rest of the run is still rendering.

Two ways to keep your own expectations out of it:

- **Blind Rating** puts the finished takes in a shuffled order that stays put, numbers them, and hides which arm each one is everywhere on the page, the settings panel included. Rate them, then untick blind: the grid goes back to its layout with the ratings in place.
- **Bracket Rating** shuffles the finished takes and shows two at a time. Pick the better one (left / right arrow) and it goes on to the next round, until one is left. The result is a ranking of every take, kept with the run, which can be copied as text. It needs at least two finished takes.
- **Clear Ratings** clears every rating of the run after asking: thumbs, 0-10 scores and the bracket's ranking. Notes and the thumbs' names stay.

https://github.com/user-attachments/assets/72fdbf25-8370-4add-89ce-b16b3ce9fd87

### 3. Lay the grid out by what the run changed

```
Across            a setting that differs between the arms: one column per value
Down              (nothing), or another of those settings
swap (G)          swap across and down, when down is a setting
```

`across` and `down` offer only the settings that differ between this run's arms (steps, a LoRA's strength, the words in a slot, and so on), never arms or seeds, in the order they were typed into the arms box. Across starts on the first, down on the second. A LoRA is named by its file.

https://github.com/user-attachments/assets/455d8be7-5d01-4341-8939-7c8f1c53cf64

- Everything else that differs between the takes becomes more rows, under the down setting: `steps 8 · seed 1`, `steps 8 · seed 2`. Each cell is one take.
- Settings that always change together count as one choice, named for both (`steps + shift`).
- A control arm is its own column, beside the baseline's.
- A combination that wasn't rendered is left empty; nothing is drawn for it.
- On an axis, off, none and a setting the baseline doesn't have come first, then numbers in order.
- A run with one row of more than six takes wraps it to fit; each cell then says its value.
- The layout is remembered for the run, in this browser.

### 4. Colour the map by a judgement

```
Heatmap Color      0-10 / thumb: <each of your names> / nothing; starts on 0-10
the map            in the middle of the toolbar: one block per take, in the grid's layout, in those colours
Heatmap on Clips   the same colours on the clips' frames (off at first)
Display Notes      each take's note in the strip under its clip (off at first)
```

```
a thumb       green: up        red: down        grey: not rated
the score     red at 0, through orange and yellow to about 7, then green, teal and blue at 10; grey: not scored
```

Hover a block for its setting, score and note. Clicking a block does what clicking its clip does. Switch `Heatmap Color` from one thumb to the next to look at the same run through each of your judgements in turn.

https://github.com/user-attachments/assets/97b21125-9320-42f2-a75e-b17b140d0799

Below: three thumbs of my own (`face, clothes, balls`), `Heatmap Color` set to the face thumb with the colours on the clips, and notes showing. Every karras take is red, and so is most of the simple row.

![A run of four samplers against three schedulers, framed in red and green by the face thumb, with a note under each take and the rating card open under one](media/thumbs.png)

### Reading it

With a setting across and seeds down, each column is one value of that setting on every seed:

- **A column all one colour**: that value did the same thing on every seed.
- **A gradient along a row**: the judgement moves with the setting.
- **A patchwork**: the judgement follows the seed, or something that isn't on the grid, more than it follows that setting.

The map shows the whole run as colour at once, whatever the size of the cells.

### Taking it with you

- **Copy Ratings** (in the toolbar, with the other rating controls) copies every rated take as plain text: its arm and what the arm changes, its seed, its thumbs, score and note.
- **Export** makes a video of chosen takes on one playhead, each under its settings.
- In compare, the **map** (M) shows the whole run as small stills in the grid's layout, framed in the `Heatmap Color` colours, with A and B marked. Click a still to put that take on screen.

What I mostly do with Copy ratings is paste it into a chat with an assistant and ask what's going wrong. Twelve lines of thumbs and notes is a small enough thing for it to read all at once, and it is quicker than I am at seeing which setting the bad ones share. This is the run in the picture above:

![The copied ratings pasted into Claude Code, and its answer: it's the scheduler, and the sampler hardly matters](media/copy-ratings-claude.png)

## Compare

Enter, or A/B Compare in the toolbar, opens the picked takes full window. One take alone, or two.

https://github.com/user-attachments/assets/ae1175cc-4ec1-40c9-9682-415f15778a5c


```
Side by Side / Overlay (S)           two pictures next to each other, or overlaid in one place
Show A / Show B (F)                  in overlay: flip to the other take
the line at the picture's left edge  in overlay: drag it right to wipe the other take in, left of the line
Previous / Up / Down / Next, arrows  step one side through the run while the other stays put
Step A Instead / Step B Instead (L)  swap which side stays
Same Seed                            left and right step through the arms on the seed of the side that stays
Map (M)                              the whole run as stills under the picture; click one to put it on screen
Info (I)                             settings and prompt, beside the picture
```

- The rating row under the pictures (0-10, thumbs, note) is for the side that moves; the side that stays is what you are rating against.
- Overlay, where the wipe line sits, Same Seed and the playback speed are remembered in this browser.
- Both sides run on one playhead: play, one frame back and forward (`,` `.`), speed, volume and a scrub bar.
- **Joins.** For a take made of several pieces, the Join buttons and `[` and `]` jump to where the pieces join, and the scrub bar shows each piece and the frames a bridge holds from the shots it holds (one side only for a `hold start` or `hold end` bridge).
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
- **Pieces**: for each piece of the take, the exact words it was sent, small copies of the pictures it was handed under the tag its words call them by (a place or the still included), whether it got the reference video and sounds, which of the media loader's videos and sounds it was handed (by the loader's numbers), how many frames it was rendered as and how many of those are a hidden lead-in, and what was locked into it. Above them, each join as a pair of frames: the last frame of one piece and the first shown frame of the next. Click one to go there.
- **Prompt** and **Storyboard**, with the slots marked and the words each picked arm uses for them.
- **The plan** as the box printed it.
- **Place**: the picture every take of the run happens in, when the place is on.
- **Structure lock**: the preview of who was tracked beside the drawing H3 was steered by.
- **Run note**: a line about the whole run; the search finds it.
- **Came from**: the run and take this run was started from, if it was.
- **Every arm**: the list.

## A places run

A run made with `mode = places only` has no takes (see [a place H3 draws for itself](long-scenes.md#a-place-h3-draws-for-itself)). Its page shows the four candidate places with their seeds.

![Four candidate places, each with a Use this place button under it](media/places.png)


```
Use this place     start the full run in that place
Four more          draw four more candidates on the next four seeds, as a new places run
```

Both go into Comfy's queue and show up in the run list by themselves.

## Export

**Export** makes one video of several takes on one playhead, or several videos. A sketch beside the choices shows the layout, the final size in pixels and how many videos will be made.

```
Takes     A and B / Every arm on seed N / Every finished take of the run / What the grid shows now
Layout    Automatic (up to four in a row) / Side by side / Stacked / Grid, N across / As on the page (the grid's across and down)
Split     No, one video / One per seed / One per arm / Every N takes
Size      Automatic (takes up to 960 wide, 4K at most) / 1080p / 1440p / 4K / Custom width
Labels    each take under what its arm changes, its arm number and its seed; or none
Sound     the first take's, or none
```

- A fixed size is the whole video's: the takes shrink to fit inside it and are never stretched.
- One video holds 12 takes at most; split to export more.
- Each video is downloaded and also kept in the run's folder. The choices are remembered in this browser.

## The foot of the page

- **Keys** lists the keys.
- **Logging** says what is saved with each run: Everything, or Settings Only when words are not kept. **Cache** says how much is used of what is allowed, or Off. A click on either opens Settings.
- In the middle, the open run's name (double-click, or the pencil, renames it). At the right, the three buttons that act on the run.
- **Settings**, saved to `h3_royale.json` in Comfy's user folder; they count from the next thing that runs:

```
Default Thumbs             the thumbs a run starts with (up to four); Custom Thumbs still changes them for one run
Start New Runs Blind       runs started from then on open blind
Play the Grid by Itself    kept in this browser
Keep Words                 off: nothing typed is saved or shown
Runs Folder                where new runs are saved; runs already in Comfy's output folder stay there and stay in the list
Cache Folder               where rendered pieces, masks and places are kept
Rendered Pieces, Masks     the size of each cache in GB; 0 turns it off
Keep Places                days; 0 turns it off
Clear Cache                empties the cache, so every piece renders again the next time it is needed
```

A run made with words not kept shows its settings and takes but not its prompt, storyboard or what its pieces were sent, and cannot be upscaled, continued or re-run from the page. Load into workflow still opens it, with the prompt and storyboard empty.

## Keys

```
Space        play / pause
, .          one frame back / forward
[ ]          jump to a join
arrows       move through the grid; in compare, step the side that moves
Enter        compare the picked takes
Esc          back
S            side by side / overlay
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
