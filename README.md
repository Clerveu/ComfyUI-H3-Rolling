# H3 Royale

I made this for myself. I'm not a maintainer and I don't want to be one.

The only reason it's public: I went looking for what other people use to compare MiniMax H3 renders side by side, and I couldn't find a single tool that does it. So here's mine. Take whatever is useful.

https://github.com/user-attachments/assets/c3762447-741b-470a-849b-a8b4cd83c1fe

A ComfyUI node pack for MiniMax H3 video. It does two things:

- **H3 Royale**: render one scene many ways at once, and compare the results on a page built for looking at a lot of videos.
- **Long scenes**: make a video longer than one clip, from a storyboard, without it degrading as it goes.

## The three parts

### [H3 Royale](docs/royale.md): set up the comparison

One box in ComfyUI. You set a scene up once, the way you normally would. Then you list what you want to try, one row each: a different number of steps, a LoRA on and off, a LoRA at five strengths, another model, different words in the prompt. The same goes for things a plain H3 workflow makes awkward: a LoRA on only some of the model's blocks, or kept off the sound; a saved character's look and voice at separate strengths; a picture held on a chosen frame; a control video; a video carried on or edited. Press Run once and it renders every version on the same seeds, so the only difference between any two of them is the thing you changed. It tells you what it is about to do and roughly how long it will take before it renders anything.

<img src="docs/media/royale-box.png" alt="The H3 Royale box with its panel open: every setting for the render on the left, what to compare on the right" width="640">

[Read more: the Royale box](docs/royale.md)

### [The results page](docs/results-page.md): look at what came back

A page in your browser, served by ComfyUI, that fills in while the run renders. Every take sits in a grid. Pick any two and watch them side by side on one playhead, or flip between them in place. As you watch, give each take a score out of ten, a thumbs up or down on whatever you care about, and a note.

https://github.com/user-attachments/assets/ae1175cc-4ec1-40c9-9682-415f15778a5c

Then lay the grid out by the settings you changed and colour it by your ratings. Now the whole run is one picture: a setting that helps shows up as a row of green, a setting that hurts as a row of red, and a setting that makes no difference as a patchwork. That is the part built for how people actually see things.

https://github.com/user-attachments/assets/97b21125-9320-42f2-a75e-b17b140d0799

[Read more: the results page](docs/results-page.md)

### [Long scenes](docs/long-scenes.md): one continuous video from a storyboard

You write the scene as a list of moments, one line each. The pack renders the moments separately, each one fresh, and then renders the stretches between them so that each one starts exactly where the last moment ended and arrives exactly where the next one begins. Nothing is ever a copy of a copy, so nothing builds up, however long the video gets. Change one line and only that part renders again.

https://github.com/user-attachments/assets/0ee637ae-1e98-4204-a992-8fc59c5cca1a

Three lines of storyboard, 35 seconds: she writes on the board, and the picture of the room changes twice along the way.

And the part about nothing building up, as one run: 16 clips and the 15 stretches between them, two and a half minutes. The last second looks like the first.

[![A run in 16 shots and 15 bridges, 2 minutes 34 seconds](https://img.youtube.com/vi/4NjcilVhwvI/hqdefault.jpg)](https://youtube.com/shorts/4NjcilVhwvI)

<sub>That run is there for one thing: the picture not wearing out. Her pace wanders from clip to clip because it was rendered with an older, shorter handoff between clips, since fixed, and with 5-second clips, far shorter than you'd use for real, to pack that many joins into one video.</sub>

[Read more: long scenes and storyboards](docs/long-scenes.md)

### As many references as the scene needs

H3 takes nine pictures, three videos and three sounds at a time. A run doesn't have to stop there: load as many as you like in the media loader, and the storyboard hands each shot the ones it needs, up to H3's limit per shot. Videos and sounds go to H3 whole, exactly as its own box takes them, so everything H3's prompting guide describes (editing or continuing a video, copying a soundtrack, a voice to imitate) is said in the prompt and works per shot.

Nothing else needs wiring. The model, its text encoder and its VAEs are picked on the box, so any of them can be compared like any other setting, and a clip to edit, its mask and a control video come through the loader too. The box has four connections: the words, the storyboard, the loader and RefMods.

[Read more: pictures, videos and sounds](docs/royale.md#pictures-videos-and-sounds)

### How they fit together

They are one tool, not three. A long scene is something the Royale renders: any take can be a single clip or a whole storyboard, so everything about long scenes can be trialled and compared like any other setting, and reviewed on the same page.

The Royale is the part I set out to share. The long-scene side is here because this is my own combined tool, it was already built into the same box, and I was too lazy to pull the two apart first.

## Why I built it

### 1. Finding out what a setting actually does

Every H3 render is a roll of the dice. Change a setting, render again, and the new clip is different, but you can't tell whether that was the setting or just the roll. To know, you have to render the same scene both ways on the same seed, and then again on a few more seeds to be sure, and then again for the next setting you're curious about. That is a lot of wiring, a lot of queueing, and at the end a folder full of videos with names like `00042.mp4`.

Then comes the harder half: actually comparing them. Nobody can watch thirty clips and hold in their head which one had which settings and which ones had the good hands. People are good at spotting a difference between two things side by side, and good at seeing a pattern in a picture. They are bad at remembering a pile of numbers.

### 2. Long videos that don't fall apart

H3 makes short clips. The usual way to make a long video is to chain them: each clip continues from the end of the one before. Every link in that chain is a copy of a copy, and the damage adds up. Colours drift, detail goes soft, faces and places wander. The longer the video, the worse the end looks next to the start.

I wanted long, continuous scenes where the last second looks as good as the first, and I wanted to write them the way you'd describe a scene to someone: this happens, then this, then this.

## What I learned using it

- **One seed is a roll.** A setting that looked like a fix on one seed moved the other way on the next more than once. Three seeds an arm is the least I trust for anything subtle.
- **If something happens on every single take, one short take is the test.** Three seeds of a long video is for finding out whether a thing is real. Once it shows up every time, a 5 second version on one seed answers "is it there or not" in a few minutes.
- **Test in a place where nothing can move.** I chased a "camera drift" for a while that was partly clouds drifting behind the subject and snapping back at the end of a bridge. A room with no windows fixed the test.
- **The scheduler was the grain.** On my model `simple` against `beta` was the whole difference between a clean picture and a noisy one, under two different samplers. I would not have found that without the map.
- **Paste the ratings into a chat.** Copy ratings puts every take's thumbs, score and note on the clipboard as plain text. I rate a run, paste that to an assistant and ask what's going wrong. It is quicker than I am at seeing which setting the bad takes share.

<img src="docs/media/copy-ratings-claude.png" alt="The copied ratings pasted into Claude Code, and its answer: it's the scheduler, and the sampler hardly matters" width="820">

There is a second list, about writing long scenes, on [that page](docs/long-scenes.md#misc-development-notes).

## Install

1. Clone or download this folder into `ComfyUI/custom_nodes/`.
2. Install the [Fantastic H3 Prompt Builder](https://github.com/Adudeguyman/ComfyUI-Fantastic-MiniMaxH3-PromptBuilder) pack: the starter workflow loads its pictures, videos and sounds through its media loader.
3. Restart ComfyUI.

The boxes show up under **MiniMax H3/rolling**. The starter workflow is `workflows/H3_Rolling_Royale.json`. The results page is at `/h3royale` on your ComfyUI's address, for example `http://127.0.0.1:8188/h3royale`.

### What it needs

- A ComfyUI recent enough to include native MiniMax H3 support.
- The H3 models, in ComfyUI's usual folders: a diffusion model ([MiniMax H3](https://huggingface.co/MiniMaxAI/MiniMax-H3)), the H3 text encoder, the video VAE and the audio VAE.
- **ffmpeg on PATH.** Every take is written with it; a run is refused with a message if it is missing.

| Pack | Needed for |
|---|---|
| [Fantastic H3 Prompt Builder](https://github.com/Adudeguyman/ComfyUI-Fantastic-MiniMaxH3-PromptBuilder) | The starter workflow's media loader, and RefMods: saved characters, pictures and a voice, whose look and voice an arm can turn up, down or off. Wired into the Royale box, the loader holds any number of pictures, videos and sounds; it is the one way media comes in. |
| [Minimax H3 Latent Upscaler](https://github.com/LBH-123-AI/Comfyui_Minimax_h3_latent_Upscaler) (optional) | The upscale pass. Its [model files](https://huggingface.co/LBH-123-AI/Minimax_h3_latent_Upscaler) go in `models/latent_upscale_models`. |
| [H3 Modality LoRA Loader](https://github.com/Dantemss/ComfyUI-H3-Modality-Lora-Loader) (optional) | Setting how much of a LoRA reaches the picture, the sound and the words, each on its own number. A style LoRA can stay off the voice. |

Without an optional pack, a run that asks for what it does is refused before anything renders, with the pack named.

### What it runs on

Built on a 32 GB card with 64 GB of RAM; nothing smaller has been tested. ComfyUI moves the model between the card and RAM as needed, so a smaller card makes a take slower rather than refusing it.

- **Card:** 24 to 32 GB recommended. 16 GB should work, slower.
- **RAM:** 64 GB recommended. The H3 model is about 21 GB and its text encoder up to 27 GB, and whatever doesn't fit on the card waits in RAM.

A long video doesn't need more of either. It is made one piece at a time, so the card only ever works on one shot or bridge, and every take is written to disk as it renders, so only a few seconds of it are in RAM at once. If the card runs out while decoding a piece, ComfyUI retries it in tiles by itself. Put simply, a 10 hour video is only as expensive as its biggest single clip.

If a take runs out of memory, these are what set it:

- `shot seconds` and `bridge seconds`: the longest piece decides the most memory a take uses.
- `mp` and `upscale mp`: the picture size of each piece.
- `upscaler = tiled`: polishes the upscale in 512 px tiles when the card can't hold the whole piece. Single shots only.
- A video in the media loader is held in RAM whole while the take renders: about 7 GB a minute at 480p, 36 GB a minute at 1080p. The long videos are read a stretch at a time, so their length doesn't matter: the two picked on the box (`reference video file`, `source video file`), and a clip marked for editing in the loader.

### What it keeps on disk

The first time you press Run with the Royale box in a workflow, a note says this before anything is queued. In short:

- **A cache of rendered pieces**, so the same piece is never rendered twice: up to 8 GB, plus up to 4 GB of masks, the oldest going first, and places for 30 days. It lives in `h3_royale_cache` in Comfy's user folder unless you point it somewhere else.
- **A folder for each run** in `output/h3_royale`: the takes, small copies for the results page, and what is needed to reopen the run. A run writes nothing outside its folder and the cache, and deleting it on the results page removes everything it made.
- **Your prompts and storyboards**, saved with each run so the page can show them. Turn `keep words` off and none of them is written anywhere.

All of it is changed under **settings** at the bottom of the results page: each size (0 turns that cache off), where the cache lives, and whether words are kept. More in [Caches and privacy](docs/royale.md#caches-and-privacy).

## Reference

- [The Royale box](docs/royale.md)
- [The results page](docs/results-page.md)
- [Long scenes and storyboards](docs/long-scenes.md)
- [Cheat sheet](ROYALE_CHEATSHEET.md): every line an arm can take, with an example for each
- [Storyboard cheat sheet](STORYBOARD_GUIDE.md) and [a full storyboard, explained](STORYBOARD_EXAMPLE.md)
- For agents: [installing and a first test](AGENTSinstall.md), and [driving the pack through ComfyUI's API](AGENTS.md)

## Credits and related work

The idea behind the long-scene side, rendering fresh clips and filling the gap between two of them with a clip locked to both, is not unique to this pack. Other people arrived at the same place by their own routes, and two things here came directly from their work. No code from any of these projects is in this pack.

- **chanon**, [comfyui-obvpm-timeline](https://github.com/chanon/comfyui-obvpm-timeline): a timeline editor with extend, prepend, bridge and loop from saved latents.
- **roycho87**, [Geiru Context Suite](https://github.com/roycho87/geiru_context_suite) and [NerdNotes](https://github.com/roycho87/NerdNotes): Context, Anchoring, Keystone and the 17-frame block rules. The masked hold in this pack follows his nodes' method, the 22-frame holds come from his feedback on this pack, and the keystone setting is his Keystone idea.
- **drozbay** ([MaskVidExperiments](https://github.com/drozbay/MaskVidExperiments)) and **seitanism** ([Motion-Context-MultiRef](https://github.com/seitanism/ComfyUI-H3-Motion-Context-MultiRef)) for the masked-latent method itself, and **kijai** for ComfyUI's H3 support.
- The [Minimax H3 Latent Upscaler](https://github.com/LBH-123-AI/Comfyui_Minimax_h3_latent_Upscaler) used by the upscale pass.

If something here is wrong about your work, or I've missed crediting someone, open an issue and I'll fix it.

## For AI agents

If you are an agent reading this for someone, go to the file that matches what they asked for. Each one is written
for you and stands on its own.

| They asked you to… | Read |
|---|---|
| install this, set it up, or check that it works | [`AGENTSinstall.md`](AGENTSinstall.md) |
| run a comparison, queue a run, read or rate results, or use the results page | [`AGENTS.md`](AGENTS.md), Part 1 |
| make a long video or a storyboard | [`AGENTS.md`](AGENTS.md), Part 2 (it builds on Part 1's queueing) |
| write a storyboard's lines | [`STORYBOARD_GUIDE.md`](STORYBOARD_GUIDE.md) and [`STORYBOARD_EXAMPLE.md`](STORYBOARD_EXAMPLE.md) |
| write arm lines | [`ROYALE_CHEATSHEET.md`](ROYALE_CHEATSHEET.md) |

The rest of this page and the pages under `docs/` are written for people; you don't need them to do the work.

## License

MIT
