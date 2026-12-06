"""The one config file: h3_royale.json in Comfy's user folder, made with its defaults the first time.

    keep_words        true     false = no prompt, storyboard, arm words, place words or plan text is written
                               anywhere (run folders, saved jobs, the console); every setting still is
    cache_dir         ""       where rendered pieces, masks and places are kept; empty = <user folder>/h3_royale_cache
    cache_gb          8        rendered pieces; the oldest go first
    mask_cache_gb     4
    places_keep_days  30
"""
import json
import os
import time

DEFAULTS = {"keep_words": True, "cache_dir": "", "cache_gb": 8, "mask_cache_gb": 4, "places_keep_days": 30}
_state = {"at": 0.0, "cfg": None}


def _user_dir():
    import folder_paths
    return folder_paths.get_user_directory()


def path():
    return os.path.join(_user_dir(), "h3_royale.json")


def load():
    """Read at most once a second; a file that can't be read is the defaults, with a line saying so."""
    if _state["cfg"] is not None and time.time() - _state["at"] < 1.0:
        return _state["cfg"]
    cfg, p = dict(DEFAULTS), path()
    try:
        with open(p, encoding="utf-8") as f:
            got = json.load(f)
        cfg.update({k: v for k, v in got.items() if k in DEFAULTS})
    except FileNotFoundError:
        try:
            with open(p, "w", encoding="utf-8") as f:
                json.dump(DEFAULTS, f, indent=1)
        except OSError:
            pass
    except (OSError, ValueError) as e:
        print(f"[H3 Royale] {p} can't be read ({e}); using the defaults")
    _state.update(at=time.time(), cfg=cfg)
    return cfg


def keep_words():
    """Off is false, 0, or the text false / off / no / 0, however the file has it written."""
    v = load()["keep_words"]
    if isinstance(v, str):
        return v.strip().lower() not in ("false", "off", "no", "0", "")
    return bool(v)


def cache_dir(sub=""):
    root = str(load()["cache_dir"] or "").strip() or os.path.join(_user_dir(), "h3_royale_cache")
    d = os.path.join(root, sub) if sub else root
    os.makedirs(d, exist_ok=True)
    return d


def trim(folder, gigabytes, suffix=""):
    """Oldest-used files out until the folder is under its size. Files only, not folders inside it."""
    try:
        files = [(e.stat().st_mtime, e.stat().st_size, e.path) for e in os.scandir(folder)
                 if e.is_file() and e.name.endswith(suffix)]
    except OSError:
        return
    total, budget = sum(s for _, s, _ in files), float(gigabytes) * 2**30
    for _, size, p in sorted(files):
        if total <= budget:
            break
        try:
            os.remove(p)
            total -= size
        except OSError:
            pass


def trim_days(folder, days):
    try:
        old = time.time() - float(days) * 86400
        for e in os.scandir(folder):
            if e.is_file() and e.stat().st_mtime < old:
                os.remove(e.path)
    except OSError:
        pass
