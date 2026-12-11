"""The one config file: h3_royale.json in Comfy's user folder, made with its defaults the first time.

    keep_words        true     false = no prompt, storyboard, arm words, place words or plan text is written
                               anywhere (run folders, saved jobs, the console); every setting still is
    cache_dir         ""       where rendered pieces, masks and places are kept; empty = <user folder>/h3_royale_cache
    cache_gb          8        rendered pieces; the oldest go first. 0 = off: nothing is kept, every piece renders fresh
    mask_cache_gb     4        0 = off
    places_keep_days  30       0 = off: a place is kept only in its run folder
    keep_transcripts  true     the Rolling box's dialogue transcripts
    runs_dir          ""       where new runs are saved; empty = <Comfy's output folder>/h3_royale. Runs already in
                               the output folder stay there and stay in the page's list
    default_thumbs    ""       the thumbs a run starts with on the results page, separated by commas, four at most
    blind_new         false    runs started from now on open blind on the results page (blind_new_at: since when)
    told_cache        false    the first Run in Comfy has shown what is kept where, and it was acknowledged
"""
import json
import os
import time

DEFAULTS = {"keep_words": True, "cache_dir": "", "cache_gb": 8, "mask_cache_gb": 4, "places_keep_days": 30,
            "keep_transcripts": True, "told_cache": False, "runs_dir": "", "default_thumbs": "", "blind_new": False,
            "blind_new_at": 0}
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


def save(values):
    """Write the settings the results page sends; only known keys, each checked. -> the settings as now saved."""
    cur = dict(load())
    for k, v in (values or {}).items():
        if k not in DEFAULTS or k == "blind_new_at":
            continue
        if k in ("keep_words", "keep_transcripts", "told_cache"):
            v = bool(v)
        elif k == "blind_new":
            v = bool(v)
            if v and not flag("blind_new"):
                cur["blind_new_at"] = time.time()
        elif k == "default_thumbs":
            v = ", ".join([x.strip() for x in str(v or "").split(",") if x.strip()][:4])
        elif k == "runs_dir":
            v = str(v or "").strip()
            if v:
                if not os.path.isabs(v):
                    raise ValueError("The runs folder has to be a full path, such as D:\\h3_runs.")
                try:
                    os.makedirs(v, exist_ok=True)
                except OSError as e:
                    raise ValueError(f"The runs folder can't be made there: {e.strerror or e}")
        elif k == "cache_dir":
            v = str(v or "").strip()
            if v:
                if not os.path.isabs(v):
                    raise ValueError("The cache folder has to be a full path, such as D:\\h3_cache.")
                try:
                    os.makedirs(v, exist_ok=True)
                except OSError as e:
                    raise ValueError(f"The cache folder can't be made there: {e.strerror or e}")
        elif k == "places_keep_days":
            v = int(float(v))
            if v < 0:
                raise ValueError("Days to keep places can't be below 0 (0 = don't keep them).")
        else:
            v = float(v)
            if v < 0:
                raise ValueError("A cache size can't be below 0 GB (0 = off).")
            v = int(v) if v == int(v) else v
        cur[k] = v
    with open(path(), "w", encoding="utf-8") as f:
        json.dump(cur, f, indent=1)
    _state.update(at=0.0, cfg=None)
    return load()


def keep_words():
    return flag("keep_words")


def flag(k):
    """Off is false, 0, or the text false / off / no / 0, however the file has it written."""
    v = load()[k]
    if isinstance(v, str):
        return v.strip().lower() not in ("false", "off", "no", "0", "")
    return bool(v)


def size(k):
    """A cache's size or days as a number; anything unreadable counts as off."""
    try:
        return max(0.0, float(load()[k]))
    except (TypeError, ValueError):
        return 0.0


def default_runs_dir():
    import folder_paths
    return os.path.join(folder_paths.get_output_directory(), "h3_royale")


def runs_dir():
    """Where a new run's folder is made."""
    return str(load().get("runs_dir") or "").strip() or default_runs_dir()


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
