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
