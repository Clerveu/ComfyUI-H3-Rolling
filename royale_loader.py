"""Any number of pictures, videos and sounds out of the Fantastic pack's media loader, without a copy of it.

That loader stops at nine pictures, three videos and three sounds because H3 takes that many at a time. A Royale
run hands each shot and bridge its own, so the run as a whole can have any number. Nothing of the loader is
changed on disk: when Comfy runs, its `load` is wrapped so the bundle it hands over also carries everything that
is switched on, under a key of ours (KEY). The bundle's own lists stay as the loader made them (nine, three and
three at most), so the splitter, the prompt builder and the pack's encoder see what they always did.
web/h3_royale_loader.js does the panel's side.

The wrap leans on three things in that pack: the module's four limits (LIMITS), `load` cutting its lists with
them, and VALIDATE_INPUTS refusing above them. status() says whether they were found; when they weren't, the loader is as its
author shipped it (nine pictures) and a run that needs more is refused with told().

Loaded once with the pack (a change here needs a restart)."""

import inspect
import os
import re
import sys
import threading

LOADER = "MiniMaxH3MediaLoader"
KEY = "h3royale"       # in the bundle: {"pictures", "videos", "video_audios", "audios"}, every one of each
LIMITS = {"PICTURES": "pictures", "VIDEOS": "videos", "VIDEO_AUDIOS": "video_audios", "AUDIOS": "audios"}
CHECKED = "1.8.3"      # the newest version of the Fantastic pack this was checked against
OPEN = 10 ** 6

_lock = threading.Lock()
_depth = 0
_state = {"done": False, "ok": False, "why": "", "version": None}


def _version(mod):
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(mod.__file__)), "pyproject.toml"), encoding="utf-8") as f:
            m = re.search(r'(?m)^version\s*=\s*"([^"]+)"', f.read())
        return m.group(1) if m else None
    except OSError:
        return None


class _lifted:
    """The loader's module with its limits out of the way, for the length of one call. Counted under a lock: a
    job being checked and a job running can both be inside. was: {limit's name: what it is}."""

    def __init__(self, mod, was):
        self.mod, self.was = mod, was

    def __enter__(self):
        global _depth
        with _lock:
            _depth += 1
            for name in self.was:
                setattr(self.mod, name, OPEN)

    def __exit__(self, *exc):
        global _depth
        with _lock:
            _depth -= 1
            if _depth == 0:
                for name, n in self.was.items():
                    setattr(self.mod, name, n)


def install():
    """Wrap the loader, once. Called when Comfy asks what the Royale box takes, which is before any job with a
    Royale box in it is checked or run, and after every pack has loaded whatever order they load in."""
    if _state["done"]:
        return
    import nodes
    cls = nodes.NODE_CLASS_MAPPINGS.get(LOADER)
    if cls is None:
        _state.update(done=True, ok=False, why="the media loader isn't installed")
        return
    mod = sys.modules.get(cls.__module__)
    _state["version"] = _version(mod) if mod is not None else None
    try:
        was = {name: getattr(mod, name, None) for name in LIMITS}
        if any(isinstance(n, bool) or not isinstance(n, int) or not 1 <= n < OPEN for n in was.values()):
            raise ValueError("its limits aren't where they were")
        load = cls.__dict__.get("load")
        check = cls.__dict__.get("VALIDATE_INPUTS")
        if not inspect.isfunction(load) or not isinstance(check, classmethod):
            raise ValueError("its load or its check isn't where it was")
        spec = inspect.getfullargspec(check.__func__)
        if spec.args[:2] != ["cls", "media_state"] or spec.varkw is None:
            raise ValueError("its check takes something else now")
        check = check.__func__

        def open_load(self, *a, **kw):
            with _lifted(mod, was):
                out = load(self, *a, **kw)
            bundle = out[0] if isinstance(out, tuple) and out else None
            if isinstance(bundle, dict) and all(isinstance(bundle.get(k), list) for k in LIMITS.values()):
                bundle[KEY] = {k: list(bundle[k]) for k in LIMITS.values()}
                for name, k in LIMITS.items():
                    bundle[k] = bundle[k][:was[name]]
                if isinstance(bundle.get("video_specs"), list):   # one per video, as the pack's encoder reads them
                    bundle["video_specs"] = bundle["video_specs"][:was["VIDEOS"]]
            return out

        def open_check(cls_, media_state="[]", **kwargs):
            with _lifted(mod, was):
                return check(cls_, media_state, **kwargs)

        open_load.__doc__, open_check.__doc__ = load.__doc__, check.__doc__
        cls.load = open_load
        cls.VALIDATE_INPUTS = classmethod(open_check)
        _state.update(done=True, ok=True, why="")
    except Exception as e:
        _state.update(done=True, ok=False, why=str(e))
        print(f"[H3 Royale] more than nine pictures, three videos and three sounds is off: the Fantastic pack's media loader has changed ({e}). "
              + told())


def status():
    install()
    return {"ok": _state["ok"], "why": _state["why"], "version": _state["version"], "checked": CHECKED}


def told(why=None):
    """What a user is told when more than nine pictures can't be had: what happened and the two ways out."""
    v, why = _state["version"], why or _state["why"]
    return ("The Fantastic H3 pack" + (f" (version {v})" if v else "") + " has changed in a way H3 Royale doesn't know, "
            "so its media loader is back to 9 pictures, 3 videos and 3 sounds. Up to those everything works as before. To get "
            "more back: update H3 Royale (ComfyUI-H3-Royale) in the Manager and restart Comfy; or, in the Manager, switch "
            f"the Fantastic pack to version {CHECKED}, the last one Royale was checked with, and restart Comfy."
            + (f" What was found: {why}." if why else ""))


def _names(bundle):
    """What the loader calls each video and each sound on its own, in the order it hands them over."""
    vids, snds = [], []
    for i in bundle.get("items") or []:
        if not isinstance(i, dict) or i.get("enabled") is False:
            continue
        nm = str(i.get("name") or i.get("file") or "")
        if i.get("kind") == "video":
            vids.append(nm)
            if i.get("has_audio") and i.get("audio_mode") == "standalone":
                snds.append(nm + "'s sound")
        elif i.get("kind") == "audio":
            snds.append(nm)
    return {"videos": vids, "sounds": snds}


def media(bundle, sockets, wires=()):
    """What the run gets when the loader's bundle is wired into the Royale box -> (pictures, refs).
    pictures: every picture switched on in the loader, in its order, so picture 12 there is image 12 in the
    storyboard; with none in the loader, what is wired into the picture sockets (sockets).
    refs: its videos and sounds, each to be handed to H3 whole: {"videos", "tracks" (the soundtrack paired with
    each video, or None), "sounds", "names"}; None when it has neither.
    wires: (socket's name, what is wired into it) for the node's own video and sound sockets. One of the loader's
    own videos or sounds on one of them (through the splitter) would go to H3 twice, and is refused."""
    if not isinstance(bundle, dict):
        raise ValueError("the references wire carries something that isn't the media loader's output")
    every = bundle.get(KEY)
    if every is None:
        every = {k: list(bundle.get(k) or []) for k in LIMITS.values()}
    items = [i for i in bundle.get("items") or [] if isinstance(i, dict) and i.get("enabled") is not False]
    for kind, key, word in (("picture", "pictures", "pictures"), ("video", "videos", "videos")):
        on = sum(1 for i in items if i.get("kind") == kind)
        if len(every[key]) < on:
            install()
            raise ValueError(f"the media loader has {on} {word} switched on and handed over {len(every[key])}. "
                             + told(_state["why"] or f"the loader cut its {word} short"))
    pics = every["pictures"]
    if pics and any(p is not None for p in sockets):
        raise ValueError("pictures come in on the references wire (the media loader) and on the picture sockets as "
                         "well: use one or the other")
    vids = every["videos"]
    tracks = (list(every["video_audios"]) + [None] * len(vids))[:len(vids)]
    snds = [x for x in every["audios"] if x is not None]
    mine = [x for x in vids + tracks + snds if x is not None]
    for name, x in wires:
        if x is not None and any(x is m for m in mine):
            raise ValueError(f"the media loader's own video or sound also comes in on the {name} wire (through the "
                             "splitter box): it would go to H3 twice. Take that wire off; with the loader's "
                             "references output wired into the Royale box, the splitter isn't needed")
    refs = {"videos": vids, "tracks": tracks, "sounds": snds, "names": _names(bundle)} if vids or snds else None
    return (list(pics) if pics else list(sockets)), refs


# ---------------------------------------------------------------- the clip being edited, and its mask
# The media loader marks one clip as the one being edited and keeps its mask in a file (its trim and mask
# window). Its bundle carries that as settings ("edit"), not frames. Here they become what the Royale's edit
# works from, read a stretch at a time the way a video picked on the box is, with the pack's own readers so the
# frames and the mask are framed exactly as the loader frames them (trim, crop, mirror, size).

def _pack():
    """The Fantastic pack's modules that read a clip, its mask and shape an edit: (media_io, object_mask, video_edit)."""
    import nodes
    cls = nodes.NODE_CLASS_MAPPINGS.get(LOADER)
    pkg = cls.__module__.rsplit(".", 1)[0] if cls is not None else ""
    mods = [sys.modules.get(f"{pkg}.{m}") for m in ("media_io", "object_mask", "video_edit")]
    if cls is None or any(m is None for m in mods):
        raise ValueError("the media loader's clip being edited can't be read: the Fantastic pack's readers aren't "
                         "where they were. " + told("its media_io, object_mask or video_edit module is missing"))
    return mods


class _Stretches:
    """What a take asks of a wired video or mask ([a:b], [a:b, ...], a frame number, a list of them), answered
    by reading only the stretch asked for."""

    def __len__(self):
        return self.shape[0]

    def __getitem__(self, key):
        import torch
        n = self.shape[0]
        if isinstance(key, tuple):
            return self[key[0]][(slice(None),) + key[1:]]
        if isinstance(key, int):
            return self[key:key + 1][0] if key >= 0 else self[n + key]
        if isinstance(key, slice):
            a, b, step = key.indices(n)
            if step != 1:
                raise IndexError("the loader's clip is read in plain stretches")
            return self._read(a, b) if b > a else torch.zeros((0,) + tuple(self.shape[1:]))
        idx = [int(i) for i in key]
        runs, s = [], 0
        for k in range(1, len(idx) + 1):
            if k == len(idx) or idx[k] != idx[k - 1] + 1:
                runs.append(self[idx[s]:idx[k - 1] + 1])
                s = k
        return torch.cat(runs) if runs else torch.zeros((0,) + tuple(self.shape[1:]))


def _stamp(*parts):
    import hashlib
    import json
    return hashlib.sha1(json.dumps(parts, default=str).encode()).hexdigest()


def _file_stamp(path):
    st = os.stat(path)
    return [os.path.basename(path), st.st_size, st.st_mtime_ns]


class LoaderClip(_Stretches):
    """The clip being edited as the loader frames it, frames [n, h, w, 3] in 0..1."""

    def __init__(self, spec, io, frames):
        self.spec, self.io = spec, io
        t = spec.get("trim") if isinstance(spec.get("trim"), dict) else {}
        self.t0 = float(t.get("start") or 0)
        self.fps = float(getattr(io, "FPS", 24))
        first = self._load(0, 1)
        self.shape = (int(frames), int(first.shape[1]), int(first.shape[2]), 3)
        self.start = self.t0
        self.file_id = _stamp("loader clip", _file_stamp(io.resolve(spec["file"])), spec.get("trim"), spec.get("crop"),
                              bool(spec.get("mirror")), spec.get("resize"), list(self.shape))

    def _load(self, a, b):
        return self.io.load_video_frames(self.spec["file"], start=(self.t0 + a / self.fps) or None, end=self.t0 + b / self.fps,
                                         crop=self.spec.get("crop"), mirror=bool(self.spec.get("mirror")),
                                         resize=self.spec.get("resize"))

    def _read(self, a, b):
        import torch
        f = self._load(a, b)[..., :3].float()
        if f.shape[0] > b - a:
            f = f[:b - a]
        elif f.shape[0] < b - a:   # the decoder came up a frame short at the end of a stretch: hold the last
            f = torch.cat([f, f[-1:].expand(b - a - f.shape[0], -1, -1, -1)]) if f.shape[0] else torch.zeros((b - a,) + self.shape[1:])
        return f


class LoaderMask(_Stretches):
    """The clip's mask, [n, h, w] in 0..1 at the size it was saved at, white where the clip is made again. Frames
    the mask doesn't cover come out empty (kept as filmed), as the loader's own reader has them."""

    def __init__(self, spec, io, om, frames):
        self.spec, self.io, self.om = spec, io, om
        t = spec.get("trim") if isinstance(spec.get("trim"), dict) else {}
        self.t0 = float(t.get("start") or 0)
        self.fps = float(getattr(io, "FPS", 24))
        first = self._read(0, 1)
        self.shape = (int(frames), int(first.shape[1]), int(first.shape[2]))
        self.file_id = _stamp("loader mask", _file_stamp(io.resolve(spec["mask"])), spec.get("trim"), spec.get("crop"),
                              bool(spec.get("mirror")), list(self.shape))

    def reshape(self, *shape):
        return self

    def float(self):
        return self

    def _read(self, a, b):
        import numpy as np
        import torch
        mirror, crop = bool(self.spec.get("mirror")), self.spec.get("crop")
        try:   # only this stretch of the file (one bit a pixel, a frame after another)
            from safetensors import safe_open
            with safe_open(self.io.resolve(self.spec["mask"]), framework="pt") as fh:
                meta = fh.metadata() or {}
                rows = fh.get_slice("mask")
                total = int(rows.get_shape()[0])
                at = round(self.t0 * self.fps) - int(meta.get("start_frame", 0)) + a
                lo, hi = max(0, at), min(total, at + (b - a))
                got = rows[lo:hi] if hi > lo else None
                shape = rows.get_shape()
            if meta.get("format") == "packed1":
                w = int(meta["width"])
                unpack = lambda x: torch.from_numpy(np.unpackbits(x.numpy(), axis=-1, count=w).astype(bool))
            else:
                w = int(shape[-1])
                unpack = lambda x: x > 0
            m = torch.zeros(b - a, int(shape[1]), w)
            if got is not None:
                m[lo - at:hi - at] = unpack(got).float()
            return self.io._apply_crop(self.om.turn(m, 0, mirror)[..., None], crop)[..., 0]
        except Exception as e:   # the file isn't laid out as it was: the pack's own reader, which reads all of it
            if not getattr(self, "_said", False):
                self._said = True
                print(f"[H3 Royale] the edit's mask is read whole for each piece ({e})")
            return self.om.load_mask(self.spec["mask"], b - a, start=self.t0 + a / self.fps, mirror=mirror, crop=crop).float()


def edit(bundle):
    """The clip the media loader has marked for editing, for the Royale's edit -> None (it has none), or
    {"video", "mask" (read a stretch at a time), "sound" (the clip's own, when the loader keeps it), "grow",
    "feather", "invert" (the mask window's), "hide", "blur", "name", "at": which of the loader's videos it is}.
    Crop to mask and a softened reference are the loader's own single-clip machinery: refused, in words."""
    spec = bundle.get("edit") if isinstance(bundle, dict) else None
    if not isinstance(spec, dict) or not spec.get("mask") or not spec.get("file"):
        return None
    name = spec.get("name") or spec["file"]
    if float(spec.get("context") or 0) > 0:
        raise ValueError(f"the media loader's clip being edited ({name}) has crop to mask on. A Royale take renders "
                         "the whole frame for every shot: switch crop to mask off in the loader's mask window")
    if float(spec.get("ref_strength") or 1.0) < 1.0:
        raise ValueError(f"the media loader's clip being edited ({name}) has its reference strength below 1. A Royale "
                         "take can't soften the reference that way: set it back to 1 in the loader's mask window "
                         "(hide the masked area there instead, which is carried over)")
    io, om, ve = _pack()
    from . import rolling_core
    t = spec.get("trim") if isinstance(spec.get("trim"), dict) else {}
    frames = rolling_core.VideoFile(io.resolve(spec["file"]), float(t.get("start") or 0), float(t.get("end") or 0)).shape[0]
    sound = None
    if spec.get("keep_audio", True) and spec.get("has_audio"):
        sound = io.extract_audio(spec["file"], start=float(t.get("start") or 0) or None, end=float(t["end"]) if t.get("end") else None)
    videos = [i for i in bundle.get("items") or [] if isinstance(i, dict) and i.get("enabled") is not False and i.get("kind") == "video"]
    at = next((k for k, i in enumerate(videos) if i.get("edit") and i.get("mask")), None)
    return {"video": LoaderClip(spec, io, frames), "mask": LoaderMask(spec, io, om, frames), "sound": sound,
            "grow": int(spec.get("grow", 16)), "feather": int(spec.get("feather") or 0), "invert": bool(spec.get("invert")),
            "hide": spec.get("hide") if spec.get("hide") in ("blur", "invert", "blur_invert") else "off",
            "blur": float(spec.get("blur") or 24.0), "name": name, "at": at, "spec": spec}


def hidden(frames, info):
    """The clip being edited as it is handed to H3 as a reference, with its masked area hidden the way the
    loader's mask window says (blurred, inverted), so what is being replaced doesn't creep back in. The pack's own
    two functions do it. frames: the whole clip as the loader handed it over."""
    io, om, ve = _pack()
    spec, n = info["spec"], int(frames.shape[0])
    t = spec.get("trim") if isinstance(spec.get("trim"), dict) else {}
    mask = om.load_mask(spec["mask"], n, start=float(t.get("start") or 0) or None, mirror=bool(spec.get("mirror")), crop=spec.get("crop"))
    w, h = int(frames.shape[2]), int(frames.shape[1])
    obj, box = ve.shape(mask, n, w, h, info["grow"], info["invert"], 0)
    return ve.hide_area(frames, obj, box, w, h, info["invert"], info["hide"], info["blur"])
