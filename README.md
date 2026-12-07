# ComfyUI H3 Royale

A ComfyUI node pack for MiniMax H3 video. It does two things:

- **H3 Royale**: render one scene many ways at once, and compare the results on a page built for looking at a lot of videos.
- **Long scenes**: make a video longer than one clip, from a storyboard, without it degrading as it goes.

This is a personal tool, shared as it is. I built it to make my own videos, I'm not maintaining it as a product, and I can't promise support. Take whatever is useful.

## The two problems

### 1. Finding out what a setting actually does

Every H3 render is a roll of the dice. Change a setting, render again, and the new clip is different, but you can't tell whether that was the setting or just the roll. To know, you have to render the same scene both ways on the same seed, and then again on a few more seeds to be sure, and then again for the next setting you're curious about. That is a lot of wiring, a lot of queueing, and at the end a folder full of videos with names like `00042.mp4`.

Then comes the harder half: actually comparing them. Nobody can watch thirty clips and hold in their head which one had which settings and which ones had the good hands. People are good at spotting a difference between two things side by side, and good at seeing a pattern in a picture. They are bad at remembering a pile of numbers.

I went looking for a tool that handled both halves, the trialling and the reviewing, and didn't find one. So this is mine.

### 2. Long videos that don't fall apart

H3 makes short clips. The usual way to make a long video is to chain them: each clip continues from the end of the one before. Every link in that chain is a copy of a copy, and the damage adds up. Colours drift, detail goes soft, faces and places wander. The longer the video, the worse the end looks next to the start.

I wanted long, continuous scenes where the last second looks as good as the first, and I wanted to write them the way you'd describe a scene to someone: this happens, then this, then this.

## The three parts

### [H3 Royale](docs/royale.md): set up the comparison

One box in ComfyUI. You set a scene up once, the way you normally would. Then you list what you want to try, one short line each: a different number of steps, a LoRA on and off, a LoRA at five strengths, another model, different words in the prompt. Press Run once and it renders every version on the same seeds, so the only difference between any two of them is the thing you changed. It tells you what it is about to do and roughly how long it will take before it renders anything.

[Read more: the Royale box](docs/royale.md)

### [The results page](docs/results-page.md): look at what came back

A page in your browser, served by ComfyUI, that fills in while the run renders. Every take sits in a grid. Pick any two and watch them side by side on one playhead, or flip between them in place. As you watch, give each take a thumbs up or down on whatever you care about, or a score out of ten.

Then lay the grid out by the settings you changed and colour it by your ratings. Now the whole run is one picture: a setting that helps shows up as a row of green, a setting that hurts as a row of red, and a setting that makes no difference as a patchwork. That is the part built for how people actually see things.

[Read more: the results page](docs/results-page.md)

### [Long scenes](docs/long-scenes.md): one continuous video from a storyboard

You write the scene as a list of moments, one line each. The pack renders the moments separately, each one fresh, and then renders the stretches between them so that each one starts exactly where the last moment ended and arrives exactly where the next one begins. Nothing is ever a copy of a copy, so nothing builds up, however long the video gets. Change one line and only that part renders again.

[Read more: long scenes and storyboards](docs/long-scenes.md)

### How they fit together

They are one tool, not three. A long scene is something the Royale renders: any take can be a single clip or a whole storyboard, so everything about long scenes can be trialled and compared like any other setting, and reviewed on the same page.

The Royale is the part I set out to share. When I found there wasn't really anything like it out there, I wanted to put it up. The long-scene side is here because this is my own combined tool, it was already built into the same box, and I was too lazy to pull the two apart first.

## Install

1. Clone or download this folder into `ComfyUI/custom_nodes/`.
2. Install the [Fantastic H3 Prompt Builder](https://github.com/Adudeguyman/ComfyUI-Fantastic-MiniMaxH3-PromptBuilder) pack: the starter workflow loads its pictures, videos and sounds through it.
3. Restart ComfyUI.

The boxes show up under **MiniMax H3/rolling**. The starter workflow is `workflows/H3_Rolling_Royale.json`. The results page is at `/h3royale` on your ComfyUI's address, for example `http://127.0.0.1:8188/h3royale`.

### What it needs

- A ComfyUI recent enough to include native MiniMax H3 support.
- The H3 models, in ComfyUI's usual folders: a diffusion model ([MiniMax H3](https://huggingface.co/MiniMaxAI/MiniMax-H3)), the H3 text encoder, the video VAE and the audio VAE.
- **ffmpeg on PATH.** Every take is written with it; a run is refused with a message if it is missing.

| Pack | Needed for |
|---|---|
| [Fantastic H3 Prompt Builder](https://github.com/Adudeguyman/ComfyUI-Fantastic-MiniMaxH3-PromptBuilder) | The starter workflow, and RefMods. The Royale box itself takes ordinary picture, video and audio wires from any box. |
| [Minimax H3 Latent Upscaler](https://github.com/LBH-123-AI/Comfyui_Minimax_h3_latent_Upscaler) (optional) | The upscale pass. Its [model files](https://huggingface.co/LBH-123-AI/Minimax_h3_latent_Upscaler) go in `models/latent_upscale_models`. |
| [H3 Modality LoRA Loader](https://github.com/Dantemss/ComfyUI-H3-Modality-Lora-Loader) (optional) | Setting how much of a LoRA reaches the picture, the sound and the words. |

Without an optional pack, a run that asks for what it does is refused before anything renders, with the pack named.

## Reference

- [The Royale box](docs/royale.md)
- [The results page](docs/results-page.md)
- [Long scenes and storyboards](docs/long-scenes.md)
- [Cheat sheet](ROYALE_CHEATSHEET.md): every line an arm can take, with an example for each
- [Storyboard cheat sheet](STORYBOARD_GUIDE.md) and [a full storyboard, explained](STORYBOARD_EXAMPLE.md)
- For agents: [installing and a first test](AGENTSinstall.md), and [driving the pack through ComfyUI's API](AGENTS.md)
- [The older video-to-video boxes](docs/ref2va.md), still in the pack, unchanged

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
