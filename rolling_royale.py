"""H3 Rolling Royale: one scene rendered several ways, for comparing settings.

The node's own widgets are the BASELINE (arm 0). The arms box lists the other arms, one per line, and each
line only says what is different from the baseline. Every arm is rendered with the same seed(s) by the
Timeline's own run (rolling_timeline.run_timeline), so shots and bridges, the storyboard box and the piece
cache all behave exactly as they do there.

The arms box
  one arm per line; several changes on a line are separated by  ;
      hold = 22
      lora 2 = on; lora 1 = off; steps = 8
  a sweep: several values separated by  |  make one arm each
      lora 1 strength = 0.6 | 0.8 | 1.0
  two sweeps on one line need  cross:  in front and run every combination
      cross: steps = 4 | 6 | 8; lora 1 strength = 0.8 | 1.0
  control  = the baseline again with the piece cache off (how much two identical runs differ)
  lines starting with # are ignored

What a line can change
  model = <name or a unique part of it>
  lora N = on | off | <strength>          lora N strength = 0.8          lora N file = <name or part>
                                          (N is the row's number, or any part of its file name that only it has.
                                           A strength of 0 is that LoRA off: not loaded, the same pieces as off)
  lora 2 picture = 0.5    lora 2 sound = 0    lora 2 words = 0
                                          (how much of that LoRA reaches the picture rows, the sound rows, the text
                                           rows; 1 = left alone. An arm that gives a LoRA one of the three off 1 puts
                                           it on through the H3 Modality LoRA Loader's own node (that pack has to be
                                           installed); every other arm uses Comfy's loader. lora 2 audio = lora 2 sound)
  loras sound = 0                         (the sound number of every row at once)
  lora 2 blocks = 0-24                    (which of H3's 50 blocks that LoRA goes onto; all = every block)
  eta = 0.5        s noise = 0.8          (the sampler's own two numbers, where it has them)
  pin hold = 0.9   pin hold sound = 0.9   (how clean H3 is shown pinned and reference pictures / sounds)
  upscaler = 3d | 2d | tiled              (what the upscale pass runs)
  sparse attention = off | sla 10         (Comfy's Model Sparse Attention on the model)
  steps = 8        sampler = euler        scheduler = simple
  mp = 0.6                                (megapixels; the size is worked out from mp and aspect, as on the node)
  aspect = 9:16                           (any unique part of an aspect ratio's name)
  size = 1024x576                         (an exact size instead)
  shot seconds = 7        bridge seconds = 3        hold = 5 | 22
  upscale = on | off      upscale mp = 1.5     upscale steps = 2     upscale denoise = 0.4
  pictures = match | max
  keystone = on | off                     (shot 1's first frame locked into frame 0 of every later shot; a storyboard
                                           shot can say keystone on / keystone off for itself)
  lead in = on | off                      (every shot after the first renders 17 frames ahead of the ones shown)
  bridge colour = on | off                (each bridge's free frames eased onto its shots' colours after decoding)
  bridge method = mask | keyframe         (how a bridge holds its two shots: their own frames locked in, or guides)
  same seed = on | off                    (on: every shot and bridge renders on the take's seed; off: shot N uses
                                           seed + N - 1 and bridge N seed + 50000 + N - 1)
  attention = kitchen | default           (kitchen = Comfy's INT8 attention, as Seed Hunter runs; default = the model as loaded)
  shift = 6 | 12          audio shift = 3 | 6     (where the steps are spent; 12 and 3 are H3's own and leave the model untouched)
  volume = off | level | match            (the saved file's volume. level: ridden to one level all the way through, like
                                           a livestream; match: one gain for the whole file. Nothing is rendered again)
  refmod 1 look = 0.6     refmod 1 voice = 0      refmod 1 = off | on | 0.8
                                          (a RefMod from the stack wired into mods, by its place in the stack or by
                                           name: refmod mira look = 0.6. Up to 1 is strength, above 1 adds copies,
                                           0 or off leaves it out. Without look / voice the line sets both.)
  refmod pictures = every 4th | all       (how many pictures of a RefMod made from several H3's text encoder is shown;
                                           the model itself always gets all of them)
  encoder = int8 | nvfp4                  (the H3 text encoder file, any unique part of its name; the baseline's is the
                                           one wired into the node)
  seeds = 3                               (this arm's own number of seeds)
  a = some words                          (what goes where {a} is in the prompt or storyboard; b, c ... too)

Slots: {a} in the prompt or the storyboard is a slot. {a: handheld, slight sway} gives it the words the
baseline uses. An arm that sets a slot runs on the node's seeds like any other arm, or on its own  seeds = N.

The place (the node's place switch, place_prompt and place_seed): before any take, H3 draws the place from
place_prompt alone, with the scene's pictures and RefMods attached and the baseline's model and settings, and the
middle frame of that short clip goes into the first free picture slot for every take of every arm. {place} in the
prompt or storyboard is that picture's tag. It renders on place_seed (-1 = the run's seed). mode = places only draws
four candidates of the first place (that seed and the next three), saves them in the run folder and stops.
More places: each further row (words, seed) is drawn the same way into the next free picture slot and is
{place 2}, {place 3} ... in the words ({place 1} is {place}); a storyboard line hands them over or not like any
picture. With the switch off, {place} is sent as typed.

Each run gets a folder, output/h3_royale/<time>/, with one mp4 per take and royale.json (rewritten after
every take, so a page reading it fills in while the run is going).
"""
import copy
import gc
import itertools
import json
import math
import os
import re
import statistics
import time

from . import rolling_core, rolling_refmods, rolling_timeline, royale_config, royale_proxy
from .royale_fields import ASPECTS, ASPECT_VIDEO, BRIDGE_HOLDS
from . import storyboard as storyboard_mod

TAG = "[H3 Rolling Royale]"
SLOT = re.compile(r"\{([a-z])(?::([^{}]*))?\}")
HOLDS = {v[0]: v for v in BRIDGE_HOLDS.values()}
# The aspect list (royale_fields.ASPECTS) and the sum are Comfy's own Resolution Selector's
# (comfy_extras/nodes_resolution.py); sizes snap to 32.
SIZE_MULTIPLE = 32


def size_for(aspect, megapixels, multiple=SIZE_MULTIPLE, video=None):
    """video: (width, height) of the video the take goes by, for the aspect that follows it."""
    wr, hr = (video or ASPECTS["16:9 (Widescreen)"]) if aspect == ASPECT_VIDEO else ASPECTS[aspect]
    scale = math.sqrt(megapixels * 1024 * 1024 / (wr * hr))
    return max(multiple, round(wr * scale / multiple) * multiple), max(multiple, round(hr * scale / multiple) * multiple)


_VIDEO = [None]  # (width, height) of the run's reference video, else its source video: what "Same as the video" follows


def aspect_word(aspect):
    if aspect == ASPECT_VIDEO:
        return "the video's shape" if _VIDEO[0] else "16:9, no video to follow"
    return aspect.split(" ")[0]


def resolve_size(S):
    """Fill in S['width'] and S['height']: the exact size if one was given, else from aspect and megapixels."""
    S["width"], S["height"] = S["exact"] if S.get("exact") else size_for(S["aspect"], S["mp"], video=_VIDEO[0])
SEED_STEP = 1000      # take k of an arm uses seed + 1000 * k: far enough apart that a storyboard's shots (seed + N) never meet
PLACE_CANDIDATES = 4  # mode = places only: this many places, on place_seed and the seeds after it
BASE_PIXELS = 864 * 480
BASE_FRAMES = 175
K_DEFAULT = 2.65      # seconds per step at 864x480, 175 frames, pictures only (bench, 10-15)
PIECE_OVERHEAD = 4.0  # encode + decode per piece, roughly


# ---------------------------------------------------------------- slots

def slots_in(*texts):
    """{letter: baseline words} for every slot in the texts."""
    found = {}
    for t in texts:
        for m in SLOT.finditer(t or ""):
            words = (m.group(2) or "").strip()
            if m.group(1) not in found or (words and not found[m.group(1)]):
                found[m.group(1)] = words
    return found


def fill_slots(text, values):
    def sub(m):
        if m.group(1) in values:
            return values[m.group(1)]
        return (m.group(2) or "").strip()
    return SLOT.sub(sub, text or "")


# ---------------------------------------------------------------- the arms box

def parse_arms(text):
    """-> list of {"label", "changes": [(key, value)], "control": bool, "line": n}."""
    arms = []
    for n, raw in enumerate((text or "").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        cross = False
        if line.lower().startswith("cross:"):
            cross, line = True, line[6:].strip()
        parts = [c.strip() for c in line.split(";") if c.strip()]
        control, fixed, sweeps = False, [], []
        for part in parts:
            if part.lower() == "control":
                control = True
                continue
            key, eq, val = part.partition("=")
            if not eq:
                raise ValueError(f"arms line {n}: \"{part}\" isn't  setting = value  (or the word control)")
            key = " ".join(key.lower().split())
            vals = ["" if v.strip().lower() == "(empty)" else v.strip() for v in val.split("|")]
            if len(vals) > 1:
                sweeps.append((key, vals))
            else:
                fixed.append((key, vals[0]))
        if len(sweeps) > 1 and not cross:
            raise ValueError(f"arms line {n} has {len(sweeps)} sweeps. Start the line with  cross:  to run every "
                             f"combination ({' x '.join(str(len(v)) for _, v in sweeps)} arms), or put them on separate lines.")
        if control and (fixed or sweeps):
            raise ValueError(f"arms line {n}: control is the baseline as it is; it can't also change something")
        combos = itertools.product(*[[(k, v) for v in vals] for k, vals in sweeps]) if sweeps else [()]
        for combo in combos:
            changes = fixed + list(combo)
            label = "control" if control else "; ".join(f"{k} = {v if v != '' else '(empty)'}" for k, v in changes)
            arms.append({"label": label, "changes": changes, "control": control, "line": n})
    return arms


MODEL_FILES = {   # kind: (Comfy's folder, what a file of H3's has in its name, the one taken when there are several, its words)
    "encoder": ("text_encoders", ("h3",), "nvfp4", "text encoder"),
    "video_vae": ("vae", ("video_vae",), "int8", "video VAE"),
    "audio_vae": ("vae", ("audio_vae",), "fp32", "audio VAE"),
}


def model_file(kind, value):
    """The file a model picker or an arm line means. Nothing said (auto): H3's own in that folder. A name: that
    file, or the one H3 file with that in its name."""
    import folder_paths
    folder, marks, first, what = MODEL_FILES[kind]
    every = folder_paths.get_filename_list(folder)
    mine = [x for x in every if all(m in x.lower() for m in marks) and (kind == "encoder" or "h3" in x.lower() or "minimax" in x.lower())]
    if value in (None, "") or str(value).strip().lower() == "auto":
        if not mine:
            raise ValueError(f"no H3 {what} file was found in ComfyUI's models/{folder} folder. Put one there, or pick "
                             f"the file as the node's {what}")
        return next((x for x in mine if first in x.lower()), mine[0])
    if value in every:
        return value
    # only H3's own are candidates (other models' files share words like int8), unless none are named so
    return _match(str(value), mine or every, what)


def _match(value, names, what):
    if value in names:
        return value
    low = value.lower()
    hits = [x for x in names if low in x.lower()]
    exact = [x for x in hits if os.path.splitext(os.path.basename(x))[0].lower() == low]
    if len(exact) == 1:
        return exact[0]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise ValueError(f"no {what} matches \"{value}\"")
    raise ValueError(f"\"{value}\" matches {len(hits)} {what}s: {', '.join(hits[:8])}. Give more of the name.")


def _onoff(v):
    v = v.lower()
    if v in ("on", "true", "yes", "1"):
        return True
    if v in ("off", "false", "no", "0"):
        return False
    raise ValueError(f"\"{v}\" isn't on or off")


def apply_change(S, key, value, unets, loras, slots):
    """Change one setting in S (in place). Raises ValueError with what was wrong."""
    if key in ("loras sound", "lora audio", "lora sound"):  # every row at once
        v = _lora_side(value, "sound")
        for slot in S["loras"]:
            slot["sound"] = v
        return
    m = re.fullmatch(r"lora (.+?)(?: (strength|file|audio|sound|picture|words|blocks))?", key)
    if m:
        who = m.group(1)
        if who.isdigit():
            i = int(who) - 1
            if not 0 <= i < len(S["loras"]):
                raise ValueError(f"lora {who}: there " + ("is 1 LoRA row" if len(S["loras"]) == 1 else f"are {len(S['loras'])} LoRA rows") + " on the node")
        else:  # by any part of the file name that only one row has
            hits = [k for k, l in enumerate(S["loras"]) if who in os.path.basename(l["file"]).lower()]
            if len(hits) != 1:
                raise ValueError(f"lora {who}: " + ("no row's file name has that in it" if not hits else f"{len(hits)} rows' file names have that in them; say more of the name, or the row's number"))
            i = hits[0]
        slot = S["loras"][i]
        if m.group(2) == "strength":
            if float(value) == 0:  # the same arm as  lora N = off
                slot["on"] = False
                return
            slot["strength"] = float(value)
        elif m.group(2) in ("audio", "sound"):
            slot["sound"] = _lora_side(value, "sound")
            return
        elif m.group(2) in ("picture", "words"):
            slot[m.group(2)] = _lora_side(value, m.group(2))
            return
        elif m.group(2) == "blocks":
            slot["blocks"] = _lora_blocks(value)
            return
        elif m.group(2) == "file":
            slot["file"] = _match(value, loras, "LoRA")
        else:
            try:
                v = float(value)
            except ValueError:
                slot["on"] = _onoff(value)
            else:
                if v == 0:  # typed to see the take without it: off, the same arm as  lora N = off
                    slot["on"] = False
                else:
                    slot["strength"], slot["on"] = v, True
        if slot["on"] and slot["file"] in ("", "none"):
            raise ValueError(f"lora {i + 1} is on and has no file (pick one on the node, or  lora {i + 1} file = ...)")
        return
    if key in ("refmod pictures", "refmod stack pictures", "stack pictures"):
        S["refmod_pictures"] = _stack_pictures(value)
        return
    if key in ("encoder", "text encoder"):
        S["encoder"] = model_file("encoder", value)
        return
    if key in ("video vae", "video_vae", "vae", "audio vae", "audio_vae"):
        kind = "audio_vae" if key.startswith("audio") else "video_vae"
        S[kind] = model_file(kind, value)
        return
    m = re.fullmatch(r"pin (\d+)", key)
    if m:
        i, n = int(m.group(1)) - 1, len(S.get("pins") or [])
        if not 0 <= i < n:
            raise ValueError(f"the node has {n} pin" + ("" if n == 1 else "s"))
        if value.lower() in ("on", "off"):
            S["pins"][i]["on"] = value.lower() == "on"
        else:  # moved: first frame, last frame, frame 48
            S["pins"][i]["where"], S["pins"][i]["on"] = storyboard_mod.read_where(value, f"pin {i + 1}"), True
        return
    m = re.fullmatch(r"refmod (\S+?)(?: (look|voice))?", key)
    if m:
        rolling_refmods.change(S.get("refmods") or [], m.group(1), m.group(2), value)
        return
    if key == "model":
        S["model"] = _match(value, unets, "model")
    elif key == "steps":
        S["steps"] = int(value)
    elif key in ("sampler", "sampler name"):
        import comfy.samplers
        S["sampler"] = _match(value, list(comfy.samplers.KSampler.SAMPLERS), "sampler")
    elif key == "scheduler":
        import comfy.samplers
        S["scheduler"] = _match(value, list(comfy.samplers.KSampler.SCHEDULERS), "scheduler")
    elif key in ("size", "resolution"):
        mm = re.fullmatch(r"(\d+)\s*x\s*(\d+)", value.lower())
        if not mm:
            raise ValueError("size is written 1024x576")
        S["exact"] = [int(mm.group(1)), int(mm.group(2))]
    elif key in ("mp", "megapixels"):
        S["mp"], S["exact"] = float(value), None
    elif key in ("aspect", "aspect ratio"):
        S["aspect"], S["exact"] = _match(value, [ASPECT_VIDEO] + list(ASPECTS), "aspect ratio"), None
    elif key in ("shot seconds", "shot"):
        S["shot_seconds"] = float(value.rstrip("s"))
    elif key in ("bridge seconds", "bridge"):
        S["bridge_seconds"] = float(value.rstrip("s"))
    elif key in ("hold", "bridge hold"):
        h = int(value.split()[0])
        if h not in HOLDS:
            raise ValueError("hold is 5 or 22")
        S["hold"] = h
    elif key in ("upscale", "upscale pass"):
        S["upscale"] = _onoff(value)
    elif key in ("upscale mp", "upscale megapixels"):
        S["upscale_mp"] = float(value)
    elif key == "upscale steps":
        S["upscale_steps"] = int(value)
    elif key == "upscale denoise":
        S["upscale_denoise"] = float(value)
    elif key in ("pictures", "ref image size"):
        if value not in ("match", "max"):
            raise ValueError("pictures is match or max")
        S["ref_image_size"] = value
    elif key == "keystone":
        S["keystone"] = _onoff(value)
    elif key in ("lead in", "lead-in", "lead_in"):
        S["lead_in"] = _onoff(value)
    elif key in ("bridge colour", "bridge color", "bridge_color"):
        S["bridge_color"] = _onoff(value)
    elif key in ("bridge method", "bridge_method"):
        S["bridge_method"] = rolling_timeline.read_bridge_method(value)
    elif key in ("same seed", "same_seed"):
        S["same_seed"] = _onoff(value)
    elif key in ("attention", "attention backend"):
        S["attention"] = _attention(value)
    elif key in ("shift", "video shift"):
        S["shift"] = _shift(value, "shift")
    elif key == "audio shift":
        S["audio_shift"] = _shift(value, "audio shift")
    elif key == "audio":  # silent is the old word for generate with the sound off
        S["audio"], on = rolling_timeline.read_sound_setting(value)
        S["sound"] = S.get("sound", True) and on
    elif key in ("audio 2", "audio_2"):
        S["audio_2"] = rolling_timeline.read_audio_2(value)
    elif key == "sound":
        S["sound"] = rolling_timeline.read_onoff(value)
    elif key == "volume":
        S["volume"] = rolling_core.read_volume(value)
    elif key == "model kind":
        S["model_kind"] = rolling_timeline.read_kind(value)
    elif key == "eta":
        S["eta"] = rolling_timeline.read_number(value, "eta", 0, 10)
    elif key in ("s noise", "s_noise"):
        S["s_noise"] = rolling_timeline.read_number(value, "s noise", 0, 100)
    elif key == "pin hold":
        S["pin_hold"] = rolling_timeline.read_number(value, "pin hold", 0, 1)
    elif key == "pin hold sound":
        S["pin_hold_sound"] = rolling_timeline.read_number(value, "pin hold sound", 0, 1)
    elif key == "upscaler":
        S["upscaler"] = rolling_timeline.read_upscaler(value)
    elif key == "sparse attention":
        S["sparse"] = _sparse(value)
    elif key == "source":  # checked against what is wired when the plan is drawn up
        S["source"] = " ".join(value.lower().split())
    elif key == "lock":  # checked against what is wired when the plan is drawn up
        S["lock"] = " ".join(value.split())
    elif key == "seeds":
        S["seeds"], S["seeds_set"] = max(1, int(value)), True
    elif re.fullmatch(r"[a-z]", key):
        if key not in slots:
            raise ValueError(f"the prompt and storyboard have no {{{key}}} slot")
        S["slots"][key] = value
    else:
        raise ValueError(f"\"{key}\" isn't a setting an arm can change")




def _stack_pictures(value):
    v = " ".join(str(value).lower().split())
    if v in ("every 4th", "4th", "every fourth", "default"):
        return "every 4th"
    if v in ("all", "every", "every one"):
        return "all"
    raise ValueError("refmod pictures is  every 4th  or  all")


def wired_encoder(job):
    """The file name in the text encoder loader wired into the Royale node, from the job as queued ('' if it
    can't be told)."""
    try:
        g = job["prompt"]
        src = g[str(job["node_id"])]["inputs"]["clip"][0]
        return str(g[str(src)]["inputs"].get("clip_name") or "")
    except (KeyError, IndexError, TypeError):
        return ""


def short_encoder(name):
    return os.path.splitext(os.path.basename(name or ""))[0] or "(wired)"


SHIFTS = (12.0, 3.0)  # H3's own video and audio shift (comfy/supported_models.py); at these the model is left as loaded


def _shift(value, what):
    try:
        v = float(value)
    except ValueError:
        raise ValueError(f"{what} is a number (H3's own is {SHIFTS[0]:g} for the picture and {SHIFTS[1]:g} for the sound)")
    if not 0.01 <= v <= 100:
        raise ValueError(f"{what} is between 0.01 and 100")
    return v


def with_shift(model, S):
    """The model with this arm's shifts, by Comfy's own ModelSamplingMiniMaxH3 node. H3's own values = no change."""
    sv, sa = float(S.get("shift", SHIFTS[0])), float(S.get("audio_shift", SHIFTS[1]))
    if (sv, sa) == SHIFTS:
        return model
    from comfy_extras.nodes_minimax_h3 import MiniMaxH3SigmaShift
    return MiniMaxH3SigmaShift.execute(model, sv, sa).args[0]


def _attention(value):
    v = value.strip().lower()
    if v in ("default", "pytorch", "off", "none"):
        return "default"
    if "kitchen" in v or v in ("ck", "int8", "on"):
        return "comfy kitchen"
    raise ValueError("attention is  kitchen  or  default")


def _lora_side(value, side="sound"):
    """How much of a LoRA reaches one side (picture, sound or words): 0 keeps it off, 1 leaves it alone."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"a LoRA's {side} is a number: 0 keeps it off the {side}, 1 leaves it alone")
    if not 0 <= v <= 2:
        raise ValueError(f"a LoRA's {side} is between 0 and 2")
    return round(v, 4)


H3_BLOCKS = 50
BLOCK_KEY = re.compile(r"blocks[._](\d+)[._]")


def _lora_blocks(value):
    """Which of H3's 50 blocks a LoRA goes onto, as typed (0-24, or 0-9,40-49, or 12, or all) -> the same list
    written one way ("0-9,40-49"), or None for every block."""
    v = "".join(str(value if value is not None else "").lower().split())
    if v in ("", "all", "none", f"0-{H3_BLOCKS - 1}"):
        return None
    got = set()
    for part in v.split(","):
        m = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
        a, b = (int(m.group(1)), int(m.group(2) or m.group(1))) if m else (1, 0)
        if not m or a > b or b >= H3_BLOCKS:
            raise ValueError(f"a LoRA's blocks are written 0-24, or 0-9,40-49, or all; H3 has blocks 0 to {H3_BLOCKS - 1} (got \"{value}\")")
        got.update(range(a, b + 1))
    if len(got) == H3_BLOCKS:
        return None
    out, run = [], None
    for n in sorted(got):
        if run and n == run[1] + 1:
            run[1] = n
        else:
            run = [n, n]
            out.append(run)
    return ",".join(str(a) if a == b else f"{a}-{b}" for a, b in out)


def _block_set(blocks):
    return None if blocks is None else {n for part in blocks.split(",") for n in range(int(part.split("-")[0]), int(part.split("-")[-1]) + 1)}


def _in_blocks(key, blocks):
    """Does this LoRA tensor (or module path) belong on the model, given the blocks asked for? Anything that
    isn't inside one of the 50 blocks (the patch and output layers, the token refiner) always does."""
    if blocks is None or "token_refiner" in key:
        return True
    m = BLOCK_KEY.search(key)
    return m is None or int(m.group(1)) in blocks


def lora_on(model, file, strength, blocks=None):
    """One LoRA onto the model as weight patches: Comfy's own loader. With `blocks`, only the tensors of those
    blocks (plus whatever isn't in a block)."""
    import nodes
    if blocks is None:
        return nodes.LoraLoaderModelOnly().load_lora_model_only(model, file, strength)[0]
    import comfy.sd
    import comfy.utils
    import folder_paths
    sd = comfy.utils.load_torch_file(folder_paths.get_full_path_or_raise("loras", file), safe_load=True)
    want = _block_set(blocks)
    keep = {k: v for k, v in sd.items() if _in_blocks(k, want)}
    inside = sum(1 for k in sd if BLOCK_KEY.search(k) and "token_refiner" not in k)
    if blocks is not None:
        print(f"{TAG} lora blocks: {os.path.splitext(os.path.basename(file))[0]} on blocks {blocks}: "
              f"{sum(1 for k in sd if _in_blocks(k, want))} of {len(sd)} tensors "
              f"({len(sd) - inside} of them aren't in a block and always go on)")
        if not inside:
            raise ValueError(f"lora blocks: none of {os.path.basename(file)}'s tensors names a block, so it can't be cut by blocks")
    if not keep:
        return model
    return comfy.sd.load_lora_for_models(model, None, keep, strength, 0)[0]


SPARSE_METHODS = {"sol-attn": ("tau", 1.3, 0.0, 4.0), "sla": ("keep_percent", 10.0, 0.5, 95.0), "vsa": ("keep_percent", 10.0, 0.5, 95.0)}
SPARSE_SINKS = ("exact_kv", "exact_kv_and_rows", "off")
SPARSE_OWN = {"start": 0.2, "end": 1.0, "sink": "exact_kv_and_rows", "dense": "", "extra": 256, "min": 12288}


def _sparse_parts(value):
    """sparse attention as typed -> None (off) or {"method", "n", "start", "end", "sink", "dense", "extra", "min"}:
    Comfy's Model Sparse Attention node, its own defaults for whatever isn't said.
        off | on (= sol-attn 1.3) | sol-attn 1.3 | sla 10 | vsa 10
        then any of: start 0.2, end 1, sink exact_kv, dense 0,1,47-49, extra 256, min 12288"""
    t = str(value if value is not None else "").lower().split()
    if not t or t[0] in ("off", "none", "false", "no", "0"):
        return None
    if t[0] in ("on", "true", "yes"):
        t[0] = "sol-attn"
    method = {"sol": "sol-attn", "solattn": "sol-attn"}.get(t[0], t[0])
    if method not in SPARSE_METHODS:
        raise ValueError(f"sparse attention is off, or one of {' | '.join(SPARSE_METHODS)} with its number (sla 10), not \"{value}\"")
    name, own, lo, hi = SPARSE_METHODS[method]
    d = dict(SPARSE_OWN, method=method, n=own)
    i = 1
    try:
        if i < len(t) and re.fullmatch(r"[\d.]+", t[i]):
            d["n"], i = float(t[i]), i + 1
        while i < len(t):
            k = t[i]
            if k not in SPARSE_OWN or i + 1 >= len(t):
                raise ValueError
            v = t[i + 1]
            d[k] = float(v) if k in ("start", "end") else int(v) if k in ("extra", "min") else v
            i += 2
    except ValueError:
        raise ValueError(f"sparse attention = {value}: after the method and its number come any of  start 0.2, end 1, "
                         "sink exact_kv, dense 0,1,47-49, extra 256, min 12288")
    if not lo <= d["n"] <= hi:
        raise ValueError(f"sparse attention: {method}'s number ({name.replace('_', ' ')}) is from {lo:g} to {hi:g}")
    if not (0 <= d["start"] <= 1 and 0 <= d["end"] <= 1):
        raise ValueError("sparse attention: start and end are from 0 to 1")
    if d["sink"] not in SPARSE_SINKS:
        raise ValueError(f"sparse attention: sink is one of {' | '.join(SPARSE_SINKS)}")
    if not re.fullmatch(r"(\d+(-\d+)?(,\d+(-\d+)?)*)?", d["dense"]):
        raise ValueError("sparse attention: dense is a list of blocks with no spaces, like 0,1,47-49")
    if not (0 <= d["extra"] <= 256 and d["min"] >= 0):
        raise ValueError("sparse attention: extra is from 0 to 256, and min is 0 or more")
    return d


def _sparse(value):
    """The same, written one way: "" for off, else "sla 10" plus whatever isn't the node's own default."""
    d = _sparse_parts(value)
    if d is None:
        return ""
    return f"{d['method']} {d['n']:g}" + "".join(f" {k} {d[k]:g}" if isinstance(d[k], float) else f" {k} {d[k]}"
                                                 for k in SPARSE_OWN if d[k] != SPARSE_OWN[k])


def with_sparse(model, text):
    """The model through Comfy's Model Sparse Attention node, as it would be wired on a canvas."""
    d = _sparse_parts(text)
    if d is None:
        return model
    from comfy_extras.nodes_sparse_attention import BlockSparseAttention
    return BlockSparseAttention.execute(
        model, {"selection": d["method"], SPARSE_METHODS[d["method"]][0]: d["n"]}, d["start"], d["end"],
        dense_blocks=d["dense"], min_tokens=d["min"], extra_tokens=d["extra"], sink_conditioning=d["sink"]).args[0]


def settle_dials(S):
    """The dials as they will be used: a number that is the sampler's or H3's own anyway becomes None (nothing
    said), so such an arm is seen to be the baseline. Raises for a sampler that has no eta / s noise."""
    d = rolling_timeline.sampler_dials(S["sampler"], S.get("eta"), S.get("s_noise"))
    S["eta"], S["s_noise"] = d.get("eta"), d.get("s_noise")
    h = rolling_timeline.read_holds(S.get("pin_hold"), S.get("pin_hold_sound"))
    S["pin_hold"], S["pin_hold_sound"] = (h.get(k) for _, k, _ in rolling_timeline.PIN_HOLDS)
    S["upscaler"] = rolling_timeline.read_upscaler(S.get("upscaler"))
    S["sparse"] = _sparse(S.get("sparse"))
    S["lead_in"], S["bridge_color"] = bool(S.get("lead_in", True)), bool(S.get("bridge_color", True))
    S["bridge_method"] = rolling_timeline.read_bridge_method(S.get("bridge_method"))
    for l in S["loras"]:
        if float(l["strength"]) == 0:  # a strength of 0 is that LoRA off: not loaded, the same pieces as off
            l["on"] = False
        l["sound"], l["picture"], l["words"] = (_lora_side(l.get(k, 1.0), k) for k in ("sound", "picture", "words"))
        l["blocks"] = _lora_blocks(l.get("blocks"))


def chain_of(S):
    """(model, ((file, strength, audio, picture, words, blocks, live) of every LoRA that is on), attention, sparse
    attention). audio / picture / words = how much of that LoRA reaches the sound, the picture and the text rows;
    1 = left alone. blocks = which blocks it goes onto ("0-24"), None = all. live = it goes on through the H3
    Modality LoRA Loader's node, not Comfy's loader (set_live)."""
    return (S["model"], tuple((l["file"], round(float(l["strength"]), 4), round(float(l.get("sound", 1.0)), 4),
                               round(float(l.get("picture", 1.0)), 4), round(float(l.get("words", 1.0)), 4), l.get("blocks"),
                               bool(l.get("live")))
                              for l in S["loras"] if l["on"] and l["file"] not in ("", "none")),
            S.get("attention", "default"), S.get("sparse", ""))


def set_live(arms):
    """Marks, on every arm's settings (l["live"]), the LoRAs that go on through the H3 Modality LoRA Loader's node
    instead of Comfy's loader: the ones that arm itself gives a picture, sound or words number off 1. True when
    there is one. That node has no blocks, so a LoRA cut by blocks can't also have a side number."""
    found = False
    for a in arms:
        for i, l in enumerate(a["S"]["loras"], 1):
            on = l["on"] and l["file"] not in ("", "none")
            l["live"] = bool(on and (float(l.get("sound", 1.0)), float(l.get("picture", 1.0)),
                                     float(l.get("words", 1.0))) != (1.0, 1.0, 1.0))
            if l["live"] and l.get("blocks"):
                raise ValueError(f"arm {a['n']} ({a['label']}): lora {i} has both blocks and a picture / sound / words number. "
                                 "A side number goes through the H3 Modality LoRA Loader's node, which has no blocks; use one or the other")
            found = found or l["live"]
    return found


def modality_pack(need=True):
    """-> the H3 Modality LoRA Loader's node class; None when it isn't installed and need is False."""
    import nodes
    cls = nodes.NODE_CLASS_MAPPINGS.get("H3ModalityLoraLoader")
    if cls is None and need:
        raise ValueError("lora picture / sound / words needs the H3 Modality LoRA Loader pack "
                         "(ComfyUI-H3-Modality-Lora-Loader) in custom_nodes")
    return cls


def pack_lora(model, file, strength, audio, picture, words):
    """One LoRA through the H3 Modality LoRA Loader's own node, called as Comfy calls it from a graph: one row with
    its strength, and the node's audio / video / text numbers. Nothing of that pack is reached into."""
    cls = modality_pack()
    stack = json.dumps([{"on": True, "lora": file, "str": float(strength)}])
    return getattr(cls(), cls.FUNCTION)(model, stack_data=stack, audio=float(audio), video=float(picture), text=float(words))[0]


TRACK = re.compile(r"""\btrack\s+("[^"]*"|'[^']*'|\S+)""", re.I)


def hide_track(lock):
    """A structure lock's setting with the words that say who is tracked taken out (keep_words off)."""
    return TRACK.sub("track (words)", str(lock or ""))


def _blank_settings(st):
    """The node's settings with what was typed taken out: arms, the places' words, who a lock tracks."""
    if isinstance(st, str):
        try:
            st = json.loads(st)
        except ValueError:
            return st
    if not isinstance(st, dict):
        return st
    st = dict(st, arms="", place_prompt="")
    if st.get("lock"):
        st["lock"] = hide_track(st["lock"])
    if isinstance(st.get("more_places"), list):
        st["more_places"] = [dict(r, words="") if isinstance(r, dict) else "" for r in st["more_places"]]
    return st


def full_canvas(canvas, job):
    """The workflow a run is saved with, for opening it in Comfy again. Queued from Comfy's page, the canvas came with
    the job whole. Queued another way (an agent's script sends no canvas, or one with only some of the boxes the job
    used), the pack's own H3 Royale workflow, filled from the job: the node's settings, the words, the files picked in
    the loaders, the media loader's pictures, the RefMods picked in the stack."""
    prompt = job.get("prompt") if isinstance(job, dict) else None
    if not isinstance(prompt, dict):
        return canvas
    if isinstance(canvas, dict):
        have = {str(n.get("id")) for n in canvas.get("nodes") or [] if isinstance(n, dict)}
        if all(str(k).split(":")[0] in have for k in prompt):
            return canvas
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "workflows", "H3_Rolling_Royale.json"), encoding="utf-8") as f:
            wf = json.load(f)
    except (OSError, ValueError):
        return canvas
    nodes = [n for n in wf.get("nodes") or [] if isinstance(n, dict)]
    royale = next((n for n in nodes if n.get("type") == "H3RollingRoyale"), None)
    me = (prompt.get(str(job.get("node_id"))) or {}).get("inputs") or {}
    if royale is None or not me:
        return canvas
    by_id, links = {n.get("id"): n for n in nodes}, {l[0]: l for l in wf.get("links") or [] if isinstance(l, list) and len(l) >= 4}

    def ours(name):      # the box in the pack's workflow wired into the node's input `name`
        inp = next((i for i in royale.get("inputs") or [] if i.get("name") == name), None)
        l = links.get(inp.get("link")) if inp else None
        return by_id.get(l[1]) if l else None

    def theirs(name):    # the box in the job wired into the node's input `name`
        v = me.get(name)
        return prompt.get(str(v[0])) if isinstance(v, list) and v else None

    def parsed(v):
        if isinstance(v, str):
            try:
                return json.loads(v)
            except ValueError:
                return v
        return v

    if me.get("settings") is not None:
        royale["widgets_values"] = [parsed(me["settings"])]
    st = (royale.get("widgets_values") or [None])[0]
    for name, key, field in (("clip", "clip_name", "encoder"), ("vae", "vae_name", "video_vae"), ("audio_vae", "vae_name", "audio_vae")):
        t = theirs(name)   # a job from before 12-12 had these on loaders wired into the node: they are its settings now
        got = (t.get("inputs") or {}).get(key) if t else None
        if isinstance(st, dict) and isinstance(got, str) and got and st.get(field) in (None, "", "auto"):
            st[field] = got
    for name, cls, keys in (("clip", "CLIPLoader", ("clip_name", "type", "device")), ("vae", "VAELoader", ("vae_name",)),
                            ("audio_vae", "VAELoader", ("vae_name",)), ("prompt", "H3RoyaleWords", ("words",))):
        o, t = ours(name), theirs(name)
        if o is not None and t and t.get("class_type") == cls == o.get("type"):
            vals = [parsed(t["inputs"].get(k)) for k in keys]
            if all(v is not None for v in vals):
                o["widgets_values"] = vals + list((o.get("widgets_values") or [])[len(vals):])
    o, t = ours("mods"), theirs("mods")     # the RefMods picked in a stack wired into mods
    if o is not None and t and t.get("class_type") == o.get("type") == "MiniMaxH3RefModStack":
        st = (t.get("inputs") or {}).get("stack_state")
        if isinstance(st, str):
            o["widgets_values"] = [st] + list((o.get("widgets_values") or [])[1:])
    loader = next((n for n in prompt.values() if isinstance(n, dict) and n.get("class_type") == "MiniMaxH3MediaLoader"), None)
    ml = next((n for n in nodes if n.get("type") == "MiniMaxH3MediaLoader"), None)
    state = loader["inputs"].get("media_state") if loader and isinstance(loader.get("inputs"), dict) else None
    if not isinstance(state, str):      # pictures from plain image loaders wired into picture 1-9 go into the media loader
        items = []
        for i in range(1, 10):
            t = theirs(f"picture_{i}")
            img = (t.get("inputs") or {}).get("image") if t and t.get("class_type") == "LoadImage" else None
            if isinstance(img, str) and img:
                items.append({"kind": "picture", "file": img, "name": os.path.basename(img.split(" [")[0]), "duration": None,
                              "width": None, "height": None, "has_audio": False, "audio_mode": "off"})
        state = json.dumps(items) if items else None
    if state and ml is not None:
        ml["widgets_values"] = [state] + list((ml.get("widgets_values") or [])[1:])
    return wf


def blank_canvas(workflow):
    """A run's canvas (the workflow as Comfy saves it) with what was typed taken out (keep_words off): the Royale
    node's arms, place words and tracked person, and every text box of the nodes wired into its prompt and
    storyboard. Everything else stays, so the canvas opens as it was laid out."""
    wf = copy.deepcopy(workflow)
    levels = [wf] + [g for g in ((wf.get("definitions") or {}).get("subgraphs") or []) if isinstance(g, dict)]
    for g in levels:
        nodes_ = [n for n in g.get("nodes") or [] if isinstance(n, dict)]
        origin = {}
        for l in g.get("links") or []:  # a link: [id, from node, from socket, to node, ...] or the same as names
            if isinstance(l, (list, tuple)) and len(l) >= 4:
                origin[l[0]] = l[1]
            elif isinstance(l, dict):
                origin[l.get("id")] = l.get("origin_id")
        words_from = set()
        for n in nodes_:
            if n.get("type") == "H3RollingRoyale":
                for inp in n.get("inputs") or []:
                    if isinstance(inp, dict) and inp.get("name") in ("prompt", "storyboard") and inp.get("link") is not None:
                        words_from.add(origin.get(inp["link"]))
                if isinstance(n.get("widgets_values"), list):
                    n["widgets_values"] = [_blank_settings(v) if isinstance(v, (dict, str)) else v for v in n["widgets_values"]]
        for n in nodes_:
            if n.get("type") == "H3RoyaleWords" or n.get("id") in words_from:
                v = n.get("widgets_values")
                if isinstance(v, list):
                    n["widgets_values"] = [("" if isinstance(x, str) else {k: ("" if isinstance(y, str) else y) for k, y in x.items()}
                                            if isinstance(x, dict) else x) for x in v]
                elif isinstance(v, dict):
                    n["widgets_values"] = {k: ("" if isinstance(y, str) else y) for k, y in v.items()}
    return wf


def blank_words(graph, node_id):
    """A saved job with what was typed taken out (keep_words off): the prompt and storyboard, whichever node they
    are wired from, and the arms and the place's words in the node's own settings. Every setting stays."""
    graph = copy.deepcopy(graph)
    node = graph.get(str(node_id)) or {}
    ins = node.get("inputs") or {}
    for key in ("prompt", "storyboard"):
        v = ins.get(key)
        if isinstance(v, list) and len(v) == 2 and str(v[0]) in graph:  # a wire: blank the text boxes of the node it comes from
            src = graph[str(v[0])].get("inputs") or {}
            for k, x in list(src.items()):
                if isinstance(x, str):
                    src[k] = ""
                elif isinstance(x, dict):
                    src[k] = {kk: ("" if isinstance(vv, str) else vv) for kk, vv in x.items()}
        elif key in ins:
            ins[key] = ""
    st = ins.get("settings")
    if isinstance(st, str):
        try:
            st = json.loads(st)
        except ValueError:
            st = {}
    if isinstance(st, dict):
        ins["settings"] = _blank_settings(st)
    return graph


def probe_patch(model, file, block=10):
    """For chasing a problem (royale_debug.json {"probe": true}): what Comfy's weight patch of a LoRA actually
    does to a layer, measured. For each row layer of one block: the layer's output on random rows with the LoRA
    patched in, minus its output without, against the LoRA's own part (alpha / rank x up x down x rows). Prints
    how long the measured change is next to the LoRA's part (1.0 = the whole of it) and how well they line up."""
    import torch
    import comfy.model_management as mm
    import comfy.utils
    import folder_paths
    sd = comfy.utils.load_torch_file(folder_paths.get_full_path_or_raise("loras", file), safe_load=True)
    patched = lora_on(model, file, 1.0)
    dev = mm.get_torch_device()
    out = {}
    for which, mp in (("with", patched), ("without", model)):
        mm.load_models_gpu([mp])
        blk = mp.model.diffusion_model.blocks[block]
        for name, layer in (("attn.qkv_proj", blk.attn.qkv_proj), ("attn.out_proj", blk.attn.out_proj),
                            ("mlp.fc1", blk.mlp.fc1), ("mlp.fc2", blk.mlp.fc2)):
            g = torch.Generator("cpu").manual_seed(7)
            x = torch.randn((512, layer.weight.shape[1]), generator=g).to(dev, torch.bfloat16)
            with torch.no_grad():
                out[(which, name)] = (layer(x).float().cpu(), x.float().cpu())
    for name in ("attn.qkv_proj", "attn.out_proj", "mlp.fc1", "mlp.fc2"):
        base = f"diffusion_model.blocks.{block}.{name}"
        down, up = sd.get(base + ".lora_A.weight"), sd.get(base + ".lora_B.weight")
        if down is None:
            print(f"{TAG} probe: {name}: the file has no lora_A / lora_B for block {block}")
            continue
        alpha = float(sd[base + ".alpha"]) if base + ".alpha" in sd else float(down.shape[0])
        y1, x = out[("with", name)]
        y0, _ = out[("without", name)]
        want = (x @ down.float().T) @ up.float().T * (alpha / down.shape[0])
        got = y1 - y0
        cos = float((got * want).sum() / (got.norm() * want.norm() + 1e-12))
        print(f"{TAG} probe: block {block} {name}: the patch changes the output by {float(got.norm()):.3f}, the LoRA's part is "
              f"{float(want.norm()):.3f} (ratio {float(got.norm() / (want.norm() + 1e-12)):.3f}), lined up {cos:.3f}; "
              f"the layer's own output is {float(y0.norm()):.1f}; what is left over, patch minus LoRA: {float((got - want).norm()):.3f}")


def _touched(b, a):
    """Which settings one change moved, named as the results page names them: s:<key>, l:<i>, l:<i>:<part>, w:<slot>, s:size."""
    out = []
    for k in a:
        if k in ("seeds", "seeds_set"):
            continue
        if k == "loras":
            bl, al = b.get("loras") or [], a.get("loras") or []
            for i, y in enumerate(al):
                x = bl[i] if i < len(bl) else {}
                if any(x.get(f) != y.get(f) for f in ("on", "file", "strength")):
                    out.append(f"l:{i}")
                out += [f"l:{i}:{f}" for f in ("picture", "sound", "words", "blocks") if x.get(f) != y.get(f)]
        elif k == "slots":
            out += [f"w:{w}" for w in (a.get("slots") or {}) if (b.get("slots") or {}).get(w) != a["slots"][w]]
        elif k in ("width", "height", "exact"):
            if b.get(k) != a.get(k) and "s:size" not in out:
                out.append("s:size")
        elif b.get(k) != a.get(k):
            out.append(f"s:{k}")
    return out


def diff_lines(S, base):
    """What differs from the baseline, as short words for a column header."""
    out = []
    if S["model"] != base["model"]:
        out.append("model " + os.path.splitext(os.path.basename(S["model"]))[0])
    for i, (a, b) in enumerate(zip(S["loras"], base["loras"]), 1):
        an = a["on"] and a["file"] not in ("", "none")
        bn = b["on"] and b["file"] not in ("", "none")
        nm = os.path.splitext(os.path.basename(a["file"]))[0]
        if an and not bn:
            out.append(f"+ {nm} @ {a['strength']:g}")
        elif bn and not an:
            out.append(f"- {os.path.splitext(os.path.basename(b['file']))[0]}")
        elif an and bn and a["file"] != b["file"]:
            out.append(f"lora {i}: {nm} @ {a['strength']:g}")
        elif an and bn and float(a["strength"]) != float(b["strength"]):
            out.append(f"{nm} @ {a['strength']:g}")
    for key, word in (("steps", "steps"), ("sampler", ""), ("scheduler", ""), ("hold", "hold"),
                      ("shot_seconds", "shots"), ("bridge_seconds", "bridges"), ("ref_image_size", "pictures"),
                      ("upscale_mp", "upscale MP"), ("upscale_steps", "upscale steps"), ("upscale_denoise", "upscale denoise")):
        if S[key] != base[key]:
            unit = "s" if key.endswith("seconds") else ""
            out.append(f"{word} {S[key]:g}{unit}".strip() if isinstance(S[key], float) else f"{word} {S[key]}{unit}".strip())
    if S.get("exact"):
        if (S["width"], S["height"]) != (base["width"], base["height"]):
            out.append(f"{S['width']}x{S['height']}")
    else:
        if S["aspect"] != base["aspect"] or base.get("exact"):
            out.append(aspect_word(S["aspect"]))
        if S["mp"] != base["mp"] or base.get("exact"):
            out.append(f"{S['mp']:g} MP ({S['width']}x{S['height']})")
    if S["upscale"] != base["upscale"]:
        out.append("upscale on" if S["upscale"] else "upscale off")
    if S.get("keystone", False) != base.get("keystone", False):
        out.append("keystone on" if S.get("keystone") else "keystone off")
    if S.get("same_seed", False) != base.get("same_seed", False):
        out.append("same seed on" if S.get("same_seed") else "same seed off")
    if S.get("lead_in", True) != base.get("lead_in", True):
        out.append("lead-in on" if S.get("lead_in", True) else "lead-in off")
    if S.get("bridge_color", True) != base.get("bridge_color", True):
        out.append("bridge colour on" if S.get("bridge_color", True) else "bridge colour off")
    if S.get("bridge_method", "mask") != base.get("bridge_method", "mask"):
        out.append(f"bridge method {S.get('bridge_method', 'mask')}")
    if S.get("attention", "default") != base.get("attention", "default"):
        out.append(f"{S.get('attention', 'default')} attention")
    for a, b in zip(S["loras"], base["loras"]):
        if a["on"] and a["file"] not in ("", "none") and float(a.get("sound", 1.0)) != (
                float(b.get("sound", 1.0)) if b["on"] and b["file"] == a["file"] else 1.0):
            out.append(f"{os.path.splitext(os.path.basename(a['file']))[0]} sound {float(a.get('sound', 1.0)):g}")
        if a["on"] and a["file"] not in ("", "none"):
            same = b["on"] and b["file"] == a["file"]
            nm = os.path.splitext(os.path.basename(a["file"]))[0]
            for side in ("picture", "words"):
                if float(a.get(side, 1.0)) != (float(b.get(side, 1.0)) if same else 1.0):
                    out.append(f"{nm} {side} {float(a.get(side, 1.0)):g}")
            if a.get("live") and not (same and b.get("live")):
                out.append(f"{nm} by the Modality pack's node")
            if a.get("blocks") != (b.get("blocks") if same else None):
                out.append(f"{nm} blocks {a.get('blocks') or 'all'}")
    for key, word, own in (("shift", "shift", SHIFTS[0]), ("audio_shift", "audio shift", SHIFTS[1])):
        if float(S.get(key, own)) != float(base.get(key, own)):
            out.append(f"{word} {float(S.get(key, own)):g}")
    if S.get("audio", "generate") != base.get("audio", "generate"):
        out.append(f"audio {S.get('audio', 'generate')}")
    if S.get("audio_2", "off") != base.get("audio_2", "off"):
        out.append(f"audio 2 {S.get('audio_2', 'off')}")
    if S.get("sound", True) != base.get("sound", True):
        out.append("sound on" if S.get("sound", True) else "sound off")
    if S.get("volume", "off") != base.get("volume", "off"):
        out.append(f"volume {S.get('volume', 'off')}")
    if (S.get("source") or "") != (base.get("source") or ""):
        out.append(f"source {S.get('source') or 'as wired'}")
    if (S.get("lock") or "") != (base.get("lock") or ""):
        out.append(f"lock {S.get('lock') or 'as wired'}")
    if S.get("model_kind", "reference") != base.get("model_kind", "reference"):
        out.append(f"model kind {S.get('model_kind', 'reference')}")
    for key, word, own in (("eta", "eta", "the sampler's own"), ("s_noise", "s noise", "the sampler's own"),
                           ("pin_hold", "pin hold", "H3's own"), ("pin_hold_sound", "pin hold sound", "H3's own")):
        if S.get(key) != base.get(key):
            out.append(f"{word} " + (own if S.get(key) is None else f"{S[key]:g}"))
    if S.get("upscaler", "3d") != base.get("upscaler", "3d"):
        out.append(f"upscaler {S.get('upscaler', '3d')}")
    if S.get("sparse", "") != base.get("sparse", ""):
        out.append(f"sparse attention {S.get('sparse') or 'off'}")
    out += rolling_refmods.diff(S.get("refmods"), base.get("refmods"))
    for i, (a, b) in enumerate(zip(S.get("pins") or [], base.get("pins") or []), 1):
        if a != b:
            out.append(f"pin {i} off" if not a["on"] else f"pin {i}: {storyboard_mod.pin_words(a)}")
    if S.get("refmod_pictures", "every 4th") != base.get("refmod_pictures", "every 4th"):
        out.append(f"encoder shown {S.get('refmod_pictures')} RefMod picture" + ("s" if S.get("refmod_pictures") == "all" else ""))
    if S.get("encoder", "") != base.get("encoder", ""):
        out.append(f"encoder {short_encoder(S.get('encoder'))}")
    for kind, word in (("video_vae", "video VAE"), ("audio_vae", "audio VAE")):
        if S.get(kind, "") != base.get(kind, ""):
            out.append(f"{word} {short_encoder(S.get(kind))}")
    for k in sorted(S["slots"]):
        if S["slots"][k] != base["slots"].get(k, ""):
            out.append(f"{{{k}}}: {S['slots'][k] or '(empty)'}")
    # a line that asks for its own number of seeds is an arm even when nothing else differs: the baseline again
    # on more (or fewer) seeds. Only when the line said so.
    if S.get("seeds_set") and S.get("seeds") != base.get("seeds"):
        out.append(f"{S['seeds']} seed" + ("" if S["seeds"] == 1 else "s"))
    return out


# ---------------------------------------------------------------- time estimate

def _timing_file():
    return os.path.join(royale_config.cache_dir(), "royale_timing.json")


def _timings():
    """The numbers in the timing file, oldest first. A file that is missing, unreadable or of some other shape
    gives none, and anything in it that isn't a number is left out, so one bad write can't stop the estimate
    from tuning itself again."""
    try:
        with open(_timing_file(), encoding="utf-8") as f:
            d = json.load(f)
        ks = d.get("k") if isinstance(d, dict) else None
        if not isinstance(ks, list):
            return []
        return [float(x) for x in ks if isinstance(x, (int, float)) and not isinstance(x, bool) and 0.2 < x < 60]
    except Exception:  # whatever is in there (a file nested too deep to parse raises RecursionError, not ValueError)
        return []


def _k():
    """Seconds per step at the bench size, from this machine's own Royale takes if there are any."""
    ks = _timings()[-20:]
    if ks:
        return float(statistics.median(ks)), len(ks)
    return K_DEFAULT, 0


def _units(S, frames_list):
    """Work in one take: sum over its pieces of steps x size x length, in bench units."""
    px = (S["width"] // 32 * 32) * (S["height"] // 32 * 32) / BASE_PIXELS
    u = sum(S["steps"] * px * f / BASE_FRAMES for f in frames_list)
    if S["upscale"]:
        u += sum(S["upscale_steps"] * (S["upscale_mp"] * 1024 * 1024 / BASE_PIXELS) * f / BASE_FRAMES for f in frames_list)
    return u


def _piece_units(S, render, up):
    """(first stage, upscale or None): one piece's share of the work, in the same units as _units."""
    px = (S["width"] // 32 * 32) * (S["height"] // 32 * 32) / BASE_PIXELS
    return (round(S["steps"] * px * render / BASE_FRAMES, 4),
            round(S["upscale_steps"] * (S["upscale_mp"] * 1024 * 1024 / BASE_PIXELS) * render / BASE_FRAMES, 4) if up else None)


def _remember(S, frames_list, seconds):
    u = _units(S, frames_list)
    if u <= 0:
        return
    k = (seconds - PIECE_OVERHEAD * len(frames_list)) / u
    if not 0.2 < k < 60:
        return
    # The file is rewritten whole from the numbers that could be read, so an odd one is replaced; written beside
    # it and swapped in, so a Comfy stopped mid-write leaves the old file, not an empty one.
    tmp = _timing_file() + ".tmp"
    try:
        ks = (_timings() + [round(k, 3)])[-50:]
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"k": ks}, f)
        os.replace(tmp, _timing_file())
    except Exception as e:  # only the time estimate reads this; a take never fails over it
        print(f"{TAG} couldn't save the timing for the estimate ({e})")
        try:
            os.remove(tmp)
        except OSError:
            pass


def _hms(s):
    s = int(round(s))
    return f"{s // 3600}h {s % 3600 // 60:02d}m" if s >= 3600 else f"{s // 60}m {s % 60:02d}s"


# ---------------------------------------------------------------- the run

def _write(path, data, patience=6.0):
    """Rewrite the manifest. On Windows the swap fails for as long as another program has the file open (the
    results page reads it every few seconds), so it is retried, and a write that still can't land is skipped:
    the manifest is written again after the next take, and a missed update must never stop a run."""
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
        deadline = time.time() + patience
        while True:
            try:
                os.replace(tmp, path)
                return True
            except PermissionError:
                if time.time() > deadline:
                    break
                time.sleep(0.1)
    except OSError as e:
        print(f"{TAG} couldn't write {os.path.basename(path)}: {e}")
        return False
    print(f"{TAG} {os.path.basename(path)} was held open by another program for {patience:.0f}s; skipped this update")
    return False


def _debug():
    """royale_debug.json beside this file, if there is one (not in the repo): switches for chasing a problem.
    {"args": {a Comfy launch flag: value}} sets those flags for every take and puts them back after; {"mem": true}
    prints the card's memory before each take; {"probe": true} runs probe_patch on each model chain's first LoRA."""
    try:
        with open(os.path.join(os.path.dirname(__file__), "royale_debug.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _set_args(values, quiet=False):
    """Set Comfy launch flags (comfy.cli_args.args) and return what they were, to hand back here afterwards."""
    if not values:
        return None
    from comfy.cli_args import args
    was = {k: getattr(args, k) for k in values if hasattr(args, k)}
    for k in was:
        setattr(args, k, values[k])
    if not quiet:
        print(f"{TAG} debug: Comfy flags for this take: {values}" + ("" if len(was) == len(values) else f" (known: {sorted(was)})"))
    return was


def run_royale(clip, vae, audio_vae, prompt, storyboard, arms_text, base, shots, seed, frame_labels,
               mode, pictures, ref_video=None, ref_audio=None, job=None, origin=None, mods=None, refmod_weights=None,
               place=None, ref_audio_2=None, source_video=None, source_mask=None, control_video=None, run_name="",
               canvas=None, refs=None, models=None, loader_edit=None):
    # clip, vae, audio_vae: None unless a job from before 12-12 wires them in; the node loads the files picked on
    # its panel (model_file), the baseline's kept in `models` between runs. loader_edit: the media loader's clip
    # being edited is the source video; its mask window's grow, feather and invert (source_for).
    # refs: the videos and sounds out of the media loader, each handed to H3 whole (rolling_timeline, "videos and
    # sounds out of the media loader").
    # place: {"on", "words", "seed", "more": [{"words", "seed"}, ...]} from the node (see "The place" at the top
    # of this file). canvas: the workflow as Comfy has it on the canvas, saved into the run folder.
    # mods: a RefMod bundle from a RefMod Stack (rolling_refmods). refmod_weights: the weights a run started
    # from a take hands over, by name, in place of the stack's own.
    import comfy.model_management as mm
    import folder_paths
    import nodes

    import shutil
    if mode != "plan only" and shutil.which("ffmpeg") is None:
        raise ValueError("ffmpeg isn't on this machine's PATH, and every take is written with it. Install ffmpeg "
                         "(ffmpeg.org), make sure a terminal can run  ffmpeg -version , and restart Comfy")
    keep = royale_config.keep_words()
    unets = folder_paths.get_filename_list("diffusion_models")
    loras = folder_paths.get_filename_list("loras")
    slots = slots_in(prompt, storyboard)
    base = copy.deepcopy(base)
    base.setdefault("keystone", False)
    base["same_seed"] = bool(base.get("same_seed", False))
    base["attention"] = _attention(base.get("attention") or "default")
    base["shift"], base["audio_shift"] = (_shift(base.get("shift", SHIFTS[0]), "shift"),
                                          _shift(base.get("audio_shift", SHIFTS[1]), "audio shift"))
    if "aspect" not in base:  # an older caller that still hands over a width and a height
        base.update({"aspect": "16:9 (Widescreen)", "mp": 0.4, "exact": [base.pop("width"), base.pop("height")]})
    base.setdefault("exact", None)
    base["pins"] = storyboard_mod.read_pins(base.get("pins"))
    # what each wired sound is for, and whether the file gets sound: rolling_timeline, "sound"
    base["audio"], base["sound"] = rolling_timeline.read_sound_setting(base.get("audio"), base.get("sound"))
    base["audio_2"] = rolling_timeline.read_audio_2(base.get("audio_2"), ref_audio_2 is not None)
    base["volume"] = rolling_core.read_volume(base.get("volume"))
    sounds = [ref_audio, ref_audio_2]
    wired = [x is not None for x in sounds]

    def roles_of(S):
        return rolling_timeline.sound_roles(S["audio"], S["audio_2"], wired[0], wired[1], ref_video is not None,
                                            source_video is not None)

    base["source"] = " ".join(str(base.get("source") or "").lower().split())
    base["lock"] = " ".join(str(base.get("lock") or "").split())
    base["model_kind"] = rolling_timeline.read_kind(base.get("model_kind"))
    base.pop("lora_live", None)  # a job saved before 12-05 may carry it; which loader a LoRA gets follows the arm's own numbers
    for l in base["loras"]:
        l["sound"] = _lora_side(l.get("sound", 1.0))
    try:
        settle_dials(base)
    except ValueError as e:
        raise ValueError(f"the node's own settings: {e}")
    shaped = ref_video if ref_video is not None else source_video
    _VIDEO[0] = (int(shaped.shape[2]), int(shaped.shape[1])) if shaped is not None else None
    resolve_size(base)
    base.update({"slots": dict(slots), "seeds_set": False})
    base["refmod_pictures"] = _stack_pictures(base.get("refmod_pictures") or "every 4th")
    base["encoder"] = wired_encoder(job) if clip is not None else model_file("encoder", base.get("encoder"))
    base["video_vae"] = "" if vae is not None else model_file("video_vae", base.get("video_vae"))
    base["audio_vae"] = "" if audio_vae is not None else model_file("audio_vae", base.get("audio_vae"))
    models = models if isinstance(models, dict) else {}

    def source_for(S):
        """S's source setting. With the loader's clip being edited: an edit, with the mask window's grow, feather
        and invert unless the setting says its own."""
        text = S["source"]
        t = text.split()
        if not loader_edit or (t and t[0] != "edit"):
            return text
        return " ".join(["edit", "grow", str(loader_edit["grow"]), "feather", str(loader_edit["feather"])]
                        + (["invert"] if loader_edit["invert"] else []) + t[1:])

    LOCK_VIDEO = re.compile(r"\bvideo\s+(\d+)\b,?", re.I)

    def lock_for(S):
        """S's lock setting -> (the setting without the video it names, the control video). lock = video 3: the
        media loader's third video is the control video."""
        text = S["lock"] or ""
        m = LOCK_VIDEO.search(TRACK.sub("", text))
        if not m:
            return text, control_video
        n, have = int(m.group(1)), len(refs["videos"]) if refs else 0
        if not 1 <= n <= have:
            raise ValueError(f"lock = {text}: video {n} is asked for as the control video, and the media loader has "
                             + (f"{have} video(s)" if have else "no videos"))
        rest = " ".join(LOCK_VIDEO.sub(" ", text, count=1).replace(",", " ").split())
        return (rest if rest.split()[:1] in (["on"], ["off"]) else ("on " + rest).strip()), refs["videos"][n - 1]
    mod_groups = rolling_refmods.groups(mods)
    base["refmods"] = rolling_refmods.state(mod_groups)
    for r in base["refmods"]:
        was = next((x for x in refmod_weights or [] if x.get("name") == r["name"]), None)
        for ch in rolling_refmods.CHANNELS:
            if was and r[ch] is not None and was.get(ch) is not None:
                r[ch] = float(was[ch])
    for i, l in enumerate(base["loras"], 1):
        if l["on"] and l["file"] in ("", "none"):
            l["on"] = False

    # ---- the arms: baseline first, then the box
    arms = [{"n": 0, "label": "baseline", "changes": [], "control": False, "S": base, "touched": []}]
    for a in parse_arms(arms_text):
        S = copy.deepcopy(base)
        touched = []      # the settings this arm changes, in the order they were typed: the results page lays the grid out by it
        try:
            for key, value in a["changes"]:
                before = copy.deepcopy(S)
                apply_change(S, key, value, unets, loras, slots)
                touched += [t for t in _touched(before, S) if t not in touched]
        except ValueError as e:
            raise ValueError(f"arms line {a['line']} ({a['label']}): {e}")
        try:
            settle_dials(S)
        except ValueError as e:
            raise ValueError(f"arms line {a['line']} ({a['label']}): {e}")
        resolve_size(S)
        arms.append({"n": len(arms), "label": a["label"], "changes": a["changes"], "control": a["control"], "S": S, "touched": touched})
    by_pack = set_live(arms)
    if by_pack:
        modality_pack()  # not installed: said here, before anything renders
    for a in arms:
        a["diff"] = ["control (cache off)"] if a["control"] else diff_lines(a["S"], base)
        a["chain"] = chain_of(a["S"])
    # an arm that comes out the same as the baseline or as an earlier arm (usual in a sweep that includes the
    # baseline's own value) is left out and named in the plan
    seen, kept, skipped = {}, [arms[0]], []
    for a in arms[1:]:
        sig = json.dumps(a["S"], sort_keys=True, default=str)
        if a["control"]:
            kept.append(a)
        elif not a["diff"]:
            skipped.append(f"\"{a['label']}\" is the baseline")
        elif sig in seen:
            skipped.append(f"\"{a['label']}\" is the same as \"{seen[sig]}\"")
        else:
            seen[sig] = a["label"]
            kept.append(a)
    arms = kept
    for i, a in enumerate(arms):
        a["n"] = i

    # ---- pieces of each arm (text only), for the plan and the estimate
    place = dict(place or {})
    place_on = bool(place.get("on"))
    scene_pictures = list(pictures)   # what the place itself is drawn with: everything but the place
    pictures = list(pictures)
    place_slot = place_seed = None
    place_notes = []
    places = []   # every place H3 draws: {"n", "words", "seed", "slot"}; the first is the node's own three settings
    PLACE_TAG = re.compile(r"\{place(?: (\d+))?\}")
    said_places = {int(m.group(1) or 1) for m in PLACE_TAG.finditer(prompt + storyboard)}
    if place_on:
        free = [i for i, p in enumerate(pictures) if p is None]
        rows_ = [{"words": place.get("words"), "seed": place.get("seed", -1)}] + [r for r in place.get("more") or [] if isinstance(r, dict)]
        had = sum(1 for p in scene_pictures if p is not None)
        if had > 9:
            raise ValueError(f"place is on and {had} pictures are loaded: a place is drawn with every loaded picture, "
                             "and H3 takes 9 at a time. Switch place off, or load 9 pictures or fewer")
        while len(free) < len(rows_):   # a place takes a free picture slot, or a new one after the last
            pictures.append(None)
            free.append(len(pictures) - 1)
        for n, r in enumerate(rows_, 1):
            words = fill_slots(r.get("words") or "", base["slots"]).strip()
            if not words:
                raise ValueError("place is on and place_prompt is empty: it needs the words that describe the place" if n == 1 else
                                 f"place {n} has no words: type what the place is, or take the row out")
            s = -1 if r.get("seed") in (None, "") else int(r["seed"])
            places.append({"n": n, "words": words, "seed": int(seed) if s < 0 else s, "slot": free[n - 1]})
            if n not in said_places:
                place_notes.append(f"nothing in the prompt or storyboard says {{place{'' if n == 1 else ' ' + str(n)}}}: the picture "
                                   f"is handed over as <Picture {free[n - 1] + 1}> without being named")
        place["words"], place_seed, place_slot = places[0]["words"], places[0]["seed"], places[0]["slot"]
    elif mode == "places only":
        raise ValueError("mode is places only and the place switch is off")
    elif said_places:
        place_notes.append("the place switch is off: {place} is sent as typed, and names nothing")
    for n in sorted(said_places - {pl["n"] for pl in places}) if place_on else []:
        place_notes.append(f"{{place {n}}} names a place that isn't on the node: it is sent as typed")
    place_slots = {pl["n"]: pl["slot"] for pl in places}

    def place_words(text):
        """{place} (or {place 1}), {place 2} ... are the tags of the pictures H3 drew of the places. One that names
        no place is sent as typed: nothing is taken out of the words."""
        return PLACE_TAG.sub(lambda m: f"<Picture {place_slots[int(m.group(1) or 1)] + 1}>"
                             if int(m.group(1) or 1) in place_slots else m.group(0), text)

    loaded = [i for i in range(1, len(pictures) + 1) if pictures[i - 1] is not None or i - 1 in place_slots.values()]
    refs = refs if refs and (refs.get("videos") or refs.get("sounds")) else None
    if refs:   # a loader video an arm's lock names as its control video isn't handed over unless the storyboard names it
        refs["skip"] = sorted({int(m.group(1)) - 1 for a in arms for m in [LOCK_VIDEO.search(TRACK.sub("", a["S"]["lock"] or ""))] if m})
    shape = rolling_timeline.refs_shape(refs)
    after = len(rolling_timeline.ref_sounds(shape))   # the node's own sounds are numbered after the loader's

    def timeline_for(S, take_seed):
        p_text = place_words(fill_slots(prompt, S["slots"]))
        s_text = place_words(fill_slots(storyboard, S["slots"])).strip()
        if s_text[:1] in ("[", "{"):  # a timeline as data: the engine puts the pins on its shots
            return s_text, p_text, None, [], S["pins"]
        built = storyboard_mod.build(s_text, p_text, shots, take_seed, loaded, ref_video is not None,
                                     rolling_timeline.sound_media(roles_of(S)), "", pins=S["pins"], refs=shape,
                                     fill=rolling_timeline.fill_of(ref_video, source_video, source_mask, source_for(S),
                                                                   S["shot_seconds"], S["bridge_seconds"],
                                                                   HOLDS[S["hold"]], S["bridge_method"]))
        return {"pieces": built["pieces"]}, p_text, built["solo"], built["notes"], None

    k, k_n = _k()
    takes_total, est_total, rows = 0, 0.0, []
    for a in arms:
        S = a["S"]
        try:  # a pin that can't be placed, or a sound setting with nothing wired for it, stops the run here
            roles = roles_of(S)
            tl, p_text, solo_i, _, tl_pins = timeline_for(S, seed)
            pieces, _ = rolling_timeline.parse_timeline(tl, p_text, "", round(S["shot_seconds"] * rolling_core.FPS),
                                                        round(S["bridge_seconds"] * rolling_core.FPS))
            # holds, the keystone and the lead-in as a take will have them
            runup = 17 if S["lead_in"] else 0
            rolling_timeline.set_holds(pieces, HOLDS[S["hold"]], S["bridge_method"])
            rolling_timeline.set_keystone(pieces, S["keystone"])
            # what the source video is for in this arm; continue puts its clip on shot 1 as a pin
            sv = rolling_timeline.set_source(pieces, tl_pins, rolling_timeline.read_source(source_for(S), source_video, source_mask),
                                             source_mask is not None)
            a["source"], a["sv"] = rolling_timeline.source_words(sv), sv
            a["pin_lines"] = rolling_timeline.plan_pins(pieces, tl_pins, loaded, sv=sv, wired=wired, shape=shape)
            a["pinned"] = {g["aud"] for p in pieces for g in p["fpins"] if "aud" in g}
            # model kind = image: which pins go in as Image to Video's own first / last frame, what is left out,
            # and the refusal of a reference tag
            image = S["model_kind"] == "image"
            a["pin_lines"] = a["pin_lines"] + rolling_timeline.set_kind(
                pieces, S["model_kind"], runup, loaded, ref_video is not None, roles,
                any(r.get("on", True) for r in S.get("refmods") or []))
            name = os.path.basename(S["model"]).lower()
            if ("fl2v" in name and not image) or ("ref2v" in name and image):
                a["pin_lines"] = a["pin_lines"] + [
                    f"note: the model's file name says {'fl2va' if 'fl2v' in name else 'ref2va'} and model kind is "
                    f"{S['model_kind']}. If that isn't meant: model kind = {'image' if 'fl2v' in name else 'reference'}"]
            roles = rolling_timeline.kind_roles(S["model_kind"], roles)
            edit = sv is not None and sv["mode"] == "edit"
            if edit and any(p["key"] for p in pieces):
                a["pin_lines"] = a["pin_lines"] + ["keystone: left off, an edit already holds every shot to the source video"]
            rolling_timeline.check_edit(pieces, sv, source_mask, runup, rolling_timeline.layout(pieces)[1], roles)
            lock_text, a["cv"] = lock_for(S)
            a["lk"] = rolling_timeline.read_lock(lock_text, a["cv"], source_video)
            rolling_timeline.check_lock(a["lk"], S["upscaler"], S["upscale"])
            if S["upscale"]:  # the upscaler's own model file is there; a solo shot is a single shot
                rolling_timeline.pick_upscaler(S["upscaler"])
                rolling_timeline.check_tiled(S["upscaler"], 1 if solo_i is not None and pieces[solo_i]["kind"] == "shot" else len(pieces), edit)
            solo_first = None if solo_i is None else solo_i - (pieces[solo_i]["kind"] == "bridge")  # a solo run without shot 1 drops the keystone
            if solo_first or edit:
                for p in pieces:
                    p["key"] = False
            rolling_timeline.keystone_clash(pieces, runup)
            if any(p["key_set"] is not None for p in pieces):  # a storyboard line said keystone on / off for its shot
                got = [str(p["no"]) for p in pieces if p["key"]]
                a["pin_lines"] = a["pin_lines"] + ["keystone: " + ("shot " + ", ".join(got) if got else "no shot") + " (as the storyboard's lines say)"]
            # a sound tag in a piece's words for a sound that piece won't be handed
            if not image:
                rolling_timeline.check_sound_words(pieces, roles, sounds, ref_video is not None,
                                                   len(loaded), runup, shape)
            # the words piece 1 is sent, read the way a take reads them
            p1 = copy.deepcopy(pieces[0])
            bundle = rolling_refmods.rows(mod_groups, S["refmods"]) if mods is not None and not image else ()
            cp = next((kk for kk, r in enumerate(roles) if r == "copy"), None)
            rolling_timeline.piece_media(
                p1, "shot 1", len(loaded), loaded, ref_video is not None, wired, roles, cp,
                cp is not None and not rolling_timeline.sound_left(sounds[cp], 0), image,
                sum(1 for m, _ in bundle if m.kind == "audio"), ref_video is not None and not image, False, shape)
            a["words1"] = rolling_timeline.sent_words(
                p1, len(loaded), ref_video is not None and not image,
                {kk: sum(1 for m, _ in bundle if m.kind == kk) for kk in ("image", "video")}, False)[0]
        except ValueError as e:
            raise ValueError(f"arm {a['n']} ({a['label']}): {e}")
        a["frames_list"] = [p["frames"] + (runup if (p["kind"] == "shot" and i > 0) else 0) for i, p in enumerate(pieces)]
        a["est"] = _units(S, a["frames_list"]) * k + PIECE_OVERHEAD * len(pieces)
        takes_total += S["seeds"]
        est_total += a["est"] * S["seeds"]
        rows.append(f"  arm {a['n']}: {' | '.join(a['diff']) or 'baseline'}  -  {S['seeds']} seed(s), "
                    f"{len(pieces)} pieces, up to ~{_hms(a['est'])} a take")
        rows += [f"    {x}" for x in a["pin_lines"]]

    # ---- order: baseline, then arms grouped by model + LoRA chain so each chain loads once
    order, chains = [arms[0]], [arms[0]["chain"]]
    for a in arms[1:]:
        if a["chain"] not in chains:
            chains.append(a["chain"])
    first_of = {}
    for i, c in enumerate(chains):
        first_of.setdefault(c[0], i)
    for ch in sorted(chains, key=lambda c: (first_of[c[0]], chains.index(c))):
        order += sorted([a for a in arms[1:] if a["chain"] == ch], key=lambda a: a["S"].get("encoder", ""))
    plan = (f"baseline {base['width']}x{base['height']}" + ("" if base.get("exact") else f" ({aspect_word(base['aspect'])}, {base['mp']:g} MP)") + "\n"
            f"{len(arms)} arms, {takes_total} takes, {len(chains)} model chain(s). Rough ceiling ~{_hms(est_total)} "
            f"({'from ' + str(k_n) + ' earlier takes here' if k_n else 'from the October bench numbers; it tunes itself after the first run'}; "
            f"pieces two arms share render once, so the real time is usually less).\n" + "\n".join(rows))
    if clip is None:   # the files the node loads itself, as picked on its panel (auto: H3's own)
        plan += (f"\n  text encoder {short_encoder(base['encoder'])}, video VAE {short_encoder(base['video_vae'])}, "
                 f"audio VAE {short_encoder(base['audio_vae'])}")
    if loader_edit:
        plan += f"\n  editing {loader_edit['name'] if keep else 'the clip marked in the media loader'}, with its mask, from the media loader"
    for x in skipped:
        plan += "\n  left out: " + x
    if base["refmods"]:
        loaded_n = sum(1 for p in pictures if p is not None)
        plan += "\n  RefMods (baseline, with all the media): " + ("; ".join(rolling_refmods.tags(
            rolling_refmods.rows(mod_groups, base["refmods"]), loaded_n, (ref_video is not None) + shape["videos"],
            len(rolling_timeline.sound_order(roles_of(base), ref_video is not None)) + after))
            or "all switched off")
    if source_video is not None:
        plan += f"\n  source video ({source_video.shape[0]} frames): " + "; ".join(
            ("baseline" if a["n"] == 0 else f"arm {a['n']}") + f" {a['source'] or 'off'}"
            for a in arms if a["n"] == 0 or (not a["control"] and a["source"] != arms[0]["source"]))
    # the structure lock: a drawn one is drawn here, once for the arms that share it, before anything renders (and in
    # a plan only run too: its preview is how the tracking is checked before a long render)
    lock_previews = []
    if any(a["lk"] for a in arms):
        seen = []
        for a in arms:
            lk = a["lk"]
            words = rolling_timeline.lock_words(lk) or "off"
            if a["n"] == 0 or (not a["control"] and words != seen[0]):
                plan += f"\n  {'baseline' if a['n'] == 0 else 'arm ' + str(a['n'])}: " + (
                    rolling_timeline.lock_line(lk, a["cv"].shape[0] if lk["from"] == "wire" else source_video.shape[0])
                    if lk else "structure lock off")
            seen.append(words)
            if lk and lk["from"] == "source":
                # written in Comfy's temp folder (Comfy empties it); a run copies it into its own folder
                _, checks, preview = rolling_timeline.lock_control(lk, a["cv"], source_video,
                                                                   folder_paths.get_temp_directory())
                if preview and preview not in lock_previews:
                    lock_previews.append(preview)
                    plan += "\n    " + checks.replace("\n", "\n    ") + f"\n    lock preview: {preview}"

    def kroles(S):
        return rolling_timeline.kind_roles(S["model_kind"], roles_of(S))

    said = rolling_timeline.sound_lines(kroles(base), wired, ref_video is not None and base["model_kind"] != "image", base["sound"],
                                        arms[0]["sv"], arms[0]["pinned"], tags=base["model_kind"] != "image", after=after)
    if said:
        plan += "\n  sound (baseline): " + "; ".join(said)
    for a in arms[1:]:  # an arm that changes what a sound is for: its own tags, since they can move
        if not a["control"] and ((a["S"]["audio"], a["S"]["audio_2"]) != (base["audio"], base["audio_2"]) or (
                any(wired) and a["S"]["model_kind"] != base["model_kind"]) or (
                "clip" in roles_of(a["S"]) and a["source"] != arms[0]["source"])):  # the source video's sound goes where it goes
            plan += f"\n  sound (arm {a['n']}): " + ("; ".join(rolling_timeline.sound_lines(
                kroles(a["S"]), wired, ref_video is not None and a["S"]["model_kind"] != "image", a["S"]["sound"], a["sv"],
                a["pinned"], tags=a["S"]["model_kind"] != "image", after=after)) or "H3 makes it")
    held = {}
    for a in arms:  # one line for whichever hold any arm uses: what the number covers
        held.update(rolling_timeline.read_holds(a["S"]["pin_hold"], a["S"]["pin_hold_sound"]))
    for what, key, own in rolling_timeline.PIN_HOLDS:
        if key in held:
            plan += (f"\n  {what}: how clean H3 is shown every " + ("pinned and reference picture" if what == "pin hold" else "pinned and reference sound")
                     + f" ({own:g} is its own; H3 has one number for pins and references alike). Frames held by a mask "
                     "(a bridge's, the keystone, an edit, a copied sound) aren't touched")
    if by_pack:
        plan += ("\n  lora sides: an arm that gives a LoRA a picture, sound or words number off 1 puts that LoRA on through "
                 "the H3 Modality LoRA Loader's own node, exactly as that node does in any graph; the other arms use "
                 "Comfy's loader. The two loaders are not the same picture on the same seed, so such an arm differs from "
                 "the rest by the loader as well as by the number")
    if any(a["S"]["sparse"] for a in arms):
        plan += ("\n  note: sparse attention doesn't give the same picture twice on one seed (Comfy's own node, run twice, "
                 "lands about half as far apart as sparse is from dense). A take with it is kept in the cache like any "
                 "other; a control of it would differ")
    if slots:
        plan += "\n  slots: " + "; ".join(f"{{{s}}} = {v or '(empty)'}" for s, v in sorted(slots.items()))
    if place_on:
        cand = [place_seed + j for j in range(PLACE_CANDIDATES)]
        plan += (f"\n  place: H3 draws it first from place_prompt ({rolling_timeline.PLACE_FRAMES} frames, the baseline's "
                 f"settings, the scene's pictures and RefMods), " + (
                     f"four candidates on seeds {', '.join(map(str, cand))}, and nothing else is rendered"
                     if mode == "places only" else
                     f"on seed {place_seed}; its middle frame is <Picture {place_slot + 1}> for every take"))
        for pl in places[1:] if mode != "places only" else []:
            plan += (f"\n  place {pl['n']}: drawn the same way on seed {pl['seed']}; its middle frame is "
                     f"<Picture {pl['slot'] + 1}> ({{place {pl['n']}}}) for every take")
    for x in place_notes:
        plan += "\n  note: " + x
    # the exact words piece 1 is sent: the baseline's, and any arm's that differ from them
    for a in arms:
        if a["n"] == 0 or (not a["control"] and a["words1"] != arms[0]["words1"]):
            plan += (f"\n  shot 1 is sent ({'baseline' if a['n'] == 0 else 'arm ' + str(a['n'])}):\n"
                     + "\n".join("    | " + ln for ln in (a["words1"] or "(no words)").splitlines()))
    # ---- words kept or not (the config file's keep_words): what is written down and printed
    numbered = {}

    def shown(S):
        """S as it is written down: with words not kept, a slot's words are (words 1), (words 2) ..."""
        S = {kk: v for kk, v in S.items() if kk != "seeds_set"}
        if not keep:
            S["lock"] = hide_track(S.get("lock"))
            S["slots"] = {k: (f"(words {numbered.setdefault((k, v), sum(1 for x in numbered if x[0] == k) + 1)})" if v else "")
                          for k, v in sorted(S["slots"].items())}
        return S

    shown_base = shown(base)
    for a in arms:
        a["shown"] = shown(a["S"])
        if not keep and not a["control"]:
            a["diff"] = diff_lines(dict(a["shown"], seeds_set=a["S"].get("seeds_set")), shown_base)
            a["label"] = "baseline" if a["n"] == 0 else "; ".join(
                f"{k} = {a['shown']['slots'].get(k) or '(empty)'}" if k in slots else
                f"{k} = {hide_track(v)}" if k == "lock" else f"{k} = {v if v != '' else '(empty)'}" for k, v in a["changes"])
    # what the node hands back and Comfy shows under it and keeps: the plan, or with words not kept only the arms
    told = plan if keep else "\n".join(
        [f"{len(arms)} arms, {takes_total} takes (words are not kept: keep_words is off in {royale_config.path()})"]
        + [f"  arm {a['n']}: {' | '.join(a['diff']) or 'baseline'}" for a in arms])
    print(f"{TAG} {told}")
    if mode == "plan only":
        return told, ""

    # ---- the run folder and its manifest
    run_id = time.strftime("%Y%m%d_%H%M%S")
    folder = os.path.join(royale_config.runs_dir(), run_id)
    os.makedirs(folder, exist_ok=True)
    man = {"v": 2, "id": run_id, "name": str(run_name or "").strip(), "privacy": "everything" if keep else "no words",
           "status": "running", "started": time.time(), "finished": None, "fps": rolling_core.FPS, "seed": seed,
           "seed_step": SEED_STEP, "prompt": prompt if keep else "", "storyboard": storyboard if keep else "",
           "arms_box": arms_text if keep else "", "plan": plan if keep else "", "baseline": shown_base,
           "arms": [{"n": a["n"], "label": a["label"], "diff": a["diff"], "control": a["control"], "axes": a.get("touched", []),
                     "units": round(_units(a["S"], a["frames_list"]), 4), "n_pieces": len(a["frames_list"]),
                     "chain": chains.index(a["chain"]),   # arms with the same number share a loaded model
                     "settings": a["shown"],
                     "takes": ([] if mode == "places only" else
                               [{"seed": seed + SEED_STEP * t, "status": "waiting"} for t in range(a["S"]["seeds"])])}
                    for a in arms]}
    man["order"] = [a["n"] for a in order]   # the arms in the order they render, unless the page asks otherwise
    # for the page's time left before this run has finished a piece: this machine's seconds per unit, and per piece
    man["rate"] = {"k": round(_k()[0], 3), "overhead": PIECE_OVERHEAD}
    if mode == "places only":
        man["mode"] = mode
    if place_on:
        man["place"] = {"words": place["words"] if keep else "", "seed": place_seed, "slot": place_slot + 1}
        man["places"] = []
        if places[1:] and mode != "places only":  # the further places, as they are drawn
            man["more_places"] = [{"n": pl["n"], "words": pl["words"] if keep else "", "seed": pl["seed"], "slot": pl["slot"] + 1}
                                  for pl in places[1:]]
    if lock_previews:  # the tracked person in red beside the drawing H3 is steered by: a copy in the run's folder
        import shutil
        man["lock_previews"] = []
        for k, src_file in enumerate(lock_previews):
            try:
                shutil.copyfile(src_file, os.path.join(folder, f"lock_preview_{k + 1}.mp4"))
                man["lock_previews"].append(f"lock_preview_{k + 1}.mp4")
            except OSError as e:
                print(f"{TAG} couldn't copy the lock preview into the run folder ({e}); it is at {src_file}")
    if origin:
        man["origin"] = origin
    if job:  # the job as queued, so the results page can start a new run from one of these takes
        try:
            with open(os.path.join(folder, "job.json"), "w", encoding="utf-8") as f:
                clean = dict(job, saved=time.time(), v=2, words=keep)
                if isinstance(clean.get("prompt"), dict):
                    # Comfy writes each node's IS_CHANGED answer onto the job. Ours is NaN (so every queue
                    # runs), and NaN in a JSON file is something Python reads and a browser refuses.
                    clean["prompt"] = {k: ({kk: vv for kk, vv in v.items() if kk != "is_changed"}
                                           if isinstance(v, dict) else v) for k, v in clean["prompt"].items()}
                    if not keep:
                        clean["prompt"] = blank_words(clean["prompt"], clean["node_id"])
                json.dump(clean, f)
        except (OSError, TypeError, ValueError) as e:
            print(f"{TAG} couldn't save the job ({e}); this run can't be upscaled from the page")
    canvas = full_canvas(canvas, job)
    if isinstance(canvas, dict):  # the canvas as it was when this run was queued, for opening the run in Comfy again
        try:
            with open(os.path.join(folder, "canvas.json"), "w", encoding="utf-8") as f:
                json.dump(canvas if keep else blank_canvas(canvas), f)
            man["canvas"] = "canvas.json"
        except (OSError, TypeError, ValueError) as e:
            print(f"{TAG} couldn't save the canvas ({e}); this run can't be opened in Comfy from the page")
    mpath = os.path.join(folder, "royale.json")

    def keep_picture(slot, img):
        """A small copy of a picture the run was handed (slot: 1, 2 ...), for the page's per-piece view. Not with
        words not kept."""
        if not keep:
            return
        try:
            from PIL import Image
            arr = (img[0, ..., :3].float().clamp(0, 1) * 255).round().byte().cpu().numpy()
            im = Image.fromarray(arr)
            im.thumbnail((512, 512))
            im.save(os.path.join(folder, f"picture_{slot}.jpg"), quality=85)
            man.setdefault("pictures", [])
            man["pictures"] = sorted([x for x in man["pictures"] if x["slot"] != slot]
                                     + [{"slot": slot, "file": f"picture_{slot}.jpg"}], key=lambda x: x["slot"])
        except Exception as e:  # only the page's view reads these; a run never fails over one
            print(f"{TAG} couldn't keep a small copy of picture {slot} ({e})")

    for i, p in enumerate(pictures):
        if p is not None:
            keep_picture(i + 1, p)
    _write(mpath, man)

    model_cache = {"unet": None, "base": None, "chain": None, "model": None}
    clip_cache = {"name": None, "clip": None}

    def kept(kind, load):
        """The baseline's own text encoder or VAE: loaded when a take first needs it, and kept for the next run."""
        name = base[kind]
        if (models.get(kind) or (None,))[0] != name:
            models.pop(kind, None)
            gc.collect()
            mm.soft_empty_cache()
            print(f"{TAG} loading {MODEL_FILES[kind][3]} {name}")
            models[kind] = (name, load(name))
        return models[kind][1]

    vae_cache = {"video_vae": (None, None), "audio_vae": (None, None)}

    def vae_for(S, kind="video_vae"):
        """The video (or audio) VAE this arm asks for: the node's own unless its line names another file."""
        wired = vae if kind == "video_vae" else audio_vae
        name = S.get(kind) or ""
        if not name or name == base[kind]:
            return wired if wired is not None else kept(kind, lambda n: nodes.VAELoader().load_vae(n)[0])
        if vae_cache[kind][0] != name:
            print(f"{TAG} loading {MODEL_FILES[kind][3]} {name}")
            vae_cache[kind] = (name, nodes.VAELoader().load_vae(name)[0])
        return vae_cache[kind][1]

    def clip_for(S):
        """The text encoder this arm asks for: the node's own unless its line names another file."""
        name = S.get("encoder") or ""
        if not name or name == base["encoder"]:
            return clip if clip is not None else kept("encoder", lambda n: nodes.CLIPLoader().load_clip(n, "minimax", "default")[0])
        if clip_cache["name"] != name:
            clip_cache["clip"] = clip_cache["name"] = None   # let go of the last one before the next loads
            gc.collect()
            mm.soft_empty_cache()
            print(f"{TAG} loading text encoder {name}")
            clip_cache["clip"] = nodes.CLIPLoader().load_clip(name, "minimax", "default")[0]
            clip_cache["name"] = name
        return clip_cache["clip"]

    def cond_tag(S):
        """What goes into the piece cache's fingerprint beyond the usual: see run_timeline. The text encoder isn't
        here: run_timeline fingerprints the encoder it is handed, whichever file an arm loaded."""
        tag = []
        if S.get("refmod_pictures", "every 4th") != "every 4th":
            tag.append(["refmod pictures", S["refmod_pictures"]])
        # the model file and every LoRA that is on, by name, with its strength, side numbers, blocks and which
        # loader puts it on: always, so no two chains are ever one piece whatever the model's own fingerprint reads
        tag.append(["chain", S["model"], [list(x) for x in chain_of(S)[1]]])
        if S.get("sparse"):  # an attention override: a function, which the model's fingerprint only names
            tag.append(["sparse attention", S["sparse"]])
        return tag or None

    def model_for(S):
        ch = chain_of(S)
        if model_cache["chain"] == ch:
            return model_cache["model"]
        # a different chain: let go of the patched copy before the next one loads (two patched copies of a
        # 20 GB model on the card at once is the 3x slowdown from the October bench)
        model_cache["model"] = model_cache["chain"] = None
        if model_cache["unet"] != S["model"]:
            model_cache["base"] = None
        mm.unload_all_models()
        gc.collect()
        mm.soft_empty_cache()
        if model_cache["base"] is None:
            print(f"{TAG} loading {S['model']}")
            model_cache["base"] = nodes.UNETLoader().load_unet(S["model"], "default")[0]
            model_cache["unet"] = S["model"]
        model_cache["chain"], model_cache["model"] = ch, chained(S, model_cache["base"])
        return model_cache["model"]

    def chained(S, m):
        """The base model m with S's LoRAs and attention on: a patched copy, nothing is loaded onto the card."""
        ch = chain_of(S)
        if _debug().get("probe") and ch[1]:
            probe_patch(m, ch[1][0][0])
        for x in ch[1]:  # in the rows' order: Comfy's loader, or the Modality pack's node for a LoRA with a side number
            m = pack_lora(m, x[0], x[1], x[2], x[3], x[4]) if x[6] else lora_on(m, x[0], x[1], x[5])
        if ch[2] == "comfy kitchen":  # what the core Model Attention Backend node does for 'comfy kitchen attention'
            import comfy.ldm.modules.attention as attn
            fn = attn.get_attention_function("comfy_kitchen_int8", None)
            if fn is None:
                raise ValueError("comfy kitchen attention isn't available in this Comfy (it needs an Nvidia or AMD card)")
            m = m.clone()
            m.set_model_optimized_attention(fn)
        return with_sparse(m, ch[3])

    def draw_place(s, used, pl=None):
        """One place on seed s, with the baseline's model and settings; its picture is copied into the run folder.
        pl: which place (None: the first)."""
        import shutil
        pl = pl or places[0]
        img, info = rolling_timeline.place_frame(
            with_shift(model_for(base), base), clip_for(base), vae_for(base), vae_for(base, "audio_vae"), pl["words"], base["width"],
            base["height"], base["steps"], base["sampler"], base["scheduler"], s, base["ref_image_size"],
            pictures=scene_pictures, mods=rolling_refmods.rows(mod_groups, base["refmods"]) if mods is not None else None,
            stack_pictures=base.get("refmod_pictures", "every 4th"), cond_tag=cond_tag(base),
            model_kind=base["model_kind"], eta=base["eta"], s_noise=base["s_noise"], pin_hold=base["pin_hold"],
            pin_hold_sound=base["pin_hold_sound"])
        name = f"place_{s}.png" if pl["n"] == 1 else f"place{pl['n']}_{s}.png"
        try:
            shutil.copyfile(info["file"], os.path.join(folder, name))
            if royale_config.size("places_keep_days") <= 0:  # places aren't kept: only the run folder's copy stays
                os.remove(info["file"])
        except OSError as e:
            print(f"{TAG} couldn't copy the place picture into the run folder ({e})")
        if pl["n"] == 1:
            man["places"].append({"seed": s, "file": name, "cached": info["cached"], "seconds": info["seconds"], "used": used})
        else:
            man["more_places"][pl["n"] - 2].update(file=name, cached=info["cached"], seconds=info["seconds"])
        if used:
            keep_picture(pl["slot"] + 1, img)
        _write(mpath, man)
        return img

    # ---- what the results page asks of a run that is going: control.json in the run folder
    #   stop_after  end the run when the take that is rendering is finished
    #   order       ["arm-take", ...]: which waiting takes render next, in this order; the rest follow in the run's own
    ctl_path = os.path.join(folder, "control.json")

    def control():
        try:
            with open(ctl_path, encoding="utf-8") as f:
                c = json.load(f)
            return c if isinstance(c, dict) else {}
        except (OSError, ValueError):
            return {}

    todo = []   # the takes still waiting, filled when the takes start (a places only run has none)

    def todo_in_order():
        """The takes still waiting, in the order they will render as the page has asked for it now."""
        want = [k for k in control().get("order") or [] if isinstance(k, str)]
        key = {f"{a['n']}-{t}": (a, t) for a, t in todo}
        first = [k for k in dict.fromkeys(want) if k in key]
        return [key[k] for k in first] + [x for x in todo if f"{x[0]['n']}-{x[1]}" not in first]

    def takes_in_order():
        todo[:] = [(a, t) for a in order for t in range(a["S"]["seeds"])]
        while todo:
            mm.throw_exception_if_processing_interrupted()
            if control().get("stop_after"):
                print(f"{TAG} stopped from the results page after the take that was rendering; {len(todo)} take(s) not rendered")
                return
            pick = todo_in_order()[0]
            todo.remove(pick)
            yield pick

    def take_call(model, a, take_seed, **more):
        """One take of arm a through the Timeline engine; names_only=True names its pieces and renders nothing."""
        S = a["S"]
        tl, p_text, solo, notes, tl_pins = timeline_for(S, take_seed)
        return rolling_timeline.run_timeline(
            model, clip_for(S), vae_for(S), vae_for(S, "audio_vae"), tl, p_text, "", round(S["shot_seconds"] * rolling_core.FPS),
            round(S["bridge_seconds"] * rolling_core.FPS), S["width"], S["height"], S["steps"],
            S["sampler"], S["scheduler"], take_seed, S["ref_image_size"], pin_mode=S["bridge_method"],
            runup=17 if S["lead_in"] else 0, bridge_color=S["bridge_color"],
            audio=S["audio"], audio_2=S["audio_2"], ref_audio_2=ref_audio_2, sound=S["sound"],
            volume=S["volume"], upscale_pass=S["upscale"], upscale_megapixels=S["upscale_mp"],
            upscale_steps=S["upscale_steps"], upscale_denoise=S["upscale_denoise"],
            frame_labels=frame_labels, pictures=pictures, ref_video=ref_video, ref_audio=ref_audio,
            solo=solo, extra_notes=notes, hold=HOLDS[S["hold"]],
            piece_cache=False if a["control"] else None,
            keystone=S["keystone"], same_seed=S.get("same_seed", False), frame_pins=tl_pins,
            source_video=source_video, source_mask=source_mask, source=source_for(S),
            control_video=a["cv"], lock=lock_for(S)[0],
            model_kind=S["model_kind"], eta=S["eta"], s_noise=S["s_noise"], pin_hold=S["pin_hold"],
            pin_hold_sound=S["pin_hold_sound"], upscaler=S["upscaler"], upscale_model=S.get("upscale_model"),
            mods=rolling_refmods.rows(mod_groups, S["refmods"]) if mods is not None else None,
            stack_pictures=S.get("refmod_pictures", "every 4th"), cond_tag=cond_tag(S), refs=refs, **more)

    # ---- which pieces of the waiting takes will come from the cache, for the page's strips and its time left.
    # A take is named once its model file and text encoder are loaded (its LoRAs go onto a copy, nothing new is
    # loaded); a take on another model file or encoder is named when the run gets to that model.
    names = {}   # (arm, take) -> run_timeline's names_only answer; None = it couldn't be named

    def name_takes(now):
        """Name the take that is starting and every waiting take the loaded model and encoder can name. -> the
        seconds it took."""
        t0, n, built = time.time(), 0, {}
        for a, t in [now] + todo:
            S = a["S"]
            if (a["n"], t) in names or S["model"] != model_cache["unet"] or model_cache["base"] is None or (
                    S.get("encoder") and S["encoder"] not in (base["encoder"], clip_cache["name"])):
                continue
            ch = chain_of(S)
            try:
                if ch not in built:
                    built[ch] = model_cache["model"] if model_cache["chain"] == ch else chained(S, model_cache["base"])
                names[(a["n"], t)] = take_call(with_shift(built[ch], S), a, seed + SEED_STEP * t, names_only=True)
                n += 1
            except mm.InterruptProcessingException:
                raise
            except Exception as e:  # the strip shows it as not checked; the take itself says what's wrong when it runs
                names[(a["n"], t)] = None
                print(f"{TAG} arm {a['n']} seed {seed + SEED_STEP * t}: couldn't work out its cache names ({type(e).__name__}: {e})")
        if n:
            print(f"{TAG} worked out the cache names of {n} waiting take(s) in {time.time() - t0:.1f}s")
        return time.time() - t0

    def label_takes(now):
        """Mark each piece of each named waiting take: cached (in the cache now), shared (a take before it in this
        run renders it) or render. now = the take that is starting, which renders first (the page reads its marks
        until the take's own progress comes in)."""
        will = set()
        for a, t in [now] + todo_in_order():
            nm, entry = names.get((a["n"], t)), man["arms"][a["n"]]["takes"][t]
            entry.pop("expect", None)
            if nm is None:
                continue
            out = []
            for p in nm["pieces"]:
                row = {"name": p["name"], "kind": p["kind"], "frames": p["frames"]}
                row["u_lo"], row["u_hi"] = _piece_units(a["S"], p["render"], nm["upscale"])
                for stage in ("lo", "hi") if nm["upscale"] else ("lo",):
                    fp = p[stage]
                    if not nm["cache"] or fp is None:
                        row[stage] = "render"
                    elif rolling_timeline.cache_has(fp):
                        row[stage] = "cached"
                    elif fp in will:
                        row[stage] = "shared"
                    else:
                        row[stage], _ = "render", will.add(fp)
                row.setdefault("hi", None)
                out.append(row)
            entry["expect"] = {"upscale": nm["upscale"], "pieces": out}

    done = 0
    try:
        if mode == "places only":
            for j in range(PLACE_CANDIDATES):
                mm.throw_exception_if_processing_interrupted()
                draw_place(place_seed + j, False)
            order = []
        elif place_on:
            try:
                for pl in places:
                    pictures[pl["slot"]] = draw_place(pl["seed"], True, pl)
            except mm.InterruptProcessingException:
                raise
            except Exception as e:  # no place, no takes: the run stops here and says why
                man["error"] = f"the place couldn't be drawn, so no take was rendered: {type(e).__name__}: {e}"
                raise ValueError(man["error"])
        for a, t in takes_in_order():
            S, entry = a["S"], man["arms"][a["n"]]
            take = entry["takes"][t]
            take_seed = seed + SEED_STEP * t
            name = f"arm{a['n']:02d}_seed{t + 1}.mp4"
            prog = {"upscale": False, "pieces": []}
            take.update({"status": "rendering", "file": name, "started": round(time.time(), 2), "progress": prog})
            _write(mpath, man)

            def on_progress(ev, S=S, prog=prog):
                """What the page's progress strip reads: each piece's state (the ones already in the cache marked
                so from the start), its share of the work (the same units as the plan's estimate) and how long its
                sampling steps took."""
                now = round(time.time(), 2)
                if ev.get("event") == "pieces":
                    up = bool(ev["upscale"])
                    prog["upscale"] = up
                    prog["pieces"] = []
                    for p in ev["pieces"]:
                        u_lo, u_hi = _piece_units(S, p["render"], up)
                        has = p.get("cached") or (False, False)
                        prog["pieces"].append({"name": p["name"], "kind": p["kind"], "frames": p["frames"], "u_lo": u_lo, "u_hi": u_hi,
                                               "lo": "cached" if has[0] else "waiting",
                                               "hi": ("cached" if has[1] else "waiting") if up else None})
                else:
                    p, stage = prog["pieces"][ev["piece"]], ev["stage"]
                    p[stage] = ev["state"]
                    p[stage + ("_t0" if ev["state"] == "rendering" else "_at")] = now
                    if ev.get("seconds") is not None:
                        p[stage + "_s"] = round(ev["seconds"], 2)
                _write(mpath, man, patience=1.0)
            print(f"{TAG} take {done + 1}/{takes_total}: arm {a['n']} ({' | '.join(a['diff']) or 'baseline'}), seed {take_seed}")
            t0 = time.time()
            rep = {}
            dbg = _debug()
            was_args = _set_args(dict(dbg.get("args") or {}), quiet=not dbg)
            if dbg.get("mem"):
                import torch
                free, total = torch.cuda.mem_get_info()
                print(f"{TAG} debug mem before take: card free {free / 2**30:.2f} GiB, torch allocated "
                      f"{torch.cuda.memory_allocated() / 2**30:.2f}, reserved {torch.cuda.memory_reserved() / 2**30:.2f}")
            try:
                model = with_shift(model_for(S), S)
                clip_for(S)
                t0 += name_takes((a, t))   # not part of this take's time
                label_takes((a, t))
                _write(mpath, man, patience=1.0)
                frames, _, take_plan = take_call(model, a, take_seed, stream_to=os.path.join(folder, name), report=rep,
                                                 progress=on_progress)
                del frames
                secs = time.time() - t0
                try:  # a small copy for the page's grid; the page falls back to the full file without it
                    royale_proxy.make_proxy(os.path.join(folder, name))
                    # and its middle frame as a still (the page's server makes one that is missing)
                    royale_proxy.make_still(os.path.join(folder, name), (rep.get("frames") or 0) // 2, rolling_core.FPS)
                except Exception as e:
                    print(f"{TAG} no proxy or still for {name}: {e}")
                used = rep.get("used", {})
                if not keep:  # what a piece was sent is words: not written down
                    for piece in rep.get("pieces") or []:
                        piece.pop("sent", None)
                take.update({"status": "done", "seconds": round(secs, 1), "frames": rep.get("frames"),
                             "width": rep.get("width"), "height": rep.get("height"), "pieces": rep.get("pieces"),
                             "rendered": len(used.get("rendered", [])), "upscaled": len(used.get("upscaled", [])),
                             "cached": len(used.get("cached", [])), "plan": take_plan if keep else ""})
                if not used.get("cached") and not used.get("upscaled") and rep.get("pieces"):
                    _remember(S, a["frames_list"], secs)
            except mm.InterruptProcessingException:
                take.update({"status": "stopped"})
                raise
            except Exception as e:
                take.update({"status": "failed", "error": f"{type(e).__name__}: {e}", "seconds": round(time.time() - t0, 1)})
                print(f"{TAG} arm {a['n']} seed {take_seed} failed: {type(e).__name__}: {e}")
                import traceback
                print(f"{TAG} where it failed:")
                print("".join(traceback.format_exc().splitlines(True)[-24:]))
            finally:
                _set_args(was_args, quiet=True)
            done += 1
            _write(mpath, man)
        man["status"] = "stopped" if any(tk["status"] == "waiting" for e in man["arms"] for tk in e["takes"]) else "done"
    except mm.InterruptProcessingException:
        man["status"] = "stopped"
        raise
    finally:
        if man["status"] == "running":
            man["status"] = "failed"
        man["finished"] = time.time()
        _write(mpath, man, patience=60.0)
        model_cache.clear()
        clip_cache.clear()

    lines = []
    if mode == "places only":
        lines.append("  places: " + ", ".join(f"seed {p['seed']} -> {p['file']}" for p in man.get("places", [])))
        lines.append("  to use one: put its seed in place_seed, set mode to run, queue again (it comes from the cache)")
    for a in arms:
        for tk in man["arms"][a["n"]]["takes"]:
            if tk["status"] == "done":
                src = f"{tk['rendered']} rendered" + (f", {tk['cached']} from cache" if tk["cached"] else "") + (
                    f", {tk['upscaled']} upscaled from cache" if tk["upscaled"] else "")
                lines.append(f"  arm {a['n']} seed {tk['seed']}: {_hms(tk['seconds'])} ({src}) -> {tk['file']}")
            else:
                lines.append(f"  arm {a['n']} seed {tk['seed']}: {tk['status']}" + (f" - {tk['error']}" if tk.get("error") else ""))
    report = told + f"\n\npage: /h3royale?run={run_id} on this Comfy's address\nfolder: {folder}\ntook {_hms(man['finished'] - man['started'])}\n" + "\n".join(lines)
    return report, folder
