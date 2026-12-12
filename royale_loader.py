"""More than nine pictures out of the Fantastic pack's media loader, without a copy of it.

That loader stops at nine pictures because H3 takes nine at a time. A Royale run hands each shot and bridge its
own pictures, so the run as a whole can have any number. Nothing of the loader is changed on disk: when Comfy
runs, its `load` is wrapped so the bundle it hands over also carries every picture that is switched on, under a
key of ours (KEY). The bundle's own "pictures" stay as the loader made them (nine at most), so the splitter, the
prompt builder and the pack's encoder see what they always did. web/h3_royale_loader.js does the panel's side.

The wrap leans on three things in that pack: the module's PICTURES number, `load` cutting its list with it, and
VALIDATE_INPUTS refusing above it. status() says whether they were found; when they weren't, the loader is as its
author shipped it (nine pictures) and a run that needs more is refused with told().

Loaded once with the pack (a change here needs a restart)."""

import inspect
import os
import re
import sys
import threading

LOADER = "MiniMaxH3MediaLoader"
KEY = "h3royale_pictures"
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
    """The loader's module with its picture limit out of the way, for the length of one call. Counted under a
    lock: a job being checked and a job running can both be inside."""

    def __init__(self, mod, was):
        self.mod, self.was = mod, was

    def __enter__(self):
        global _depth
        with _lock:
            _depth += 1
            self.mod.PICTURES = OPEN

    def __exit__(self, *exc):
        global _depth
        with _lock:
            _depth -= 1
            if _depth == 0:
                self.mod.PICTURES = self.was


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
        was = getattr(mod, "PICTURES", None)
        if isinstance(was, bool) or not isinstance(was, int) or not 1 <= was < OPEN:
            raise ValueError("its picture limit isn't where it was")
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
            if isinstance(bundle, dict) and isinstance(bundle.get("pictures"), list):
                every = bundle["pictures"]
                bundle[KEY] = list(every)
                bundle["pictures"] = every[:was]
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
        print(f"[H3 Royale] more than nine pictures is off: the Fantastic pack's media loader has changed ({e}). "
              + told())


def status():
    install()
    return {"ok": _state["ok"], "why": _state["why"], "version": _state["version"], "checked": CHECKED}


def told(why=None):
    """What a user is told when more than nine pictures can't be had: what happened and the two ways out."""
    v, why = _state["version"], why or _state["why"]
    return ("The Fantastic H3 pack" + (f" (version {v})" if v else "") + " has changed in a way H3 Royale doesn't know, "
            "so its media loader is back to 9 pictures. Up to 9 pictures everything works as before. To get more than 9 "
            "back: update H3 Royale (ComfyUI-H3-Royale) in the Manager and restart Comfy; or, in the Manager, switch "
            f"the Fantastic pack back to version {CHECKED}, the last one Royale was checked with, and restart Comfy."
            + (f" What was found: {why}." if why else ""))


def pictures(bundle, sockets):
    """The run's pictures when the loader's bundle is wired into the Royale box: every picture switched on in the
    loader, in its order, so picture 12 there is image 12 in the storyboard. sockets: what is wired into
    picture_1 ... on the box."""
    if not isinstance(bundle, dict):
        raise ValueError("the references wire carries something that isn't the media loader's output")
    every = bundle.get(KEY)
    if every is None:
        every = bundle.get("pictures") or []
    on = sum(1 for i in bundle.get("items") or [] if isinstance(i, dict) and i.get("kind") == "picture"
             and i.get("enabled") is not False)
    if len(every) < on:
        install()
        raise ValueError(f"the media loader has {on} pictures switched on and handed over {len(every)}. "
                         + told(_state["why"] or "the loader cut its pictures short"))
    if every and any(p is not None for p in sockets):
        raise ValueError("pictures come in on the references wire (the media loader) and on the picture sockets as "
                         "well: use one or the other")
    return list(every) if every else list(sockets)
