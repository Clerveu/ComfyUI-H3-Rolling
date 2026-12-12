"""Every setting the Royale node has, once. The node's panel (web/h3_royale_node.js) is drawn from this list and
a saved job is read back through it, so the two can't drift apart.

The Royale node keeps all of its settings in one input, `settings`: a dict (or the same as JSON text) with any of
the keys below; a key left out is at its default. From an API graph that is all there is to it:
    "settings": {"model": "h3.safetensors", "steps": 8, "arms": "shift = 6 | 12", "loras": [{"file": "x.safetensors"}]}

No Comfy imports here, so it can be read and tested on its own.
"""
import json

FPS = 24
ASPECT_CUSTOM = "Custom Resolution"   # an exact width and height, typed on the panel in place of megapixels
ASPECT_VIDEO = "Same as the video"   # the shape of the reference video (else the source video); 16:9 with neither
ASPECTS = {"1:1 (Square)": (1, 1), "2:3 (Portrait Photo)": (2, 3), "3:2 (Photo)": (3, 2), "3:4 (Portrait Standard)": (3, 4),
           "4:3 (Standard)": (4, 3), "9:16 (Portrait Widescreen)": (9, 16), "16:9 (Widescreen)": (16, 9),
           "21:9 (Ultrawide)": (21, 9)}
BRIDGE_HOLDS = {"5 frames": (5, 0), "22 frames": (22, 17)}
SEED_MAX = 0xffffffffffffffff
AUTO = "auto"  # a dropdown left on this is "nothing said": the engine decides from what is wired

# the sections, in the order the panel draws them: (id, title, column)
GROUPS = [
    ("every", "Run and model", "left"), ("loras", "LoRAs", "left"), ("size", "Size and length", "left"), ("sampling", "Sampling", "left"),
    ("upscale", "Upscale", "left"), ("refs", "Reference pictures", "left"), ("review", "For review", "left"),
    ("compare", "What to compare", "right"), ("pins", "Pins: lock a frame", "right"), ("audio", "Audio", "right"),
    ("long", "Storyboard Scenes", "right"), ("place", "Places", "right"),
    ("source", "Long rolling reference video / continuation", "right"),
]


def _f(key, t, lab, default, group, tip="", **more):
    return dict(key=key, t=t, lab=lab, default=default, group=group, tip=tip, **more)


# t: text | area | bool | int | num | optnum (a number that may be left empty = the engine's own) | combo |
#    loras | arms | pins | source | lock | places | size (the last seven are drawn by their own code in the panel)
# when / unless: {another key: its value}: the row is shown only while (or except while) that setting has that value
FIELDS = [
    _f("name", "text", "name", "", "every", "How this run is listed on the results page. Empty: it is listed by its time.",
       ph="how this run is listed on the page"),
    _f("model", "combo", "model", "", "every", "The baseline's diffusion model. The node loads it itself, so an arm can swap it.", opts="unets"),
    _f("encoder", "combo", "text encoder", AUTO, "every",
       "The H3 text encoder file: it reads the prompt and looks at the references. auto: the H3 one in the "
       "text_encoders folder (the 4-bit one when there are several). An arm can swap it: encoder = int8.", opts="encoders"),
    _f("video_vae", "combo", "video VAE", AUTO, "every",
       "The H3 video VAE file: it turns the model's output into frames, and pictures and videos into what the model "
       "reads. auto: the H3 one in the vae folder (the int8 one when there are several). An arm can swap it: "
       "video vae = fp16.", opts="video_vaes"),
    _f("audio_vae", "combo", "audio VAE", AUTO, "every",
       "The H3 audio VAE file, the same for sound. auto: the H3 one in the vae folder. An arm can swap it: "
       "audio vae = fp32.", opts="audio_vaes"),
    _f("model_kind", "combo", "model kind", "reference", "every",
       "Which family of H3 checkpoint the model is. reference: the prompt points at pictures, a video and sounds "
       "(Comfy's Reference to Video). image: text to video and image to video (Comfy's Image to Video); a picture "
       "pinned on the first or last frame goes in as that frame, and reference pictures, the reference video, "
       "reference sounds and RefMods are left out. It can't be read off the file.",
       opts=["reference", "image"]),
    _f("loras", "loras", "LoRAs", [], "loras",
       "Any number of rows. Off = in the list but not used by the baseline; an arm can turn it on (lora 2 = on). "
       "A row with no file picked isn't used, and a strength of 0 is that LoRA off. Behind the arrow: how much of it reaches the picture, the sound and the words (1 = left alone), and which "
       "of H3's 50 blocks it goes onto."),
    _f("aspect_ratio", "combo", "aspect_ratio", "16:9 (Widescreen)", "size", "The shape of the picture. Same as the video: the reference video's own shape (the source video's when "
       "there is no reference video), at the megapixels below; with no video it is 16:9. Custom Resolution: an exact width "
       "and height, typed below.", opts=[ASPECT_VIDEO] + list(ASPECTS) + [ASPECT_CUSTOM]),
    _f("megapixels", "num", "megapixels", 0.4, "size",
       "How big. 0.4 at 16:9 is 864x480, 0.6 is 1056x608; the plan shows the exact size (snapped to 32).",
       min=0.1, max=4.0, step=0.1, unless={"aspect_ratio": ASPECT_CUSTOM}),
    _f("resolution", "size", "width x height", [864, 480], "size",
       "The exact size of the picture, in pixels. Each side is brought down to a multiple of 32, as H3 needs.",
       min=64, max=4096, step=32, when={"aspect_ratio": ASPECT_CUSTOM}),
    _f("shot_seconds", "num", "shot_seconds", 5.0, "size",
       "Length of a shot that doesn't give its own. Snapped to the nearest length H3 can make (17k+5 frames), "
       "the same as a length typed on a storyboard line.", min=0.9, max=15.0, step=0.1),
    _f("seed", "int", "seed", 0, "sampling",
       "Every arm uses this seed. With more seeds per arm, take 2 uses seed + 1000, take 3 seed + 2000.",
       min=0, max=SEED_MAX),
    _f("steps", "int", "steps", 6, "sampling", "", min=1, max=100),
    _f("sampler_name", "combo", "sampler", "er_sde", "sampling", "", opts="samplers"),
    _f("scheduler", "combo", "scheduler", "beta", "sampling", "", opts="schedulers"),
    _f("shift", "num", "shift", 12.0, "sampling",
       "Where the steps are spent. Higher: more of them on layout and motion. Lower: more on fine detail. 12 is "
       "H3's own (with audio_shift at 3 the model is left untouched).", min=0.01, max=100.0, step=0.5),
    _f("audio_shift", "num", "audio_shift", 3.0, "sampling", "The same for the sound. 3 is H3's own.", min=0.01, max=100.0, step=0.5),
    _f("eta", "optnum", "eta", "", "sampling",
       "The sampler's eta: how much fresh noise each step adds. Empty: the sampler's own (er_sde: 1; 0 makes it a "
       "plain ODE). A sampler without one is refused.", step=0.05, ph="sampler's own"),
    _f("s_noise", "optnum", "s_noise", "", "sampling",
       "The sampler's s_noise: how strong the noise it adds is. Empty: the sampler's own (1).", step=0.05, ph="sampler's own"),
    _f("attention", "combo", "attention", "default", "sampling",
       "comfy kitchen: Comfy's INT8 attention (the Model Attention Backend node's 'comfy kitchen attention'). "
       "default: the model as loaded. The same seed gives a slightly different take under each.",
       opts=["default", "comfy kitchen"]),
    _f("sparse_attention", "text", "sparse attention", "", "sampling",
       "Comfy's Model Sparse Attention: off, on (sol-attn 1.3), sol-attn 1.3, sla 10 or vsa 10; then any of "
       "start 0.2, end 1, sink exact_kv, dense 0,1,47-49, extra 256, min 12288. Faster on long pieces; sla and "
       "vsa want weights trained for them.", ph="off"),
    _f("upscale_pass", "bool", "upscale_pass", False, "upscale",
       "Per piece: a latent upscale, then a short polish pass. Pieces already rendered at preview size are reused."),
    _f("upscaler", "combo", "upscaler", "3d", "upscale",
       "What the upscale pass runs. 3d: the 3D latent upscaler, then the polish steps on the whole piece. 2d: the "
       "pack's 2D upscaler, then the same polish. tiled: the 3D upscaler, then the polish in 512 px tiles, for "
       "sizes the card can't polish whole (a single shot only, and not an edit).",
       opts=["3d", "2d", "tiled"]),
    _f("upscale_model", "combo", "upscale model", AUTO, "upscale",
       "The latent upscaler's model file. auto: the one whose name says 3d (or 2d, for the 2D upscaler).",
       opts="upscale_models"),
    _f("upscale_megapixels", "num", "upscale_megapixels", 1.5, "upscale", "", min=0.2, max=4.0, step=0.1),
    _f("upscale_steps", "int", "upscale_steps", 2, "upscale", "", min=1, max=30),
    _f("upscale_denoise", "num", "upscale_denoise", 0.4, "upscale", "", min=0.05, max=1.0, step=0.05),
    _f("ref_image_size", "combo", "picture size", "max", "refs",
       "How big the reference pictures are handed over: max, or matched to the take's size.", opts=["max", "match"]),
    _f("refmod_pictures", "combo", "refmod_pictures", "every 4th", "refs",
       "For a RefMod made from several pictures: how many of them H3's text encoder is shown. every 4th: the first "
       "and every fourth after it (the RefMod pack's default). all: every picture; a little slower. The model "
       "itself always gets all of them.", opts=["every 4th", "all"]),
    _f("frame_labels", "bool", "frame_labels", False, "review",
       "Burn in which piece and which frame of it every frame is, plus the frame number and time."),
    _f("arms", "arms", "Arms", "", "compare",
       "The node's own settings are the baseline. Each row is one more arm and only says what is different."),
    _f("seeds_per_arm", "int", "seeds_per_arm", 1, "compare",
       "How many seeds every arm is rendered on. One take per arm compares luck as much as settings.", min=1, max=10),
    _f("mode", "combo", "mode", "run", "compare",
       "plan only: list the arms, count the takes and estimate the time, render nothing. places only (with the "
       "place switch on): draw four candidates of the first place, on place_seed and the three seeds after it, "
       "show them on the page and stop.", opts=["run", "plan only", "places only"]),
    _f("pins", "pins", "Pins", [], "pins",
       "A picture locked onto a frame: the first frame, the last, or a frame number (negative counts from the end). "
       "One picture per frame. A row can also be a clip of the source video, or a sound in the media loader from a frame on "
       "(audio 2 is the loader's <Audio 2>). On a storyboard a frame number counts inside shot 1."),
    _f("pin_hold", "optnum", "how hard a pin holds (picture)", "", "pins",
       "How clean H3 is shown the pictures it is handed, 0 to 1. Empty: H3's own (0.999). Lower mixes that much "
       "noise in, so they hold less hard. One number for pinned pictures and clips and reference pictures and "
       "videos alike. Frames held by a mask (a bridge's shared frames, the keystone, an edit) aren't touched.",
       step=0.001, ph="0.999"),
    _f("pin_hold_sound", "optnum", "how hard a pin holds (sound)", "", "pins",
       "The same for sounds, 0 to 1. Empty: H3's own (1). A copied sound is held by a mask and isn't touched.",
       step=0.01, ph="1"),
    _f("sound", "bool", "the file gets sound", True, "audio",
       "Off changes nothing that is rendered: the same pieces, from the cache if they are there, saved without sound."),
    _f("volume", "combo", "volume", "off", "audio",
       "The saved file's volume. off: as it was made. level: the volume is ridden so every shot sits at one level, "
       "the way a livestream sounds (applause comes up to the voice's level), then set to online loudness (-14). "
       "match: one gain for the whole file to -14; loud and quiet parts keep their distance. Changes nothing that "
       "is rendered.", opts=["off", "level", "match"]),
    _f("ref_file", "video", "reference video file", {"file": "", "start": 0.0, "end": 0.0}, "source",
       "A long video to re-make piece by piece: a video in ComfyUI's input folder (Upload adds one), from start to "
       "end in seconds (end 0: to its end). Each piece is handed its own stretch of it as a reference video, and "
       "reads only that stretch, so a long video doesn't fill the RAM. A video for H3 to take whole goes in the "
       "media loader.", opts="videos"),
    _f("audio", "combo", "its sound", AUTO, "source",
       "What the reference video's own sound is for. source: it goes with the video, each piece getting the stretch "
       "that goes with its stretch of the video. copy: it is the take's sound, held from the first frame, and the "
       "picture is drawn to fit it. reference: a voice to imitate. generate: it isn't used and H3 makes the sound. "
       "auto: source. (A sound in the media loader is handed over, pinned or copied from the storyboard.)",
       opts=[AUTO, "generate", "reference", "copy", "source"]),
    _f("source_file", "video", "source video file", {"file": "", "start": 0.0, "end": 0.0}, "source",
       "A video the take carries on from, or whose frames are pinned: picked the same way, and read a stretch at a "
       "time. (A clip to edit, with its mask, is marked in the media loader.)", opts="videos"),
    _f("audio_2", "combo", "its sound", AUTO, "source",
       "What the source video's own sound is for. source: it goes where the source video goes (pinned with every "
       "clip of it; held under an edit). off: it isn't used. auto: source.",
       opts=[AUTO, "off", "reference", "copy", "source"]),
    _f("source", "source", "source video", "", "source",
       "What the source video is for. pins: used only where a pin names it. continue: the take carries on from it, "
       "its last frames pinned from the first frame (5, 22, 39 ... work). edit: video to video; each piece starts "
       "from its own stretch of it and the mask's white is made again (grow 16, feather 8, invert, no paste). "
       "auto: edit when the media loader has a clip marked for editing with a mask, else pins when a pin names "
       "it, else continue."),
    _f("lock", "lock", "structure lock", "", "source",
       "Comfy's H3 Fun ControlNet. video 3: the media loader's third video is the control video (edges, a pose, "
       "depth); it is then not handed over as a reference unless the storyboard names it. on, with no video named: "
       "one is drawn from the source video, the tracked person blanked out of an edge drawing of the frame, so the "
       "scene, framing and camera follow the source and the person is drawn freely. strength 0 to 10; start and end "
       "are the share of the steps it is on for; track says who (person if empty); grow widens the blank; people "
       "is how many. Needs the Fun ControlNet Union patch in models/model_patches."),
    _f("shots", "int", "shots", 0, "long", "How many shots when the storyboard has no pieces in it (one bridge between each pair). "
       "0: as many as it takes to fill the reference video (under an edit, the source video) from its start to its "
       "end, at shot_seconds each; the last shot is cut to fit, so the take ends where the video does. With no "
       "video, 0 is one shot.", min=0, max=500),
    _f("bridge_seconds", "num", "bridge_seconds", 5.0, "long",
       "Length of a bridge that doesn't give its own, including the frames it shares with the shot on each side. "
       "Snapped to the nearest length H3 can make.",
       min=0.9, max=15.0, step=0.25),
    _f("bridge_hold", "combo", "bridge_hold", "5 frames", "long",
       "How much of its two neighbours a bridge holds. 5 frames: the last 5 of the shot before and 5 of the shot "
       "after; good for short storyboard transitions. 22 frames: 22 at each end, about a second of real motion to "
       "match, so pace carries across the join; shots and bridges then need to be about 3 seconds or longer. One "
       "bridge can say 'hold 5' or 'hold 22' on its storyboard line.", opts=list(BRIDGE_HOLDS)),
    _f("keystone", "bool", "keystone", False, "long",
       "Geiru Keystone, from roycho87's Geiru Context Suite: shot 1's first frame, the only frame from before any "
       "drift, is locked into the hidden first frame of every later shot, so each shot starts from shot 1's place, "
       "framing and pose. One shot can say 'keystone on' or 'keystone off' on its storyboard line."),
    _f("same_seed", "bool", "same_seed", False, "long",
       "On: every shot and bridge renders on the take's seed, so only the words and what is locked into a piece "
       "make it different. Off: shot N uses seed + N - 1 and bridge N seed + 50000 + N - 1."),
    _f("lead_in", "bool", "lead-in on later shots", True, "long",
       "Every shot after the first renders 17 extra frames at its start that are never shown, so the bridge before "
       "it arrives on the shot already in motion. Off: a later shot is rendered from its first shown frame."),
    _f("bridge_color", "bool", "bridge colour easing", True, "long",
       "After decoding, each bridge's free frames are eased onto the colours of the shot on each side, which takes "
       "out a brightness step where they meet. Changes nothing that is rendered."),
    _f("bridge_method", "combo", "bridge method", "mask", "long",
       "How a bridge holds its two shots. mask: the shots' own frames are written into the bridge and locked, so "
       "the joins are plain cuts. keyframe: they are handed over as guides, the bridge draws its own copy of them "
       "and each join is a 5-frame crossfade (a keyframe bridge holds 5 frames whatever bridge_hold says).",
       opts=["mask", "keyframe"]),
    _f("place", "bool", "place (H3 draws it)", False, "place",
       "Before any take, the node renders one 3-second clip from place_prompt alone, with the baseline's settings "
       "and the scene's pictures and RefMods, and puts its middle frame in the picture slot after the last picture for "
       "every take. Write {place} in the prompt or storyboard where that picture's tag goes. Off: {place} is sent as typed."),
    _f("place_prompt", "area", "place_prompt", "", "place",
       "The place, in words: the room and what is in it, the light, where the camera sits, and that no people are visible.",
       ph="the room, the light, where the camera sits. No people are visible.", rows=3),
    _f("place_seed", "int", "place_seed", -1, "place",
       "The seed the place is drawn on. -1: the run's seed. mode = places only draws this seed and the next three.",
       min=-1, max=SEED_MAX),
    _f("more_places", "places", "more places", [], "place",
       "More places, each drawn the same way from its own words on its own seed (-1: the run's seed) into the next "
       "free picture slot. Write {place 2}, {place 3} ... where that picture's tag goes ({place 1} is {place}); a "
       "storyboard line hands one over or not like any picture (image 4 / -image 4, by its slot; the plan says "
       "which). They are drawn only while the place switch is on."),
]
BY_KEY = {f["key"]: f for f in FIELDS}
LORA_ROW = {"file": "none", "on": True, "strength": 1.0, "picture": 1.0, "sound": 1.0, "words": 1.0, "blocks": ""}
PLACE_ROW = {"words": "", "seed": -1}


def defaults():
    return {f["key"]: (list(f["default"]) if isinstance(f["default"], list) else
                       dict(f["default"]) if isinstance(f["default"], dict) else f["default"]) for f in FIELDS}


def said(value):
    """A dropdown on auto, an empty box, None -> None; anything else as it is."""
    if value is None or (isinstance(value, str) and value.strip().lower() in ("", AUTO)):
        return None
    return value


def read(settings):
    """The node's `settings` input (a dict, JSON text, or nothing) -> every key, the ones not given at their
    default. Raises ValueError in plain words for a key it doesn't know or a value of the wrong kind."""
    if settings in (None, ""):
        settings = {}
    if isinstance(settings, str):
        try:
            settings = json.loads(settings)
        except ValueError as e:
            raise ValueError(f"settings isn't valid JSON: {e}")
    if not isinstance(settings, dict):
        raise ValueError("settings is a list of names and values, like {\"steps\": 8}")
    out = defaults()
    for key, v in settings.items():
        if key.startswith("_"):  # the panel's own state (which view the arms are in, what the seed does after a run)
            continue
        f = BY_KEY.get(key)
        if f is None:
            raise ValueError(f"settings: \"{key}\" isn't one of the node's settings")
        t = f["t"]
        try:
            if t == "bool":
                if isinstance(v, str):
                    v = v.strip().lower() in ("on", "true", "yes", "1")
                v = bool(v)
            elif t == "int":
                v = int(v)
            elif t == "num":
                v = float(v)
            elif t == "optnum":
                v = "" if said(v) is None else float(v)
            elif t == "loras":
                v = [lora_row(r, n) for n, r in enumerate(v or [], 1)]
            elif t == "places":
                v = [place_row(r, n) for n, r in enumerate(v or [], 2)]
            elif t == "video":
                v = video_pick(v)
            elif t == "size":
                if isinstance(v, str):
                    v = [x for x in v.lower().replace("x", " ").replace(",", " ").split()]
                v = [int(float(x)) for x in v]
                if len(v) != 2 or not all(f["min"] <= x <= f["max"] for x in v):
                    raise ValueError("two numbers")
            elif t == "pins":
                if isinstance(v, str) and v.strip():
                    v = json.loads(v)
                v = list(v or [])
            elif t in ("text", "area", "arms", "source", "lock", "combo"):
                v = "" if v is None else (json.dumps(v) if isinstance(v, (dict, list)) else str(v))
        except (TypeError, ValueError):
            raise ValueError(f"settings: {key} = {v!r} isn't a value it can take")
        for lim, worse in (("min", lambda a, b: a < b), ("max", lambda a, b: a > b)):
            if lim in f and isinstance(v, (int, float)) and not isinstance(v, bool) and worse(v, f[lim]):
                raise ValueError(f"settings: {key} = {v:g} is past its {lim} ({f[lim]:g})")
        out[key] = v
    return out


def video_pick(v):
    """A video picker's value -> {"file", "start", "end"}: a file name alone is the whole file."""
    if v in (None, ""):
        v = {}
    if isinstance(v, str):
        v = {"file": v}
    if not isinstance(v, dict) or set(v) - {"file", "start", "end"}:
        raise ValueError("a video picker is a file name, or {\"file\": ..., \"start\": 0, \"end\": 0}")
    out = {"file": str(v.get("file") or ""), "start": float(v.get("start") or 0), "end": float(v.get("end") or 0)}
    if out["start"] < 0 or out["end"] < 0:
        raise ValueError("a video picker's start and end are seconds from 0 up")
    return out


def lora_row(r, n=0):
    if isinstance(r, str):
        r = {"file": r}
    if not isinstance(r, dict):
        raise ValueError(f"LoRA row {n} is a file name or {{\"file\": ..., \"strength\": 1}}")
    unknown = set(r) - set(LORA_ROW) - {"live", "open"}
    if unknown:
        raise ValueError(f"LoRA row {n}: \"{sorted(unknown)[0]}\" isn't part of a row ({', '.join(LORA_ROW)})")
    row = dict(LORA_ROW, **{k: v for k, v in r.items() if k in LORA_ROW})
    row["file"] = str(row["file"] or "none")
    row["on"] = bool(row["on"])
    row["strength"] = float(row["strength"])
    row["blocks"] = "" if str(row["blocks"] or "").strip().lower() in ("", "all") else str(row["blocks"]).strip()
    return row


def place_row(r, n=0):
    if isinstance(r, str):
        r = {"words": r}
    if not isinstance(r, dict) or set(r) - set(PLACE_ROW):
        raise ValueError(f"place {n} is its words, or {{\"words\": ..., \"seed\": -1}}")
    seed = r.get("seed", -1)
    return {"words": str(r.get("words") or ""), "seed": -1 if seed in (None, "") else int(seed)}


def base_of(st):
    """The read settings -> the baseline the engine works from (rolling_royale.run_royale's `base`)."""
    return {
        "model": st["model"],
        "loras": [{"file": r["file"], "strength": r["strength"], "on": r["on"], "sound": r["sound"],
                   "picture": r["picture"], "words": r["words"], "blocks": r["blocks"] or None} for r in st["loras"]],
        "steps": st["steps"], "sampler": st["sampler_name"], "scheduler": st["scheduler"],
        "aspect": st["aspect_ratio"], "mp": st["megapixels"], "shot_seconds": st["shot_seconds"],
        # Custom Resolution: the exact size (the node hands it on as the run's exact size, with the nearest shape)
        "resolution": [x // 32 * 32 for x in st["resolution"]] if st["aspect_ratio"] == ASPECT_CUSTOM else None,
        "bridge_seconds": st["bridge_seconds"], "hold": BRIDGE_HOLDS.get(st["bridge_hold"], (5, 0))[0],
        "upscale": st["upscale_pass"], "upscale_mp": st["upscale_megapixels"], "upscale_steps": st["upscale_steps"],
        "upscale_denoise": st["upscale_denoise"], "upscaler": said(st["upscaler"]), "upscale_model": said(st["upscale_model"]),
        "ref_image_size": st["ref_image_size"], "seeds": st["seeds_per_arm"], "keystone": st["keystone"],
        "attention": st["attention"], "shift": st["shift"], "audio_shift": st["audio_shift"],
        "refmod_pictures": st["refmod_pictures"], "same_seed": st["same_seed"], "pins": st["pins"],
        "audio": said(st["audio"]), "audio_2": said(st["audio_2"]), "sound": st["sound"], "volume": st["volume"],
        "source": said(st["source"]), "lock": said(st["lock"]), "model_kind": said(st["model_kind"]),
        "eta": said(st["eta"]), "s_noise": said(st["s_noise"]), "pin_hold": said(st["pin_hold"]),
        "pin_hold_sound": said(st["pin_hold_sound"]), "sparse": said(st["sparse_attention"]),
        "lead_in": st["lead_in"], "bridge_color": st["bridge_color"], "bridge_method": st["bridge_method"],
        "encoder": said(st["encoder"]), "video_vae": said(st["video_vae"]), "audio_vae": said(st["audio_vae"]),
    }


def settings_of(S, take_seed=None):
    """One arm's settings as the manifest has them -> the node's `settings` for a new run with that arm as its
    baseline (royale_jobs). Only what an arm can change; the caller keeps the rest of the old job's settings."""
    out = {
        "model": S["model"],
        "loras": [{"file": l.get("file") or "none", "on": bool(l.get("on")), "strength": float(l.get("strength", 1.0)),
                   "picture": float(l.get("picture", 1.0)), "sound": float(l.get("sound", 1.0)),
                   "words": float(l.get("words", 1.0)), "blocks": l.get("blocks") or ""} for l in S.get("loras") or []],
        "steps": int(S["steps"]), "sampler_name": S["sampler"], "scheduler": S["scheduler"],
        "shot_seconds": float(S["shot_seconds"]), "bridge_seconds": float(S["bridge_seconds"]),
        "bridge_hold": f"{int(S['hold'])} frames", "ref_image_size": S["ref_image_size"],
        "upscale_pass": bool(S.get("upscale")), "upscale_megapixels": float(S["upscale_mp"]),
        "upscale_steps": int(S["upscale_steps"]), "upscale_denoise": float(S["upscale_denoise"]),
        "upscaler": S.get("upscaler") or "3d", "upscale_model": S.get("upscale_model") or AUTO,
        "keystone": bool(S.get("keystone")), "same_seed": bool(S.get("same_seed")),
        "attention": S.get("attention", "default"), "shift": float(S.get("shift", 12.0)),
        "audio_shift": float(S.get("audio_shift", 3.0)), "refmod_pictures": S.get("refmod_pictures", "every 4th"),
        "pins": S.get("pins") or [], "audio": S.get("audio") or AUTO, "audio_2": S.get("audio_2") or AUTO,
        "sound": bool(S.get("sound", True)), "volume": S.get("volume") or "off", "source": S.get("source") or "", "lock": S.get("lock") or "",
        "model_kind": S.get("model_kind") or "reference", "sparse_attention": S.get("sparse") or "",
        "lead_in": bool(S.get("lead_in", True)), "bridge_color": bool(S.get("bridge_color", True)),
        "bridge_method": S.get("bridge_method") or "mask",
        "encoder": S.get("encoder") or AUTO, "video_vae": S.get("video_vae") or AUTO, "audio_vae": S.get("audio_vae") or AUTO,
    }
    for key in ("eta", "s_noise", "pin_hold", "pin_hold_sound"):
        out[key] = "" if S.get(key) is None else S[key]
    if take_seed is not None:
        out["seed"] = int(take_seed)
    return out


def panel(lists):
    """What the panel is drawn from: the fields with their dropdowns filled in. lists: {"unets": [...], ...}."""
    fields = []
    for f in FIELDS:
        f = dict(f)
        if isinstance(f.get("opts"), str):
            f["opts"] = list(lists.get(f["opts"]) or [])
        if f["key"] == "model" and f["opts"]:
            f["default"] = f["opts"][0]
        fields.append(f)
    return {"fields": fields, "groups": GROUPS, "loras": ["none"] + list(lists.get("loras") or []),
            "lora_row": LORA_ROW, "place_row": PLACE_ROW, "has": dict(lists.get("has") or {})}
