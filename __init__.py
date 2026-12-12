"""H3 Rolling: nodes for MiniMax H3 in ComfyUI.

  H3 Royale             one scene rendered several ways (arms x seeds) for comparing settings, with a results
                        page at /h3royale. Its settings are one input, drawn as a panel by web/h3_royale_node.js
                                                               rolling_royale.py, royale_server.py, royale_page/
  H3 Royale Words       the prompt and the storyboard, wired into H3 Royale
  H3 Timeline           a long video from shots and bridges, inside your own graph
                                                               rolling_timeline.py, storyboard.py
  H3 Rolling Source     a video file cut to a time range, as frames and sound for any video or sound input
  H3 Rolling Picture    a picture slot that may be left empty
  H3 Notes              a text box kept in Comfy's user folder, not in the workflow

royale_fields.py is the one list of settings (the panel, the Timeline node's inputs and saved jobs all come from
it). royale_config.py reads h3_royale.json in Comfy's user folder: keep_words, and where the caches are and how big.

The Royale and the Timeline share one engine (rolling_timeline.run_timeline) and one piece cache. rolling_core,
rolling_timeline, rolling_royale, rolling_refmods, royale_fields, royale_config and storyboard are reloaded on every run, so an edit to them
needs no restart; this file, royale_server.py and royale_proxy.py do."""

import importlib
import os

import comfy.samplers
import folder_paths

from . import rolling_core, rolling_refmods, rolling_royale, rolling_timeline, royale_config, royale_fields

VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v")
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff")



def _video_files():
    root = folder_paths.get_input_directory()
    found = []
    for dirpath, _, files in os.walk(root):
        for f in files:
            if f.lower().endswith(VIDEO_EXTS):
                found.append(os.path.relpath(os.path.join(dirpath, f), root).replace("\\", "/"))
    return sorted(found)


def _image_files():
    """Every picture in the input folder, subfolders included (cast/zara.png)."""
    root = folder_paths.get_input_directory()
    found = []
    for dirpath, _, files in os.walk(root):
        for f in files:
            if f.lower().endswith(IMAGE_EXTS):
                found.append(os.path.relpath(os.path.join(dirpath, f), root).replace("\\", "/"))
    return sorted(found)


EMPTY_PICTURE = "(empty).png"


def _ensure_empty_picture():
    """The empty slot is a real file in the input folder, so the picture widget has something to show
    instead of 'Image failed to load'. The node never loads it."""
    path = os.path.join(folder_paths.get_input_directory(), EMPTY_PICTURE)
    if os.path.exists(path):
        return
    try:
        from PIL import Image, ImageDraw
        im = Image.new("RGB", (512, 512), (21, 23, 28))
        d = ImageDraw.Draw(im)
        d.rectangle([24, 24, 487, 487], outline=(58, 63, 75), width=3)
        d.line([24, 24, 487, 487], fill=(40, 44, 54), width=2)
        d.line([24, 487, 487, 24], fill=(40, 44, 54), width=2)
        im.save(path)
    except Exception as e:
        print(f"[H3 Rolling] couldn't write {EMPTY_PICTURE}: {e}")


def _is_empty(image):
    return not image or image in ("none", EMPTY_PICTURE)


class H3RollingPicture:
    """A picture slot that can be left empty. '(empty).png' hands nothing on, so the node it feeds treats the slot as
    not plugged in; core Load Image always needs a file and stops the run without one."""

    CATEGORY = "MiniMax H3/rolling"
    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("image",)
    FUNCTION = "load"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ([EMPTY_PICTURE] + [f for f in _image_files() if f != EMPTY_PICTURE],
                      {"default": EMPTY_PICTURE, "image_upload": True,
                       "tooltip": "(empty).png = this slot is empty and is ignored. Pictures in subfolders of the input folder are listed too."}),
        }}

    @classmethod
    def IS_CHANGED(cls, image):
        if _is_empty(image):
            return "none"
        try:
            return f"{image}|{os.path.getmtime(folder_paths.get_annotated_filepath(image))}"
        except Exception:
            return image

    @classmethod
    def VALIDATE_INPUTS(cls, image):
        if _is_empty(image):
            return True
        if not folder_paths.exists_annotated_filepath(image):
            return f"Picture not found in the input folder: {image}"
        return True

    def load(self, image):
        if _is_empty(image):
            return (None,)
        import nodes
        return (nodes.LoadImage().load_image(image)[0],)


class H3RollingSource:
    """A video file cut to a time range: scrub to set start/end, frames come out at 24 fps with the sound."""

    CATEGORY = "MiniMax H3/rolling"
    RETURN_TYPES = ("IMAGE", "AUDIO", "STRING")
    RETURN_NAMES = ("frames", "audio", "info")
    FUNCTION = "load"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "video": (_video_files() or [""], {"tooltip": "Any video in ComfyUI's input folder (use Upload in the player below to add one). Any frame rate; it's resampled to 24 fps."}),
            "start_seconds": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 86400.0, "step": 0.01}),
            "end_seconds": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 86400.0, "step": 0.01,
                                      "tooltip": "0 = play to the end of the file"}),
            "short_edge": ("INT", {"default": 480, "min": 0, "max": 4096, "step": 16,
                                   "tooltip": "Shrink the video so its short edge is this many pixels (0 = keep). As a reference for motion, about 480 is plenty."}),
        }}

    @classmethod
    def IS_CHANGED(cls, video, start_seconds, end_seconds, short_edge):
        try:
            mtime = os.path.getmtime(folder_paths.get_annotated_filepath(video))
        except Exception:
            mtime = 0
        return f"{video}|{mtime}|{start_seconds}|{end_seconds}|{short_edge}"

    @classmethod
    def VALIDATE_INPUTS(cls, video, **kwargs):
        if not video or not folder_paths.exists_annotated_filepath(video):
            return f"Video not found in input folder: {video}"
        return True

    def load(self, video, start_seconds, end_seconds, short_edge):
        importlib.reload(rolling_core)
        return rolling_core.load_source(folder_paths.get_annotated_filepath(video),
                                        start_seconds, end_seconds, short_edge)


STORYBOARD_TIP = """Optional. Empty = the prompt above, for every piece ('shots' of them).

>  starts a shot,  ~  starts a bridge. Everything up to the next marker is that piece's text. It goes where {beat} is in the prompt, or on the end of the prompt if there is no {beat}, or is the whole prompt if the prompt box is empty.

Settings are bare lowercase words right after the marker:
  7s or 158f = length    image 3 = start handing picture_3 over    -image 2 = stop handing picture_2 over
  take 2 = another roll of this piece    seed 5001 = this exact seed    solo = render only this piece

Above the first piece, optional:
  image 1: <Subject 1> is the woman in <Picture>.
    keep: her appearance and clothing from <Picture>
  image 2, 3: <Subject 2> is the room in <Picture>.
  start: image 1, image 2
The node then writes the subject_definitions and retention_analysis lines for each piece from the images that piece has, with the picture numbers filled in.

<Picture N> typed by hand always means picture_N. JSON (a list of pieces) is still accepted here."""


ARMS_TIP = """The node's own settings are the baseline. Each line here is one more arm and only says what is different.

  hold = 22
  lora 2 = on; lora 1 = off; steps = 8          several changes on one line:  ;
  lora 1 strength = 0.6 | 0.8 | 1.0             a sweep, one arm per value:  |
  lora grain = 0.6                              a LoRA row by any part of its file name that only it has
  cross: steps = 4 | 6; lora 1 strength = 0.8 | 1.0     two sweeps, every combination
  a = locked-off tripod shot | (empty)          what goes where {a} is in the prompt or storyboard
  refmod 1 look = 0.6 | 1.0                     a RefMod from the stack wired into mods (by place or name)
  shift = 6 | 12                                where the steps are spent (12 = H3's own); audio shift = 3 | 6
  lora 2 sound = 0 | 0.3 | 1                    how much of that LoRA reaches the sound (1 = left alone); loras sound = 0 is every row
  audio = generate | copy | reference           what the sound wired into ref_audio is for; also source.  audio 2 = the second sound
  sound = on | off                              whether the file gets sound (changes nothing that is rendered)
  volume = off | level | match                  the saved file's volume: level rides it to one level like a livestream, match is one gain for the file
  lora 2 picture = 0.5; lora 2 words = 0        how much of it reaches the picture rows / the text rows. An arm that sets one off 1 puts that LoRA on through the H3 Modality LoRA Loader's node
  lora 2 blocks = 0-24 | 25-49 | all            which of H3's 50 blocks that LoRA goes onto
  eta = 0 | 0.5; s noise = 0.8                  the sampler's own two numbers (er_sde: 1 and 1)
  pin hold = 0.9 | 0.999                        how clean H3 is shown pinned and reference pictures; pin hold sound for sounds
  upscaler = 3d | 2d | tiled                    what the upscale pass runs
  sparse attention = off | sla 10               Comfy's Model Sparse Attention
  control                                       the baseline again with the piece cache off
  # a note

Settings: model, lora N (on / off / a strength; 0 is off), lora N strength, lora N file, lora N sound, loras sound, steps, sampler, scheduler,
mp (megapixels), aspect (9:16), size (an exact 1024x576), shot seconds, bridge seconds, hold (5 / 22), upscale (on / off), upscale mp, upscale steps,
upscale denoise, upscaler, pictures (match / max), keystone, same seed, lead in (on / off), bridge colour (on / off),
bridge method (mask / keyframe), attention, sparse attention, shift, audio shift, eta, s noise,
pin hold, pin hold sound, lora N picture, lora N words, lora N blocks, audio, audio 2, sound, volume, encoder (the text encoder file),
refmod pictures (every 4th / all), refmod N (on / off / a weight), refmod N look, refmod N voice,
seeds, and any slot letter.

{a: handheld, slight sway} in the prompt is a slot with the words the baseline uses. An arm that sets a slot runs on the node's seeds like any other arm."""

BRIDGE_HOLDS = royale_fields.BRIDGE_HOLDS
WIRE_TIPS = {
    "ref_video": "Reference video frames at 24 fps (2-15s): <Video 1> in the prompt.",
    "ref_audio": "A sound: a voice to imitate (<Audio 1> in the prompt), the take's own sound, or a video's soundtrack. What it is for is `audio`.",
    "ref_audio_2": ("A second sound, so a voice to imitate can ride beside a video's own sound or beside a sound that is "
                    "copied. What it is for is `audio 2`. With both as references, ref_audio is <Audio 1> and this one "
                    "<Audio 2>; a reference video's own soundtrack always comes first."),
    "mods": ("RefMods from a Fantastic H3 RefMod Stack. In the prompt they come after the media: a look made from several "
             "pictures is the next <Video n>, a voice the next <Audio n>; the report lists the exact tags."),
    "source_video": ("A video the take is built on, as frames at 24 fps (ref_video is something else: a video the prompt "
                     "points at). What it is for is `source video`. Its own sound goes into ref_audio or ref_audio_2 with "
                     "that sound set to source."),
    "source_mask": ("For an edit of the source video: white is the area that is made again, the rest is held. One mask "
                    "per frame of the source video, or a single mask for the whole clip."),
    "control_video": ("A control video for the structure lock (Comfy's H3 Fun ControlNet): edges, a pose or depth, made by "
                      "any node. It runs along the take from its first frame and steers every piece with its own stretch."),
}
_told = set()


def _wires(optional=None):
    optional = optional if optional is not None else {}
    for name, kind in (("ref_video", "IMAGE"), ("ref_audio", "AUDIO"), ("ref_audio_2", "AUDIO"), ("mods", "H3_REF_MODS"),
                       ("source_video", "IMAGE"), ("source_mask", "MASK"), ("control_video", "IMAGE")):
        optional[name] = (kind, {"tooltip": WIRE_TIPS[name]})
    # the pictures come last: on the Royale node only the wired ones and one free socket are shown, and the list grows
    for i in range(1, 10):
        optional[f"picture_{i}"] = ("IMAGE", {"tooltip": f"image {i} in the storyboard, <Picture {i}> in the prompt"})
    return optional


def _packs():
    """Which of the other packs are here: {"fantastic", "modality", "upscaler"} and the upscaler's model files.
    The Fantastic pack is required (the shipped workflow is built on it); the other two switch extras on."""
    import sys
    import nodes
    has = {"fantastic": rolling_refmods.ENCODER in nodes.NODE_CLASS_MAPPINGS,
           "modality": rolling_royale.modality_pack(need=False) is not None,
           "upscaler": "MinimaxH3LatentUpscaler3D" in nodes.NODE_CLASS_MAPPINGS}
    models = []
    if has["upscaler"]:
        try:
            mod = sys.modules[nodes.NODE_CLASS_MAPPINGS["MinimaxH3LatentUpscaler3D"].__module__]
            models = [m for m in mod.scan_models() if not m.startswith("(")]
        except Exception:
            pass
    if not has["fantastic"] and "fantastic" not in _told:
        _told.add("fantastic")
        print(f"[H3 Royale] {rolling_refmods.PACK} isn't installed. The H3 Royale workflow needs it: install it "
              "from the Manager and restart Comfy.")
    import shutil
    if shutil.which("ffmpeg") is None and "ffmpeg" not in _told:
        _told.add("ffmpeg")
        print("[H3 Royale] ffmpeg isn't on this machine's PATH, and every take is written with it. Install ffmpeg "
              "(ffmpeg.org) and restart Comfy.")
    return has, models


class H3RollingTimeline:
    """A long H3 video from pictures and prompts, inside your own graph: it hands out frames and audio. The video
    is a list of pieces: shots rendered on their own, and bridges pinned between each pair of shots. The same
    engine as H3 Royale, and its settings come from the same list (royale_fields), minus the arms."""

    CATEGORY = "MiniMax H3/rolling"
    RETURN_TYPES = ("IMAGE", "AUDIO", "STRING")
    RETURN_NAMES = ("frames", "audio", "plan")
    FUNCTION = "run"

    @classmethod
    def INPUT_TYPES(cls):
        optional = _wires({
            "sampler": ("SAMPLER", {"tooltip": "Not wired = er_sde"}),
            "sigmas": ("SIGMAS", {"tooltip": "Not wired = 6 steps, beta"}),
        })
        required = {
            "model": ("MODEL",),
            "clip": ("CLIP",),
            "vae": ("VAE", {"tooltip": "Video VAE"}),
            "audio_vae": ("VAE", {"tooltip": "Audio VAE"}),
            "prompt": ("STRING", {"multiline": True, "default": "",
                                  "tooltip": "Sent to H3 as typed, for every piece, with the pictures that piece has. Optional: {beat} marks where each storyboard piece's text goes."}),
            "storyboard": ("STRING", {"multiline": True, "default": "", "tooltip": STORYBOARD_TIP}),
            "width": ("INT", {"default": 864, "min": 256, "max": 2048, "step": 32}),
            "height": ("INT", {"default": 480, "min": 256, "max": 2048, "step": 32}),
        }
        required.update(royale_fields.native_inputs(lists={"upscale_models": [royale_fields.AUTO] + _packs()[1]}))
        # hidden: the job as queued and this node's id in it, so the piece cache can tell what was wired into `model`
        return {"required": required, "optional": optional, "hidden": {"job_graph": "PROMPT", "node_id": "UNIQUE_ID"}}

    def run(self, model, clip, vae, audio_vae, prompt, storyboard="", width=864, height=480, sampler=None, sigmas=None,
            ref_video=None, ref_audio=None, ref_audio_2=None, mods=None, source_video=None, source_mask=None,
            control_video=None,
            # not on the node; honoured from an API graph
            timeline="", beat="", steps=6, sampler_name="er_sde", scheduler="beta", pin_mode=None,
            job_graph=None, node_id=None, **kw):
        from . import storyboard as storyboard_mod
        for mod in (royale_fields, royale_config, rolling_core, rolling_refmods, rolling_timeline, storyboard_mod):
            importlib.reload(mod)
        wired = rolling_timeline.wired_id(job_graph, node_id, "model")
        st = royale_fields.defaults()
        st.update({k: kw.pop(k) for k in list(kw) if k in royale_fields.BY_KEY})
        pictures, said = kw, royale_fields.said
        mod_groups = rolling_refmods.groups(mods)
        box = (storyboard or "").strip() or (timeline or "").strip()
        solo, notes = None, []
        pins = storyboard_mod.read_pins(said(st["pins"]))
        sound = st["sound"] if isinstance(st["sound"], str) else ("on" if st["sound"] else "off")
        audio, sound = rolling_timeline.node_sound(said(st["audio"]), sound, ref_audio is not None)
        audio_2 = said(st["audio_2"])
        roles = rolling_timeline.sound_roles(audio, audio_2, ref_audio is not None, ref_audio_2 is not None,
                                             ref_video is not None, source_video is not None)
        if box[:1] in ("[", "{"):  # a timeline as JSON
            tl = box
        else:
            loaded = [i for i in range(1, 10) if pictures.get(f"picture_{i}") is not None]
            built = storyboard_mod.build(box, prompt, st["shots"], st["seed"], loaded, ref_video is not None,
                                         rolling_timeline.sound_media(roles), beat, pins=pins,
                                         fill=rolling_timeline.fill_of(
                                             ref_video, source_video, source_mask, said(st["source"]), st["shot_seconds"],
                                             st["bridge_seconds"], BRIDGE_HOLDS.get(st["bridge_hold"], (5, 0)),
                                             pin_mode or st["bridge_method"]))
            tl, solo, notes, pins = {"pieces": built["pieces"]}, built["solo"], built["notes"], None
            if royale_config.keep_words():
                for k, p in enumerate(built["pieces"]):
                    print(f"[H3 Rolling Timeline] piece {k + 1} ({p['kind']}) is sent:\n{p['prompt']}\n")
        return rolling_timeline.run_timeline(
            model, clip, vae, audio_vae, tl, prompt, beat, round(st["shot_seconds"] * rolling_core.FPS),
            round(st["bridge_seconds"] * rolling_core.FPS), width, height, steps, sampler_name, scheduler, st["seed"],
            st["ref_image_size"], pin_mode=pin_mode or st["bridge_method"], runup=17 if st["lead_in"] else 0,
            bridge_color=st["bridge_color"], audio=audio, audio_2=audio_2, ref_audio_2=ref_audio_2, sound=sound,
            upscale_pass=st["upscale_pass"], upscale_megapixels=st["upscale_megapixels"],
            upscale_steps=st["upscale_steps"], upscale_denoise=st["upscale_denoise"],
            frame_labels=st["frame_labels"], pictures=[pictures.get(f"picture_{i}") for i in range(1, 10)],
            ref_video=ref_video, ref_audio=ref_audio, sampler=sampler, sigmas=sigmas, solo=solo, extra_notes=notes,
            hold=BRIDGE_HOLDS.get(st["bridge_hold"], (5, 0)), keystone=st["keystone"], frame_pins=pins,
            source_video=source_video, source_mask=source_mask, source=said(st["source"]),
            model_kind=said(st["model_kind"]), eta=said(st["eta"]), s_noise=said(st["s_noise"]),
            pin_hold=said(st["pin_hold"]), pin_hold_sound=said(st["pin_hold_sound"]), upscaler=said(st["upscaler"]),
            upscale_model=said(st["upscale_model"]), control_video=control_video, lock=said(st["lock"]),
            mods=rolling_refmods.rows(mod_groups, rolling_refmods.state(mod_groups)) if mods is not None else None,
            cond_tag=[["wired model", wired]] if wired else None)


class H3RoyaleWords:
    """The prompt and the storyboard, in two boxes that can be as big as you like, wired into H3 Royale's prompt
    and storyboard inputs. Any node that outputs text can be wired there instead."""

    CATEGORY = "MiniMax H3/rolling"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("prompt", "storyboard")
    FUNCTION = "run"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"words": ("H3_ROYALE_WORDS", {"storyboard_tip": STORYBOARD_TIP, "prompt_tip": (
            "Sent to H3 as typed, for every piece, with the pictures that piece has. {a}, {b} ... are slots an arm "
            "can fill; {a: some words} gives the baseline's words.")})}}

    def run(self, words=None):
        import json
        if isinstance(words, str):
            try:
                words = json.loads(words)
            except ValueError:
                words = {"prompt": words}
        words = words if isinstance(words, dict) else {}
        return (str(words.get("prompt") or ""), str(words.get("storyboard") or ""))


def _picked(st, ref_video, source_video, ref_audio, ref_audio_2):
    """The videos picked on the Royale box, in place of the wires they stand for: each is read a stretch at a time
    (rolling_core.VideoFile). A picked video's sound goes into the first sound input nothing is wired into, the
    reference video's first. A video both picked and wired is refused."""
    sounds = [ref_audio, ref_audio_2]
    out = []
    for key, wired, what, wire in (("ref_file", ref_video, "reference", "ref_video"),
                                   ("source_file", source_video, "source", "source_video")):
        pick = st.get(key) or {}
        if not pick.get("file"):
            out.append(wired)
            continue
        if wired is not None:
            raise ValueError(f"a {what} video is picked on the box ({pick['file']}) and another comes in on the {wire} "
                             "wire (from the media loader, for example): use one or the other")
        if not folder_paths.exists_annotated_filepath(pick["file"]):
            raise ValueError(f"{what} video file not found in the input folder: {pick['file']}")
        path = folder_paths.get_annotated_filepath(pick["file"])
        video = rolling_core.VideoFile(path, pick["start"], pick["end"])
        print(f"[H3 Rolling Royale] {what} video {pick['file']}: {video.shape[0]} frames at {video.shape[2]}x{video.shape[1]}, "
              "read a stretch at a time")
        out.append(video)
        if None in sounds:
            snd = rolling_core._load_audio(path, video.start, video.shape[0] / rolling_core.FPS)
            if snd is not None:
                sounds[sounds.index(None)] = snd
    return out[0], out[1], sounds[0], sounds[1]


class H3RollingRoyale:
    """One scene rendered several ways on the same seeds, for comparing settings. The node's own settings are the
    baseline; the arms say what each other arm changes. Loads the model and LoRAs itself so arms can swap them.
    Writes one mp4 per take and royale.json to output/h3_royale/<time>/. Every setting is in the one `settings`
    input (see royale_fields.py)."""

    CATEGORY = "MiniMax H3/rolling"
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("report", "folder")
    FUNCTION = "run"
    OUTPUT_NODE = True

    @classmethod
    def INPUT_TYPES(cls):
        has, up_models = _packs()
        panel = royale_fields.panel({
            "unets": folder_paths.get_filename_list("diffusion_models"),
            "loras": folder_paths.get_filename_list("loras"),
            "samplers": list(comfy.samplers.KSampler.SAMPLERS), "schedulers": list(comfy.samplers.KSampler.SCHEDULERS),
            "upscale_models": [royale_fields.AUTO] + up_models, "videos": _video_files(), "has": has})
        panel["arms_tip"] = ARMS_TIP
        required = {
            "clip": ("CLIP",),
            "vae": ("VAE", {"tooltip": "Video VAE"}),
            "audio_vae": ("VAE", {"tooltip": "Audio VAE"}),
            "prompt": ("STRING", {"forceInput": True, "tooltip": "The prompt, from H3 Royale Words or any node that outputs text."}),
            "settings": ("H3_ROYALE_SETTINGS", {"panel": panel}),
        }
        optional = {"storyboard": ("STRING", {"forceInput": True, "tooltip": "Optional. " + STORYBOARD_TIP.split("\n")[0]})}
        # hidden: the whole job as queued (saved into the run folder so the results page can start a new run
        # from one of this run's takes), this node's id in it, and what the page sent along when it did
        return {"required": required, "optional": _wires(optional),
                "hidden": {"job_graph": "PROMPT", "node_id": "UNIQUE_ID", "extra": "EXTRA_PNGINFO"}}

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        # Runs on every queue, never served from Comfy's node cache: a run where a take failed still ends
        # normally, so Comfy would hand that result back on the next queue and nothing could be retried.
        # Finished pieces and takes come from our own caches, so a queue with nothing new is quick.
        return float("NaN")

    def run(self, clip, vae, audio_vae, prompt, settings=None, storyboard="", ref_video=None, ref_audio=None,
            ref_audio_2=None, mods=None, source_video=None, source_mask=None, control_video=None,
            job_graph=None, node_id=None, extra=None, **kw):
        from . import storyboard as storyboard_mod
        for mod in (royale_fields, royale_config, rolling_core, rolling_refmods, rolling_timeline, storyboard_mod, rolling_royale):
            importlib.reload(mod)
        st = royale_fields.read(settings)
        if not st["model"]:
            raise ValueError("no model is picked on the node")
        ref_video, source_video, ref_audio, ref_audio_2 = _picked(st, ref_video, source_video, ref_audio, ref_audio_2)
        base = royale_fields.base_of(st)
        base["pins"] = storyboard_mod.read_pins(base["pins"])
        base["audio"], base["sound"] = rolling_timeline.node_sound(base["audio"], "on" if st["sound"] else "off",
                                                                   ref_audio is not None)
        extra = extra if isinstance(extra, dict) else {}
        if (extra.get("h3royale_base") or {}).get("exact"):  # a run started from a take that had an exact size
            base["exact"] = [int(x) for x in extra["h3royale_base"]["exact"]]
        # "base": what a run started from the page was handed beside the job, so Continue can hand it over again
        job = ({"prompt": job_graph, "node_id": str(node_id), "base": extra.get("h3royale_base") or {}}
               if job_graph and node_id is not None else None)
        report, folder = rolling_royale.run_royale(
            clip, vae, audio_vae, prompt or "", storyboard or "", st["arms"], base, st["shots"], st["seed"],
            st["frame_labels"], st["mode"], [kw.get(f"picture_{i}") for i in range(1, 10)], ref_video=ref_video,
            ref_audio=ref_audio, ref_audio_2=ref_audio_2, source_video=source_video, source_mask=source_mask,
            control_video=control_video, job=job, origin=extra.get("h3royale_origin"), mods=mods,
            refmod_weights=(extra.get("h3royale_base") or {}).get("refmods"),
            place={"on": bool(st["place"]), "words": st["place_prompt"] or "", "seed": int(st["place_seed"]),
                   "more": st["more_places"]},
            run_name=st["name"], canvas=extra.get("workflow"))
        return {"ui": {"text": [report]}, "result": (report, folder)}


class H3Notes:
    """A plain text box for notes. Its words are kept in a file in Comfy's user folder (h3_notes.txt) by
    web/h3_notes.js, not in the workflow, so they are the same in every workflow and survive one being rebuilt
    or never saved. Does nothing when a job runs."""

    CATEGORY = "MiniMax H3/rolling"
    RETURN_TYPES = ()
    FUNCTION = "run"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"notes": ("STRING", {"multiline": True, "default": "",
                                                   "tooltip": "Kept outside the workflow: the same notes wherever this node is, saved as you type."})}}

    def run(self, notes=""):
        return ()


class H3RoyaleHowTo:
    """Shows the pack's cheat sheet (ROYALE_CHEATSHEET.md) as it is on disk; web/h3_royale_boxes.js reads it
    every time a workflow with this box opens. Nothing is kept in the workflow. Does nothing when a job runs."""

    CATEGORY = "MiniMax H3/rolling"
    RETURN_TYPES = ()
    FUNCTION = "run"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"sheet": ("H3_ROYALE_HOWTO", {})}}

    def run(self, sheet=None):
        return ()


class H3StoryboardHowTo(H3RoyaleHowTo):
    """The same box showing the storyboard guide (STORYBOARD_GUIDE.md): how a take of several shots is written."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"sheet": ("H3_ROYALE_HOWTO", {"sheet": "storyboard"})}}


NODE_CLASS_MAPPINGS = {
    "H3Notes": H3Notes,
    "H3RoyaleHowTo": H3RoyaleHowTo,
    "H3StoryboardHowTo": H3StoryboardHowTo,
    "H3RollingSource": H3RollingSource,
    "H3RollingPicture": H3RollingPicture,
    "H3RollingTimeline": H3RollingTimeline,
    "H3RollingRoyale": H3RollingRoyale,
    "H3RoyaleWords": H3RoyaleWords,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "H3Notes": "H3 Notes (kept outside the workflow)",
    "H3RoyaleHowTo": "H3 Royale How To (the cheat sheet)",
    "H3StoryboardHowTo": "H3 Storyboard How To (several shots in one take)",
    "H3RollingSource": "H3 Rolling Source (scrub)",
    "H3RollingPicture": "H3 Rolling Picture (may be empty)",
    "H3RollingTimeline": "H3 Timeline (shots + bridges)",
    "H3RollingRoyale": "H3 Royale",
    "H3RoyaleWords": "H3 Royale Words",
}
WEB_DIRECTORY = "./web"

_ensure_empty_picture()

# The Royale results page: http://<this Comfy>:8188/h3royale
try:
    from server import PromptServer

    from . import royale_server
    royale_server.register(PromptServer.instance.routes)
except Exception as e:  # the nodes still work without the page
    print(f"[H3 Rolling Royale] results page not available: {e}")
