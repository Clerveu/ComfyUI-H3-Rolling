"""The Royale results page, served by Comfy itself: http://<comfy>:8188/h3royale

  GET  /h3royale                      the page (royale_page/index.html, read from disk on every request)
  GET  /h3royale/page/<file>          the page's own .js and .css files
  GET  /h3royale/old                  the page as it was before v2 (royale_page/old.html)
  GET  /h3royale/runs                 every v2 run in output/h3_royale, newest first, one row each (a run whose
                                      name an older run already has is given a number, kept in its page.json):
                                      id, name, started, finished, status, arms, seeds, takes, done, failed, mode,
                                      still, what, notes, origin, words
       ?since=<rev>                   {boot, rev, runs: the rows that changed after <rev>, ids: every run there is}
  GET  /h3royale/search?q=            {words, hits: {run id: [1 or 0 per word]}}: name, prompt, storyboard, notes,
                                      arm labels, take notes
  GET  /h3royale/run/<id>/<file>      royale.json (with the page's name and notes, a still and a proxy named per
                                      take, and no words when keep_words is off), ratings.json, job.json, a take's
                                      mp4 (range requests work, so video seeks), its .jpg still (made the first time
                                      it is asked for), a place's png; ?dl=1 sends it as a download
  POST /h3royale/run/<id>/meta        {name, notes, place}: kept in page.json in the run folder
  POST /h3royale/run/<id>/rate        {key, patch} or {prefs}: merged into ratings.json; answers with all of it
  POST /h3royale/run/<id>/delete      removes the run folder (not while it is rendering)
  POST /h3royale/run/<id>/control     {stop_after, order}: kept in control.json, which the run reads between
                                      takes (rolling_royale.py)
  GET  /h3royale/run/<id>/frame/<take file>/<n>     frame n of a take as a small jpg (the join strip)
  POST /h3royale/run/<id>/export      {takes: [arm-take], labels: [png data] or [], w, h, label_h, cols or pos: [[col, row]],
                                      canvas: [w, h] or null, sound}: one mp4 of those takes
                                      side by side on one playhead, each under its label; answers {file}
  POST /h3royale/run/<id>/queue       {what: upscale, arm, take}, {what: place, seed}, {what: continue} or
                                      {what: places}: builds a job from the run's job.json (royale_jobs.py) and puts
                                      it in Comfy's queue
  GET  /h3royale/status               {keep_words, cache: {files, bytes}}
  POST /h3royale/cache/clear          empties the piece, mask, place and transcript caches
  POST /h3royale/run/<id>/votes       the old page's ratings (votes.json)
  GET  /h3royale/where                {root, sep}: the folder the runs are saved in, for the pages' Copy path
"""
import asyncio
import base64
import importlib
import json
import os
import re
import shutil
import subprocess
import time

from aiohttp import web

import folder_paths

from . import royale_config, royale_proxy

PAGE_DIR = os.path.join(os.path.dirname(__file__), "royale_page")
RUN_ID = re.compile(r"^[0-9]{8}_[0-9]{6}$")
FILE = re.compile(r"^[A-Za-z0-9_.-]+\.(json|mp4|png|jpg)$")
PAGE_FILE = re.compile(r"^[a-z0-9_.-]+\.(js|css)$")
BOOT = time.time()
CACHES = ("pieces", "masks", "places", "transcripts")

_index = {}                 # run id -> {sig, man, row, hay, body, etag}; man None = not a v2 run
_state = {"rev": 0, "listed": 0.0, "ids": []}
_locks = {}
_stills = asyncio.Semaphore(2)


def _root():
    """Where new runs go."""
    return royale_config.runs_dir()


def _roots():
    """Every folder runs are listed from: the one in Settings, and Comfy's output folder, where runs made before
    the folder was set still are."""
    a, b = _root(), royale_config.default_runs_dir()
    return [a] if os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b)) else [a, b]


def _dir(rid):
    """A run's folder, in whichever of the folders it is."""
    for root in _roots():
        d = os.path.join(root, rid)
        if os.path.isdir(d):
            return d
    return os.path.join(_root(), rid)


def _run_dir(request):
    rid = request.match_info["run"]
    if not RUN_ID.match(rid):
        raise web.HTTPNotFound()
    d = _dir(rid)
    if not os.path.isdir(d):
        raise web.HTTPNotFound()
    return d


def _stat(path):
    try:
        s = os.stat(path)
        return (s.st_mtime_ns, s.st_size)
    except OSError:
        return None


def _read_json(path, tries=4):
    """A run rewrites royale.json after every take, and on Windows a read can land in the middle of the swap:
    tried a few times, then None."""
    for k in range(tries):
        try:
            with open(path, "rb") as f:
                return json.loads(f.read())
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            if k < tries - 1:
                time.sleep(0.02)
    return None


async def _save_json(path, data):
    """Written beside the file and swapped in; False when the swap can't land (the file is held open)."""
    tmp = f"{path}.{os.getpid()}.{time.time_ns()}.tmp"
    landed = False
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
        for _ in range(40):
            try:
                os.replace(tmp, path)
                landed = True
                break
            except PermissionError:
                await asyncio.sleep(0.05)
    except OSError:
        pass
    finally:
        if not landed:
            try:
                os.remove(tmp)
            except OSError:
                pass
    return landed


TRACK = re.compile(r"""\btrack\s+("[^"]*"|'[^']*'|\S+)""", re.I)  # as rolling_royale.hide_track


def _no_words(man):
    """The manifest with what was typed taken out, the way a run made with keep_words off is written: prompt,
    storyboard, arms box, plan, place words, slot words (in settings, diffs and labels), who a lock tracks, what
    each piece was sent, the copies of the pictures and the label of the take the run came from."""
    man.update(prompt="", storyboard="", arms_box="", plan="", privacy="no words")
    man.pop("pictures", None)
    if isinstance(man.get("place"), dict):
        man["place"]["words"] = ""
    for pl in man.get("more_places") or []:
        if isinstance(pl, dict):
            pl["words"] = ""
    if isinstance(man.get("origin"), dict) and man["origin"].get("label") not in (None, "", "baseline"):
        man["origin"]["label"] = "an arm" if man["origin"].get("arm") else "baseline"
    numbered = {}

    def number(k, v):
        return f"(words {numbered.setdefault((k, v), sum(1 for x in numbered if x[0] == k) + 1)})" if v else ""

    def scrub(S):
        if isinstance(S, dict):
            if isinstance(S.get("slots"), dict):
                S["slots"] = {k: number(k, v) if not str(v).startswith("(words ") else v for k, v in sorted(S["slots"].items())}
            if S.get("lock"):
                S["lock"] = TRACK.sub("track (words)", str(S["lock"]))
        return S

    scrub(man.get("baseline"))
    for a in man["arms"]:
        slots = scrub(a.get("settings")).get("slots") or {} if isinstance(a.get("settings"), dict) else {}
        diff = []
        for line in a.get("diff") or []:
            line = str(line)
            m = re.match(r"^\{([a-z])\}: ", line) or re.match(r"^([a-z]) = ", line)
            if m and m.group(1) in slots:
                line = f"{{{m.group(1)}}}: {slots[m.group(1)] or '(empty)'}"
            elif line.startswith("lock "):
                line = TRACK.sub("track (words)", line)
            diff.append(line)
        a["diff"] = diff
        if a.get("n") and not a.get("control"):
            a["label"] = "; ".join((ln[1] + " = " + ln[5:]) if re.match(r"^.[a-z].: ", ln) and ln[0] == "{" else ln for ln in diff)   # as the run writes a label
        for t in a["takes"]:
            t.pop("plan", None)
            for p in t.get("pieces") or []:
                if isinstance(p, dict):
                    p.pop("sent", None)


def _shape(rid, d, keep):
    """royale.json as the page gets it, or None when the folder holds no v2 run."""
    man = _read_json(os.path.join(d, "royale.json"))
    if not isinstance(man, dict) or man.get("v") != 2 or not isinstance(man.get("arms"), list):
        return None
    man["id"] = rid
    man["arms"] = [a for a in man["arms"] if isinstance(a, dict)]
    page = _read_json(os.path.join(d, "page.json"))
    page = page if isinstance(page, dict) else {}
    if isinstance(page.get("name"), str):
        man["name"] = page["name"]
    man["notes"] = page["notes"] if isinstance(page.get("notes"), str) else ""
    try:
        files = set(os.listdir(d))
    except OSError:
        files = set()
    # a run that says it is rendering, last written before this Comfy started: it was cut off
    stale = man.get("status") == "running" and (_stat(os.path.join(d, "royale.json")) or (0,))[0] / 1e9 < BOOT
    if stale:
        man["status"] = "stopped"
    for n, a in enumerate(man["arms"]):
        a["n"] = a.get("n", n)
        a["takes"] = [t for t in a.get("takes") or [] if isinstance(t, dict)]
        for t in a["takes"]:
            if stale and t.get("status") == "rendering":
                t["status"] = "stopped"
            f = t.get("file")
            if t.get("status") == "done" and isinstance(f, str) and f.endswith(".mp4"):
                t["still"] = f[:-4] + ".jpg"
                proxy = f[:-4] + ".proxy.mp4"
                t["proxy"] = proxy if proxy in files else None
    man["places"] = [p for p in man.get("places") or [] if isinstance(p, dict)]
    if "place" in page:
        for p in man["places"]:
            p["used"] = p.get("seed") == page["place"]
    ctl = _read_json(os.path.join(d, "control.json")) if man.get("status") in ("running", "stopped") else None
    ctl = ctl if isinstance(ctl, dict) else {}
    man["control"] = ctl if man.get("status") == "running" else {}
    # ended by Pause run (the take that was rendering finished), not cut off
    man["paused"] = (man.get("status") == "stopped" and not stale and bool(ctl.get("stop_after"))
                     and not any(t.get("status") == "stopped" for a in man["arms"] for t in a["takes"]))
    man["has_job"] = "job.json" in files
    man["words"] = keep and man.get("privacy") != "no words"
    if not man["words"]:
        _no_words(man)
    return man


def _row(man):
    takes = [t for a in man["arms"] for t in a["takes"]]
    first = next((t for t in takes if t.get("status") == "done" and t.get("still")), None)
    place = next((p for p in man["places"] if p.get("file")), None)
    return {"id": man["id"], "name": man.get("name") or "", "started": man.get("started"), "finished": man.get("finished"),
            "status": man.get("status"), "arms": len(man["arms"]), "seeds": max([len(a["takes"]) for a in man["arms"]] or [0]),
            "takes": len(takes), "done": sum(t.get("status") == "done" for t in takes),
            "failed": sum(t.get("status") == "failed" for t in takes), "mode": man.get("mode") or "run",
            "still": first["still"] if first else place["file"] if place else None,
            "what": re.sub(r"\s+", " ", re.sub(r"[{}<>]", "", str(man.get("prompt") or ""))).strip()[:90],
            "notes": man["notes"], "origin": man.get("origin"), "words": man["words"], "paused": man["paused"]}


def _entry(rid):
    d = _dir(rid)
    keep = royale_config.keep_words()
    sig = (_stat(os.path.join(d, "royale.json")), _stat(os.path.join(d, "page.json")),
           _stat(os.path.join(d, "ratings.json")), keep, _stat(os.path.join(d, "control.json")))
    e = _index.get(rid)
    if e and e["sig"] == sig:
        return e
    man = _shape(rid, d, keep) if sig[0] else None
    if man is None:
        if e and e["man"] is not None and sig[0]:
            return e                       # caught mid-rewrite: what was read last stands until the next look
        e = _index[rid] = {"sig": sig, "man": None}
        return e
    row = _row(man)
    rates = _read_json(os.path.join(d, "ratings.json"))
    notes = [str(v.get("note") or "") for k, v in rates.items() if isinstance(v, dict) and k != "_"] if isinstance(rates, dict) else []
    hay = " ".join([row["name"], row["notes"], str(row["status"]), str(man.get("prompt") or ""), str(man.get("storyboard") or ""),
                    " ".join(str(a.get("label") or "") for a in man["arms"]), " ".join(notes)]).lower()
    changed = not e or e.get("row") != row
    if changed:
        _state["rev"] += 1
    e = _index[rid] = {"sig": sig, "man": man, "row": row, "hay": hay, "rev": _state["rev"] if changed else e["rev"],
                       "body": json.dumps(man).encode("utf-8"), "etag": '"%x"' % (hash(sig) & 0xffffffffffff)}
    return e


def _list():
    """Every v2 run, newest first. The folder is looked at no more than once a second."""
    if time.time() - _state["listed"] > 1.0:
        names = set()
        for root in _roots():
            try:
                names.update(x for x in os.listdir(root) if RUN_ID.match(x))
            except OSError:
                pass
        for gone in set(_index) - set(names):
            del _index[gone]
        _state["ids"] = [rid for rid in sorted(names, reverse=True) if _entry(rid)["man"] is not None]
        _number(_state["ids"])
        _state["listed"] = time.time()
    return [_index[rid] for rid in _state["ids"] if rid in _index and _index[rid]["man"] is not None]


def _number(ids):
    """A run whose name an older run already has gets a number after it ("Den test 2"), written once into its
    page.json the way a rename is, so same-named runs stay apart and a search for the name finds them all. A name
    the user gave a run on the page is left alone."""
    taken = {_index[rid]["row"]["name"].lower() for rid in ids}
    seen = set()
    for rid in reversed(ids):                      # oldest first: the first run of a name keeps it as it is
        name = _index[rid]["row"]["name"]
        if not name:
            continue
        if name.lower() not in seen:
            seen.add(name.lower())
            continue
        d = _dir(rid)
        page = _read_json(os.path.join(d, "page.json"))
        page = page if isinstance(page, dict) else {}
        if isinstance(page.get("name"), str):
            continue
        n = 2
        while f"{name} {n}".lower() in taken:
            n += 1
        page["name"] = f"{name} {n}"
        try:
            tmp = os.path.join(d, f"page.json.{os.getpid()}.tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(page, f, indent=1)
            os.replace(tmp, os.path.join(d, "page.json"))
        except OSError:
            continue
        taken.add(page["name"].lower())
        seen.add(page["name"].lower())
        _entry(rid)


def _forget(rid=None):
    _state["listed"] = 0.0
    if rid:
        _index.pop(rid, None)


def _json(data, status=200):
    return web.json_response(data, status=status, headers={"Cache-Control": "no-store"})


def _fail(msg, status=400):
    return _json({"error": msg}, status)


_TYPES = {".mp4": "video/mp4", ".png": "image/png", ".jpg": "image/jpeg", ".json": "application/json"}


async def _send_file(request, path, extra=None):
    """Send a file in plain chunks, with byte ranges. Not aiohttp's FileResponse: on Windows that goes through
    the system's sendfile, and video downloads were seen to hang with headers sent and no bytes (12-04)."""
    size = os.path.getsize(path)
    start, end, status = 0, size - 1, 200
    rng = request.headers.get("Range", "")
    m = re.match(r"bytes=(\d*)-(\d*)$", rng.strip())
    if m and (m.group(1) or m.group(2)) and size:
        if m.group(1):
            start = int(m.group(1))
            end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
        else:
            start = max(0, size - int(m.group(2)))
        if start > end or start >= size:
            return web.Response(status=416, headers={"Content-Range": f"bytes */{size}"})
        status = 206
    length = end - start + 1 if size else 0
    headers = {"Content-Type": _TYPES.get(os.path.splitext(path)[1].lower(), "application/octet-stream"),
               "Accept-Ranges": "bytes", "Content-Length": str(length)}
    if status == 206:
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    headers.update(extra or {})
    resp = web.StreamResponse(status=status, headers=headers)
    await resp.prepare(request)
    if request.method == "HEAD" or not length:
        return resp
    try:
        with open(path, "rb") as f:
            f.seek(start)
            left = length
            while left > 0:
                chunk = f.read(min(262144, left))
                if not chunk:
                    break
                await resp.write(chunk)
                left -= len(chunk)
        await resp.write_eof()
    except (ConnectionError, asyncio.CancelledError, OSError):
        pass  # the browser dropped the player; nothing to finish
    return resp


def _frame(video, out, n, fps):
    """Frame n of a take as a 270 px tall jpg."""
    exe = shutil.which("ffmpeg")
    if exe is None:
        return False
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmp = out[:-4] + ".tmp.jpg"
    r = subprocess.run([exe, "-v", "error", "-y", "-ss", f"{max(0, n) / fps:.4f}", "-i", video, "-frames:v", "1",
                        "-vf", "scale=-2:270", "-q:v", "4", tmp])
    if r.returncode != 0 or not os.path.isfile(tmp):
        return False
    os.replace(tmp, out)
    return True


def _export(d, files, labels, w, h, lh, pos, canvas, sound, out):
    """One mp4: each take scaled into a w x h box under its label (a picture lh tall; none when lh is 0), each at its
    (column, row) in pos, all on one playhead, centred on a canvas of a set size when one is given; the sound is the
    first take's, or none. Returns "" or what went wrong."""
    exe = shutil.which("ffmpeg")
    if exe is None:
        return "ffmpeg isn't installed on the Comfy machine"
    n, cmd, graph, tmp = len(files), [exe, "-v", "error", "-y"], [], []
    try:
        for f in files:
            cmd += ["-i", os.path.join(d, f)]
        for k, png in enumerate(labels):
            path = os.path.join(d, f"export_label_{os.getpid()}_{k}.png")
            with open(path, "wb") as f:
                f.write(png)
            tmp.append(path)
            cmd += ["-i", path]
        for k in range(n):
            box = f"[{k}:v]fps=24,scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h + lh}:(ow-iw)/2:{lh}+({h}-ih)/2:black,setsar=1"
            graph.append(f"{box}[p{k}];[{n + k}:v]scale={w}:{lh}[l{k}];[p{k}][l{k}]overlay=0:0[t{k}]" if lh else f"{box}[t{k}]")
        if n == 1:
            graph.append("[t0]null[g]")
        else:
            layout = "|".join(f"{c * w}_{r * (h + lh)}" for c, r in pos)
            graph.append("".join(f"[t{k}]" for k in range(n)) + f"xstack=inputs={n}:layout={layout}:fill=black[g]")
        graph.append(f"[g]pad={canvas[0]}:{canvas[1]}:(ow-iw)/2:(oh-ih)/2:black[out]" if canvas else "[g]null[out]")
        part = out[:-4] + ".tmp.mp4"
        cmd += ["-filter_complex", ";".join(graph), "-map", "[out]"] + (["-map", "0:a?"] if sound else []) + ["-c:v", "libx264", "-preset", "veryfast",
                "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", part]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0 or not os.path.isfile(part):
            return "ffmpeg couldn't make the video: " + (r.stderr or "").strip()[-300:]
        os.replace(part, out)
        return ""
    finally:
        for path in tmp:
            try:
                os.remove(path)
            except OSError:
                pass


def _cache_size():
    files = size = 0
    for sub in CACHES:
        try:
            for e in os.scandir(os.path.join(royale_config.cache_dir(), sub)):
                if e.is_file():
                    files += 1
                    size += e.stat().st_size
        except OSError:
            pass
    return {"files": files, "bytes": size}


def register(routes):
    def static(name, kind):
        async def handler(request):
            with open(os.path.join(PAGE_DIR, name), encoding="utf-8") as f:
                return web.Response(text=f.read(), content_type=kind, headers={"Cache-Control": "no-store"})
        return handler

    routes.get("/h3royale")(static("index.html", "text/html"))
    routes.get("/h3royale/old")(static("old.html", "text/html"))

    @routes.get("/h3royale/page/{file}")
    async def page_file(request):
        name = request.match_info["file"]
        if not PAGE_FILE.match(name) or not os.path.isfile(os.path.join(PAGE_DIR, name)):
            raise web.HTTPNotFound()
        return await static(name, "text/css" if name.endswith(".css") else "application/javascript")(request)

    @routes.get("/h3royale/howto")
    async def howto(request):
        # a sheet as it is on disk right now (the How To boxes, web/h3_royale_boxes.js): the cheat sheet, or with
        # ?sheet=storyboard the storyboard guide
        name = "STORYBOARD_GUIDE.md" if request.query.get("sheet") == "storyboard" else "ROYALE_CHEATSHEET.md"
        try:
            with open(os.path.join(os.path.dirname(__file__), name), encoding="utf-8") as f:
                return web.Response(text=f.read(), content_type="text/plain", headers={"Cache-Control": "no-store"})
        except OSError:
            raise web.HTTPNotFound()

    @routes.get("/h3royale/run/{run}/open")
    async def open_run(request):
        """What web/h3_royale_open.js needs to show a run, or one take of it, in an unsaved Comfy tab: the run's
        canvas if it saved one, the node's settings as queued, and for a take what to lay over them."""
        from . import royale_jobs
        importlib.reload(royale_jobs)
        d = _run_dir(request)
        man = _read_json(os.path.join(d, "royale.json"))
        if not isinstance(man, dict):
            return _fail("couldn't read this run's royale.json", 404)
        out = {"run": request.match_info["run"], "name": man.get("name") or request.match_info["run"],
               "canvas": _read_json(os.path.join(d, "canvas.json")) if man.get("canvas") else None,
               "settings": None, "take": None}
        job = _read_json(os.path.join(d, "job.json"))
        try:  # the node's settings as the run was queued with them: for a run that has no canvas
            st = job["prompt"][str(job["node_id"])]["inputs"].get("settings")
            out["settings"] = json.loads(st) if isinstance(st, str) else st
        except (KeyError, TypeError, ValueError):
            pass
        if request.query.get("arm") not in (None, ""):
            try:
                out["take"] = royale_jobs.open_take(man, int(request.query["arm"]), int(request.query.get("take", 0)))
            except (ValueError, KeyError, TypeError) as e:
                return _fail(str(e) if isinstance(e, ValueError) else f"this run's royale.json isn't in the shape expected ({type(e).__name__}: {e})")
        elif out["canvas"] is None and man.get("privacy") != "no words" and man.get("words") is not False:
            out["take"] = {"patch": {}, "prompt": man.get("prompt", ""), "storyboard": man.get("storyboard", ""), "encoder": None, "notes": []}
        if not royale_config.keep_words():  # the switch is off now: a run recorded with words is shown without them
            from . import rolling_royale
            out["settings"] = None
            if out["canvas"] is not None:
                out["canvas"] = rolling_royale.blank_canvas(out["canvas"])
            if out["take"]:
                out["take"]["prompt"] = out["take"]["storyboard"] = None
                if "track" in str(out["take"]["patch"].get("lock") or ""):
                    del out["take"]["patch"]["lock"]
        return _json(out)

    @routes.get("/h3royale/runs")
    async def runs(request):
        entries = _list()
        if "since" not in request.query:
            return _json([e["row"] for e in entries])
        try:
            since = int(request.query["since"])
        except ValueError:
            since = 0
        return _json({"boot": BOOT, "rev": _state["rev"], "ids": [e["row"]["id"] for e in entries],
                      "runs": [e["row"] for e in entries if e["rev"] > since]})

    @routes.get("/h3royale/search")
    async def search(request):
        words = [w for w in request.query.get("q", "").lower().split() if w][:12]
        hits = {}
        for e in _list():
            got = [int(w in e["hay"]) for w in words]
            if any(got):
                hits[e["row"]["id"]] = got
        return _json({"words": words, "hits": hits})

    @routes.get("/h3royale/where")
    async def where(request):
        rid = request.query.get("run", "")
        return _json({"root": os.path.dirname(_dir(rid)) if RUN_ID.match(rid) else _root(), "sep": os.sep})

    @routes.get("/h3royale/status")
    async def status(request):
        size = await asyncio.get_running_loop().run_in_executor(None, _cache_size)
        return _json({"keep_words": royale_config.keep_words(), "cache": size})

    @routes.get("/h3royale/settings")
    async def settings_get(request):
        return _json({"settings": royale_config.load(), "defaults": royale_config.DEFAULTS, "cache_path": royale_config.cache_dir(),
                      "runs_path": _root()})

    @routes.post("/h3royale/settings")
    async def settings_set(request):
        try:
            got = royale_config.save(await request.json())
        except (ValueError, TypeError) as e:
            return _json({"error": str(e)}, status=400)
        return _json({"settings": got, "defaults": royale_config.DEFAULTS})

    @routes.post("/h3royale/cache/clear")
    async def cache_clear(request):
        def clear():
            gone = 0
            for sub in CACHES:
                try:
                    for e in os.scandir(os.path.join(royale_config.cache_dir(), sub)):
                        if e.is_file():
                            try:
                                os.remove(e.path)
                                gone += 1
                            except OSError:
                                pass
                except OSError:
                    pass
            return gone
        gone = await asyncio.get_running_loop().run_in_executor(None, clear)
        return _json({"ok": True, "removed": gone, "cache": _cache_size()})

    @routes.get("/h3royale/run/{run}/{file}")
    async def run_file(request):
        name, rid = request.match_info["file"], request.match_info["run"]
        if not FILE.match(name):
            raise web.HTTPNotFound()
        d = _run_dir(request)
        path = os.path.join(d, name)
        if name == "royale.json":
            e = _entry(rid)
            if e["man"] is None:
                raise web.HTTPNotFound()
            if request.headers.get("If-None-Match") == e["etag"]:
                return web.Response(status=304, headers={"ETag": e["etag"], "Cache-Control": "no-cache"})
            return web.Response(body=e["body"], content_type="application/json",
                                headers={"ETag": e["etag"], "Cache-Control": "no-cache"})
        if name.endswith(".json"):
            if name == "job.json" and not royale_config.keep_words():
                return _fail("keep_words is off, so a run's saved job isn't shown", 403)
            data = _read_json(path)
            if data is None:
                if name in ("votes.json", "ratings.json"):
                    return _json({})
                raise web.HTTPNotFound()
            return _json(data)
        if re.match(r"^picture_\d+\.jpg$", name) and not (_entry(rid)["man"] or {}).get("words"):
            raise web.HTTPNotFound()   # a copy of a picture the run was handed: not shown with words not kept
        if name.endswith(".jpg") and not os.path.isfile(path):
            # a take's still, made the first time it is asked for: its middle frame
            video = path[:-4] + ".mp4"
            if not os.path.isfile(video):
                raise web.HTTPNotFound()
            man = _entry(rid)["man"] or {}
            take = next((t for a in man.get("arms") or [] for t in a["takes"] if t.get("file") == name[:-4] + ".mp4"), {})
            async with _stills:
                if not os.path.isfile(path):
                    await asyncio.get_running_loop().run_in_executor(
                        None, royale_proxy.make_still, video, int(take.get("frames") or 0) // 2, int(man.get("fps") or 24))
        if not os.path.isfile(path):
            raise web.HTTPNotFound()
        if request.query.get("dl"):
            # ?dl=1: save it instead of playing it, named after the run so takes from different runs don't collide
            return await _send_file(request, path, {"Content-Disposition": f'attachment; filename="royale_{rid}_{name}"'})
        return await _send_file(request, path)

    @routes.post("/h3royale/run/{run}/meta")
    async def meta(request):
        d, rid = _run_dir(request), request.match_info["run"]
        try:
            body = await request.json()
        except (ValueError, RecursionError):
            body = None
        if not isinstance(body, dict):
            return _fail("the request wasn't readable")
        async with _locks.setdefault(rid, asyncio.Lock()):
            page = _read_json(os.path.join(d, "page.json"))
            page = page if isinstance(page, dict) else {}
            for key in ("name", "notes"):
                if isinstance(body.get(key), str):
                    page[key] = body[key].strip()[:2000]
            if "place" in body:
                page["place"] = body["place"] if isinstance(body["place"], int) else None
            if not await _save_json(os.path.join(d, "page.json"), page):
                return _fail("couldn't save it (the run folder can't be written)", 503)
        _forget()
        return _json({"ok": True, "row": (_entry(rid).get("row"))})

    @routes.post("/h3royale/run/{run}/rate")
    async def rate(request):
        d, rid = _run_dir(request), request.match_info["run"]
        try:
            body = await request.json()
        except (ValueError, RecursionError):
            body = None
        if not isinstance(body, dict) or len(json.dumps(body)) > 20000:
            return _fail("the rating wasn't readable")
        async with _locks.setdefault(rid, asyncio.Lock()):
            rates = _read_json(os.path.join(d, "ratings.json"))
            rates = rates if isinstance(rates, dict) else {}
            key, patch = body.get("key"), body.get("patch")
            if isinstance(key, str) and re.match(r"^\d+-\d+$", key) and isinstance(patch, dict):
                rates[key] = dict(rates.get(key) if isinstance(rates.get(key), dict) else {}, **patch)
            if isinstance(body.get("prefs"), dict):
                rates["_"] = dict(rates.get("_") if isinstance(rates.get("_"), dict) else {}, **body["prefs"])
            if not await _save_json(os.path.join(d, "ratings.json"), rates):
                return _fail("couldn't save the rating (the run folder can't be written)", 503)
        return _json(rates)

    @routes.post("/h3royale/run/{run}/control")
    async def control(request):
        d, rid = _run_dir(request), request.match_info["run"]
        try:
            body = await request.json()
        except (ValueError, RecursionError):
            body = None
        if not isinstance(body, dict):
            return _fail("the request wasn't readable")
        async with _locks.setdefault(rid, asyncio.Lock()):
            ctl = _read_json(os.path.join(d, "control.json"))
            ctl = ctl if isinstance(ctl, dict) else {}
            if "stop_after" in body:
                ctl["stop_after"] = bool(body["stop_after"])
            if isinstance(body.get("order"), list):
                ctl["order"] = [k for k in body["order"] if isinstance(k, str) and re.match(r"^\d+-\d+$", k)][:5000]
            if not await _save_json(os.path.join(d, "control.json"), ctl):
                return _fail("couldn't save it (the run folder can't be written)", 503)
        return _json(ctl)

    @routes.get("/h3royale/run/{run}/frame/{file}/{n}")
    async def frame(request):
        d, name = _run_dir(request), request.match_info["file"]
        try:
            n = int(request.match_info["n"])
        except ValueError:
            raise web.HTTPNotFound()
        if not FILE.match(name) or not name.endswith(".mp4") or not os.path.isfile(os.path.join(d, name)) or not 0 <= n < 100000:
            raise web.HTTPNotFound()
        out = os.path.join(d, "frames", f"{name[:-4]}_{n}.jpg")
        if not os.path.isfile(out):
            fps = int((_entry(request.match_info["run"])["man"] or {}).get("fps") or 24)
            async with _stills:
                if not os.path.isfile(out):
                    await asyncio.get_running_loop().run_in_executor(None, _frame, os.path.join(d, name), out, n, fps)
        if not os.path.isfile(out):
            raise web.HTTPNotFound()
        return await _send_file(request, out, {"Cache-Control": "max-age=86400"})

    @routes.post("/h3royale/run/{run}/export")
    async def export(request):
        d, rid = _run_dir(request), request.match_info["run"]
        man = _entry(rid)["man"]
        try:
            body = await request.json()
            keys, w, h, lh = list(body["takes"]), int(body["w"]), int(body["h"]), int(body["label_h"])
            labels = [base64.b64decode(str(x).split(",", 1)[-1]) for x in body["labels"]] if lh else []
            if body.get("pos") is not None:
                pos = [(int(c), int(r)) for c, r in body["pos"]]
            else:
                cols = int(body["cols"])
                pos = [(k % cols, k // cols) for k in range(len(keys))] if cols >= 1 else []
            canvas = [int(x) for x in body["canvas"]] if body.get("canvas") else None
            sound = bool(body.get("sound", True))
        except (ValueError, KeyError, TypeError, RecursionError, ZeroDivisionError):
            return _fail("the export request wasn't readable")
        if man is None or not 1 <= len(keys) <= 12 or len(labels) != (len(keys) if lh else 0) or len(pos) != len(keys) \
                or len(set(pos)) != len(pos) or any(not (0 <= c < 12 and 0 <= r < 12) for c, r in pos):
            return _fail("an export is 1 to 12 takes of one run, each in its own spot")
        gw, gh = (1 + max(c for c, _ in pos)) * w, (1 + max(r for _, r in pos)) * (h + lh)
        if w % 2 or h % 2 or lh % 2 or not (64 <= w <= 3840 and 64 <= h <= 3840 and (lh == 0 or 16 <= lh <= 200)) \
                or sum(map(len, labels)) > 8_000_000 or gw > 7680 or gh > 7680:
            return _fail("the export's sizes are out of range")
        if canvas and (len(canvas) != 2 or canvas[0] % 2 or canvas[1] % 2 or not (gw <= canvas[0] <= 7680 and gh <= canvas[1] <= 7680)):
            return _fail("the export's size is smaller than its takes, or out of range")
        files = []
        for key in keys:
            m = re.match(r"^(\d+)-(\d+)$", str(key))
            arm = next((a for a in man["arms"] if m and a.get("n") == int(m.group(1))), None)
            take = arm["takes"][int(m.group(2))] if arm and int(m.group(2)) < len(arm["takes"]) else None
            if not take or take.get("status") != "done" or not os.path.isfile(os.path.join(d, str(take.get("file")))):
                return _fail(f"take {key} isn't finished, so it can't be in the export")
            files.append(take["file"])
        stem, k = f"export_{time.strftime('%H%M%S')}", 1
        name = stem + ".mp4"
        while os.path.exists(os.path.join(d, name)):      # several videos of one export land in the same second
            k += 1
            name = f"{stem}_{k}.mp4"
        err = await asyncio.get_running_loop().run_in_executor(None, _export, d, files, labels, w, h, lh, pos, canvas, sound, os.path.join(d, name))
        return _fail(err, 500) if err else _json({"ok": True, "file": name})

    @routes.post("/h3royale/run/{run}/delete")
    async def delete(request):
        d, rid = _run_dir(request), request.match_info["run"]
        e = _entry(rid)
        if e["man"] is not None and e["man"].get("status") == "running":
            return _fail("This run is still rendering. Stop it first, then delete it.", 409)
        if os.path.dirname(os.path.realpath(d)) not in [os.path.realpath(r) for r in _roots()]:
            raise web.HTTPNotFound()
        # moved aside first: on Windows that only works when no file of the run is open, so a run is deleted
        # whole or not at all
        gone = f"{d}.deleting"
        for k in range(12):
            try:
                os.rename(d, gone)
                break
            except OSError:
                if k == 11:
                    return _fail("A file of this run is open somewhere (a player, or Comfy still writing it). Close it and delete again.", 503)
                await asyncio.sleep(0.3)
        _forget(rid)
        await asyncio.get_running_loop().run_in_executor(None, lambda: shutil.rmtree(gone, ignore_errors=True))
        return _json({"ok": True})

    @routes.post("/h3royale/run/{run}/queue")
    async def queue(request):
        import aiohttp

        from . import royale_jobs
        importlib.reload(royale_jobs)
        d = _run_dir(request)

        def fail(msg, status=400):
            return web.json_response({"error": msg}, status=status)
        try:
            body = await request.json()
            with open(os.path.join(d, "royale.json"), "rb") as f:
                man = json.loads(f.read())
        except (OSError, ValueError, RecursionError):
            return fail("couldn't read the request or this run's royale.json")
        if not isinstance(body, dict) or not isinstance(man, dict):
            return fail("the request and this run's royale.json both have to be JSON objects")
        try:
            with open(os.path.join(d, "job.json"), "rb") as f:
                job = json.loads(f.read())
        except (OSError, ValueError):
            return fail("This run has no saved job, so a new render can't be started from it. Runs made from now on have one.", 409)
        try:
            arm_n, take_i = int(body.get("arm", -1)), int(body.get("take", -1))
        except (ValueError, TypeError, OverflowError):
            return fail("arm and take have to be whole numbers")
        if not royale_config.keep_words():
            return fail("keep_words is off, so nothing is started from a run's saved words", 403)
        what = body.get("what")
        try:
            if what == "place":   # a places-only run, started for real in the place that was picked
                graph, extra = royale_jobs.build_place_job(job, man, body.get("seed"))
            elif what == "continue":   # a stopped or paused run, queued again as it was
                graph, extra = royale_jobs.build_continue_job(job, man)
                canvas = _read_json(os.path.join(d, "canvas.json")) if man.get("canvas") else None
                if isinstance(canvas, dict):   # so the new run keeps its canvas too
                    extra["workflow"] = canvas
            elif what == "places":   # four more candidate places
                graph, extra = royale_jobs.build_more_places_job(job, man)
            elif what == "upscale":
                graph, extra = royale_jobs.build_job(job, man, arm_n, take_i)
            else:
                return fail(f"don't know how to start '{what}'")
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as e:
            return fail(str(e) if isinstance(e, ValueError) else f"this run's saved job or royale.json isn't in the shape expected ({type(e).__name__}: {e})")
        url = f"http://127.0.0.1:{request.url.port or 8188}/prompt"
        try:
            async with aiohttp.ClientSession() as s:
                async with s.post(url, json={"prompt": graph, "client_id": "h3royale",
                                             "extra_data": {"extra_pnginfo": extra}}) as r:
                    data = await r.json(content_type=None)
                    if r.status != 200:
                        err = data.get("error") if isinstance(data, dict) else None
                        msg = (err.get("message") if isinstance(err, dict) else str(err or data))[:400]
                        nodes_err = data.get("node_errors") if isinstance(data, dict) else None
                        if nodes_err:
                            msg += " | " + "; ".join(f"{k}: " + ", ".join(e.get("details", e.get("message", "")) for e in v.get("errors", []))
                                                     for k, v in nodes_err.items())[:600]
                        return fail("Comfy didn't take the job: " + msg)
        except (aiohttp.ClientError, ValueError) as e:
            return fail(f"couldn't reach Comfy's queue: {e}", 502)
        if not isinstance(data, dict):
            return fail("Comfy answered the queue request with something that isn't a job receipt", 502)
        return web.json_response({"ok": True, "prompt_id": data.get("prompt_id"), "number": data.get("number"),
                                  "node_id": str(job["node_id"])})

    @routes.post("/h3royale/run/{run}/votes")
    async def votes(request):
        d = _run_dir(request)
        try:
            data = await request.json()
        except (ValueError, RecursionError):
            return web.json_response({"error": "the ratings weren't readable JSON"}, status=400)
        if not isinstance(data, dict) or len(json.dumps(data)) > 200000:
            return web.json_response({"error": "the ratings have to be one JSON object under 200 KB"}, status=400)
        tmp = os.path.join(d, f"votes.json.{os.getpid()}.{id(request)}.tmp")  # its own name: two saves at once don't share one
        landed = False
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=1)
            for _ in range(40):
                try:
                    os.replace(tmp, os.path.join(d, "votes.json"))
                    landed = True
                    break
                except PermissionError:
                    await asyncio.sleep(0.05)
        except OSError:
            pass
        finally:
            if not landed:  # nothing half-written is left in the run folder
                try:
                    os.remove(tmp)
                except OSError:
                    pass
        if not landed:
            return web.json_response({"error": "couldn't save the ratings (votes.json is held open or the folder can't be written)"}, status=503)
        return web.json_response({"ok": True})
