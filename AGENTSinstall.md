# For agents: installing this pack and rendering a first test

This file is for an AI agent asked to set this pack up on someone's ComfyUI and prove it works. It ends with one
short test run and its page handed to the person. Running the pack day to day is in `AGENTS.md`.

`<comfy>` below is the address of the Comfy you are setting up, for example `http://127.0.0.1:8188`. Every check here
is a plain HTTP request to it, so it works whether you are on that machine or beside it.

**Ask before you do any of these.** They belong to the person, not to you:
- downloading model files (they are tens of gigabytes);
- installing or updating ComfyUI itself, or ffmpeg;
- restarting their Comfy (something may be rendering);
- queueing a render (it takes their GPU).

## 1. What has to be there

| What | Needed for | How to tell |
|---|---|---|
| ComfyUI with native MiniMax H3 support | everything | step 2 |
| The H3 model files | everything | step 3 |
| ffmpeg on the Comfy machine's PATH | every take is written with it; a run is refused without it | step 5 |
| [Fantastic H3 Prompt Builder](https://github.com/Adudeguyman/ComfyUI-Fantastic-MiniMaxH3-PromptBuilder) pack | the starter workflow the person opens in Comfy, and RefMods | step 5 |
| [Minimax H3 Latent Upscaler](https://github.com/LBH-123-AI/Comfyui_Minimax_h3_latent_Upscaler) pack (optional) | the upscale pass | step 5 |
| [H3 Modality LoRA Loader](https://github.com/Dantemss/ComfyUI-H3-Modality-Lora-Loader) pack (optional) | a LoRA's picture / sound / words numbers | step 5 |

The pack has no Python packages of its own to install: it uses what ComfyUI already ships with.

The test in step 6 is queued through Comfy's API and needs none of the three other packs. The Fantastic pack matters
as soon as the person opens the starter workflow themselves, so install it unless they say otherwise.

## 2. Check the Comfy

```
GET <comfy>/system_stats                                  it answers; `system.comfyui_version`, `system.argv`, and the card under `devices`
GET <comfy>/queue                                         `queue_running` and `queue_pending` empty = nothing is rendering
GET <comfy>/api/object_info/MiniMaxH3ReferenceToVideo     an object with that key = this Comfy has native H3 support
```

If the last one comes back empty, this Comfy is too old for the pack. Tell the person; updating ComfyUI is theirs to
decide.

## 3. Check the model files

Comfy lists what is installed. Read these before anything else; do not guess a file name.

```
GET <comfy>/api/object_info/UNETLoader      input.required.unet_name[0]      diffusion models
GET <comfy>/api/object_info/CLIPLoader      input.required.clip_name[0]      text encoders
GET <comfy>/api/object_info/VAELoader       input.required.vae_name[0]       VAEs
GET <comfy>/api/object_info/LoraLoader      input.required.lora_name[0]      LoRAs
```

Four files are needed, and one more is usual:

| File | Folder under ComfyUI's `models/` | Notes |
|---|---|---|
| An H3 diffusion model | `diffusion_models` | A Reference to Video checkpoint for most of what the pack does. |
| The H3 text encoder | `text_encoders` | Loaded with `CLIPLoader`, type `minimax`. |
| The H3 video VAE | `vae` | |
| The H3 audio VAE | `vae` | |
| A turbo (few-step) LoRA for H3 | `loras` | Not required. The node's default of 6 steps assumes one; without it use about 18 steps. |

The files the pack was built with, as a guide to what to look for in those lists (other H3 files work):

```
Minimax-h3_Singularity_ref2va_Pruned_v1.3_int8          diffusion model (Reference to Video)
minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16          turbo LoRA, strength 1
qwen3vl_32b_minimax_h3_nvfp4_awq                        text encoder
minimax_h3_video_vae_int8_convrot                       video VAE
minimax_h3_audio_vae_fp32                               audio VAE
```

If the person already renders H3 in this Comfy, all of it is there. If any of the four is missing, stop and tell them
which. The model's home is [MiniMaxAI/MiniMax-H3](https://huggingface.co/MiniMaxAI/MiniMax-H3); which build to
download is their choice, and a download this size needs their go-ahead.

Two more folders matter only for extras: the latent upscaler's model files go in `models/latent_upscale_models`, and
the structure lock's control patch in `models/model_patches`. Neither is needed for the test.

## 4. Install the pack

The pack is a folder inside ComfyUI's `custom_nodes`. Where that is depends on the install: beside `main.py` in a
portable or git install, or in the user's Comfy folder in the desktop app. `system.argv` from step 2 shows how this
Comfy was started. If you cannot tell where `custom_nodes` is, ask.

```
cd <ComfyUI>/custom_nodes
git clone https://github.com/Clerveu/ComfyUI-H3-Royale
git clone https://github.com/Adudeguyman/ComfyUI-Fantastic-MiniMaxH3-PromptBuilder
```

- Without git: download the repo as a zip and unpack it into `custom_nodes` as one folder.
- The other packs can also be installed from ComfyUI Manager, if this Comfy has it.
- To update later: `git pull` in the pack's folder, then restart Comfy.

**Restart Comfy.** Custom nodes load only at start. How it is restarted depends on how the person runs it; if it is
not yours to restart, ask them to.

## 5. Check the install

```
GET <comfy>/api/object_info/H3RollingRoyale      an object with that key = the pack loaded
GET <comfy>/h3royale/status                      {"keep_words": …, "cache": {…}} = the results page's server is up
```

In the first answer, `input.required.settings[1].panel` holds:
- `has`: `{"fantastic", "modality", "upscaler"}`, true or false for each of the three other packs;
- `fields`: every setting with its default and choices. The entry with `"key": "model"` lists the diffusion models in
  its `opts`;
- `loras`: the LoRA files that are installed.

If `H3RollingRoyale` is missing after a restart, the pack did not load: read Comfy's console for the import error
under the pack's folder name. If ffmpeg is missing, the console says so at start in a line beginning `[H3 Royale]`,
and a run is refused with the same message.

The first time the pack loads it makes its config file, `h3_royale.json`, in Comfy's user folder. Nothing in it needs
changing for a test.

## 6. A first test

The test is one 1.6-second clip rendered two ways: the baseline, and one arm with more steps. Two takes, one seed.

**A picture.** The pack's usual path hands H3 at least one reference picture. Use one the person gives you. If it is
not already in Comfy's `input` folder, upload it with Comfy's own `POST <comfy>/upload/image` (a multipart form, field
`image`); the answer has the `name` to use below.

**Plan first.** Queue this with your file names filled in from step 3. `"mode": "plan only"` checks everything and
renders nothing.

```json
{
  "prompt": {
    "3":  {"class_type": "CLIPLoader", "inputs": {"clip_name": "<H3 text encoder file>", "type": "minimax", "device": "default"}},
    "4":  {"class_type": "VAELoader",  "inputs": {"vae_name": "<H3 video VAE file>"}},
    "5":  {"class_type": "VAELoader",  "inputs": {"vae_name": "<H3 audio VAE file>"}},
    "10": {"class_type": "H3RoyaleWords", "inputs": {"words": {
      "prompt": "The person in <Picture 1> looks at the camera and slowly nods. A static, locked-off view.",
      "storyboard": ""}}},
    "20": {"class_type": "LoadImage", "inputs": {"image": "<the picture's name>"}},
    "50": {"class_type": "H3RollingRoyale", "inputs": {
      "clip": ["3", 0], "vae": ["4", 0], "audio_vae": ["5", 0],
      "prompt": ["10", 0], "storyboard": ["10", 1],
      "picture_1": ["20", 0],
      "settings": {
        "name": "install test",
        "model": "<H3 diffusion model file>",
        "loras": [{"file": "<turbo LoRA file>", "on": true, "strength": 1}],
        "steps": 6, "megapixels": 0.4, "shot_seconds": 1.6,
        "seed": 1234,
        "arms": "steps = 8",
        "mode": "plan only"
      }}}
  }
}
```

- No turbo LoRA: leave `loras` out, set `"steps": 18` and make the arm `steps = 24`.
- The same picture through the pack's usual loader (any number of pictures, videos and sounds; AGENTS.md, "Pictures,
  videos and sounds"): in place of node 20 and `picture_1`, add
  `"20": {"class_type": "MiniMaxH3MediaLoader", "inputs": {"media_state": "[{\"kind\": \"picture\", \"file\": \"<the picture's name>\", \"name\": \"<the picture's name>\"}]"}}`
  and `"references": ["20", 0]` on node 50. `GET <comfy>/h3royale/loader` should answer `"ok": true`; if it doesn't,
  its `told` says what to tell the person (the loader is then limited to 9 pictures, 3 videos and 3 sounds).
- The model is an image-to-video or text-to-video checkpoint, not Reference to Video: add `"model_kind": "image"`,
  take `<Picture 1>` out of the prompt, and leave `picture_1` unwired.

`POST <comfy>/prompt` answers with a `prompt_id`. When the job is done, `GET <comfy>/history/<prompt_id>` has the plan
at `outputs["50"].text[0]`. A good plan reads like:

```
baseline 864x480 (16:9, 0.4 MP)
2 arms, 2 takes, 1 model chain(s). Rough ceiling ~… (…)
  arm 0: baseline  -  1 seed(s), 1 pieces, up to ~… a take
  arm 1: steps 8  -  1 seed(s), 1 pieces, up to ~… a take
  shot 1 is sent (baseline):
    | The person in <Picture 1> looks at the camera and slowly nods. …
```

A refusal comes back as a failed job, `status.status_str == "error"`, with the reason in plain words: a file name
that matches nothing, ffmpeg missing, a setting that needs a pack that is not installed. Fix what it names and plan
again.

**Then run it.** Check `GET <comfy>/queue` is empty, tell the person you are about to render, change `"mode"` to
`"run"` and queue the same graph. The first run loads the model, so allow a few minutes.

## 7. Check the result and hand it over

When the job finishes, `outputs["50"].text[0]` ends with:

```
page: /h3royale?run=<run id> on this Comfy's address
folder: <the run's folder>
took …
  arm 0 seed 1234: … (1 rendered) -> arm00_seed1.mp4
  arm 1 seed 1234: … (1 rendered) -> arm01_seed1.mp4
```

**A finished job is not proof.** A take that fails does not fail the job. Read the run itself:

```
GET <comfy>/h3royale/run/<run id>/royale.json
```

The test passed when `status` is `done` and both `arms[].takes[0].status` are `done`. A take that says `failed` has
its reason in `error`.

Then give the person:
- the page: `<comfy>/h3royale?run=<run id>`. Both takes are in the grid; pick the two and press Enter to compare them;
- the starter workflow, `workflows/H3_Rolling_Royale.json` in the pack's folder, to open in Comfy for their own runs;
- where to read more: `README.md`, and the pages under `docs/`.

Say plainly what you did and did not do: what you installed, what you checked, and anything from the table in step 1
that is still missing.

## If something goes wrong

```
H3RollingRoyale isn't in object_info           the pack didn't load: was Comfy restarted? read the console for the import error
MiniMaxH3ReferenceToVideo isn't in object_info this Comfy has no native H3 support: it needs updating
"no model is picked on the node"               `model` is missing from `settings`
the model or a LoRA fails to load              its file name isn't one from the lists in step 3
"no … matches …" on an arms line               the name typed in that arm matches no installed file
"ffmpeg isn't on this machine's PATH …"        install ffmpeg on the Comfy machine and restart Comfy
a refusal that names another pack              the run asked for an extra whose pack isn't installed; install it or take that setting out
a take says failed                             its `error` in royale.json says why
/h3royale answers 404                          the pack's server didn't register: restart Comfy and read the console
```

Pass a refusal's own words on to the person as they are; they are written to be read.
