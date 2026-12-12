"""H3 Rolling: nodes for MiniMax H3 in ComfyUI.

  H3 Royale             one scene rendered several ways (arms x seeds) for comparing settings, with a results
                        page at /h3royale. Its settings are one input, drawn as a panel by web/h3_royale_node.js
                                                               rolling_royale.py, royale_server.py, royale_page/
  H3 Royale Words       the prompt and the storyboard, wired into H3 Royale

royale_fields.py is the one list of settings (the panel and saved jobs both come from it). royale_config.py reads h3_royale.json in Comfy's user folder: keep_words, and where the caches are and how big.

The Royale's engine is rolling_timeline.run_timeline (shots, bridges and the piece cache) with storyboard.py. rolling_core,
rolling_timeline, rolling_royale, rolling_refmods, royale_fields, royale_config and storyboard are reloaded on every run, so an edit to them
needs no restart; this file, royale_server.py and royale_proxy.py do."""

import importlib
import os

import comfy.samplers
import folder_paths

from . import rolling_core, rolling_refmods, rolling_royale, rolling_timeline, royale_config, royale_fields, royale_loader

VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v")



def _video_files():
    root = folder_paths.get_input_directory()
    found = []
    for dirpath, _, files in os.walk(root):
        for f in files:
            if f.lower().endswith(VIDEO_EXTS):
                found.append(os.path.relpath(os.path.join(dirpath, f), root).replace("\\", "/"))
    return sorted(found)


STORYBOARD_TIP = """Optional. Empty = the prompt above, for every piece ('shots' of them).

>  starts a shot,  ~  starts a bridge. Everything up to the next marker is that piece's text. It goes where {beat} is in the prompt, or on the end of the prompt if there is no {beat}, or is the whole prompt if the prompt box is empty.

Settings are bare lowercase words right after the marker:
  7s or 158f = length    image 3 = start handing picture 3 over    -image 2 = stop handing picture 2 over
  video 2, -video 2, audio 4, -audio 4 = the same for the media loader's videos and sounds, by its numbers
  pin audio 4 frame 48 = anchor sound 4 from that frame of this shot on    copy audio 4 = sound 4 is this shot's sound, the recording itself
  take 2 = another roll of this piece    seed 5001 = this exact seed    solo = render only this piece

Above the first piece, optional:
  image 1: <Subject 1> is the woman in <Picture>.
    keep: her appearance and clothing from <Picture>
  image 2, 3: <Subject 2> is the room in <Picture>.
  video 1: <Video> is the source video for the target video edit.
  audio 2: <Audio> is the voice-timbre reference for <Subject 1> (S1).
    keep: reference - its timbre guides the delivery without copying the signal
  start: image 1, image 2, video 1, audio 2
  copy audio 4        (on a line of its own: sound 4 is the whole take's sound, along every shot and bridge)
The node then writes the subject_definitions and retention_analysis lines for each piece from the images that piece has, with the picture numbers filled in.

<Picture N> typed by hand always means the media loader's picture N. JSON (a list of pieces) is still accepted here."""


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
  encoder = nvfp4 | h3_int8; video vae = int8 | fp16; audio vae = fp32      the model's own files, by any part of the name
  audio = source | copy | reference | generate  what the reference video file's own sound is for.  audio 2 = source | off: the source video file's
  lock = video 3 | on | off, strength 0.8       the structure lock; video 3: the media loader's third video is the control video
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
pin hold, pin hold sound, lora N picture, lora N words, lora N blocks, audio, audio 2, sound, volume, encoder (the text encoder file), video vae, audio vae,
refmod pictures (every 4th / all), refmod N (on / off / a weight), refmod N look, refmod N voice,
seeds, and any slot letter.

{a: handheld, slight sway} in the prompt is a slot with the words the baseline uses. An arm that sets a slot runs on the node's seeds like any other arm."""

BRIDGE_HOLDS = royale_fields.BRIDGE_HOLDS
WIRE_TIPS = {
    "mods": ("RefMods from a Fantastic H3 RefMod Stack. In the prompt they come after the media: a look made from several "
             "pictures is the next <Video n>, a voice the next <Audio n>; the report lists the exact tags."),
    "references": ("The media loader's references output: every picture, video and sound switched on in the "
                   "loader, any number of them, numbered as the loader numbers them (<Picture 1>, <Video 1>, "
                   "<Audio 1>). Each is handed to H3 whole, and the prompt says what it is for. H3 takes 9 pictures, "
                   "3 videos and 3 sounds at a time, so with more the storyboard says which each shot gets. A clip "
                   "marked for editing in the loader, with its mask, is the take's edit."),
}
_told = set()


# What the node takes on wires: the words, the media loader's bundle and the RefMod stack. Everything else is
# picked on its panel. The inputs below were sockets until 12-12 and are still taken when a job carries them
# (Comfy hands a node every wired input a job names, declared or not): a run made before then can be continued,
# upscaled or opened from the results page, and a workflow saved before then still runs as it was wired.
OLD_WIRES = ("clip", "vae", "audio_vae", "ref_video", "ref_audio", "ref_audio_2", "source_video", "source_mask",
             "control_video") + tuple(f"picture_{i}" for i in range(1, 10))
_MODELS = {}   # the baseline's text encoder and VAEs, kept between runs: {"encoder": (name, object), ...}


def _named(files, word):
    """The files with `word` in their name (H3's own are named so); every file when none is."""
    return [x for x in files if word in x.lower()] or list(files)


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


def _picked(st, ref_video, source_video, ref_audio, ref_audio_2, old):
    """The videos picked on the Royale box: each is read a stretch at a time (rolling_core.VideoFile). The
    reference video's own sound is the first of the node's two sounds (the `audio` setting, beside its picker) and
    the source video's the second (`audio_2`). old: the job carries sounds or videos on the node's old sockets;
    then a picked video's sound goes into the first of the two that nothing is wired into, as it did, and a video
    both picked and wired is refused. -> (ref_video, source_video, ref_audio, ref_audio_2, which of the two sounds
    came with a picked video)."""
    sounds, mine = [ref_audio, ref_audio_2], [False, False]
    out = []
    for k, (key, wired, what, wire) in enumerate((("ref_file", ref_video, "reference", "ref_video"),
                                                  ("source_file", source_video, "source", "source_video"))):
        pick = st.get(key) or {}
        if not pick.get("file"):
            out.append(wired)
            continue
        if wired is not None:
            raise ValueError(f"a {what} video is picked on the box ({pick['file']}) and another comes in on the {wire} "
                             "wire: use one or the other")
        if not folder_paths.exists_annotated_filepath(pick["file"]):
            raise ValueError(f"{what} video file not found in the input folder: {pick['file']}")
        path = folder_paths.get_annotated_filepath(pick["file"])
        video = rolling_core.VideoFile(path, pick["start"], pick["end"])
        print(f"[H3 Rolling Royale] {what} video {pick['file']}: {video.shape[0]} frames at {video.shape[2]}x{video.shape[1]}, "
              "read a stretch at a time")
        out.append(video)
        at = (sounds.index(None) if None in sounds else None) if old else (k if sounds[k] is None else None)
        if at is not None:
            snd = rolling_core._load_audio(path, video.start, video.shape[0] / rolling_core.FPS)
            if snd is not None:
                sounds[at], mine[at] = snd, True
    return out[0], out[1], sounds[0], sounds[1], mine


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
        royale_loader.install()
        panel = royale_fields.panel({
            "unets": folder_paths.get_filename_list("diffusion_models"),
            "loras": folder_paths.get_filename_list("loras"),
            "samplers": list(comfy.samplers.KSampler.SAMPLERS), "schedulers": list(comfy.samplers.KSampler.SCHEDULERS),
            "upscale_models": [royale_fields.AUTO] + up_models, "videos": _video_files(), "has": has,
            "encoders": [royale_fields.AUTO] + _named(folder_paths.get_filename_list("text_encoders"), "h3"),
            "video_vaes": [royale_fields.AUTO] + _named(folder_paths.get_filename_list("vae"), "video"),
            "audio_vaes": [royale_fields.AUTO] + _named(folder_paths.get_filename_list("vae"), "audio")})
        panel["arms_tip"] = ARMS_TIP
        required = {
            "prompt": ("STRING", {"forceInput": True, "tooltip": "The prompt, from H3 Royale Words or any node that outputs text."}),
            "settings": ("H3_ROYALE_SETTINGS", {"panel": panel}),
        }
        optional = {"storyboard": ("STRING", {"forceInput": True, "tooltip": "Optional. " + STORYBOARD_TIP.split("\n")[0]}),
                    "references": ("H3_REFS", {"tooltip": WIRE_TIPS["references"]}),
                    "mods": ("H3_REF_MODS", {"tooltip": WIRE_TIPS["mods"]})}
        # hidden: the whole job as queued (saved into the run folder so the results page can start a new run
        # from one of this run's takes), this node's id in it, and what the page sent along when it did
        return {"required": required, "optional": optional,
                "hidden": {"job_graph": "PROMPT", "node_id": "UNIQUE_ID", "extra": "EXTRA_PNGINFO"}}

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        # Runs on every queue, never served from Comfy's node cache: a run where a take failed still ends
        # normally, so Comfy would hand that result back on the next queue and nothing could be retried.
        # Finished pieces and takes come from our own caches, so a queue with nothing new is quick.
        return float("NaN")

    def run(self, prompt, settings=None, storyboard="", references=None, mods=None,
            job_graph=None, node_id=None, extra=None, **kw):
        from . import storyboard as storyboard_mod
        for mod in (royale_fields, royale_config, rolling_core, rolling_refmods, rolling_timeline, storyboard_mod, rolling_royale):
            importlib.reload(mod)
        st = royale_fields.read(settings)
        if not st["model"]:
            raise ValueError("no model is picked on the node")
        # what a job from before 12-12 still carries on the node's old sockets (OLD_WIRES)
        clip, vae, audio_vae, ref_video, ref_audio, ref_audio_2, source_video, source_mask, control_video = (
            kw.get(k) for k in OLD_WIRES[:9])
        old = any(x is not None for x in (ref_video, ref_audio, ref_audio_2, source_video, source_mask, control_video))
        ref_video, source_video, ref_audio, ref_audio_2, mine = _picked(st, ref_video, source_video, ref_audio, ref_audio_2, old)
        base = royale_fields.base_of(st)
        size = base.pop("resolution")
        if size:   # Custom Resolution on the panel: that width and height, and the shape nearest to it for an arm to start from
            A = royale_fields.ASPECTS
            base["exact"], base["mp"] = size, max(0.1, round(size[0] * size[1] / (1024 * 1024), 2))
            base["aspect"] = min(A, key=lambda k: abs(A[k][0] / A[k][1] - size[0] / size[1]))
        base["pins"] = storyboard_mod.read_pins(base["pins"])
        pictures, refs, edit = [kw.get(f"picture_{i}") for i in range(1, 10)], None, None
        if references is not None:   # the media loader's bundle: its pictures, and its videos and sounds whole
            pictures, refs = royale_loader.media(references, pictures, (
                ("ref_video", ref_video), ("ref_audio", ref_audio), ("ref_audio_2", ref_audio_2),
                ("source_video", source_video), ("control_video", control_video)))
            edit = royale_loader.edit(references)
        if edit is not None:   # the clip the loader has marked for editing, and its mask: the Royale's edit, a stretch at a time
            if source_video is not None or source_mask is not None:
                raise ValueError(f"the media loader has a clip marked for editing ({edit['name']}) and a source video is "
                                 "picked on the box as well: a take is built on one video. Clear one of the two")
            source_video, source_mask = edit["video"], edit["mask"]
            print(f"[H3 Rolling Royale] editing {edit['name']} from the media loader: {source_video.shape[0]} frames at "
                  f"{source_video.shape[2]}x{source_video.shape[1]}, read a stretch at a time")
            if edit["sound"] is not None and ref_audio_2 is None:
                ref_audio_2, mine[1] = edit["sound"], True
            if refs and edit["at"] is not None and edit["hide"] != "off" and edit["at"] < len(refs["videos"]):
                refs["videos"][edit["at"]] = royale_loader.hidden(refs["videos"][edit["at"]], edit)
        # a picked video's own sound, with nothing said about it, goes with its video (rolling_timeline, "sound").
        # With both videos picked, source is the source video's: the reference video's sound then isn't used
        if not old:
            if mine[1] and base["audio_2"] is None:
                base["audio_2"] = "source"
            if mine[0] and base["audio"] is None:
                base["audio"] = "generate" if mine[1] and base["audio_2"] == "source" else "source"
            if not mine[0] and mine[1] and base["audio"] not in (None, "generate") and royale_fields.said(st["audio_2"]) is None:
                base["audio_2"], base["audio"] = base["audio"], None   # a template from when the first free sound took it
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
            st["frame_labels"], st["mode"], pictures, ref_video=ref_video,
            ref_audio=ref_audio, ref_audio_2=ref_audio_2, source_video=source_video, source_mask=source_mask,
            control_video=control_video, job=job, origin=extra.get("h3royale_origin"), mods=mods,
            refmod_weights=(extra.get("h3royale_base") or {}).get("refmods"),
            place={"on": bool(st["place"]), "words": st["place_prompt"] or "", "seed": int(st["place_seed"]),
                   "more": st["more_places"]},
            run_name=st["name"], canvas=extra.get("workflow"), refs=refs, models=_MODELS,
            loader_edit={k: edit[k] for k in ("grow", "feather", "invert", "name", "at")} if edit is not None else None)
        return {"ui": {"text": [report]}, "result": (report, folder)}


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
    "H3RoyaleHowTo": H3RoyaleHowTo,
    "H3StoryboardHowTo": H3StoryboardHowTo,
    "H3RollingRoyale": H3RollingRoyale,
    "H3RoyaleWords": H3RoyaleWords,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "H3RoyaleHowTo": "H3 Royale How To (the cheat sheet)",
    "H3StoryboardHowTo": "H3 Storyboard How To (several shots in one take)",
    "H3RollingRoyale": "H3 Royale",
    "H3RoyaleWords": "H3 Royale Words",
}
WEB_DIRECTORY = "./web"


# The Royale results page: http://<this Comfy>:8188/h3royale
try:
    from server import PromptServer

    from . import royale_server
    royale_server.register(PromptServer.instance.routes)
except Exception as e:  # the nodes still work without the page
    print(f"[H3 Rolling Royale] results page not available: {e}")
