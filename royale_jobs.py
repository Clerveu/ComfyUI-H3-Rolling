"""Start a new Royale run from an old one (the results page's "Upscale", "Use this place", "Continue" and
"Four more"), and hand a take to the node's page as a new baseline ("Royale from this take": open_take).

Every run saves the Comfy job it was started with as job.json in its folder: the whole graph, so the pictures,
text encoder and VAEs that were wired into the node come along. build_job() takes that saved job and one take
of the run, and returns the same job with the Royale node's own settings replaced by that take's settings, so
that take becomes arm 0 (the baseline) of the new run. Its pieces are in the piece cache, so the baseline costs
almost nothing and only the upscale renders.

No Comfy imports here, so it can be tested on its own.
"""
import copy
import json
import re

try:
    from . import royale_fields
except ImportError:  # run on its own, outside the pack
    import royale_fields

ASPECTS = royale_fields.ASPECTS
SLOT = re.compile(r"\{([a-z])(?::([^{}]*))?\}")  # the same slots as rolling_royale


def fill_slots(text, values):
    def sub(m):
        if m.group(1) in values:
            return values[m.group(1)]
        return (m.group(2) or "").strip()
    return SLOT.sub(sub, text or "")


def _graph(job, manifest):
    """The saved job's graph, a copy, and its Royale node's id. Raises ValueError with words for the page."""
    graph = copy.deepcopy(job["prompt"])
    nid = str(job["node_id"])
    if nid not in graph or graph[nid].get("class_type") != "H3RollingRoyale":
        raise ValueError("the saved job has no Royale node in it")
    if job.get("v") != 2:
        raise ValueError("this run was saved by an older build of the node, and its job can't be started again from here")
    if job.get("words") is False or manifest.get("privacy") == "no words":
        raise ValueError("this run's words weren't kept (keep_words is off in h3_royale.json), so there is no prompt "
                         "to render again")
    return graph, nid


def _settings(graph, nid):
    st = graph[nid]["inputs"].get("settings") or {}
    return dict(json.loads(st) if isinstance(st, str) else st)


def _base(job, manifest):
    """What a run started from a take was handed beside its job (an exact size, RefMod weights), to hand over
    again. Raises ValueError when the run had one and its job doesn't say what it was."""
    if "base" in job:
        return job["base"] or {}
    if (manifest.get("origin") or {}).get("what") in ("upscale", "royale"):
        raise ValueError("this run was started from a take by an earlier build, which didn't save all of what it was "
                         "started with. Start it from that take again instead.")
    return {}


def build_job(job, manifest, arm_n, take_i):
    """-> (graph, extra_pnginfo): a two-row run, the take and the take with the upscale pass. Raises ValueError
    with words for the page."""
    graph, nid = _graph(job, manifest)
    arm = next((a for a in manifest["arms"] if a["n"] == arm_n), None)
    if arm is None or not 0 <= take_i < len(arm["takes"]):
        raise ValueError("no such take in this run")
    take, S = arm["takes"][take_i], arm["settings"]
    if take.get("status") != "done":
        raise ValueError("that take isn't finished")
    if S.get("upscale"):
        raise ValueError("that take was already rendered with the upscale pass")
    i = graph[nid]["inputs"]
    st = _settings(graph, nid)
    st.update(royale_fields.settings_of(S, take["seed"]))
    # the slots are written into the words, so the take's own wording is the new baseline
    slots = S.get("slots") or {}
    i["prompt"] = fill_slots(manifest.get("prompt", ""), slots)
    i["storyboard"] = fill_slots(manifest.get("storyboard", ""), slots)
    st["arms"], st["seeds_per_arm"] = "upscale = on", 1
    # the place the old run was made in stays the place: its seed is pinned, since place_seed = -1 would follow
    # this take's own seed
    used = next((p for p in manifest.get("places") or [] if p.get("used")), None)
    if used:
        st["place_seed"] = int(used["seed"])
    st["mode"] = "run"
    if S.get("encoder"):  # the take's text encoder goes into the loader that is wired to the node
        try:
            graph[str(i["clip"][0])]["inputs"]["clip_name"] = S["encoder"]
        except (KeyError, IndexError, TypeError):
            pass
    base = {}
    if S.get("refmods"):  # the take's RefMod weights, handed over beside the job: the stack in it has the old baseline's
        base["refmods"] = S["refmods"]
    if S.get("aspect") and not S.get("exact"):
        st["aspect_ratio"], st["megapixels"] = S["aspect"], float(S["mp"])
    else:  # an exact size: handed over beside the job
        w, h = int(S["width"]), int(S["height"])
        base["exact"] = [w, h]
        # and the two fields set to the nearest match, so an arm that says mp = or aspect = starts from this shape
        st["aspect_ratio"] = min(ASPECTS, key=lambda k: abs(ASPECTS[k][0] / ASPECTS[k][1] - w / h))
        st["megapixels"] = max(0.1, round(w * h / (1024 * 1024), 2))
    i["settings"] = st
    diff = arm.get("diff") or []
    origin = {"run": manifest["id"], "arm": arm_n, "take": take_i, "seed": int(take["seed"]), "what": "upscale",
              "label": "baseline" if arm_n == 0 else " | ".join(diff), "file": take.get("file")}
    return graph, {"h3royale_origin": origin, "h3royale_base": base}


def slot_defaults(text, values):
    """The words with each slot an arm filled given that arm's words as its default: {a: old} -> {a: new}."""
    return SLOT.sub(lambda m: "{%s: %s}" % (m.group(1), values[m.group(1)]) if m.group(1) in values else m.group(0), text or "")


def open_take(manifest, arm_n, take_i):
    """One take of a run, as what the node's page needs to show it as a new baseline (web/h3_royale_open.js puts
    it onto the Royale node of an unsaved tab; nothing is queued). -> {"patch": settings to lay over the node's,
    "prompt", "storyboard" (None when the run's words weren't kept), "encoder", "notes": what the node can't hold}.
    Raises ValueError with words for the page."""
    arm = next((a for a in manifest.get("arms") or [] if a.get("n") == arm_n), None)
    if arm is None or not 0 <= take_i < len(arm["takes"]):
        raise ValueError("no such take in this run")
    take, S = arm["takes"][take_i], arm["settings"]
    patch = royale_fields.settings_of(S, take["seed"])
    patch["arms"] = ""
    used = next((p for p in manifest.get("places") or [] if p.get("used")), None)
    if used:  # the place the run was made in stays the place: place_seed = -1 would follow this take's seed
        patch["place_seed"] = int(used["seed"])
    notes = []
    if S.get("aspect") and not S.get("exact"):
        patch["aspect_ratio"], patch["megapixels"] = S["aspect"], float(S["mp"])
    else:
        w, h = int(S["width"]), int(S["height"])
        patch["aspect_ratio"] = min(ASPECTS, key=lambda k: abs(ASPECTS[k][0] / ASPECTS[k][1] - w / h))
        patch["megapixels"] = max(0.1, round(w * h / (1024 * 1024), 2))
        notes.append(f"This take was {w}x{h}, an exact size from an arm. The node holds a shape and megapixels, so it "
                     f"is set to the nearest; an arm 'size = {w}x{h}' gives the exact one.")
    base = next((a["settings"] for a in manifest["arms"] if a.get("n") == 0), {})
    if S.get("refmods") != base.get("refmods"):
        notes.append("This take's arm changed RefMod weights. Those are set on the RefMod boxes, not on the Royale "
                     "node, and are left as the run's baseline had them.")
    out = {"patch": patch, "prompt": None, "storyboard": None, "encoder": S.get("encoder") or None, "notes": notes}
    if manifest.get("privacy") == "no words" or manifest.get("words") is False:
        notes.append("This run's words weren't kept, so the prompt and storyboard are not filled in.")
    else:
        slots = S.get("slots") or {}
        out["prompt"] = slot_defaults(manifest.get("prompt", ""), slots)
        out["storyboard"] = slot_defaults(manifest.get("storyboard", ""), slots)
    return out


def build_place_job(job, manifest, seed):
    """-> (graph, extra_pnginfo): the saved job of a places-only run, set to run for real in the place drawn on
    `seed` (it comes from the place cache). Raises ValueError with words for the page."""
    graph, nid = _graph(job, manifest)
    place = next((p for p in manifest.get("places") or [] if p.get("seed") == seed), None)
    if place is None:
        raise ValueError("no such place in this run")
    graph[nid]["inputs"]["settings"] = dict(_settings(graph, nid), mode="run", place_seed=int(seed))
    return graph, {"h3royale_origin": {"run": manifest["id"], "arm": 0, "take": 0, "seed": int(seed), "what": "place",
                                      "label": f"place on seed {int(seed)}", "file": place.get("file")},
                   "h3royale_base": _base(job, manifest)}


def build_continue_job(job, manifest):
    """-> (graph, extra_pnginfo): a stopped or paused run's own job, as it was queued. It becomes a new run of the
    same name; the takes and pieces the old one finished come from the cache. Raises ValueError with words for
    the page."""
    graph, nid = _graph(job, manifest)
    if manifest.get("status") != "stopped":
        raise ValueError("only a run that was stopped or paused can be continued")
    return graph, {"h3royale_origin": {"run": manifest["id"], "arm": 0, "take": 0, "seed": int(manifest.get("seed") or 0),
                                      "what": "continue", "label": "", "file": None},
                   "h3royale_base": _base(job, manifest)}


PLACE_CANDIDATES = 4  # as rolling_royale: a places-only run draws this many, on place_seed and the seeds after it


def build_more_places_job(job, manifest):
    """-> (graph, extra_pnginfo): a places-only run's job again, on the four seeds after the ones it drew. Raises
    ValueError with words for the page."""
    graph, nid = _graph(job, manifest)
    if manifest.get("mode") != "places only" or not isinstance(manifest.get("place"), dict):
        raise ValueError("this run didn't make places only")
    seed = int(manifest["place"]["seed"]) + PLACE_CANDIDATES
    graph[nid]["inputs"]["settings"] = dict(_settings(graph, nid), mode="places only", place_seed=seed)
    return graph, {"h3royale_origin": {"run": manifest["id"], "arm": 0, "take": 0, "seed": seed, "what": "places",
                                      "label": f"four more places from seed {seed}", "file": None},
                   "h3royale_base": _base(job, manifest)}


if __name__ == "__main__":
    import sys
    job = json.load(open(sys.argv[1], encoding="utf-8"))
    man = json.load(open(sys.argv[2], encoding="utf-8"))
    g, extra = build_job(job, man, int(sys.argv[3]), int(sys.argv[4]))
    node = g[str(job["node_id"])]["inputs"]
    print(json.dumps(node.get("settings"), indent=1))
    print(json.dumps(extra, indent=1))
