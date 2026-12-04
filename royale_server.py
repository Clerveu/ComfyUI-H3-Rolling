"""The Royale results page, served by Comfy itself: http://<comfy>:8188/h3royale

  GET  /h3royale                      the page (royale_page/index.html, read from disk on every request)
  GET  /h3royale/runs                 every run folder in output/h3_royale, newest first
  GET  /h3royale/run/<id>/<file>      royale.json, votes.json, a take's mp4 (range requests work, so video seeks) or a place's png;
                                      ?dl=1 sends it as a download named royale_<id>_<file>
  GET  /h3royale/where                {root, sep}: where the run folders live on the Comfy machine
  POST /h3royale/run/<id>/votes       saves the thumbs and comments as votes.json in the run folder
  POST /h3royale/run/<id>/queue       {arm, take, what: upscale|royale, arms, mode: run|plan}: builds a job from
                                      the run's job.json with that take as the baseline (royale_jobs.py) and
                                      puts it in Comfy's queue
"""
import asyncio
import importlib
import json
import os
import re

from aiohttp import web

import folder_paths

PAGE = os.path.join(os.path.dirname(__file__), "royale_page", "index.html")
RUN_ID = re.compile(r"^[0-9]{8}_[0-9]{6}$")
FILE = re.compile(r"^[A-Za-z0-9_.-]+\.(json|mp4|png)$")


def _root():
    return os.path.join(folder_paths.get_output_directory(), "h3_royale")


def _run_dir(request):
    rid = request.match_info["run"]
    if not RUN_ID.match(rid):
        raise web.HTTPNotFound()
    d = os.path.join(_root(), rid)
    if not os.path.isdir(d):
        raise web.HTTPNotFound()
    return d


_TYPES = {".mp4": "video/mp4", ".png": "image/png", ".json": "application/json"}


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


def register(routes):
    @routes.get("/h3royale")
    async def page(request):
        with open(PAGE, encoding="utf-8") as f:
            return web.Response(text=f.read(), content_type="text/html", headers={"Cache-Control": "no-store"})

    @routes.get("/h3royale/runs")
    async def runs(request):
        out = []
        root = _root()
        for rid in sorted(os.listdir(root) if os.path.isdir(root) else [], reverse=True):
            if not RUN_ID.match(rid):
                continue
            try:
                with open(os.path.join(root, rid, "royale.json"), "rb") as f:
                    raw = f.read()
                m = json.loads(raw)
                # one manifest that isn't the shape expected is left out; it never takes the whole list down
                arms = [a for a in m.get("arms") or [] if isinstance(a, dict)]
                takes = [t for a in arms for t in a.get("takes") or [] if isinstance(t, dict)]
                out.append({"id": rid, "status": m.get("status"), "arms": len(arms), "takes": len(takes),
                            "origin": m.get("origin"),
                            "done": sum(t.get("status") == "done" for t in takes),
                            "what": "; ".join(" | ".join(map(str, a.get("diff") or [])) for a in arms[1:])[:160]})
            except (OSError, ValueError, AttributeError, TypeError):
                continue
        return web.json_response(out, headers={"Cache-Control": "no-store"})

    @routes.get("/h3royale/run/{run}/{file}")
    async def run_file(request):
        name = request.match_info["file"]
        if not FILE.match(name):
            raise web.HTTPNotFound()
        path = os.path.join(_run_dir(request), name)
        if not os.path.isfile(path):
            if name == "votes.json":
                return web.json_response({})
            raise web.HTTPNotFound()
        if name.endswith(".json"):
            # read it and let go at once: a run rewrites royale.json after every take, and on Windows the
            # rewrite can't happen while this file is open
            data = None
            for _ in range(20):
                try:
                    with open(path, "rb") as f:
                        data = f.read()
                    break
                except OSError:
                    await asyncio.sleep(0.05)
            if data is None:
                raise web.HTTPServiceUnavailable()
            return web.Response(body=data, content_type="application/json", headers={"Cache-Control": "no-store"})
        if request.query.get("dl"):
            # ?dl=1: save it instead of playing it, named after the run so takes from different runs don't collide
            rid = request.match_info["run"]
            return await _send_file(request, path, {"Content-Disposition": f'attachment; filename="royale_{rid}_{name}"'})
        return await _send_file(request, path)

    @routes.get("/h3royale/where")
    async def where(request):
        # the run folders' full path on the Comfy machine, for the page's copy-path button
        return web.json_response({"root": os.path.abspath(_root()), "sep": os.sep},
                                 headers={"Cache-Control": "no-store"})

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
        try:
            graph, extra = royale_jobs.build_job(job, man, arm_n, take_i,
                                                 body.get("what"), body.get("arms", ""), body.get("mode", "run"))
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
