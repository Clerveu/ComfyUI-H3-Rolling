"""H3 Rolling Timeline: a long H3 video from an ordered list of pieces. The engine behind both the Timeline
node and the Royale node (rolling_royale.py calls run_timeline once per take).

A piece is a SHOT (rendered on its own from its references and its prompt) or a BRIDGE (a normal clip whose
two ends are held to the shots on each side: 5 frames of each, or 22, see `hold`). Shots come from the
references. Bridges come from two shots. Nothing is rendered from a bridge, so nothing is ever more than one
generation from a fresh render.

Every piece can have its own length, its own prompt (or a beat that goes into the shared prompt), its own
choice of the loaded media, its own seed, and pictures pinned to its frames. Anything a piece doesn't say
comes from the run's defaults.

In this file, in order: the timeline as data (parse_timeline; the storyboard box in storyboard.py writes one),
pins (plan_pins), frame labels, the piece cache and what a fingerprint holds, the five audio modes,
run_timeline itself, and place_frame (a picture of a place drawn by H3).
"""
import json
import math
import os
import re
import time

import numpy as np
import torch

from . import rolling_refmods
from .rolling_core import FPS, FrameSink, _lab, _mark, _stream_path, _T, align, video_latent_t

PIN = 5       # frames a bridge shares with the shot on each side (one 1-frame latent + one 4-frame latent)
MIN_LEN = 22  # shortest piece: 17 + 5


# ---------------------------------------------------------------- the timeline as data

def parse_timeline(timeline, prompt, beat, shot_frames, bridge_frames):
    """Timeline (dict, list of pieces, or JSON text of either) -> list of pieces with everything filled in:
    {"kind", "frames", "text", "media", "seed"}.

    {"defaults": {"shot_frames": 22, "bridge_frames": 124, "prompt": "...{beat}...", "beat": "...", "media": "all"},
     "pieces": [{"kind": "shot"}, {"kind": "bridge", "seconds": 4, "beat": "she walks to the couch"},
                {"kind": "shot", "prompt": "a whole prompt", "media": ["picture_1", "video"]}]}

    Per piece, all optional: pins (a shot only: pictures locked onto its frames, see plan_pins; a pin names a
    picture by its slot on the node, picture 3 = picture_3, where media and <Picture N> here count the pictures
    that are plugged in), pin (a bridge only: mask or keyframe), frames or seconds, beat (goes where {beat} is in the shared prompt) or prompt
    (a whole prompt of its own, may also use {beat}), media ("all" or a list of picture_N / video / audio),
    seed. The arguments are the run's defaults; a "defaults" block in the timeline overrides them.
    """
    if isinstance(timeline, str):
        try:
            timeline = json.loads(timeline)
        except ValueError as e:
            raise ValueError(f"the timeline isn't valid JSON: {e}")
    if isinstance(timeline, list):
        timeline = {"pieces": timeline}
    d = timeline.get("defaults") or {}
    prompt = d.get("prompt", prompt)
    beat = d.get("beat", beat)
    lens = {"shot": d.get("shot_frames", shot_frames), "bridge": d.get("bridge_frames", bridge_frames)}
    media = d.get("media", "all")
    raw = timeline.get("pieces") or []
    if not raw:
        raise ValueError("the timeline has no pieces")
    out, notes = [], []
    for i, p in enumerate(raw):
        kind = p.get("kind")
        if kind not in ("shot", "bridge"):
            raise ValueError(f"piece {i + 1}: kind must be \"shot\" or \"bridge\", got {kind!r}")
        want = "shot" if i % 2 == 0 else "bridge"
        if kind != want:
            raise ValueError(f"piece {i + 1} is a {kind} where a {want} belongs: pieces go shot, bridge, shot ... "
                             "and start and end on a shot")
        if "frames" in p:
            asked = int(p["frames"])
        elif "seconds" in p:
            asked = round(float(p["seconds"]) * FPS)
        else:
            asked = int(lens[kind])
        frames = align(max(asked, MIN_LEN))
        if frames != asked and ("frames" in p or "seconds" in p):  # only a length the piece itself asked for
            notes.append(f"piece {i + 1} ({kind}): {asked} frames -> {frames} (lengths are 17k+5, at least {MIN_LEN})")
        text = p.get("prompt", prompt)
        b = p.get("beat", beat)
        if "{beat}" in text:
            if not (b or "").strip():
                raise ValueError(f"piece {i + 1}: the prompt has {{beat}} in it and this piece has no beat")
            text = text.replace("{beat}", b.strip())
        if p.get("pin") not in (None, "mask", "keyframe"):
            raise ValueError(f"piece {i + 1}: pin must be \"mask\" or \"keyframe\", got {p.get('pin')!r}")
        out.append({"kind": kind, "frames": frames, "text": text.strip(), "media": p.get("media", media),
                    "seed": p.get("seed"), "pin": p.get("pin"), "final": bool(p.get("final")),
                    "hold_set": p.get("hold") if kind == "bridge" else None, "pins": p.get("pins")})
    if len(out) % 2 == 0:
        raise ValueError(f"{len(out)} pieces: they go shot, bridge, shot ... and must end on a shot, so the count is odd")
    return out, notes


def with_still(text, tag):
    """{still} is the tag of the frame taken from the first shot. Lines that mention it only exist once
    that frame exists: for the first shot itself (tag None) they are dropped."""
    if "{still}" not in text:
        return text
    if tag is None:
        return "\n".join(ln for ln in text.splitlines() if "{still}" not in ln)
    return text.replace("{still}", tag)


def pick_media(media, n_pics, has_video, has_audio, where):
    """A piece's media choice -> (indexes into the loaded pictures, use video, use audio)."""
    if media in (None, "all"):
        return list(range(n_pics)), has_video, has_audio
    if isinstance(media, str):
        media = [media]
    idx, vid, aud = [], False, False
    for m in media:
        m = str(m).strip().lower()
        mm = re.fullmatch(r"picture[_ ]?(\d+)", m)
        if mm:
            n = int(mm.group(1))
            if not 1 <= n <= n_pics:
                raise ValueError(f"{where}: media asks for picture_{n} and {n_pics} picture(s) are loaded")
            idx.append(n - 1)
        elif m == "video":
            if not has_video:
                raise ValueError(f"{where}: media asks for the video and none is loaded")
            vid = True
        elif m == "audio":
            if not has_audio:
                raise ValueError(f"{where}: media asks for the audio and none is loaded")
            aud = True
        else:
            raise ValueError(f"{where}: media entry {m!r} isn't picture_N, video or audio")
    return sorted(set(idx)), vid, aud


def renumber_pictures(text, idx, n_pics, where):
    """Prompts name pictures by their loaded number. H3 numbers them by position among the ones it is
    handed, so a piece that gets pictures 1 and 3 has to call the second one <Picture 2>."""
    if idx == list(range(n_pics)):
        return text
    pos = {old + 1: new + 1 for new, old in enumerate(idx)}

    def sub(m):
        n = int(m.group(1))
        if n > n_pics:
            return m.group(0)
        if n not in pos:
            raise ValueError(f"{where}: the prompt mentions <Picture {n}> and this piece's media leaves that picture out")
        return f"<Picture {pos[n]}>"

    return re.sub(r"<Picture (\d+)>", sub, text)


def set_holds(pieces, hold, pin_mode, lab):
    """Every bridge gets its own "hold", "drop" and "mode": the run's (hold, drop) and pin_mode, as lab.json
    overrides them, unless the bridge says otherwise. A bridge held as keyframe guides holds 5 and re-makes
    nothing. One place, so a plan made ahead of the render (the Royale's) reads them exactly as a take does.
    -> (hold, drop, pin_mode) for the run."""
    pin_mode = lab.get("pin_mode", pin_mode)
    hold, drop = int(lab.get("hold_frames", hold[0])), int(lab.get("drop_tail", hold[1]))
    if pin_mode != "mask":
        hold, drop = PIN, 0
    for i in range(1, len(pieces), 2):
        p = pieces[i]
        h, d = (hold, drop) if p["hold_set"] is None else (int(p["hold_set"][0]), int(p["hold_set"][1]))
        p["mode"] = p["pin"] or pin_mode
        if p["mode"] != "mask":
            h, d = PIN, 0
        if (h - 5) % 17 or h < 5 or d % 17 or d < 0:
            raise ValueError(f"bridge {(i + 1) // 2}: hold {h} / drop {d}: hold is 5, 22, 39 ... and drop is a multiple of 17")
        p["hold"], p["drop"] = h, d
    return hold, drop, pin_mode


def keystone_clash(pieces, keystone, runup):
    """With the keystone on and no run-up, frame 0 of every later shot is the keystone's: a pin there is refused.
    pieces: after plan_pins. A piece's place in the whole timeline is its "gi" (a solo run) or its index."""
    if not keystone or runup:
        return
    for i, p in enumerate(pieces):
        g = p.get("gi", i)
        if g % 2 == 0 and g > 0 and p["fpins"] and p["fpins"][0]["frame"] == 0:
            raise ValueError(f"shot {g // 2 + 1}: {p['fpins'][0]['words']} is where the keystone goes when there is no "
                             "run-up; turn one of them off")


def plan_pins(pieces, run_pins, loaded, hold=(PIN, 0)):
    """Pins: a picture locked onto one frame of a shot (H3's keyframe guide, Comfy's Add Guide node).

    pieces: from parse_timeline; a shot may carry its own "pins". run_pins: the run's own list, for a timeline
    that didn't come from the storyboard box (the box has already put the run's pins on its shots).
    loaded: the picture slot numbers (1-9) with a picture plugged in.
    hold: the run's (hold, drop) for bridges that don't set their own. A bridge with a drop draws the last
    `drop` frames of the shot before it itself, so a pin there would be rendered and never shown: refused.

    Sets p["fpins"] on every piece: [{"slot", "frame", "ref", "words"}] in frame order, "frame" counted in the
    shot as shown (0 = its first frame). Raises ValueError, before anything renders, for a picture that isn't
    plugged in, a frame outside the shot, and two pins on one frame. Returns one plan line per pinned shot."""
    from . import storyboard
    n_shots = (len(pieces) + 1) // 2
    extra = storyboard.pins_by_shot(run_pins, n_shots)
    lines = []
    for i, p in enumerate(pieces):
        p["fpins"] = []
        if i % 2:
            if p.get("pins"):
                raise ValueError(f"bridge {(i + 1) // 2}: a pin goes on a shot; a bridge is already held by its two shots")
            continue
        nm, ln, at = f"shot {i // 2 + 1}", p["frames"], {}
        nxt = pieces[i + 1] if i + 1 < len(pieces) else None
        drop = 0 if nxt is None else int(nxt["drop"]) if "drop" in nxt else int((nxt.get("hold_set") or hold)[1])
        try:
            own = [x for x in storyboard.read_pins(p.get("pins")) if x["on"]]
        except ValueError as e:
            raise ValueError(f"{nm}: {e}")
        prv = pieces[i - 1] if i else None
        for g in extra.get(i // 2, []) + own:
            slot, w = storyboard.pin_slot(g), g["where"]
            if slot not in loaded:
                raise ValueError(f"{nm}: {storyboard.pin_words(g)}: nothing is plugged into picture_{slot}")
            f = 0 if w == "first" else ln - 1 if w == "last" else w if w >= 0 else ln + w
            if not 0 <= f < ln:
                raise ValueError(f"{nm}: {storyboard.pin_words(g)}: the shot is {ln} frames, 0 to {ln - 1}")
            if f >= ln - drop:
                raise ValueError(f"{nm}: {storyboard.pin_words(g)}: the bridge after this shot draws its last {drop} "
                                 f"frames itself{' (hold 22)' if drop == 17 else ''}, so a pin there would never be "
                                 f"seen. Pin frame {ln - drop - 1} or earlier, or use hold 5 on that bridge")
            if f in at:
                raise ValueError(f"{nm}: picture {at[f]} and picture {slot} are both pinned at frame {f}"
                                 + (" (its first frame)" if f == 0 else " (its last frame)" if f == ln - 1 else "")
                                 + "; a frame holds one picture")
            at[f] = slot
            # a bridge held as keyframe guides is cross-faded onto its shots over the 5 frames they share, so a
            # pin in those frames is shown mixed with the bridge's own drawing of it
            mixed = ((prv is not None and prv.get("mode", "mask") != "mask" and f < PIN)
                     or (nxt is not None and nxt.get("mode", "mask") != "mask" and f >= ln - PIN))
            p["fpins"].append({"slot": slot, "frame": f, "ref": g["ref"],
                               "words": f"picture {slot} at " + ("the first frame" if f == 0 else f"the last frame ({f})"
                                                                 if f == ln - 1 else f"frame {f}")
                                        + (" (cross-faded with the keyframe bridge beside it)" if mixed else "")})
        p["fpins"].sort(key=lambda g: g["frame"])
        if not p.get("final") and any(not g["ref"] for g in p["fpins"]):
            # a pinned picture that isn't also a reference, and words that still name it: the same refusal the
            # render would give, here, before anything renders (the storyboard box checks its own pieces)
            pics, _, _ = pick_media(p["media"], len(loaded), True, True, nm)
            gone = {loaded.index(g["slot"]) for g in p["fpins"] if not g["ref"]}
            renumber_pictures(p["text"], [j for j in pics if j not in gone], len(loaded), nm)
        if p["fpins"]:
            lines.append(f"{nm} pins: " + ", ".join(g["words"] for g in p["fpins"]))
    return lines


def layout(pieces):
    """Start frame of every piece, and the total. A bridge starts hold + drop frames before its left shot
    ends (it holds `hold` frames and re-makes the shot's last `drop`) and ends `hold` frames into its right
    shot. Every bridge carries its own hold and drop."""
    starts, pos = [], 0
    for i, p in enumerate(pieces):
        if i % 2:  # a bridge, placed against the shot before it
            pos = starts[-1] + pieces[i - 1]["frames"] - p.get("hold", PIN) - p.get("drop", 0)
        elif i:    # a shot, placed against the bridge before it
            pos = starts[-1] + pieces[i - 1]["frames"] - pieces[i - 1].get("hold", PIN)
        starts.append(pos)
    return starts, starts[-1] + pieces[-1]["frames"]


def frame_label(n, pieces, starts):
    """(text, color) for the top-left label of global frame n. Shot frames win where pieces overlap."""
    for i in range(0, len(pieces), 2):
        s, ln = starts[i], pieces[i]["frames"]
        last = i == len(pieces) - 1
        h_in = pieces[i - 1].get("hold", PIN) if i else 0
        hold, drop = (0, 0) if last else (pieces[i + 1].get("hold", PIN), pieces[i + 1].get("drop", 0))
        if s <= n < s + ln - drop:  # its last `drop` frames are shown as the bridge's
            k, f = pieces[i].get("no", i // 2 + 1), n - s + 1
            if i and f <= h_in:
                return f"SHOT {k}  f {f}/{ln} = BRIDGE {k - 1} end pin", (255, 255, 0)
            if not last and f > ln - drop - hold:
                return f"SHOT {k}  f {f}/{ln} = BRIDGE {k} start pin", (255, 255, 0)
            return f"SHOT {k}  f {f}/{ln}", (255, 255, 255)
    for i in range(1, len(pieces), 2):
        s, ln = starts[i], pieces[i]["frames"]
        if s <= n < s + ln:
            return f"BRIDGE {pieces[i].get('no', (i + 1) // 2)}  f {n - s + 1}/{ln}  FREE", (255, 165, 0)
    return "", (255, 255, 255)


def _font(size):
    from PIL import ImageFont
    for name in ("consolab.ttf", "DejaVuSansMono-Bold.ttf", "cour.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


def draw_label(arr, n, pieces, starts):
    """Burn the piece/frame label (top-left) and the global frame + time (bottom-left) into one uint8 frame."""
    from PIL import Image, ImageDraw
    img = Image.fromarray(arr)
    d = ImageDraw.Draw(img)
    h = arr.shape[0]
    text, color = frame_label(n, pieces, starts)
    t = n / FPS
    rows = [(text, color, _font(max(10, h // 26)), 16),
            (f"frame {n}  {int(t // 60)}:{t % 60:05.2f}", (255, 255, 255), _font(max(9, h // 32)), None)]
    for txt, col, font, y in rows:
        if not txt:
            continue
        box = d.textbbox((0, 0), txt, font=font)
        tw, th = box[2] - box[0], box[3] - box[1]
        if y is None:
            y = h - th - 16 - 8
        d.rectangle([8, y - 8, 16 + tw + 8, y + th + 8], fill=(0, 0, 0))
        d.text((16 - box[0], y - box[1]), txt, font=font, fill=col)
    return np.asarray(img).copy()


# ---------------------------------------------------------------- the piece cache
# Every rendered piece is saved under a fingerprint of everything that went into it. A shot depends only
# on its own prompt, length, media, seed and the run's settings; a bridge on those plus its two shots. So
# changing one shot re-renders that shot and the two bridges touching it, and nothing else.
#
# What is in a piece's fingerprint (run_timeline, `common` and `fingerprint`):
#   every piece     the model as patched (weights, LoRA patches, options: both shifts live there), the text encoder,
#                   the video VAE and the audio VAE (each by its weights, so it is the same for both nodes and
#                   needs no file name), width, height, ref_image_size, the sampler, the sigmas
#   its own         kind, words as sent, frames rendered (run-up included), seed, its pictures, the reference video
#                   and where its stretch starts, the reference sound, the still's source render
#   when used       RefMods and their strengths; cond_tag (what the caller knows that the objects don't show: the
#                   RefMod picture count, a trimmed LoRA's sound share); audio copy / source and the sound's
#                   stretch; pins (frame and picture)
#   a bridge        how it holds (mask / keyframe, hold, drop), both neighbours' fingerprints, the next shot's run-up
#   a later shot    the keystone's source, when the keystone is on
#   second stage    the first stage's fingerprint, the upscaler model, size and sigmas, its seed, and the
#                   neighbours' (or the keystone's) second-stage fingerprints
# A place picture (place_frame) is named the same way: every "every piece" entry, plus its words, frames, seed,
# pictures, RefMods and cond_tag.

CACHE_VERSION = 2  # 2: the text encoder and the VAEs joined `common`. Pieces named under 1 are never found again;
# nothing here deletes them (they leave as the cache fills). Emptying the folder is a step of moving to v2.


def _fp(*parts):
    import hashlib
    return hashlib.sha1(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()


def _tensor_id(t):
    import hashlib
    h = hashlib.sha1(str(tuple(t.shape)).encode())
    h.update(t.detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()


def _feed(h, obj, depth=0):
    """Hash what identifies an object across restarts: values and the heads of tensors, type names for the rest."""
    if depth > 6:
        return
    if isinstance(obj, torch.Tensor):
        h.update(str(tuple(obj.shape)).encode())
        h.update(obj.detach().flatten()[:16].float().cpu().numpy().tobytes())
    elif isinstance(obj, (str, int, float, bool)) or obj is None:
        h.update(repr(obj).encode())
    elif isinstance(obj, dict):
        for k in sorted(obj, key=str):
            h.update(str(k).encode())
            _feed(h, obj[k], depth + 1)
    elif isinstance(obj, (list, tuple)):
        for x in obj:
            _feed(h, x, depth + 1)
    elif callable(obj):
        h.update(getattr(obj, "__qualname__", type(obj).__name__).encode())
    else:
        h.update(type(obj).__name__.encode())
        for attr in ("weights", "strength"):
            if hasattr(obj, attr):
                _feed(h, getattr(obj, attr), depth + 1)


def model_id(model):
    """A fingerprint of the model as patched: base weights (sampled), LoRA patches, and its options."""
    import hashlib
    h = hashlib.sha1(type(model.model).__name__.encode())
    sd = model.model.diffusion_model.state_dict()
    keys = sorted(sd)
    h.update(str(len(keys)).encode())
    for k in keys[::max(1, len(keys) // 12)]:
        h.update(k.encode())
        _feed(h, sd[k])
    patches = getattr(model, "patches", {}) or {}
    pk = sorted(patches, key=str)
    h.update(str(len(pk)).encode())
    for k in pk[::max(1, len(pk) // 12)]:
        h.update(str(k).encode())
        _feed(h, patches[k])
    # model_options carries more than it looks: Comfy's ModelSamplingMiniMaxH3 writes both shifts into
    # transformer_options, which is how a video or audio shift reaches every piece's and place's fingerprint
    _feed(h, getattr(model, "model_options", {}))
    _feed(h, sorted(str(k) for k in (getattr(model, "object_patches", {}) or {})))
    return h.hexdigest()


def sampler_id(sampler, sampler_name):
    import hashlib
    if sampler is None:
        return sampler_name
    h = hashlib.sha1()
    _feed(h, [getattr(sampler, "sampler_function", None), getattr(sampler, "extra_options", None),
              getattr(sampler, "inpaint_options", None)])
    return h.hexdigest()


def weights_id(obj):
    """A fingerprint of a text encoder or a VAE: every tensor in it by name and shape (every one, so an edit to
    some layers only, an abliterated encoder say, still shows), any patches on it, and the options that change
    what it does without changing a weight.

    What is read of a tensor has to be the same before and after Comfy has used the object: a freshly loaded H3
    video VAE holds some of its weights as fp32 and casts them to fp16 on first use, so their values read
    differently an hour later. A cast never changes a packed tensor or the sign of a float, so: integer and 8-bit
    float tensors (a quantized model's bulk) by their first bytes, 16-bit and wider float tensors by the signs of
    their first 256 values.
    Two float files that differ in size only, with no sign changed anywhere in those, would be taken for the
    same; a fine-tune or an edit moves signs all over."""
    import hashlib
    net = getattr(obj, "cond_stage_model", None)
    if net is None:
        net = getattr(obj, "first_stage_model", None)
    if net is None or not hasattr(net, "state_dict"):
        raise ValueError(f"no weights found on a {type(obj).__name__}")
    h = hashlib.sha1(type(net).__name__.encode())
    sd = net.state_dict()
    h.update(str(len(sd)).encode())
    for k in sorted(sd):
        t = sd[k].detach()
        h.update(k.encode())
        h.update(str(tuple(t.shape)).encode())
        if t.dtype in (torch.float16, torch.bfloat16, torch.float32, torch.float64):
            h.update(torch.signbit(t.flatten()[:256]).cpu().numpy().tobytes())
        else:  # integers, and the 8-bit float formats quantized files are packed in: nothing casts these
            h.update(t.flatten()[:64].contiguous().view(torch.uint8).cpu().numpy().tobytes())
    patcher = getattr(obj, "patcher", None)
    patches = getattr(patcher, "patches", {}) or {}
    h.update(str(len(patches)).encode())
    for k in sorted(patches, key=str):
        h.update(str(k).encode())
        _feed(h, patches[k])
    _feed(h, getattr(patcher, "model_options", None))
    _feed(h, sorted(str(k) for k in (getattr(patcher, "object_patches", {}) or {})))
    # a text encoder's layer choice and tokenizer options; an H3 video VAE's still-frame slice (file metadata)
    _feed(h, [getattr(obj, "layer_idx", None), getattr(obj, "tokenizer_options", None), getattr(net, "still_frame", None)])
    return h.hexdigest()


def _cache_dir():
    d = os.path.join(os.path.dirname(__file__), "piece_cache")
    os.makedirs(d, exist_ok=True)
    return d


def cache_has(fp):
    return fp is not None and os.path.exists(os.path.join(_cache_dir(), fp + ".pt"))


def cache_get(fp):
    p = os.path.join(_cache_dir(), fp + ".pt")
    try:
        d = torch.load(p, map_location="cpu", weights_only=True)
    except Exception:
        return None
    os.utime(p)  # newest-used survives pruning
    return d["v"], d["a"]


def cache_put(fp, v, a, budget=8 * 2**30):
    d = _cache_dir()
    tmp = os.path.join(d, fp + ".tmp")
    torch.save({"v": v.detach().cpu(), "a": a.detach().cpu()}, tmp)
    os.replace(tmp, os.path.join(d, fp + ".pt"))
    files = sorted((os.path.join(d, f) for f in os.listdir(d) if f.endswith(".pt")), key=os.path.getmtime)
    total = sum(os.path.getsize(f) for f in files)
    while files and total > budget:
        f = files.pop(0)
        total -= os.path.getsize(f)
        os.remove(f)


# ---------------------------------------------------------------- sound
# One setting, `audio`, says what a take's sound is and what the sound wired into ref_audio is for:
#   generate    H3 makes the sound. A wired sound isn't used.
#   silent      the same pieces as generate, with no sound in the file. Nothing renders again.
#   reference   the wired sound is a voice to imitate (<Audio 1> in the prompt); it isn't copied.
#   source      the wired sound is the reference video's own soundtrack: each piece gets the stretch that goes with
#               its stretch of the video, paired with it.
#   copy        the wired sound is the take's sound. Each piece gets its stretch of it (the sound starts at the
#               video's first frame), VAE-encoded into its audio latent and locked, so the sampler keeps it and
#               draws the picture to fit. This is Seed Hunter's "<Audio 1> is Forced" group, through the same two
#               core nodes. The stretch is also the piece's <Audio 1> reference unless its media leaves audio out.
#               Where the sound has run out, H3 makes the rest.

AUDIO_MODES = ("generate", "silent", "reference", "source", "copy")
SOUND_MIN = 0.25  # seconds: a shorter leftover of the sound isn't worth encoding and is treated as its end


def read_audio(value):
    v = "generate" if value is None else str(value).strip().lower()
    if v not in AUDIO_MODES:
        raise ValueError(f"audio is one of {' | '.join(AUDIO_MODES)}, not \"{value}\"")
    return v


def audio_setting(audio, soundtrack, has_sound):
    """The node's setting. `audio` (a job / API input) wins. Until the node has its own box for it, the old
    soundtrack box stands in: silent is silent, and generated means reference when a sound is wired."""
    if audio not in (None, ""):
        return read_audio(audio)
    if str(soundtrack).lower() == "silent":
        return "silent"
    return "reference" if has_sound else "generate"


def check_audio(mode, has_sound, has_video):
    if mode in ("reference", "source", "copy") and not has_sound:
        raise ValueError(f"audio = {mode} needs a sound wired into ref_audio")
    if mode == "source" and not has_video:
        raise ValueError("audio = source is the reference video's own soundtrack, and no ref_video is wired")


def sound_ref(mode, has_sound):
    """Is the wired sound handed to the pieces as a reference of its own?"""
    return bool(has_sound) and mode in ("reference", "copy")


def sound_tagged(mode, has_sound, has_video):
    """Does the wired sound take <Audio 1> in the prompt? As a reference of its own it does, and so does a
    reference video's soundtrack: Comfy gives it an <Audio> label of its own, ahead of the video's. RefMod
    voices are numbered after it."""
    return sound_ref(mode, has_sound) or (mode == "source" and bool(has_sound) and bool(has_video))


def sound_slice(sound, f0, n, loop_frames=None):
    """The sound from video frame f0, n frames long, as an AUDIO dict. loop_frames: the sound is read as exactly
    that long and looping, the way the reference video it belongs to is. Without it the sound simply ends:
    a stretch that starts after the end (or with under SOUND_MIN of it left) is None, one that runs past the end
    comes back shorter."""
    wf, sr = sound["waveform"][:1], sound["sample_rate"]  # one sound, as Comfy's own reference encode takes it
    s0, s1 = round(f0 / FPS * sr), round((f0 + n) / FPS * sr)
    if loop_frames:
        L = round(loop_frames / FPS * sr)
        wf = wf[..., :L]
        if wf.shape[-1] < L:
            wf = torch.nn.functional.pad(wf, (0, L - wf.shape[-1]))
        return {"waveform": wf[..., torch.arange(s0, s1) % L].clone(), "sample_rate": sr}
    if wf.shape[-1] - s0 < SOUND_MIN * sr:
        return None
    return {"waveform": wf[..., s0:s1].clone(), "sample_rate": sr}


# ---------------------------------------------------------------- the run

def run_timeline(model, clip, vae, audio_vae, timeline, prompt, beat, shot_frames, bridge_frames, width, height,
                 steps, sampler_name, scheduler, seed, ref_image_size, pin_mode="mask", audio="generate",
                 upscale_pass=False, upscale_megapixels=1.5, upscale_steps=2, upscale_denoise=0.4,
                 frame_labels=False, pictures=(), ref_video=None, ref_audio=None, sampler=None, sigmas=None,
                 solo=None, extra_notes=(), hold=(PIN, 0), piece_cache=None, stream_to=None, report=None,
                 keystone=False, mods=None, stack_pictures="every 4th", cond_tag=None, progress=None,
                 same_seed=False, frame_pins=None):
    # audio: generate | silent | reference | source | copy. What ref_audio is for; see "sound" above.
    # frame_pins: the run's pins (storyboard.read_pins has the form), for a timeline handed over as data. A
    # timeline the storyboard box built already carries them on its shots, and gets None here. See plan_pins.
    # same_seed: every piece that has no seed of its own renders on the run's seed (no counting up per piece).
    # progress: a function handed a dict as the take moves along: once {"event": "pieces", "pieces": [...],
    # "upscale": bool} before anything renders, then {"piece": i, "stage": "lo" | "hi", "state": "rendering" |
    # "done" | "cached", "seconds": the sampling steps alone} per piece. If it raises, a line is printed and the
    # render goes on.
    # stack_pictures: how many pictures of a RefMod made from several the text encoder is shown ("every 4th" is
    # the pack's own default, "all" is every one). The model itself always gets all of them.
    # cond_tag: anything else that makes a piece a different piece and that the objects handed in don't show
    # (stack_pictures other than the default, how much of a LoRA reaches the sound). It goes into every piece's
    # cache fingerprint. The text encoder and the VAEs need no tag: their weights are fingerprinted here.
    # mods: a RefMod bundle (rolling_refmods). None = Comfy's own Reference to Video encodes every piece, as
    # always. A bundle, even an empty one, = the Fantastic pack's RefMod Text Encode does, so an arm with its
    # RefMods switched off is encoded the same way as the arms it is compared with.
    # keystone: shot 1's first frame is written into frame 0 of every later shot and locked (roycho87's Geiru
    # Keystone, here on fresh shots). That frame sits in the shot's run-up, so it is never shown. It gives a
    # shot rendered on its own the place and framing of shot 1 without another reference picture.
    # piece_cache: None = lab.json's setting (on), False = render everything fresh and save nothing.
    # stream_to: write the finished video straight to this mp4 (the node then returns the small proxy).
    # report: a dict that is filled with what was made (frames, size, file, pieces, what came from the cache).
    import sys

    import comfy.model_management
    import comfy.nested_tensor
    import comfy.sample
    import comfy.samplers
    import comfy.utils
    import folder_paths
    import latent_preview
    import node_helpers
    import nodes
    from comfy.ldm.minimax.model import FRAME_RESCALE
    from comfy_extras.nodes_audio import VAEEncodeAudio, vae_decode_audio
    from comfy_extras.nodes_custom_sampler import Guider_Basic
    from comfy_extras.nodes_minimax_h3 import MiniMaxH3ReferenceToVideo

    NT = comfy.nested_tensor.NestedTensor
    tag = "[H3 Rolling Timeline]"
    lab = _lab()
    audio = read_audio(audio)
    check_audio(audio, ref_audio is not None, ref_video is not None)
    as_ref = sound_ref(audio, ref_audio is not None)
    pin_mode = lab.get("pin_mode", pin_mode)
    keystone = bool(lab.get("keystone", keystone))
    pieces, notes = parse_timeline(timeline, prompt, beat, shot_frames, bridge_frames)
    notes = list(extra_notes) + notes
    if ref_audio is not None and audio in ("generate", "silent"):
        notes.append(f"audio = {audio}: the sound wired into ref_audio isn't used")
    slot_at = [n + 1 for n, x in enumerate(pictures) if x is not None]  # loaded picture k is slot slot_at[k]
    P = len(pieces)
    N = (P + 1) // 2
    hold, drop, pin_mode = set_holds(pieces, hold, pin_mode, lab)
    pin_lines = plan_pins(pieces, frame_pins, slot_at)
    for i, p in enumerate(pieces):
        if i % 2:
            need, why = 2 * p["hold"] + p["drop"] + 5, f"holds {p['hold']} frames at each end" + (
                f" and re-makes {p['drop']}" if p["drop"] else "")
        else:
            h_in = pieces[i - 1]["hold"] if i else 0
            h_out, d_out = (pieces[i + 1]["hold"], pieces[i + 1]["drop"]) if i < P - 1 else (0, 0)
            need, why = h_in + h_out + d_out, "gives its bridges " + " + ".join(str(x) for x in (h_in, h_out, d_out) if x) + " frames"
        if p["frames"] < need:
            nm = f"shot {i // 2 + 1}" if i % 2 == 0 else f"bridge {(i + 1) // 2}"
            raise ValueError(f"{nm} is {p['frames']} frames ({p['frames'] / FPS:.1f}s) and {why}: it needs at least "
                             f"{align(need)} frames ({align(need) / FPS:.1f}s). Make it longer, or use hold 5 on that bridge.")
    starts, F = layout(pieces)
    w, h = max(32, int(width) // 32 * 32), max(32, int(height) // 32 * 32)
    na = round(PIN * FRAME_RESCALE)
    _T[0] = 0.0
    _mark("start")

    # Run-up. H3 doesn't always start a clip in motion: the first few frames of a shot can hesitate (a held
    # frame at 0->1, sometimes again at 5->6), which nobody sees at the head of a standalone clip but which
    # is exactly what a bridge is asked to arrive on. With a run-up, each shot after the first renders that
    # many extra frames at its start, the bridge arrives on the frames right after them (the shot in full
    # motion, same as the frames a bridge leaves from), and the run-up is never shown.
    # A piece's "frames" stays the length that is shown; "render" is what H3 makes.
    runup = int(lab.get("runup", 17))
    if runup % 17:
        raise ValueError(f"runup {runup}: it has to be a multiple of 17 frames (H3's block size) so the pins line up")
    for i, p in enumerate(pieces):
        p["lead"] = runup if (i % 2 == 0 and i > 0) else 0
        p["gi"] = i  # its place in the whole timeline: seeds and names go by this even in a solo run
        p["no"] = i // 2 + 1 if i % 2 == 0 else (i + 1) // 2
        p["name"] = f"shot {p['no']}" if i % 2 == 0 else f"bridge {p['no']}"
        p["render"] = p["frames"] + p["lead"]
        # The reference video is read as a source as long as the whole timeline, looping if it is shorter:
        # each piece gets the frames that fall where it sits (its run-up included). A looping motion
        # reference (a run cycle) then drives every piece at one pace and in step with its neighbours.
        p["vstart"] = (starts[i] - p["lead"]) % ref_video.shape[0] if ref_video is not None else 0
        # copy: the sound runs along the timeline from its first frame, so a piece's stretch starts where its
        # render does (a later shot's run-up included) and joins line up with the neighbours' stretches
        p["astart"] = starts[i] - p["lead"]
        p["snd"] = sound_slice(ref_audio, p["astart"], p["render"]) if audio == "copy" else None

    def name(i):
        return pieces[i]["name"]

    def pin_of(i):
        """How the bridge at (or just before) piece i holds its ends.
        mask: both ends are the shots' real latents, written in and locked (exact frames, plain cuts).
        keyframe: both ends as guide clips only; the bridge draws its own copy and the joins are crossfades."""
        j = i if i % 2 else i - 1
        return (pieces[j]["pin"] if j > 0 and pieces[j]["pin"] else pin_mode)

    pics = [p for p in pictures if p is not None]
    for i, p in enumerate(pieces):
        p["pics"], p["video"], p["audio"] = pick_media(p["media"], len(pics), ref_video is not None,
                                                       ref_audio is not None, name(i))
        # a media list may name the audio whatever the mode is; it is a reference only when the mode makes it one
        p["audio"] = p["audio"] and as_ref
        if audio == "copy" and p["snd"] is None:
            p["audio"] = False  # the sound has run out before this piece: nothing to hold, nothing to refer to
        for g in p["fpins"]:
            g["pic"] = slot_at.index(g["slot"])
            if not g["ref"] and not p["final"] and g["pic"] in p["pics"]:  # pinned, and not also a reference
                p["pics"].remove(g["pic"])
        if not p["final"]:  # the storyboard box has already numbered its pieces' pictures
            p["text"] = renumber_pictures(p["text"], p["pics"], len(pics), name(i))
        p["still"] = i > 0 and "{still}" in p["text"]
        if len(p["pics"]) + p["still"] > 9:
            raise ValueError(f"{name(i)}: H3 takes 9 pictures and this piece has {len(p['pics'])} plus the still")

    # Solo: only one piece of the timeline is rendered (a bridge brings its two shots). The piece keeps its
    # place in the whole timeline (seed, run-up, slice of the reference video), so what it renders is exactly
    # what the full run would, and the full run then finds it in the piece cache.
    solo_line = ""
    if solo is not None and 0 <= solo < P:
        a, b = (solo, solo) if solo % 2 == 0 else (solo - 1, solo + 1)
        solo_line = f"solo: only {name(solo)} of the {P} pieces" + (" (with its two shots)" if solo % 2 else "")
        if any(p["still"] for p in pieces[a:b + 1]):
            solo_line += "; {still} isn't available in a solo run and was left out"
        pieces = pieces[a:b + 1]
        for p in pieces:
            p["still"] = False
        P = len(pieces)
        N = (P + 1) // 2
        starts, F = layout(pieces)
        # the plan lists the pins of the pieces this run makes, not of the whole storyboard
        pin_lines = [f"{p['name']} pins: " + ", ".join(g["words"] for g in p["fpins"]) for p in pieces if p["fpins"]]
    use_still = any(p["still"] for p in pieces)
    refmod_encoder = rolling_refmods.encoder() if mods is not None else None
    if mods:
        notes.append("RefMods, with all the media: " + "; ".join(
            rolling_refmods.tags(mods, len(pics), ref_video is not None,
                                 sound_tagged(audio, ref_audio is not None, ref_video is not None))))
    if keystone and pieces[0]["gi"] != 0:
        keystone = False
        solo_line += "; the keystone needs shot 1 and was left out of this solo run"
    keystone_clash(pieces, keystone, runup)
    if keystone and P > 1 and not runup:
        notes.append("keystone with no run-up: every later shot opens on shot 1's first frame, in view")

    upscaler, up_model = None, None
    if upscale_pass:
        upscaler = nodes.NODE_CLASS_MAPPINGS.get("MinimaxH3LatentUpscaler3D")
        if upscaler is None:
            raise ValueError("upscale_pass needs the Minimax H3 Latent Upscaler node pack")
        names = [m for m in sys.modules[upscaler.__module__].scan_models() if not m.startswith("(")]
        if not names:
            raise ValueError("no latent upscaler models found")
        up_model = next((m for m in names if "3d" in m.lower()), names[0])

    def ts(f):
        return f"{f / FPS:.2f}s"

    rows = []
    for i, p in enumerate(pieces):
        s, ln = starts[i], p["frames"]
        row = f"  {name(i)}: frames {s}-{s + ln - 1} ({ts(s)}, {ln} frames)"
        if i % 2:
            row += f", free {s + p['hold']}-{s + ln - p['hold'] - 1}"
            if (p["hold"], p["drop"]) != (hold, drop):
                row += f" | holds {p['hold']}" + (f", re-makes the last {p['drop']} of the shot before" if p["drop"] else "")
            if pin_of(i) != pin_mode:
                row += " | holds its shots " + ("as keyframe guides" if pin_of(i) != "mask" else "as their own frames")
        if p["media"] not in (None, "all"):
            got = [f"picture_{j + 1}" for j in p["pics"]] + ["video"] * p["video"] + ["audio"] * p["audio"]
            row += f" | media: {', '.join(got) or 'none'}"
        if audio == "copy" and (p["snd"] is None or p["snd"]["waveform"].shape[-1] < round(p["render"] / FPS * ref_audio["sample_rate"]) - 1):
            row += " | the sound " + ("has ended: H3 makes this piece's, and it has no <Audio 1>" if p["snd"] is None else
                                      f"ends {p['snd']['waveform'].shape[-1] / ref_audio['sample_rate']:.2f}s into this piece: H3 makes the rest")
        if p["seed"] is not None:
            row += f" | seed {p['seed']}"
        rows.append(row)
    shot_lens = sorted({p["frames"] for p in pieces[0::2]})
    bridge_lens = sorted({p["frames"] for p in pieces[1::2]})
    plan = (f"{N} shot(s) of {'/'.join(map(str, shot_lens))} frames"
            + (f" + {N - 1} bridge(s) of {'/'.join(map(str, bridge_lens))} frames" if N > 1 else "")
            + f" at {w}x{h} -> {F} frames ({F / FPS:.2f}s)"
            # how a bridge grips its two shots. Not called pins: a pin is a picture locked onto a frame (plan_pins)
            + (f" | each bridge holds {hold} frames of the shot on each side"
               + ("" if pin_mode == "mask" else ", as keyframe guides") if N > 1 else "")
            + (f" | each bridge re-makes the last {drop} frames of the shot before it" if drop else "")
            + (f" | run-up: every shot after the first renders {runup} extra frames at its start that aren't shown"
               if runup else "")
            + (" | a frame of shot 1 is an extra picture for every later piece whose prompt says {still}"
               if use_still else "")
            + (" | keystone: shot 1's first frame is locked into frame 0 of every later shot" if keystone and P > 1 else "")
            + (f" | same seed: every piece renders on seed {seed}" if same_seed and P > 1 else "")
            + {"generate": "", "silent": " | audio silent: the pieces are the ones generate makes, and the file has no sound",
               "reference": " | audio reference: the wired sound is <Audio 1>, a voice to imitate",
               "source": " | audio source: each piece gets the reference video's own sound for its stretch of the video, as <Audio 1>",
               "copy": " | audio copy: the wired sound is held from the first frame and the picture is drawn to fit it"}[audio]
            + (f" | upscale to {upscale_megapixels} MP with {up_model}, {upscale_steps} steps @ {upscale_denoise}"
               if upscaler else "") + "\n" + "\n".join(([f"  {solo_line}"] if solo_line else []) + rows
                                                       + ["  " + x for x in pin_lines] + ["  note: " + n for n in notes]))
    print(f"{tag} {plan}")

    model_sampling = model.get_model_object("model_sampling")
    if sigmas is None:
        sigmas = comfy.samplers.calculate_sigmas(model_sampling, scheduler, steps).cpu()
    if sampler is None:
        sampler = comfy.samplers.sampler_object(sampler_name)
    up_sigmas = None
    if upscaler:
        total = max(upscale_steps, int(upscale_steps / max(upscale_denoise, 1e-3)))
        up_sigmas = comfy.samplers.calculate_sigmas(model_sampling, "linear_quadratic", total).cpu()[-(upscale_steps + 1):]

    # ---- fingerprints (see "the piece cache" above)
    use_cache = bool(lab.get("piece_cache", True)) if piece_cache is None else bool(piece_cache)
    common = None
    if use_cache:
        try:
            common = [CACHE_VERSION, model_id(model), weights_id(clip), weights_id(vae), weights_id(audio_vae),
                      w, h, ref_image_size, sampler_id(sampler, sampler_name), [round(float(x), 6) for x in sigmas]]
            pic_ids = [_tensor_id(p) for p in pics]
            vid_id = _tensor_id(ref_video) if ref_video is not None else None
            aud_id = ([_tensor_id(ref_audio["waveform"]), ref_audio["sample_rate"]] if ref_audio is not None else None)
            up_parts = ([upscale_megapixels, up_model, [round(float(x), 6) for x in up_sigmas]] if upscaler else None)
            mod_ids = ([[_tensor_id(m.latent), m.kind, round(float(x), 4)] for m, x in mods] if mods is not None else None)
        except Exception as e:
            print(f"{tag} piece cache off for this run: couldn't fingerprint the inputs ({e})")
            use_cache = False
            plan += f"\n  note: the piece cache is off for this take: the inputs couldn't be fingerprinted ({e})"

    def seeds(i):
        own, g = pieces[i]["seed"], pieces[i]["gi"]
        if own is not None:
            s = int(own)  # own seed: same prompt + same seed = the same clip
        elif same_seed:
            s = seed
        elif i % 2 == 0:
            s = seed + g // 2
        else:
            s = seed + 50000 + (g - 1) // 2
        return s, s + 100000

    def resolved(p, with_the_still):
        """The words and the number of pictures this piece is actually handed."""
        n = len(p["pics"])
        if p["still"] and with_the_still:
            return with_still(p["text"], f"<Picture {n + 1}>"), n + 1
        return with_still(p["text"], None), n

    fps = {}

    def fingerprint(i, still_from=None):
        """(lo, hi) fingerprints of piece i. still_from = the fingerprint of the render the still was cut from."""
        if not use_cache:
            fps[i] = (None, None)
            return
        p = pieces[i]
        text, _ = resolved(p, still_from is not None)
        s_lo, s_hi = seeds(i)
        lo = [p["kind"], common, text, p["render"], s_lo, [pic_ids[j] for j in p["pics"]],
              [vid_id, p["vstart"]] if p["video"] else None, aud_id if p["audio"] else None,
              still_from if p["still"] else None]
        if mod_ids is not None:
            lo += ["refmods", mod_ids]
        if cond_tag:
            lo += ["cond", cond_tag]
        if audio == "copy" and p["snd"] is not None:  # the sound itself and which stretch of it this piece holds
            lo += ["copy", aud_id, p["astart"], "whole latents"]
        elif audio == "source" and p["video"]:  # the stretch is the video's, already above
            lo += ["source", aud_id]
        if p["fpins"]:  # which frame of the render, and the picture itself; the size is in `common`
            lo += ["pins", [[p["lead"] + g["frame"], pic_ids[g["pic"]]] for g in p["fpins"]]]
        if i % 2:
            lo += [pin_of(i), fps[i - 1][0], fps[i + 1][0]] + ([pieces[i + 1]["lead"]] if pieces[i + 1]["lead"] else [])
            if (p["hold"], p["drop"]) != (PIN, 0):
                lo += ["hold", p["hold"], p["drop"]]
        elif keystone and i > 0:
            lo += ["keystone", fps[0][0]]
        lo = _fp(*lo)
        hi = None
        if upscaler:
            hi = [lo, up_parts, s_hi]
            if i % 2:
                hi += [fps[i - 1][1], fps[i + 1][1]]
            elif keystone and i > 0:
                hi += [fps[0][1]]
            hi = _fp(*hi)
        fps[i] = (lo, hi)

    def cached(i):
        lo, hi = fps[i]
        return cache_has(lo) and (not upscaler or cache_has(hi))

    used = {"rendered": [], "upscaled": [], "cached": []}
    timing = {"secs": None}

    def tell(**ev):
        if progress is None:
            return
        try:
            progress(ev)
        except Exception as e:
            print(f"{tag} progress report failed ({type(e).__name__}: {e}); the render goes on")

    def encode(p, still):
        images = [pics[j] for j in p["pics"]]
        still_tag = None
        if p["still"] and still is not None:
            images = images + [still]
            still_tag = f"<Picture {len(images)}>"
        video = (ref_video[[(p["vstart"] + t) % ref_video.shape[0] for t in range(p["render"])]] if p["video"] else None)
        voice = (p["snd"] if audio == "copy" else ref_audio) if p["audio"] else None
        track = (sound_slice(ref_audio, p["vstart"], p["render"], ref_video.shape[0])
                 if audio == "source" and video is not None else None)
        if refmod_encoder is not None:
            cond, ref_map, latent = refmod_encoder.encode(
                clip, with_still(p["text"], still_tag), width=w, height=h, length=p["render"],
                ref_image_size=ref_image_size, mods=list(mods), vae=vae, audio_vae=audio_vae,
                stack_pictures="all" if stack_pictures == "all" else "every 4th",
                references={"pictures": images, "videos": [video] if video is not None else [],
                            "video_audios": [track] if track is not None else [],
                            "audios": [voice] if voice is not None else []})
            if not p.get("map_shown"):
                p["map_shown"] = True
                print(f"{tag} {p['name']} reads its references as: " + " | ".join(ref_map.splitlines()))
            return cond, latent
        out = MiniMaxH3ReferenceToVideo.execute(
            clip=clip, prompt=with_still(p["text"], still_tag), width=w, height=h, length=p["render"],
            ref_image_size=ref_image_size, vae=vae, audio_vae=audio_vae,
            ref_images={f"ref_image_{j + 1}": im for j, im in enumerate(images)} or None,
            ref_videos={"ref_video_1": video} if video is not None else None,
            ref_video_audios={"ref_video_audio_1": track} if track is not None else None,
            ref_audios={"ref_audio_1": voice} if voice is not None else None)
        return out.args

    def sample(cond, latent_samples, sig, noise_seed, mask=None):
        guider = Guider_Basic(model)
        guider.set_conds(cond)
        noise = comfy.sample.prepare_noise(latent_samples, noise_seed)
        show = latent_preview.prepare_callback(model, sig.shape[-1] - 1, {})
        ticks = []

        def callback(*a, **k):
            ticks.append(time.perf_counter())
            return show(*a, **k)

        result = guider.sample(noise, latent_samples, sampler, sig, denoise_mask=mask, callback=callback,
                               disable_pbar=not comfy.utils.PROGRESS_BAR_ENABLED, seed=noise_seed)
        # the steps alone: first step's end to the last one's, plus one step's worth for the first. Loading the
        # model onto the card happens before the first step ends, so it isn't in this number.
        timing["secs"] = (ticks[-1] - ticks[0]) * len(ticks) / (len(ticks) - 1) if len(ticks) > 1 else None
        return result.to(comfy.model_management.intermediate_device())

    def guided(i, cond, samples):
        """The shot's pins: each picture goes onto its frame as a keyframe guide, through Comfy's own Add Guide
        node, in frame order. The guide is made at the size of the latent it is for, so the upscale pass gets
        its own. Frames are counted in the render, which for a later shot starts with its run-up."""
        p = pieces[i]
        if p["fpins"]:
            from comfy_extras.nodes_minimax_h3 import MiniMaxH3AddGuide
        for g in p["fpins"]:
            cond = MiniMaxH3AddGuide.execute(positive=cond, latent={"samples": samples}, vae=vae,
                                             frame_idx=p["lead"] + g["frame"], image=pics[g["pic"]][:1]).args[0]
        return cond

    def sounded(i, samples, mask=None):
        """audio = copy: the piece's stretch of the sound, VAE-encoded, replaces the audio stream of its starting
        latent and is masked 0, so the sampler keeps it. Comfy's own VAE Encode Audio and Concat AV Latent do the
        work (Seed Hunter's forced-audio group); Concat trims a stretch that is too long and leaves the tail of a
        short one free for H3 to fill. Whatever mask the picture already has (a bridge's held frames, the
        keystone) is kept. On a bridge the stretch takes the place of the neighbours' held sound as far as it
        reaches (it is the same sound); past its end the bridge keeps what it was already holding of its
        neighbours. Done again for the upscale pass, which would otherwise re-make the sound."""
        p = pieces[i]
        if audio != "copy" or p["snd"] is None:
            return samples, mask
        if "snd_lat" not in p:
            # Comfy's VAE encode crops whatever isn't a whole number of latents (800 samples at 32 kHz) off BOTH
            # ends of what it is given, so a stretch of an odd length would lose up to 12 ms from its front and
            # play that much early (measured: a 56-frame shot, 4.2 ms). So the stretch is brought to the VAE's
            # rate here and made a whole number of latents long: with the sound that follows it where there is
            # some, with silence where the sound has ended. Concat trims the extra latent.
            import comfy.audio
            rate = int(getattr(audio_vae, "audio_sample_rate", 32000))
            hop = int(getattr(audio_vae, "downscale_ratio", 800))
            more = sound_slice(ref_audio, p["astart"], p["render"] + math.ceil(hop / rate * FPS) + 1)
            wf, sr = more["waveform"], more["sample_rate"]
            if sr != rate:
                wf = comfy.audio.resample(wf, sr, rate)
            wf = wf[..., :-(-round(p["render"] / FPS * rate) // hop) * hop]
            if wf.shape[-1] % hop:
                wf = torch.nn.functional.pad(wf, (0, hop - wf.shape[-1] % hop))
            p["snd_lat"] = VAEEncodeAudio.execute(vae=audio_vae, audio={"waveform": wf, "sample_rate": rate}).args[0]["samples"]
        from comfy_extras.nodes_lt import LTXVConcatAVLatent
        src = {"samples": samples}
        if mask is not None:
            src["noise_mask"] = mask
        z = p["snd_lat"]
        out = LTXVConcatAVLatent.execute(video_latent=src, audio_latent={"samples": z, "noise_mask": torch.zeros_like(z)}).args[0]
        was_a = samples.unbind()[1]
        if mask is not None and z.shape[-1] < was_a.shape[-1]:
            # Concat drops the sound and sound mask that were there. Where the stretch ends short of the piece,
            # put back what was held beyond it (a bridge's right-hand neighbour), so that stays locked
            n = z.shape[-1]
            v, a = out["samples"].unbind()[:2]
            mv, ma = out["noise_mask"].unbind()[:2]
            a, ma = a.clone(), ma.clone()
            a[..., n:] = was_a[..., n:].to(a)
            ma[..., n:] = mask.unbind()[1][..., n:].to(ma)
            return NT((v, a)), NT((mv, ma))
        return out["samples"], out["noise_mask"]

    def upscale(samples):
        video_lat, audio_lat = samples.unbind()
        res = upscaler.execute(latent={"samples": video_lat}, model_name=up_model,
                               mode={"mode": "megapixels", "megapixels": upscale_megapixels}, align=32,
                               enable_temporal_chunking=True, force_unload=True, device="cuda", precision="fp16")
        res = getattr(res, "args", None) or res.result
        return NT((res[0]["samples"], audio_lat))

    def held(samples, a_lat, a_len, b_lat, bl, lead=0, hd=(PIN, 0)):
        """mask pins: the left shot's last 5 frames and the right shot's first 5 written straight into the
        bridge's own starting latent and masked 0, so the sampler keeps them and they decode as the shots'
        own frames (roycho87's Geiru Context / Anchoring method, here into a piece nothing is rendered from)."""
        v, a = [t.clone() for t in samples.unbind()[:2]]
        av, aa = a_lat.unbind()[:2]
        bv, ba = b_lat.unbind()[:2]
        mv, ma = torch.ones_like(v), torch.ones_like(a)
        hold, drop = hd
        n = video_latent_t(hold)
        d = drop // 17 * 5  # latents at the left shot's end that the bridge re-makes instead of holding
        t = v.shape[2]
        e = av.shape[2] - d
        v[:, :, :n] = av[:, :, e - n:e].to(v)
        mv[:, :, :n] = 0
        o = lead // 17 * 5  # latents in the right shot's run-up
        v[:, :, t - n:] = bv[:, :, o:o + n].to(v)
        mv[:, :, t - n:] = 0
        nh = round(hold * FRAME_RESCALE)
        a0 = round((a_len - drop - hold) * FRAME_RESCALE)
        src = aa[..., a0:a0 + nh]
        k0 = min(src.shape[-1], a.shape[-1])
        a[..., :k0] = src[..., :k0].to(a)
        ma[..., :k0] = 0
        b0 = round(FRAME_RESCALE * (bl - hold))
        ao = round(lead * FRAME_RESCALE)
        k1 = max(0, min(nh, a.shape[-1] - b0, ba.shape[-1] - ao))
        if k1:
            a[..., b0:b0 + k1] = ba[..., ao:ao + k1].to(a)
            ma[..., b0:b0 + k1] = 0
        return NT((v, a)), NT((mv, ma))

    def keyed(samples, src):
        """The keystone: src's first frame (its one-frame latent 0) written into this latent's frame 0 and masked 0."""
        v, a = [t.clone() for t in samples.unbind()[:2]]
        mv, ma = torch.ones_like(v), torch.ones_like(a)
        v[:, :, :1] = src.unbind()[0][:, :, :1].to(v)
        mv[:, :, :1] = 0
        return NT((v, a)), NT((mv, ma))

    first = {}

    def pins(cond, a_lat, a_len, b_lat, bl, bridge_audio_t, lead=0):
        """keyframe pins: the same latents passed as H3 keyframe guides; the bridge draws its own copy."""
        av, aa = a_lat.unbind()[:2]
        bv, ba = b_lat.unbind()[:2]
        n = video_latent_t(PIN)
        a0 = round((a_len - PIN) * FRAME_RESCALE)
        kfs = list(cond[0][1].get("minimax_keyframes", []))
        kfs.append({"resolved_frame_index": 0, "latent": av[:, :, -n:].clone(),
                    "audio_latent": aa[..., a0:a0 + na].clone()})
        o, ao = lead // 17 * 5, round(lead * FRAME_RESCALE)
        end = {"resolved_frame_index": bl - PIN, "latent": bv[:, :, o:o + n].clone()}
        room = math.floor(bridge_audio_t - FRAME_RESCALE * (bl - PIN))
        if room > 0:
            end["audio_latent"] = ba[..., ao:ao + min(na, room)].clone()
        kfs.append(end)
        return node_helpers.conditioning_set_values(cond, {"minimax_keyframes": kfs})

    def load(fp):
        got = cache_get(fp) if cache_has(fp) else None
        return None if got is None else NT(got)

    def keep(fp, samples):
        if fp is not None:
            v, a = samples.unbind()[:2]
            cache_put(fp, v, a)

    def render_shot(i, enc):
        """enc is only needed (and only made) when something has to be rendered."""
        f_lo, f_hi = fps[i]
        s_lo, s_hi = seeds(i)
        fresh = fresh_lo = False
        lo = load(f_lo)
        if lo is None:
            cond, latent = enc()
            tell(piece=i, stage="lo", state="rendering")
            cond = guided(i, cond, latent["samples"])
            start, mask = keyed(latent["samples"], first["lo"]) if keystone and i > 0 else (latent["samples"], None)
            start, mask = sounded(i, start, mask)
            lo = sample(cond, start, sigmas, s_lo, mask)
            keep(f_lo, lo)
            fresh = fresh_lo = True
            _mark(f"{name(i)} sample")
            tell(piece=i, stage="lo", state="done", seconds=timing["secs"])
        else:
            tell(piece=i, stage="lo", state="cached")
        hi = None
        if upscaler:
            hi = load(f_hi)
            if hi is not None:
                tell(piece=i, stage="hi", state="cached")
            if hi is None:
                cond, latent = enc()
                tell(piece=i, stage="hi", state="rendering")
                big = upscale(lo)
                cond = guided(i, cond, big)
                big, mask = keyed(big, first["hi"]) if keystone and i > 0 else (big, None)
                big, mask = sounded(i, big, mask)
                hi = sample(cond, big, up_sigmas, s_hi, mask)
                keep(f_hi, hi)
                fresh = True
                _mark(f"{name(i)} upscale+polish")
                tell(piece=i, stage="hi", state="done", seconds=timing["secs"])
        used["rendered" if fresh_lo else "upscaled" if fresh else "cached"].append(name(i))
        return {"lo": lo, "hi": hi, "len": pieces[i]["frames"], "rlen": pieces[i]["render"], "lead": pieces[i]["lead"]}

    def render_bridge(i, enc, a, b):
        f_lo, f_hi = fps[i]
        s_lo, s_hi = seeds(i)
        bl = pieces[i]["frames"]
        masked = pin_of(i) == "mask"
        hd = (pieces[i]["hold"], pieces[i]["drop"])
        fresh = fresh_lo = False
        lo = load(f_lo)
        if lo is None:
            cond, latent = enc()
            tell(piece=i, stage="lo", state="rendering")
            if masked:
                start, mask = sounded(i, *held(latent["samples"], a["lo"], a["rlen"], b["lo"], bl, b["lead"], hd))
                lo = sample(cond, start, sigmas, s_lo, mask)
            else:
                at = latent["samples"].unbind()[1].shape[-1]
                start, mask = sounded(i, latent["samples"])
                lo = sample(pins(cond, a["lo"], a["rlen"], b["lo"], bl, at, b["lead"]), start, sigmas, s_lo, mask)
            keep(f_lo, lo)
            fresh = fresh_lo = True
            _mark(f"{name(i)} sample")
            tell(piece=i, stage="lo", state="done", seconds=timing["secs"])
        else:
            tell(piece=i, stage="lo", state="cached")
        hi = None
        if upscaler:
            hi = load(f_hi)
            if hi is not None:
                tell(piece=i, stage="hi", state="cached")
            if hi is None:
                cond, latent = enc()
                tell(piece=i, stage="hi", state="rendering")
                big = upscale(lo)
                if masked:
                    big, mask = sounded(i, *held(big, a["hi"], a["rlen"], b["hi"], bl, b["lead"], hd))
                    hi = sample(cond, big, up_sigmas, s_hi, mask)
                else:
                    at = latent["samples"].unbind()[1].shape[-1]
                    big, mask = sounded(i, big)
                    hi = sample(pins(cond, a["hi"], a["rlen"], b["hi"], bl, at, b["lead"]), big, up_sigmas, s_hi, mask)
                keep(f_hi, hi)
                fresh = True
                _mark(f"{name(i)} upscale+polish")
                tell(piece=i, stage="hi", state="done", seconds=timing["secs"])
        used["rendered" if fresh_lo else "upscaled" if fresh else "cached"].append(name(i))
        return {"lo": lo, "hi": hi, "len": bl}

    def decode(r):
        samples = r["hi"] if r["hi"] is not None else r["lo"]
        imgs = nodes.VAEDecode().decode(vae, {"samples": samples})[0].float().cpu()
        aud = vae_decode_audio(audio_vae, {"samples": samples})
        wf, sr = aud["waveform"].float().cpu(), aud["sample_rate"]
        lead = r.get("lead", 0)
        if lead:
            imgs, wf = imgs[lead:], wf[..., round(lead / FPS * sr):]
        return imgs, wf, sr

    st = {"sink": None, "audio": None, "sr": None, "stamped": 0}

    def place(i, r, dec=None):
        nm, s, first = name(i), starts[i], i == 0
        fade = 0 if first or pin_of(i).startswith("mask") else PIN  # masked pins decode as the same frames: plain cuts
        imgs, wf, sr = dec if dec is not None else decode(r)
        _mark(f"{nm} decode")
        if st["sink"] is None:
            hh, ww = imgs.shape[1], imgs.shape[2]
            st["sink"] = FrameSink(F, (hh, ww), stream_to or _stream_path(lab, F, hh, ww))
            st["sr"] = sr
            st["audio"] = torch.zeros((1, wf.shape[1], round(F / FPS * sr)), dtype=torch.float32)
        seg = imgs[:max(0, min(imgs.shape[0], r["len"], F - s))]
        if not first:
            m = min(pieces[i if i % 2 else i - 1]["hold"], seg.shape[0])
            d = (st["sink"].get(s, s + m) - seg[:m].float()).abs().mean(dim=(1, 2, 3)) * 255
            print(f"{tag} join {nm} @ {s}: mean abs diff over the {m} shared frames "
                  f"{' '.join(f'{x:.2f}' for x in d.tolist())} (0-255)")
        st["sink"].place(0 if first or not fade else 1, s, seg, fade)
        del imgs, seg
        out = st["audio"]
        spf = st["sr"] / FPS
        a0 = round(s * spf)
        want = max(0, min(round(r["len"] * spf), out.shape[-1] - a0))
        seg_a = wf[..., :want]
        if seg_a.shape[-1] < want:
            seg_a = torch.nn.functional.pad(seg_a, (0, want - seg_a.shape[-1]))
        ab = 0 if first else min(max(round(fade * spf), round(0.05 * st["sr"])), want)
        if ab:
            ramp = torch.linspace(0, 1, ab + 2)[1:-1]
            out[..., a0:a0 + ab] = out[..., a0:a0 + ab] * (1 - ramp) + seg_a[..., :ab] * ramp
        out[..., a0 + ab:a0 + want] = seg_a[..., ab:]

    def colorfix(i, br_dec, b_imgs):
        """Ease the bridge's free frames onto the real frames at both ends: a per-channel quantile curve where the
        free part starts (vs the left shot's frames just before it) and one where it ends (vs the right shot's
        first frames), blended linearly across the free part. Takes out the brightness step where free frames
        meet pinned ones."""
        imgs = br_dec[0]
        b0, f0, f1, k = starts[i], pieces[i]["hold"], pieces[i]["frames"] - pieces[i]["hold"], 3
        qs = torch.linspace(0, 1, 65)

        def curve(src, ref):
            src = src[:, ::4, ::4].reshape(-1, 3).float()
            ref = ref[:, ::4, ::4].reshape(-1, 3).float()
            return [(torch.quantile(src[:, ch], qs).numpy(), torch.quantile(ref[:, ch], qs).numpy()) for ch in range(3)]

        ca = curve(imgs[f0:f0 + k], st["sink"].get(b0 + f0 - k, b0 + f0))
        cb = curve(imgs[f1 - k:f1], b_imgs[:k])

        # The ease is for the small brightness step between frames of one continuous picture. If an end of
        # the bridge shows a different picture from its shot (the bridge cut to another framing), the curve
        # would "correct" one image toward another, so that end is left alone.
        def sane(c, end):
            shift = float(np.mean([np.abs(y - x).mean() for x, y in c])) * 255
            if shift <= 6:
                return c
            print(f"{tag} {name(i)}: its {end} frames differ from the shot's by {shift:.1f} levels, which is a "
                  f"different picture, not a brightness step; no color ease at that end")
            return [(x, x) for x, _ in c]

        ca, cb = sane(ca, "first free"), sane(cb, "last free")
        # Eased in place, on the decode this function was handed. A 15 s piece at 1.5 MP is 6.8 GB of frames;
        # a working copy and a clamped copy on top of it ran the machine out of RAM (11-29).
        was_a, was_b = imgs[f0:f0 + k].clone(), imgs[f1 - k:f1].clone()
        n = f1 - f0
        for f in range(f0, f1):
            wt = (f - f0 + 0.5) / n
            x = imgs[f].numpy()
            for ch in range(3):
                ya = np.interp(x[..., ch], ca[ch][0], ca[ch][1])
                yb = np.interp(x[..., ch], cb[ch][0], cb[ch][1])
                imgs[f, ..., ch] = torch.from_numpy((1 - wt) * ya + wt * yb)
        a_gain = (imgs[f0:f0 + k] - was_a).mean().item() * 255
        b_gain = (imgs[f1 - k:f1] - was_b).mean().item() * 255
        print(f"{tag} {name(i)} color eased onto its shots: {a_gain:+.2f} levels where it leaves {name(i - 1)}, "
              f"{b_gain:+.2f} where it reaches {name(i + 1)}")
        return (imgs.clamp_(0, 1),) + tuple(br_dec[1:])

    def settle(upto):
        """Frames before `upto` can no longer change: label them (if asked) and let the sink write them out.
        Labels go on only here, so nothing that compares frames ever sees one."""
        sink = st["sink"]
        upto = min(upto, F)
        if frame_labels:
            for n in range(st["stamped"], upto):
                if sink.path is None:
                    arr = draw_label(sink._u8(sink.buf[n]).numpy(), n, pieces, starts)
                    sink.buf[n] = torch.from_numpy(arr).float() / 255
                else:
                    o = n - sink.p0
                    sink.frames[o] = torch.from_numpy(draw_label(sink.frames[o].numpy(), n, pieces, starts))
            st["stamped"] = max(st["stamped"], upto)
        sink.flush(upto)

    color = bool(lab.get("bridge_color", True))

    tell(event="pieces", upscale=bool(upscaler),
         pieces=[{"name": name(i), "kind": p["kind"], "frames": p["frames"], "render": p["render"]}
                 for i, p in enumerate(pieces)])

    # shot 1: from the pictures alone
    fingerprint(0)
    enc0 = []

    def enc_first():  # asked for once by each stage that renders; the text encoder runs once
        if not enc0:
            enc0.append(encode(pieces[0], None))
        return enc0[0]

    prev = render_shot(0, enc_first)
    enc0.clear()
    first.update(lo=prev["lo"], hi=prev["hi"])
    dec0 = decode(prev)
    still = None
    if use_still:
        # always cut from the first stage, upscaled run or not: the later pieces are then handed the same
        # picture either way, so turning the upscale on reuses every cached first-stage piece (and keeps
        # the performance that was approved at preview size)
        src = dec0[0] if prev["hi"] is None else decode({"lo": prev["lo"], "hi": None})[0]
        mid = src.shape[0] // 2
        still = src[mid:mid + 1].clone()
        del src
        try:
            from PIL import Image
            d = os.path.join(folder_paths.get_output_directory(), "h3_rolling")
            os.makedirs(d, exist_ok=True)
            path = os.path.join(d, time.strftime("timeline_%Y%m%d_%H%M%S_still.png"))
            Image.fromarray((still[0].clamp(0, 1) * 255).round().byte().numpy()).save(path)
            plan += f"\n  the still = frame {mid} of shot 1, saved as {path}"
        except Exception as e:
            print(f"{tag} couldn't save the still ({e})")
    place(0, prev, dec0)
    del dec0

    # fingerprints: shots first, then bridges (a bridge's includes its two shots'). The still is identified
    # by the render it was cut from, so a cached shot 1 gives the same still fingerprint every run.
    still_from = fps[0][0] if use_still else None
    for i in list(range(2, P, 2)) + list(range(1, P, 2)):
        fingerprint(i, still_from)

    # every later piece that has to be rendered is encoded now, in one go, so the text encoder comes back
    # only once. Pieces coming from the cache aren't encoded at all.
    enc, seen = {}, {}
    for i in range(1, P):
        p = pieces[i]
        if use_cache and cached(i):
            continue
        key = (p["text"], p["render"], tuple(p["pics"]), p["vstart"] if p["video"] else None, p["audio"],
               p["astart"] if audio == "copy" and p["audio"] else None)
        if key not in seen:  # pieces with the same words, length and media (the same stretch of the video) share one encode
            seen[key] = encode(p, still)
            _mark(f"encode piece {i + 1}/{P}")
        enc[i] = seen[key]

    def get_enc(i):
        if i not in enc:  # the cache file went away between the check and the render
            enc[i] = encode(pieces[i], still)
        return enc[i]

    for i in range(2, P, 2):
        comfy.model_management.throw_exception_if_processing_interrupted()
        cur = render_shot(i, lambda: get_enc(i))
        br = render_bridge(i - 1, lambda: get_enc(i - 1), prev, cur)
        if color:
            cur_dec = decode(cur)
            br_dec = colorfix(i - 1, decode(br), cur_dec[0])
            place(i - 1, br, br_dec)
            del br_dec
            place(i, cur, cur_dec)
            del cur_dec
        else:
            place(i - 1, br)
            place(i, cur)
        print(f"{tag} rendered {name(i)}/{N} + {name(i - 1)}")
        settle(starts[i + 1] if i < P - 1 else F)
        prev = cur
        del br

    settle(F)
    final_audio = None if audio == "silent" else {"waveform": st["audio"], "sample_rate": st["sr"]}
    frames_out = st["sink"].finish(final_audio)
    if st["sink"].path:
        plan += f"\n  full video: {st['sink'].path}"
    if use_cache:
        line = (f"rendered {len(used['rendered'])} of {P} pieces"
                + (f" ({', '.join(used['rendered'])})" if used["rendered"] else "")
                + (f"; upscaled from a cached first stage: {', '.join(used['upscaled'])}" if used["upscaled"] else "")
                + (f"; from the piece cache: {', '.join(used['cached'])}" if used["cached"] else ""))
        plan += "\n  " + line
        print(f"{tag} {line}")
    if report is not None:
        report.update({"audio": audio, "frames": F, "width": st["sink"].W, "height": st["sink"].H, "path": st["sink"].path, "used": used,
                       "pieces": [{"name": name(i), "kind": p["kind"], "start": starts[i], "frames": p["frames"],
                                   "hold": p.get("hold"),
                                   "pins": [{"frame": g["frame"], "picture": g["slot"]} for g in p["fpins"]]}
                                  for i, p in enumerate(pieces)]})
    return frames_out, final_audio, plan


# ---------------------------------------------------------------- a place drawn by H3 itself

PLACE_FRAMES = 73  # 3 seconds


def place_frame(model, clip, vae, audio_vae, words, width, height, steps, sampler_name, scheduler, seed,
                ref_image_size, pictures=(), mods=None, stack_pictures="every 4th", cond_tag=None,
                sampler=None, sigmas=None, frames=PLACE_FRAMES):
    """One picture of a place, made by H3 from words: a short clip rendered with the same model, pictures and
    RefMods as the scene it is for, and its middle frame. The caller puts that frame in a picture slot, and from
    there it is a reference picture like any other.

    The frame is kept as a PNG under a fingerprint of everything that went into it (piece_cache/places), and is
    always read back from that file, so the same words, seed and settings hand over the identical picture on
    every run and the pieces rendered with it are found in the piece cache again.

    -> (image [1, H, W, 3] float, {"cached", "seconds", "file"})"""
    from PIL import Image
    tag = "[H3 Rolling Timeline]"
    words = (words or "").strip()
    if not words:
        raise ValueError("place is on and place_prompt is empty: it needs the words that describe the place")
    w, h = max(32, int(width) // 32 * 32), max(32, int(height) // 32 * 32)
    frames = align(max(int(frames), MIN_LEN))
    pics = [p for p in pictures if p is not None]
    try:
        key = _fp("place", CACHE_VERSION, model_id(model), weights_id(clip), weights_id(vae), weights_id(audio_vae),
                  w, h, ref_image_size, sampler_id(sampler, sampler_name),
                  [steps, scheduler] if sigmas is None else [round(float(x), 6) for x in sigmas], words, frames, int(seed),
                  [_tensor_id(p) for p in pics],
                  [[_tensor_id(m.latent), m.kind, round(float(x), 4)] for m, x in mods] if mods is not None else None,
                  stack_pictures, cond_tag)
    except Exception as e:  # the same failure turns the piece cache off in run_timeline; here it means: draw it again
        print(f"{tag} place: couldn't fingerprint the inputs ({e}); drawing it fresh, and it won't be found again")
        key = _fp("place, not fingerprinted", time.time(), words, int(seed))
    d = os.path.join(_cache_dir(), "places")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, key + ".png")
    info = {"cached": os.path.exists(path), "seconds": None, "file": path}
    if not info["cached"]:
        t0 = time.time()
        out, _, _ = run_timeline(
            model, clip, vae, audio_vae, {"pieces": [{"kind": "shot", "frames": frames, "prompt": words}]}, words, "",
            frames, frames, w, h, steps, sampler_name, scheduler, int(seed), ref_image_size, audio="silent",
            pictures=list(pictures), sampler=sampler, sigmas=sigmas, keystone=False, mods=mods,
            stack_pictures=stack_pictures, cond_tag=cond_tag)
        if out.shape[0] != frames:
            raise ValueError(f"the place clip came back as {out.shape[0]} frames, not {frames}; no frame was taken")
        arr = (out[frames // 2].float().clamp(0, 1) * 255).round().byte().cpu().numpy()
        del out
        tmp = path + ".tmp"
        Image.fromarray(arr).save(tmp, format="PNG")
        os.replace(tmp, path)
        info["seconds"] = round(time.time() - t0, 1)
        print(f"{tag} place: frame {frames // 2} of a {frames}-frame clip on seed {seed}, {info['seconds']}s")
    else:
        print(f"{tag} place: seed {seed} was already drawn with these words and settings; using that picture")
    img = torch.from_numpy(np.asarray(Image.open(path).convert("RGB")).copy()).float().div(255.0).unsqueeze(0)
    return img, info
