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
                                          (N is the row's number, or any part of its file name that only it has)
  lora 2 picture = 0.5    lora 2 sound = 0    lora 2 words = 0
                                          (how much of that LoRA reaches the picture rows, the sound rows, the text
                                           rows; 1 = left alone. A LoRA with any of the three off 1 in some arm is added
                                           live in every arm of the run, see set_live. Needs the H3 Modality LoRA
                                           Loader pack installed. lora 2 audio is the same as lora 2 sound)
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
  keystone = on | off                     (shot 1's first frame locked into frame 0 of every later shot)
  same seed = on | off                    (on: every shot and bridge renders on the take's seed; off: shot N uses
                                           seed + N - 1 and bridge N seed + 50000 + N - 1)
  attention = kitchen | default           (kitchen = Comfy's INT8 attention, as Seed Hunter runs; default = the model as loaded)
  shift = 6 | 12          audio shift = 3 | 6     (where the steps are spent; 12 and 3 are H3's own and leave the model untouched)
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
baseline uses. An arm that sets a slot is rendered on at least 3 seeds unless its line says seeds = N,
because new words on one seed are a different roll, not the same take nudged.

The place (the node's place switch, place_prompt and place_seed): before any take, H3 draws the place from
place_prompt alone, with the scene's pictures and RefMods attached and the baseline's model and settings, and the
middle frame of that short clip goes into the first free picture slot for every take of every arm. {place} in the
prompt or storyboard is that picture's tag. It renders on place_seed (-1 = the run's seed). mode = places only draws
four candidates (that seed and the next three), saves them in the run folder and stops.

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
from .royale_fields import ASPECTS, BRIDGE_HOLDS
from . import storyboard as storyboard_mod

TAG = "[H3 Rolling Royale]"
SLOT = re.compile(r"\{([a-z])(?::([^{}]*))?\}")
HOLDS = {v[0]: v for v in BRIDGE_HOLDS.values()}
# The aspect list (royale_fields.ASPECTS) and the sum are Comfy's own Resolution Selector's
# (comfy_extras/nodes_resolution.py); sizes snap to 32.
SIZE_MULTIPLE = 32


def size_for(aspect, megapixels, multiple=SIZE_MULTIPLE):
    wr, hr = ASPECTS[aspect]
    scale = math.sqrt(megapixels * 1024 * 1024 / (wr * hr))
    return max(multiple, round(wr * scale / multiple) * multiple), max(multiple, round(hr * scale / multiple) * multiple)


def resolve_size(S):
    """Fill in S['width'] and S['height']: the exact size if one was given, else from aspect and megapixels."""
    S["width"], S["height"] = S["exact"] if S.get("exact") else size_for(S["aspect"], S["mp"])
SEED_STEP = 1000      # take k of an arm uses seed + 1000 * k: far enough apart that a storyboard's shots (seed + N) never meet
SLOT_SEEDS = 3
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
                slot["strength"], slot["on"] = float(value), True
            except ValueError:
                slot["on"] = _onoff(value)
        if slot["on"] and slot["file"] in ("", "none"):
            raise ValueError(f"lora {i + 1} is on and has no file (pick one on the node, or  lora {i + 1} file = ...)")
        return
    if key in ("refmod pictures", "refmod stack pictures", "stack pictures"):
        S["refmod_pictures"] = _stack_pictures(value)
        return
    if key in ("encoder", "text encoder"):
        import folder_paths
        every = folder_paths.get_filename_list("text_encoders")
        # only H3's own readers are candidates (other models' encoders share words like int8), unless none are named so
        S["encoder"] = _match(value, [x for x in every if "h3" in x.lower()] or every, "text encoder")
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
        S["aspect"], S["exact"] = _match(value, list(ASPECTS), "aspect ratio"), None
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
        S["slot_changed"] = True
    else:
        raise ValueError(f"\"{key}\" isn't a setting an arm can change")


ATTENTIONS = ("default", "comfy kitchen")
STACK_PICTURES = ("every 4th", "all")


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


ROW_KEY = re.compile(r"[._](qkv_proj|out_proj|fc1|fc2)\.")  # a LoRA tensor of an attention or MLP layer (ROW_LAYERS)


def _row_key(key):
    """Is this LoRA tensor part of a layer that works on the packed rows (one of the 50 blocks' attention and MLP
    layers)? Those are the layers a LoRA can be split by side on. The token refiner has layers of the same names
    and isn't one of them."""
    return "token_refiner" not in key and ROW_KEY.search(key) is not None


def lora_on(model, file, strength, blocks=None, rows=True):
    """One LoRA onto the model as weight patches: Comfy's own loader. With `blocks`, only the tensors of those
    blocks (plus whatever isn't in a block). rows = False leaves its row layers out (a live LoRA: those are added
    at run time, see sided_loras), so only its other parts are patched in."""
    import nodes
    if blocks is None and rows:
        return nodes.LoraLoaderModelOnly().load_lora_model_only(model, file, strength)[0]
    import comfy.sd
    import comfy.utils
    import folder_paths
    sd = comfy.utils.load_torch_file(folder_paths.get_full_path_or_raise("loras", file), safe_load=True)
    want = _block_set(blocks)
    keep = {k: v for k, v in sd.items() if _in_blocks(k, want) and (rows or not _row_key(k))}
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


def check_live(file):
    """A LoRA with a side off 1 is added live, which reads plain LoRA layers only. Refused, before anything
    renders, when the file's row layers are LoKr or it has none."""
    import folder_paths
    from safetensors import safe_open
    path = folder_paths.get_full_path_or_raise("loras", file)
    if not path.endswith(".safetensors"):
        return
    with safe_open(path, framework="pt") as f:
        keys = [k for k in f.keys() if _row_key(k)]
    nm = os.path.basename(file)
    if not keys:
        raise ValueError(f"lora picture / sound / words: {nm} has nothing on the blocks' attention and MLP layers, which is where a "
                         "LoRA can be split by side")
    if any("lokr" in k.lower() for k in keys):
        raise ValueError(f"lora picture / sound / words: {nm} is a LoKr on its attention layers, and only plain LoRA layers can be "
                         "split by side")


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
    for l in S["loras"]:
        l["sound"], l["picture"], l["words"] = (_lora_side(l.get(k, 1.0), k) for k in ("sound", "picture", "words"))
        l["blocks"] = _lora_blocks(l.get("blocks"))


def chain_of(S):
    """(model, ((file, strength, audio, picture, words, blocks, live) of every LoRA that is on), attention, sparse
    attention). audio / picture / words = how much of that LoRA reaches the sound, the picture and the text rows;
    1 = left alone. blocks = which blocks it goes onto ("0-24"), None = all. live = it is added at run time and
    not patched into the weights (set_live says why and when)."""
    return (S["model"], tuple((l["file"], round(float(l["strength"]), 4), round(float(l.get("sound", 1.0)), 4),
                               round(float(l.get("picture", 1.0)), 4), round(float(l.get("words", 1.0)), 4), l.get("blocks"),
                               bool(l.get("live")))
                              for l in S["loras"] if l["on"] and l["file"] not in ("", "none")),
            S.get("attention", "default"), S.get("sparse", ""))


def sided(S):
    """True when any LoRA that is on is added live (set_live), so the model gets the row wrappers."""
    return any(x[6] for x in chain_of(S)[1])


def set_live(arms, also=()):
    """Marks which LoRAs are added live, on every arm's settings (l["live"]), and returns their files.

    A LoRA with a picture, sound or words number that isn't 1 can't be done by patching it into the weights and
    taking part of it back off. On an int8 checkpoint Comfy re-quantizes a patched weight (new scales, stochastic
    rounding), and the patched layer is nowhere near the base layer plus the LoRA: measured 12-05 on a fine-tune
    with a turbo LoRA (probe_patch), the patch moved a layer's output by about 300, the LoRA's own part was about
    2, and the two did not line up at all. So "the LoRA, less its share on these rows" came out as the rounding
    noise less the LoRA (on one sampling step, every side at 0 landed 27.9 from the LoRA off, on 0-255, where the
    LoRA on is 21.8 from off). The sound number was done that way from 11-28 to 12-05.
    So such a LoRA is added live: its attention and MLP layers stay out of the weights, and each side's rows get
    strength x that side's number of it at run time. That is exact: 0 on every side is the model without it, and
    0.5 on every side is the LoRA live at half strength (both 0.000 apart on the same check).
    Only where it is asked for: a LoRA is live in the arms whose own line (or the node's row) gives it a side number
    off 1. The other arms keep it patched in like any loader, so a baseline is the same take in every run. An arm
    with a live LoRA therefore differs from the rest by how the LoRA is put on as well as by the number, and its
    label says so. also: files that were live in the take a run was started from; those stay live in every arm."""
    also = {f for f in also if f}
    live = set()
    for a in arms:
        for l in a["S"]["loras"]:
            on = l["on"] and l["file"] not in ("", "none")
            l["live"] = bool(on and (l["file"] in also or (float(l.get("sound", 1.0)), float(l.get("picture", 1.0)),
                                                         float(l.get("words", 1.0))) != (1.0, 1.0, 1.0)))
            if l["live"]:
                live.add(l["file"])
    return sorted(live)


ROW_LAYERS = ("qkv_proj", "out_proj", "fc1", "fc2")  # the layers of a block that work on the packed rows


# The marks the Modality loader's row mask is drawn with here: one number per side, so every row says which side it
# is on. The pack's own table decides which rows are which (picture: the video rows, pinned frames and reference
# pictures; words: the text rows; sound: the audio rows, pinned and reference sounds).
SIDE_MARKS = {"picture": 1.0, "words": 2.0, "audio": 0.0}


def _runs(mask, mark=0.0):
    """[(start, end)] of the rows on one side, from the Modality loader's row mask."""
    idx = (mask == mark).nonzero().flatten().tolist()
    runs = []
    for i in idx:
        if runs and runs[-1][1] == i:
            runs[-1][1] = i + 1
        else:
            runs.append([i, i + 1])
    return [tuple(r) for r in runs]


class _Nothing:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _compiler_paused():
    """Comfy's own 'keep this out of the allocation graph' (comfy/model_prefetch.py), or nothing on a Comfy without it."""
    try:
        import comfy.model_prefetch as mp
        return mp.pause_malloc_graph()
    except (ImportError, AttributeError):
        return _Nothing()


def _rows_wrapper(prev_forward, ctx, cats, name=""):
    """A Linear's forward, then for each side in cats ([(mark, a_cat, b_cat)]) that side's share of the live LoRAs
    added on that side's rows only (strength x the side's number is already in a_cat).

    The layer is usually handed the whole packed sequence. Comfy's sparse attention hands the attention's first
    layer the sequence in slices of 4,096 rows, in order; a call with fewer rows than the sequence is taken to be
    the next slice, and a call that would run past the end starts over at row 0. ctx.ran collects the kinds of
    layer that were actually reached, so a take can say when one never was."""
    import torch
    factors, idx, seen, pos = {}, {}, [None, {}], [0]
    kind = name.rsplit(".", 1)[-1]

    def add(base, x, mark, ra, rb, runs, key):
        if not runs:
            return
        if len(runs) == 1:
            s, e = runs[0]
            base[s:e].addmm_(x[s:e] @ ra, rb)
            return
        rows = idx.get(key)  # several stretches: gather them and do the sum once
        if rows is None:
            with _compiler_paused():
                rows = torch.tensor([i for s, e in runs for i in range(s, e)], device=x.device, dtype=torch.long)
            idx[key] = rows
        base.index_add_(0, rows, (x.index_select(0, rows) @ ra) @ rb)

    def wrapper(x):
        base = prev_forward(x)
        mask = ctx.mask
        if mask is None or x.dim() != 2 or x.shape[0] > mask.shape[0]:
            odd = getattr(ctx, "_h3_odd", None)
            if odd is None:
                odd = ctx._h3_odd = set()
            what = (kind, tuple(x.shape), None if mask is None else int(mask.shape[0]))
            if what not in odd and len(odd) < 12:  # said once per kind of call: this call goes without the LoRAs' share
                odd.add(what)
                print(f"{TAG} lora sides: {name} was called with rows that aren't the packed sequence "
                      f"({what[1]}, the sequence is {what[2]} rows); nothing was added there")
            return base
        if seen[0] is not mask:
            seen[0], seen[1] = mask, {mark: _runs(mask, mark) for mark, _, _ in cats}
            idx.clear()
            pos[0] = 0
            if not getattr(ctx, "_h3_said", None) is mask:
                ctx._h3_said = mask
                print(f"{TAG} lora sides: of {mask.shape[0]} rows, " + ", ".join(
                    f"{int((mask == m).sum())} {'sound' if n == 'audio' else n}" for n, m in SIDE_MARKS.items()))
        ran = getattr(ctx, "ran", None)
        if ran is not None:
            ran.add(kind)
        key = (x.device.type, x.device.index, x.dtype)
        rt = factors.get(key)
        if rt is None:
            # These stay on the card for the whole render. Comfy's model compiler plans every block's memory from
            # what the first block asked for, and a tensor made inside a block that outlives it wrecks the plan
            # (the take ran out of "allowed memory" and the server exited), so they are made with it paused.
            factors.clear()
            with _compiler_paused():
                rt = [(mark, a.to(device=x.device, dtype=x.dtype).T.contiguous(), b.to(device=x.device, dtype=x.dtype).T.contiguous())
                      for mark, a, b in cats]
            factors[key] = rt
        total, n = mask.shape[0], x.shape[0]
        if n == total:
            pos[0] = 0
            for mark, ra, rb in rt:
                add(base, x, mark, ra, rb, seen[1][mark], (key[:2], mark))
            return base
        # a slice of the sequence: rows off to off + n
        off = pos[0] if pos[0] + n <= total else 0
        pos[0] = (off + n) % total
        if not getattr(ctx, "_h3_sliced", False):
            ctx._h3_sliced = True
            print(f"{TAG} lora sides: {kind} is handed the sequence in slices of {n} rows (sparse attention does that); each slice gets its own rows' share")
        for mark, ra, rb in rt:
            for s, e in seen[1][mark]:
                s, e = max(s, off) - off, min(e, off + n) - off
                if e > s:
                    base[s:e].addmm_(x[s:e] @ ra, rb)
        return base

    def clear():
        factors.clear()
        idx.clear()

    wrapper.clear = clear
    return wrapper


def modality_pack(need=True):
    """-> (the H3 Modality LoRA Loader's node class, its module), the one place this pack reaches into that one.
    It uses five of that pack's private names, so a copy of it without them is refused in plain words.
    need=False: (None, None) when it isn't installed or isn't the build this was made against."""
    import sys
    import nodes
    cls = nodes.NODE_CLASS_MAPPINGS.get("H3ModalityLoraLoader")
    ml = sys.modules.get(cls.__module__) if cls is not None else None
    missing = ([] if cls is None else [n for n in ("_build_key_map", "_resolve_linear_forward") if not hasattr(cls, n)]
               + [n for n in ("MaskContext", "_pristine_forward", "_make_forward_wrapper") if not hasattr(ml, n)])
    if cls is not None and not missing:
        return cls, ml
    if not need:
        return None, None
    if cls is None:
        raise ValueError("lora picture / sound / words needs the H3 Modality LoRA Loader pack "
                         "(ComfyUI-H3-Modality-Lora-Loader) in custom_nodes")
    raise ValueError("lora picture / sound / words: this copy of the H3 Modality LoRA Loader pack doesn't have "
                     f"{', '.join(missing)}, which the split by side is built on. It was made against the pack as of December 2026")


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
        ins["settings"] = dict(st, arms="", place_prompt="")
    return graph


def sided_loras(model, chain_loras):
    """chain_loras = (file, strength, audio, picture, words, blocks, live) each; at least one is live.
    A LoRA that isn't live goes on the usual way (weight patches; one cut by blocks, only onto those blocks). A live
    one (set_live) has its attention and MLP layers left out of the weights, and each side's rows get (strength x
    that side's number) x its part at run time; a side at 0 gets nothing.
    Which rows are which side comes from the H3 Modality LoRA Loader's own layout code (its forward wrapper and
    row mask), and so does the reading of the LoRA files. The parts of a LoRA outside those layers (the patch and
    output layers, the per-step scales, the token refiner) are patched in whole, on every side; a line says which."""
    import sys
    import torch
    import comfy.utils
    import nodes
    from comfy.patcher_extension import CallbacksMP
    cls, ml = modality_pack()
    m = model
    for file, strength, _, _, _, blocks, live in chain_loras:
        m = lora_on(m, file, strength, blocks, rows=not live)  # a live LoRA: only its parts outside the row layers
    dit = m.model.diffusion_model
    key_map = cls._build_key_map(dit)
    layers, left = {}, set()
    for file, strength, audio, picture, words, blocks, live in chain_loras:
        sides = [(SIDE_MARKS[n], float(v)) for n, v in (("audio", audio), ("picture", picture), ("words", words)) if float(v)]
        if not live or not sides or not float(strength):
            continue
        want = _block_set(blocks)
        sd = comfy.utils.load_torch_file(ml._get_lora_path(file), safe_load=True)
        for path, spec in ml._lora_module_paths(sd).items():
            path = key_map.get(path, path)
            name = path.rsplit(".", 1)[-1]
            if spec[0] != "lora" or name not in ROW_LAYERS or ".token_refiner." in path:
                if spec[0] != "lora" and name in ROW_LAYERS and ".token_refiner." not in path:
                    raise ValueError(f"lora picture / sound / words: {os.path.basename(file)} is a LoKr on its attention "
                                     "layers, and only plain LoRA layers can be split by side")
                left.add("token refiner" if ".token_refiner." in path else name if spec[0] == "lora" else name + " (LoKr)")
                continue
            if not _in_blocks(path, want):
                continue
            _, down, up, alpha = spec
            rank = int(down.shape[0])
            for mark, by in sides:
                layers.setdefault(path, {}).setdefault(mark, []).append(
                    (down.float() * (alpha / rank * float(strength) * by if rank else 0.0), up.float()))
    if left:
        print(f"{TAG} lora sides: these parts of the live LoRAs are patched in whole, on every side: {', '.join(sorted(left))}")
    said = "; ".join(f"{os.path.splitext(os.path.basename(f))[0]}: " + ", ".join(
        f"{n} {v:g}" for n, v in (("picture", p), ("sound", a), ("words", w)))
        for f, _, a, p, w, _, live in chain_loras if live)
    print(f"{TAG} lora sides, live: {said}; {len(layers)} layers wrapped")
    if not layers:
        return m
    patched = m.clone()
    ctx = ml.MaskContext()
    ctx.ran, ctx.wrapped = set(), {path.rsplit(".", 1)[-1] for path in layers}
    patched.h3_sides = ctx  # so a take can say when a wrapped kind of layer was never reached (sides_note)
    clears = []
    for path, by_side in layers.items():
        cats = [(mark, torch.cat([d for d, _ in parts], dim=0), torch.cat([u for _, u in parts], dim=1))
                for mark, parts in by_side.items()]
        prev = patched.object_patches.get(path + ".forward")
        if prev is None:
            prev = cls._resolve_linear_forward(dit, path)
        w = _rows_wrapper(prev, ctx, cats, path)
        clears.append(w.clear)
        patched.add_object_patch(path + ".forward", w)
        if path.rsplit(".", 1)[-1] == "fc2":
            # Comfy runs a block's MLP as one fused step, linear_input_act(fc2, fc1(x), "swiglu"), and with a
            # quantized weight that step works on the weight itself and never calls fc2's forward, so a wrapper on
            # it would never run (true of every int8 checkpoint; seen 12-05). This is Comfy's own switch for
            # "this layer has processing of its own, call it".
            patched.add_object_patch(path + ".comfy_force_forward", True)
    prev = patched.object_patches.get("diffusion_model.forward")
    if prev is None:
        prev = ml._pristine_forward(dit)
    # the three numbers only mark each row's side (video, text, audio, in the pack's order)
    patched.add_object_patch("diffusion_model.forward", ml._make_forward_wrapper(
        prev, ctx, dit, SIDE_MARKS["picture"], SIDE_MARKS["words"], SIDE_MARKS["audio"], need_rows=True, need_timestep=False))

    def _on_detach(patcher, unpatch_all, _clears=clears):
        for c in _clears:
            c()
    patched.add_callback(CallbacksMP.ON_DETACH, _on_detach)
    return patched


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


def sides_note(ctx):
    """After a take: the kinds of wrapped layer that were never called through their wrapper, as one line (or
    None). The live LoRAs were left out on that kind of layer. ctx: what sided_loras left on its model as h3_sides."""
    if ctx is None:
        return None
    missing = sorted(ctx.wrapped - ctx.ran)
    if not missing:
        return None
    return ("lora sides: " + ", ".join(missing) + " never ran through its wrapper in this take, so the live LoRAs were "
            "left out on " + ("that layer" if len(missing) == 1 else "those layers") + ". This Comfy calls it some other way")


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
            out.append(S["aspect"].split(" ")[0])
        if S["mp"] != base["mp"] or base.get("exact"):
            out.append(f"{S['mp']:g} MP ({S['width']}x{S['height']})")
    if S["upscale"] != base["upscale"]:
        out.append("upscale on" if S["upscale"] else "upscale off")
    if S.get("keystone", False) != base.get("keystone", False):
        out.append("keystone on" if S.get("keystone") else "keystone off")
    if S.get("same_seed", False) != base.get("same_seed", False):
        out.append("same seed on" if S.get("same_seed") else "same seed off")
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
                out.append(f"{nm} added live")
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
    for k in sorted(S["slots"]):
        if S["slots"][k] != base["slots"].get(k, ""):
            out.append(f"{{{k}}}: {S['slots'][k] or '(empty)'}")
    # a line that asks for its own number of seeds is an arm even when nothing else differs: the baseline again
    # on more (or fewer) seeds. Only when the line said so; the 3 seeds a slot arm gets by itself aren't listed.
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
               place=None, ref_audio_2=None, source_video=None, source_mask=None, control_video=None, run_name=""):
    # place: {"on", "words", "seed"} from the node (see "The place" at the top of this file).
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
    sounds = [ref_audio, ref_audio_2]
    wired = [x is not None for x in sounds]

    def roles_of(S):
        return rolling_timeline.sound_roles(S["audio"], S["audio_2"], wired[0], wired[1], ref_video is not None,
                                            source_video is not None)

    base["source"] = " ".join(str(base.get("source") or "").lower().split())
    base["lock"] = " ".join(str(base.get("lock") or "").split())
    base["model_kind"] = rolling_timeline.read_kind(base.get("model_kind"))
    lora_live = base.pop("lora_live", None)  # a run started from a take: the LoRA files that were live in it
    for l in base["loras"]:
        l["sound"] = _lora_side(l.get("sound", 1.0))
    try:
        settle_dials(base)
    except ValueError as e:
        raise ValueError(f"the node's own settings: {e}")
    resolve_size(base)
    base.update({"slots": dict(slots), "slot_changed": False, "seeds_set": False})
    base["refmod_pictures"] = _stack_pictures(base.get("refmod_pictures") or "every 4th")
    base["encoder"] = wired_encoder(job)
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
    arms = [{"n": 0, "label": "baseline", "changes": [], "control": False, "S": base}]
    for a in parse_arms(arms_text):
        S = copy.deepcopy(base)
        try:
            for key, value in a["changes"]:
                apply_change(S, key, value, unets, loras, slots)
        except ValueError as e:
            raise ValueError(f"arms line {a['line']} ({a['label']}): {e}")
        try:
            settle_dials(S)
        except ValueError as e:
            raise ValueError(f"arms line {a['line']} ({a['label']}): {e}")
        resolve_size(S)
        if S["slot_changed"] and not S["seeds_set"]:
            S["seeds"] = max(S["seeds"], SLOT_SEEDS)
        arms.append({"n": len(arms), "label": a["label"], "changes": a["changes"], "control": a["control"], "S": S})
    live_files = set_live(arms, lora_live or ())
    for f in live_files:
        check_live(f)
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
    if place_on:
        place["words"] = fill_slots(place.get("words") or "", base["slots"]).strip()
        if not place["words"]:
            raise ValueError("place is on and place_prompt is empty: it needs the words that describe the place")
        place_slot = next((i for i, p in enumerate(pictures) if p is None), None)
        if place_slot is None:
            raise ValueError("place is on and all nine picture slots are in use; it needs one free")
        place_seed = int(seed) if int(place.get("seed", -1)) < 0 else int(place["seed"])
        if "{place}" not in prompt + storyboard:
            place_notes.append(f"nothing in the prompt or storyboard says {{place}}: the picture is handed over as "
                               f"<Picture {place_slot + 1}> without being named")
    elif mode == "places only":
        raise ValueError("mode is places only and the place switch is off")
    elif "{place}" in prompt + storyboard:
        place_notes.append("the place switch is off: lines that say {place} were left out")

    def place_words(text):
        """{place} is the tag of the picture H3 drew of the place. With the switch off, lines that say it go."""
        if "{place}" not in text:
            return text
        if place_on:
            return text.replace("{place}", f"<Picture {place_slot + 1}>")
        return "\n".join(ln for ln in text.splitlines() if "{place}" not in ln)

    loaded = [i for i in range(1, 10) if pictures[i - 1] is not None or i - 1 == place_slot]

    def timeline_for(S, take_seed):
        p_text = place_words(fill_slots(prompt, S["slots"]))
        s_text = place_words(fill_slots(storyboard, S["slots"])).strip()
        if s_text[:1] in ("[", "{"):  # a timeline as data: the engine puts the pins on its shots
            return s_text, p_text, None, [], S["pins"]
        built = storyboard_mod.build(s_text, p_text, shots, take_seed, loaded, ref_video is not None,
                                     rolling_timeline.sound_media(roles_of(S)), "", pins=S["pins"])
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
            # holds, the keystone and the run-up as a take will have them, lab.json included
            lab = rolling_core._lab()
            rolling_timeline.set_holds(pieces, HOLDS[S["hold"]], "mask", lab)
            # what the source video is for in this arm; continue puts its clip on shot 1 as a pin
            sv = rolling_timeline.set_source(pieces, tl_pins, rolling_timeline.read_source(S["source"], source_video, source_mask),
                                             source_mask is not None)
            a["source"], a["sv"] = rolling_timeline.source_words(sv), sv
            a["pin_lines"] = rolling_timeline.plan_pins(pieces, tl_pins, loaded, sv=sv, wired=wired)
            a["pinned"] = {g["aud"] for p in pieces for g in p["fpins"] if "aud" in g}
            # model kind = image: which pins go in as Image to Video's own first / last frame, what is left out,
            # and the refusal of a reference tag
            image = S["model_kind"] == "image"
            a["pin_lines"] = a["pin_lines"] + rolling_timeline.set_kind(
                pieces, S["model_kind"], int(lab.get("runup", 17)), loaded, ref_video is not None, roles,
                any(r.get("on", True) for r in S.get("refmods") or []))
            name = os.path.basename(S["model"]).lower()
            if ("fl2v" in name and not image) or ("ref2v" in name and image):
                a["pin_lines"] = a["pin_lines"] + [
                    f"note: the model's file name says {'fl2va' if 'fl2v' in name else 'ref2va'} and model kind is "
                    f"{S['model_kind']}. If that isn't meant: model kind = {'image' if 'fl2v' in name else 'reference'}"]
            roles = rolling_timeline.kind_roles(S["model_kind"], roles)
            edit = sv is not None and sv["mode"] == "edit"
            if edit and bool(lab.get("keystone", S["keystone"])):
                a["pin_lines"] = a["pin_lines"] + ["keystone: left off, an edit already holds every shot to the source video"]
            rolling_timeline.check_edit(pieces, sv, source_mask, int(lab.get("runup", 17)),
                                        rolling_timeline.layout(pieces)[1], roles)
            a["lk"] = rolling_timeline.read_lock(S["lock"], control_video, source_video)
            rolling_timeline.check_lock(a["lk"], S["upscaler"], S["upscale"])
            if S["upscale"]:  # the upscaler's own model file is there; a solo shot is a single shot
                rolling_timeline.pick_upscaler(S["upscaler"])
                rolling_timeline.check_tiled(S["upscaler"], 1 if solo_i is not None and solo_i % 2 == 0 else len(pieces), edit)
            if S["sparse"].startswith("vsa") and sided(S):
                raise ValueError("sparse attention = vsa hands the attention its rows in another order, so a LoRA can't be "
                                 "split by side under it (lora N picture / sound / words). Use sla or sol-attn, or leave the LoRA whole")
            solo_first = None if solo_i is None else solo_i - solo_i % 2  # a solo run without shot 1 drops the keystone
            rolling_timeline.keystone_clash(pieces, bool(lab.get("keystone", S["keystone"])) and not solo_first and not edit,
                                            int(lab.get("runup", 17)))
            # a sound tag in a piece's words for a sound that piece won't be handed
            if not image:
                rolling_timeline.check_sound_words(pieces, roles, sounds, ref_video is not None,
                                                   len(loaded), int(lab.get("runup", 17)))
        except ValueError as e:
            raise ValueError(f"arm {a['n']} ({a['label']}): {e}")
        a["frames_list"] = [p["frames"] + (17 if (i % 2 == 0 and i > 0) else 0) for i, p in enumerate(pieces)]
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
    plan = (f"baseline {base['width']}x{base['height']}" + ("" if base.get("exact") else f" ({base['aspect'].split(' ')[0]}, {base['mp']:g} MP)") + "\n"
            f"{len(arms)} arms, {takes_total} takes, {len(chains)} model chain(s). Rough ceiling ~{_hms(est_total)} "
            f"({'from ' + str(k_n) + ' earlier takes here' if k_n else 'from the October bench numbers; it tunes itself after the first run'}; "
            f"pieces two arms share render once, so the real time is usually less).\n" + "\n".join(rows))
    for x in skipped:
        plan += "\n  left out: " + x
    if base["refmods"]:
        loaded_n = sum(1 for p in pictures if p is not None)
        plan += "\n  RefMods (baseline, with all the media): " + ("; ".join(rolling_refmods.tags(
            rolling_refmods.rows(mod_groups, base["refmods"]), loaded_n, ref_video is not None,
            len(rolling_timeline.sound_order(roles_of(base), ref_video is not None))))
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
                    rolling_timeline.lock_line(lk, control_video.shape[0] if lk["from"] == "wire" else source_video.shape[0])
                    if lk else "structure lock off")
            seen.append(words)
            if lk and lk["from"] == "source":
                _, checks, preview = rolling_timeline.lock_control(lk, control_video, source_video)
                if preview and preview not in lock_previews:
                    lock_previews.append(preview)
                    plan += "\n    " + checks.replace("\n", "\n    ") + f"\n    lock preview: {preview}"

    def kroles(S):
        return rolling_timeline.kind_roles(S["model_kind"], roles_of(S))

    said = rolling_timeline.sound_lines(kroles(base), wired, ref_video is not None and base["model_kind"] != "image", base["sound"],
                                        arms[0]["sv"], arms[0]["pinned"], tags=base["model_kind"] != "image")
    if said:
        plan += "\n  sound (baseline): " + "; ".join(said)
    for a in arms[1:]:  # an arm that changes what a sound is for: its own tags, since they can move
        if not a["control"] and ((a["S"]["audio"], a["S"]["audio_2"]) != (base["audio"], base["audio_2"]) or (
                any(wired) and a["S"]["model_kind"] != base["model_kind"]) or (
                "clip" in roles_of(a["S"]) and a["source"] != arms[0]["source"])):  # the source video's sound goes where it goes
            plan += f"\n  sound (arm {a['n']}): " + ("; ".join(rolling_timeline.sound_lines(
                kroles(a["S"]), wired, ref_video is not None and a["S"]["model_kind"] != "image", a["S"]["sound"], a["sv"],
                a["pinned"], tags=a["S"]["model_kind"] != "image")) or "H3 makes it")
    held = {}
    for a in arms:  # one line for whichever hold any arm uses: what the number covers
        held.update(rolling_timeline.read_holds(a["S"]["pin_hold"], a["S"]["pin_hold_sound"]))
    for what, key, own in rolling_timeline.PIN_HOLDS:
        if key in held:
            plan += (f"\n  {what}: how clean H3 is shown every " + ("pinned and reference picture" if what == "pin hold" else "pinned and reference sound")
                     + f" ({own:g} is its own; H3 has one number for pins and references alike). Frames held by a mask "
                     "(a bridge's, the keystone, an edit, a copied sound) aren't touched")
    if live_files:
        plan += ("\n  lora sides: " + ", ".join(os.path.splitext(os.path.basename(f))[0] for f in live_files) + (" is" if len(live_files) == 1 else " are")
                 + " added live in the arms that give it a picture, sound or words number off 1: its attention and MLP "
                 "layers stay out of the weights and each side's rows get their share at run time. The other arms keep it "
                 "patched in. On an int8 model live and patched in are not the same picture, so those arms differ from the "
                 "rest by that as well as by the number")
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
    for x in place_notes:
        plan += "\n  note: " + x
    # ---- words kept or not (the config file's keep_words): what is written down and printed
    numbered = {}

    def shown(S):
        """S as it is written down: with words not kept, a slot's words are (words 1), (words 2) ..."""
        S = {kk: v for kk, v in S.items() if kk not in ("slot_changed", "seeds_set")}
        if not keep:
            S["slots"] = {k: (f"(words {numbered.setdefault((k, v), sum(1 for x in numbered if x[0] == k) + 1)})" if v else "")
                          for k, v in sorted(S["slots"].items())}
        return S

    shown_base = shown(base)
    for a in arms:
        a["shown"] = shown(a["S"])
        if not keep and not a["control"]:
            a["diff"] = diff_lines(dict(a["shown"], seeds_set=a["S"].get("seeds_set")), shown_base)
            a["label"] = "baseline" if a["n"] == 0 else "; ".join(
                f"{k} = {a['shown']['slots'].get(k) or '(empty)'}" if k in slots else f"{k} = {v if v != '' else '(empty)'}" for k, v in a["changes"])
    if keep:
        print(f"{TAG} {plan}")
    else:
        print(f"{TAG} {len(arms)} arms, {takes_total} takes (words are not kept: keep_words is off in {royale_config.path()})")
        for a in arms:
            print(f"{TAG}   arm {a['n']}: {' | '.join(a['diff']) or 'baseline'}")
    if mode == "plan only":
        return plan, ""

    # ---- the run folder and its manifest
    run_id = time.strftime("%Y%m%d_%H%M%S")
    folder = os.path.join(folder_paths.get_output_directory(), "h3_royale", run_id)
    os.makedirs(folder, exist_ok=True)
    lab = rolling_core._lab()
    man = {"v": 2, "id": run_id, "name": str(run_name or "").strip(), "privacy": "everything" if keep else "no words",
           "status": "running", "started": time.time(), "finished": None, "fps": rolling_core.FPS, "seed": seed,
           "seed_step": SEED_STEP, "prompt": prompt if keep else "", "storyboard": storyboard if keep else "",
           "arms_box": arms_text if keep else "", "plan": plan if keep else "", "baseline": shown_base,
           "arms": [{"n": a["n"], "label": a["label"], "diff": a["diff"], "control": a["control"],
                     "units": round(_units(a["S"], a["frames_list"]), 4), "n_pieces": len(a["frames_list"]),
                     "settings": a["shown"],
                     "takes": ([] if mode == "places only" else
                               [{"seed": seed + SEED_STEP * t, "status": "waiting"} for t in range(a["S"]["seeds"])])}
                    for a in arms]}
    if lab:  # whatever lab.json overrode in this run
        man["lab"] = lab
    if mode == "places only":
        man["mode"] = mode
    if place_on:
        man["place"] = {"words": place["words"] if keep else "", "seed": place_seed, "slot": place_slot + 1}
        man["places"] = []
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
    mpath = os.path.join(folder, "royale.json")
    _write(mpath, man)

    model_cache = {"unet": None, "base": None, "chain": None, "model": None, "sides": None}
    clip_cache = {"name": None, "clip": None}

    def clip_for(S):
        """The text encoder this arm asks for: the wired one unless its line names another file."""
        name = S.get("encoder") or ""
        if not name or name == base["encoder"]:
            return clip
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
        ch = chain_of(S)[1]
        if sided(S) or any(x[5] for x in ch):  # a live LoRA rides in wrappers, which the model's own fingerprint only
            # names; a cut by blocks is in its patches, which that fingerprint samples. "live 2": the second layer of
            # the MLP is reached on int8 models since 12-05
            tag.append(["lora sides", [list(x) for x in ch], "live 2"])
        if S.get("sparse"):  # an attention override: a function, which the model's fingerprint only names
            tag.append(["sparse attention", S["sparse"]])
        return tag or None

    def model_for(S):
        ch = chain_of(S)
        if model_cache["chain"] == ch:
            return model_cache["model"]
        # a different chain: let go of the patched copy before the next one loads (two patched copies of a
        # 20 GB model on the card at once is the 3x slowdown from the October bench)
        model_cache["model"] = model_cache["chain"] = model_cache["sides"] = None
        if model_cache["unet"] != S["model"]:
            model_cache["base"] = None
        mm.unload_all_models()
        gc.collect()
        mm.soft_empty_cache()
        if model_cache["base"] is None:
            print(f"{TAG} loading {S['model']}")
            model_cache["base"] = nodes.UNETLoader().load_unet(S["model"], "default")[0]
            model_cache["unet"] = S["model"]
        m = model_cache["base"]
        if _debug().get("probe") and ch[1]:
            probe_patch(m, ch[1][0][0])
        if any(x[6] for x in ch[1]):
            m = sided_loras(m, ch[1])
            model_cache["sides"] = getattr(m, "h3_sides", None)  # kept here: the attention steps below clone the model
        else:
            for x in ch[1]:
                m = lora_on(m, x[0], x[1], x[5])
        if ch[2] == "comfy kitchen":  # what the core Model Attention Backend node does for 'comfy kitchen attention'
            import comfy.ldm.modules.attention as attn
            fn = attn.get_attention_function("comfy_kitchen_int8", None)
            if fn is None:
                raise ValueError("comfy kitchen attention isn't available in this Comfy (it needs an Nvidia or AMD card)")
            m = m.clone()
            m.set_model_optimized_attention(fn)
        m = with_sparse(m, ch[3])
        model_cache["chain"], model_cache["model"] = ch, m
        return m

    def draw_place(s, used):
        """One place on seed s, with the baseline's model and settings; its picture is copied into the run folder."""
        import shutil
        img, info = rolling_timeline.place_frame(
            with_shift(model_for(base), base), clip_for(base), vae, audio_vae, place["words"], base["width"],
            base["height"], base["steps"], base["sampler"], base["scheduler"], s, base["ref_image_size"],
            pictures=scene_pictures, mods=rolling_refmods.rows(mod_groups, base["refmods"]) if mods is not None else None,
            stack_pictures=base.get("refmod_pictures", "every 4th"), cond_tag=cond_tag(base),
            model_kind=base["model_kind"], eta=base["eta"], s_noise=base["s_noise"], pin_hold=base["pin_hold"],
            pin_hold_sound=base["pin_hold_sound"])
        name = f"place_{s}.png"
        try:
            shutil.copyfile(info["file"], os.path.join(folder, name))
        except OSError as e:
            print(f"{TAG} couldn't copy the place picture into the run folder ({e})")
        man["places"].append({"seed": s, "file": name, "cached": info["cached"], "seconds": info["seconds"], "used": used})
        _write(mpath, man)
        return img

    done = 0
    try:
        if mode == "places only":
            for j in range(PLACE_CANDIDATES):
                mm.throw_exception_if_processing_interrupted()
                draw_place(place_seed + j, False)
            order = []
        elif place_on:
            try:
                pictures[place_slot] = draw_place(place_seed, True)
            except mm.InterruptProcessingException:
                raise
            except Exception as e:  # no place, no takes: the run stops here and says why
                man["error"] = f"the place couldn't be drawn, so no take was rendered: {type(e).__name__}: {e}"
                raise ValueError(man["error"])
        for a in order:
            S, entry = a["S"], man["arms"][a["n"]]
            for t in range(S["seeds"]):
                take = entry["takes"][t]
                take_seed = seed + SEED_STEP * t
                name = f"arm{a['n']:02d}_seed{t + 1}.mp4"
                prog = {"upscale": False, "pieces": []}
                take.update({"status": "rendering", "file": name, "started": round(time.time(), 2), "progress": prog})
                _write(mpath, man)

                def on_progress(ev, S=S, prog=prog):
                    """What the page's progress strip reads: each piece's state, its share of the work (the same
                    units as the plan's estimate) and how long its sampling steps took."""
                    now = round(time.time(), 2)
                    if ev.get("event") == "pieces":
                        px = (S["width"] // 32 * 32) * (S["height"] // 32 * 32) / BASE_PIXELS
                        up = bool(ev["upscale"])
                        up_px = S["upscale_mp"] * 1024 * 1024 / BASE_PIXELS
                        prog["upscale"] = up
                        prog["pieces"] = [
                            {"name": p["name"], "kind": p["kind"], "frames": p["frames"],
                             "u_lo": round(S["steps"] * px * p["render"] / BASE_FRAMES, 4),
                             "u_hi": round(S["upscale_steps"] * up_px * p["render"] / BASE_FRAMES, 4) if up else None,
                             "lo": "waiting", "hi": "waiting" if up else None} for p in ev["pieces"]]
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
                    tl, p_text, solo, notes, tl_pins = timeline_for(S, take_seed)
                    frames, _, take_plan = rolling_timeline.run_timeline(
                        model, clip_for(S), vae, audio_vae, tl, p_text, "", round(S["shot_seconds"] * rolling_core.FPS),
                        round(S["bridge_seconds"] * rolling_core.FPS), S["width"], S["height"], S["steps"],
                        S["sampler"], S["scheduler"], take_seed, S["ref_image_size"], pin_mode="mask",
                        audio=S["audio"], audio_2=S["audio_2"], ref_audio_2=ref_audio_2, sound=S["sound"],
                        upscale_pass=S["upscale"], upscale_megapixels=S["upscale_mp"],
                        upscale_steps=S["upscale_steps"], upscale_denoise=S["upscale_denoise"],
                        frame_labels=frame_labels, pictures=pictures, ref_video=ref_video, ref_audio=ref_audio,
                        solo=solo, extra_notes=notes, hold=HOLDS[S["hold"]],
                        piece_cache=False if a["control"] else None, stream_to=os.path.join(folder, name), report=rep,
                        keystone=S["keystone"], same_seed=S.get("same_seed", False), frame_pins=tl_pins,
                        source_video=source_video, source_mask=source_mask, source=S["source"],
                        control_video=control_video, lock=S["lock"],
                        model_kind=S["model_kind"], eta=S["eta"], s_noise=S["s_noise"], pin_hold=S["pin_hold"],
                        pin_hold_sound=S["pin_hold_sound"], upscaler=S["upscaler"], upscale_model=S.get("upscale_model"),
                        mods=rolling_refmods.rows(mod_groups, S["refmods"]) if mods is not None else None,
                        stack_pictures=S.get("refmod_pictures", "every 4th"), cond_tag=cond_tag(S),
                        progress=on_progress)
                    del frames
                    secs = time.time() - t0
                    try:  # a small copy for the page's grid; the page falls back to the full file without it
                        royale_proxy.make_proxy(os.path.join(folder, name))
                    except Exception as e:
                        print(f"{TAG} no proxy for {name}: {e}")
                    note = sides_note(model_cache.get("sides"))
                    if note and rep.get("used", {}).get("rendered"):
                        print(f"{TAG} {note}")
                        take_plan += "\n  note: " + note
                    used = rep.get("used", {})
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
        man["status"] = "done"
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
    report = plan + f"\n\npage: /h3royale?run={run_id} on this Comfy's address\nfolder: {folder}\ntook {_hms(man['finished'] - man['started'])}\n" + "\n".join(lines)
    return report, folder
