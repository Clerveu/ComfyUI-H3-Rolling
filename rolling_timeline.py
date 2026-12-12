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
pins (plan_pins), the source video (read_source, set_source), the structure lock (read_lock, lock_control), frame labels, the piece cache and what a fingerprint holds, what each wired sound is for and whether the file gets sound,
run_timeline itself, and place_frame (a picture of a place drawn by H3).
"""
import json
import math
import os
import re
import time

import numpy as np
import torch

from . import rolling_refmods, royale_config
from .rolling_core import FPS, FrameSink, _mark, _stream_path, _T, align, read_volume, video_latent_t
from .storyboard import nearest_length, ref_sounds   # ref_sounds: the loader's sounds in its own numbering

PIN = 5       # frames a bridge shares with the shot on each side (one 1-frame latent + one 4-frame latent)
MIN_LEN = 22  # shortest piece: 17 + 5


# ---------------------------------------------------------------- the timeline as data

def parse_timeline(timeline, prompt, beat, shot_frames, bridge_frames):
    """Timeline (dict, list of pieces, or JSON text of either) -> list of pieces with everything filled in:
    {"kind", "frames", "text", "media", "seed"}.

    {"defaults": {"shot_frames": 22, "bridge_frames": 124, "prompt": "...{beat}...", "beat": "...", "media": "all"},
     "pieces": [{"kind": "shot"}, {"kind": "bridge", "seconds": 4, "beat": "she walks to the couch"},
                {"kind": "shot", "prompt": "a whole prompt", "media": ["picture_1", "video"]}]}

    A shot straight after a shot is a hard cut; a bridge sits between two shots.
    Per piece, all optional: ends (a bridge only: "both", "start" or "end": which of its two shots it holds; the
    other side is a hard cut), pins (a shot only: pictures locked onto its frames, see plan_pins; a pin names a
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
        if kind == "bridge" and (i == 0 or raw[i - 1].get("kind") == "bridge"):
            raise ValueError(f"piece {i + 1} is a bridge " + ("at the start" if i == 0 else "straight after a bridge")
                             + ": a bridge sits between two shots (two shots in a row are a hard cut)")
        if p.get("ends") not in (None, "both", "start", "end"):
            raise ValueError(f"piece {i + 1}: ends must be \"both\", \"start\" or \"end\", got {p.get('ends')!r}")
        if "frames" in p:
            asked = int(p["frames"])
        elif "seconds" in p:
            asked = round(float(p["seconds"]) * FPS)
        else:  # the run's own length: the nearest H3 can make, as a length typed on a storyboard line is
            asked = nearest_length(max(int(lens[kind]), MIN_LEN))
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
                    "hold_set": p.get("hold") if kind == "bridge" else None, "pins": p.get("pins"),
                    "ends": (p.get("ends") or "both") if kind == "bridge" else None,
                    "key_set": p.get("keystone") if kind == "shot" and i > 0 else None,
                    # {"audio": N, "from": "take" | "shot"}: the media loader's sound N is this piece's sound (see "copy")
                    "copy": p.get("copy")})
    if out[-1]["kind"] == "bridge":
        raise ValueError("the timeline ends on a bridge: a bridge needs a shot after it to arrive at")
    return number(out), notes


def number(pieces):
    """Names and places, settled on the pieces: "no" (shots count 1, 2, 3 ...; so do bridges), "name", "gi" (its
    index in the whole timeline, kept through a solo run) and "si", what its seed goes by: the shots before it
    (a bridge: before it, less one). So a bridge turned into a hard cut, or back, leaves every other piece on the
    seed it had, and a timeline that alternates has the seeds it always had."""
    shots = bridges = 0
    for i, p in enumerate(pieces):
        if p["kind"] == "shot":
            shots += 1
            p["no"], p["si"] = shots, shots - 1
        else:
            bridges += 1
            p["no"], p["si"] = bridges, shots - 1
        p["name"], p["gi"] = f"{p['kind']} {p['no']}", i
    return pieces


def bridge_at(pieces, i):
    """The bridge at index i, or None when i is outside the list or a shot sits there."""
    return pieces[i] if 0 <= i < len(pieces) and pieces[i]["kind"] == "bridge" else None


def with_still(text, tag):
    """{still} is the tag of the frame taken from the first shot. Lines that mention it only exist once
    that frame exists: for the first shot itself (tag None) they are dropped."""
    if "{still}" not in text:
        return text
    if tag is None:
        return "\n".join(ln for ln in text.splitlines() if "{still}" not in ln)
    return text.replace("{still}", tag)


def pick_media(media, n_pics, has_video, has_audio, where):
    """A piece's media choice -> (indexes into the loaded pictures, use video, which wired sounds).
    has_audio: one answer per sound input, (ref_audio wired, ref_audio_2 wired). The sounds come back as their
    places in that list: "audio" (or audio_1) is 0, audio_2 is 1."""
    has_audio = [bool(x) for x in (has_audio if isinstance(has_audio, (list, tuple)) else [has_audio])]
    if media in (None, "all"):
        return list(range(n_pics)), has_video, [k for k, x in enumerate(has_audio) if x]
    if isinstance(media, str):
        media = [media]
    idx, vid, aud = [], False, set()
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
        elif re.fullmatch(r"audio(?:[_ ]?([12]))?", m):
            k = int(re.fullmatch(r"audio(?:[_ ]?([12]))?", m).group(1) or 1) - 1
            if k >= len(has_audio) or not has_audio[k]:
                raise ValueError(f"{where}: media asks for " + ("the audio" if k == 0 else "audio_2") + " and none is loaded")
            aud.add(k)
        elif REF_NAME.fullmatch(m):   # a video or sound out of the media loader: pick_refs
            continue
        else:
            raise ValueError(f"{where}: media entry {m!r} isn't picture_N, video, audio, audio_2, clip_N, track_N or sound_N")
    return sorted(set(idx)), vid, sorted(aud)


# ---------------------------------------------------------------- videos and sounds out of the media loader
# Beside the pictures, the media loader hands over videos and sounds, any number of them. Each is given to H3
# whole, as its own Reference to Video node takes it: a video (ref_video_N), the soundtrack paired with it when
# the loader has that video on "paired" (ref_video_audio_N), a sound on its own (ref_audio_N). What H3 does with
# one is the prompt's business. H3 takes three videos and three sounds on their own at a time.
#   refs (the run's):   {"videos": [frames], "tracks": [sound or None, one per video], "sounds": [sound],
#                        "names": {"videos": [...], "sounds": [...]}}
#   shape:              the same without the media, for the plan: {"videos": n, "tracks": [bool], "sounds": n}
#   in a piece's media: clip_N (video N), track_N (video N's paired soundtrack; only with clip_N), sound_N
# The words name them as the loader numbers them, and those numbers come first: <Video 1> is the loader's first
# video, <Audio 1> its first paired soundtrack, then the sounds on their own. The reference video and the sounds
# wired into the node's own sockets are numbered after them, RefMods after those. all_sound_words and
# video_words rewrite each tag to what H3 calls that thing in the piece at hand.
REF_NAME = re.compile(r"(clip|track|sound)[_ ]?(\d+)")
REF_MAX = 3


def refs_shape(refs):
    if not refs:
        return {"videos": 0, "tracks": [], "sounds": 0, "skip": []}
    if isinstance(refs.get("videos"), int):
        return dict(refs, skip=list(refs.get("skip") or []))
    # skip: videos a lock uses as its control video; they are handed over only where a piece names them
    return {"videos": len(refs["videos"]), "tracks": [t is not None for t in refs["tracks"]], "sounds": len(refs["sounds"]),
            "skip": list(refs.get("skip") or [])}


def pick_refs(media, shape, where):
    """A piece's media choice -> (videos, soundtracks (the videos whose paired sound goes along), sounds), each
    a list of indexes into the loader's. Nothing said: all of them."""
    shape = refs_shape(shape)
    if media in (None, "all"):
        vids = [v for v in range(shape["videos"]) if v not in shape["skip"]]
        return (vids, [v for v in vids if shape["tracks"][v]], list(range(shape["sounds"])))
    got = {"clip": set(), "track": set(), "sound": set()}
    for m in [media] if isinstance(media, str) else media:
        mm = REF_NAME.fullmatch(str(m).strip().lower())
        if not mm:
            continue
        n = int(mm.group(2))
        if not 1 <= n <= shape["sounds" if mm.group(1) == "sound" else "videos"]:
            raise ValueError(f"{where}: media asks for {mm.group(1)}_{n} and the media loader has "
                             f"{shape['videos']} video(s) and {shape['sounds']} sound(s) on their own")
        got[mm.group(1)].add(n - 1)
    return (sorted(got["clip"]), sorted(v for v in got["track"] if v in got["clip"] and shape["tracks"][v]), sorted(got["sound"]))


def video_words(text, shape, vids, had_video, video):
    """A piece's words with the loader's video tags, and the reference video's after them, as H3 numbers the
    videos this piece is handed: the loader's first, then the reference video. A tag for one the piece isn't
    handed is left as typed. RefMod looks come after every video: look_words."""
    n_all = shape["videos"]
    if not n_all:
        return text

    def sub(m):
        n = int(m.group(1))
        if n <= n_all:
            return f"<Video {vids.index(n - 1) + 1}>" if n - 1 in vids else m.group(0)
        if n == n_all + 1 and had_video and video:
            return f"<Video {len(vids) + 1}>"
        return m.group(0)

    return re.sub(r"<Video (\d+)>", sub, text)


def all_sound_words(text, roles, has_video, auds, video, ended, where, voices=0, shape=None, mine=((), (), ())):
    """sound_words for a run that also has the loader's sounds. Typed, the loader's come first (ref_sounds), then
    the node's own as sound_order has them, then RefMod voices. H3 numbers what a piece is handed: the paired
    soundtracks in the order of their videos (the loader's, then the reference video's own), then the sounds on
    their own (the loader's, then the node's), then RefMod voices. A tag for a loader sound the piece isn't
    handed is left as typed."""
    shape = refs_shape(shape)
    items = ref_sounds(shape)
    if not items:
        return sound_words(text, roles, has_video, auds, video, ended, where, voices)
    _, tracks, snds = mine
    own = sound_order(roles, has_video, auds, video)
    src_in = any(roles[k] == "source" for k in own)

    def first(m):   # the loader's: settled here, and kept out of sound_words' sight. The node's: as it knows them
        n = int(m.group(1))
        if n > len(items):
            return f"<Audio {n - len(items)}>"
        kind, j = items[n - 1]
        if kind == "t" and j in tracks:
            return f"<Audio\x00{tracks.index(j) + 1}>"
        if kind == "s" and j in snds:
            return f"<Audio\x00{len(tracks) + src_in + snds.index(j) + 1}>"
        return f"<Audio\x00{n}>"

    text = sound_words(re.sub(r"<Audio (\d+)>", first, text), roles, has_video, auds, video, ended, where, voices)

    def second(m):  # the node's own, among everything the piece has: the video's soundtrack sits with the paired ones
        n = int(m.group(1))
        return f"<Audio {len(tracks) + 1}>" if src_in and n == 1 else f"<Audio {n + len(tracks) + len(snds)}>"

    return re.sub(r"<Audio (\d+)>", second, text).replace("<Audio\x00", "<Audio ")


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


def read_bridge_method(value):
    """How a bridge holds its two shots: mask (their own frames, written in and locked) or keyframe (guides)."""
    v = " ".join(str(value if value is not None else "mask").lower().split())
    if v in ("", "mask", "keyframe"):
        return v or "mask"
    raise ValueError("bridge method is  mask  or  keyframe")


def set_keystone(pieces, keystone):
    """Which shots get the keystone, settled on the pieces (p["key"]): every shot after the first when the run's
    switch is on, unless the shot's own line says keystone on / off. -> True when any shot gets it."""
    for p in pieces:
        own = p.get("key_set")
        p["key"] = p["kind"] == "shot" and p["no"] > 1 and bool(keystone if own is None else own)
    return any(p["key"] for p in pieces)


def look_words(text, all_pics, my_pics, all_video, my_video, looks):
    """A piece's words with its RefMod look tags renumbered. H3 numbers the pictures (and the video) a piece is
    handed first and the RefMods after them, so the words name a look by its number when a piece has all the
    media, and a piece with fewer (or with the still as one more) has to call it by the number it gets there.
    looks: {"image": how many RefMod picture tags, "video": how many RefMod video tags}."""
    for word, kind, full, mine in (("Picture", "image", all_pics, my_pics), ("Video", "video", all_video, my_video)):
        n_mods = int((looks or {}).get(kind) or 0)
        if not n_mods or full == mine:
            continue

        def sub(m, word=word, full=full, mine=mine, n_mods=n_mods):
            n = int(m.group(1))
            return f"<{word} {n - full + mine}>" if full < n <= full + n_mods else m.group(0)

        text = re.sub(rf"<{word} (\d+)>", sub, text)
    return text


def sent_words(p, all_pics, all_video, looks, with_the_still):
    """The words one piece is sent and the number of pictures it is handed, after piece_media. One place: a take's
    render, its cache name and the Royale's plan all read the words here."""
    n = len(p["pics"])
    k = n + 1 if p["still"] and with_the_still else n
    text = look_words(p["text"], all_pics, k, int(bool(all_video)) + p.get("refs_all", 0),
                      int(bool(p["video"])) + len(p.get("refs", ((),))[0]), looks)
    return with_still(text, f"<Picture {k}>" if k > n else None), k


def piece_media(p, where, n_pics, slot_at, had_video, wired, roles, cp, ended, image, voices, has_video, later, shape=None):
    """What one piece is handed, settled on the piece: p["pics"] (which of the loaded pictures), p["video"],
    p["auds"], whether it gets the still, and p["text"] with its picture and sound tags renumbered to what H3 will
    call them in this piece. where: the piece's name for a refusal. n_pics, slot_at: the loaded pictures and their
    slots. wired: is a sound wired, per input. cp: which sound is copied (None: none); ended: that sound has run
    out before this piece. voices: how many RefMod voices follow the sounds. later: not the first piece."""
    p["pics"], p["video"], p["auds"] = pick_media(p["media"], n_pics, had_video, wired, where)
    shape = refs_shape(shape)
    p["refs"], p["refs_all"] = pick_refs(p["media"], shape, where), shape["videos"]   # shape: the loader's videos and sounds
    # a media list may name a sound whatever it is for; it is a reference only when its setting makes it one.
    # A copied sound that has run out before this piece: nothing to hold, nothing to refer to
    p["auds"] = [k for k in p["auds"] if roles[k] in ("reference", "copy") and not (k == cp and ended)]
    for g in p["fpins"]:
        if "aud" in g or "laud" in g or g.get("clip"):
            continue
        g["pic"] = slot_at.index(g["slot"])
        if not g["ref"] and not p["final"] and g["pic"] in p["pics"]:  # pinned, and not also a reference
            p["pics"].remove(g["pic"])
    if image:  # nothing is handed over as a reference, and set_kind has refused any tag
        p["pics"], p["video"], p["auds"], p["still"] = [], False, [], False
        p["refs"] = ([], [], [])
        p["text"] = with_still(p["text"], None)
        return
    if not p["final"]:  # the storyboard box has already numbered its pieces' pictures
        p["text"] = renumber_pictures(p["text"], p["pics"], n_pics, where)
    p["text"] = all_sound_words(p["text"], roles, has_video, p["auds"], p["video"], ended, where, voices, shape, p["refs"])
    p["text"] = video_words(p["text"], shape, p["refs"][0], had_video, p["video"])
    p["still"] = later and "{still}" in p["text"]
    n_vid, n_snd = len(p["refs"][0]) + bool(p["video"]), len(p["refs"][2]) + len(p["auds"])
    if n_vid > REF_MAX or n_snd > REF_MAX:
        raise ValueError(f"{where}: H3 takes {REF_MAX} videos and {REF_MAX} sounds on their own at a time, and this piece has "
                         f"{n_vid} video(s) and {n_snd} sound(s)"
                         + (" (the reference video and the sounds wired into the node count)" if p["video"] or p["auds"] else ""))
    if len(p["pics"]) + p["still"] > 9:
        raise ValueError(f"{where}: H3 takes 9 pictures and this piece has {len(p['pics'])} plus the still")


def set_holds(pieces, hold, pin_mode):
    """Every bridge gets its own "hold" and "drop": the run's (hold, drop) and pin_mode, unless the bridge says
    otherwise. A bridge held as keyframe guides holds 5 and re-makes nothing. And "hin" / "hout": the frames it
    shares with the shot before / after, which is its hold, or 0 on a side its "ends" leaves as a hard cut (a
    bridge that doesn't hold the shot before re-makes none of it). One place, so a plan made ahead of
    the render (the Royale's) reads them exactly as a take does.
    -> (hold, drop, pin_mode) for the run."""
    hold, drop = int(hold[0]), int(hold[1])
    if pin_mode != "mask":
        hold, drop = PIN, 0
    for p in pieces:
        if p["kind"] != "bridge":
            continue
        h, d = (hold, drop) if p["hold_set"] is None else (int(p["hold_set"][0]), int(p["hold_set"][1]))
        if (p["pin"] or pin_mode) != "mask":
            h, d = PIN, 0
        if (h - 5) % 17 or h < 5 or d % 17 or d < 0:
            raise ValueError(f"{p['name']}: hold {h} / drop {d}: hold is 5, 22, 39 ... and drop is a multiple of 17")
        ends = p.get("ends") or "both"
        p["hold"] = h
        p["hin"], p["hout"] = (0 if ends == "end" else h), (0 if ends == "start" else h)
        p["drop"] = d if p["hin"] else 0
    return hold, drop, pin_mode


def fill_of(ref_video, source_video, source_mask, source, shot_seconds, bridge_seconds, hold, pin_mode):
    """What shots = 0 fills (storyboard.fill_shots): the reference video, or under an edit the source video,
    with the run's lengths and how much a bridge shares. None when there is no such video."""
    video = ref_video
    if video is None and source_video is not None:
        mode = str(source or "").split()[:1]
        if mode == ["edit"] or (not mode and source_mask is not None):
            video = source_video
    if video is None:
        return None
    h, d = (int(hold[0]), int(hold[1])) if pin_mode == "mask" else (PIN, 0)
    return {"frames": int(video.shape[0]), "shot": round(float(shot_seconds) * FPS),
            "bridge": round(float(bridge_seconds) * FPS), "hold": h, "drop": d}


def keystone_clash(pieces, runup):
    """With no run-up, frame 0 of a shot that gets the keystone is the keystone's: a pin there is refused.
    pieces: after plan_pins and set_keystone. A piece's place in the whole timeline is its "gi" (a solo run) or
    its index."""
    if runup:
        return
    for p in pieces:
        seen = [x for x in p["fpins"] if "aud" not in x]  # a pinned sound takes no picture's frame
        if p.get("key") and seen and seen[0]["frame"] == 0:
            raise ValueError(f"{p['name']}: {seen[0]['words']} is where the keystone goes when there is no "
                             "run-up; turn one of them off")


def plan_pins(pieces, run_pins, loaded, hold=(PIN, 0), sv=None, wired=(False, False), shape=None):
    """Pins: a picture locked onto one frame of a shot, or a clip out of the source video locked onto a run of
    its frames (H3's keyframe guide, Comfy's Add Guide node).

    pieces: from parse_timeline; a shot may carry its own "pins". run_pins: the run's own list, for a timeline
    that didn't come from the storyboard box (the box has already put the run's pins on its shots).
    loaded: the picture slot numbers (1, 2 ...) with a picture plugged in.
    hold: the run's (hold, drop) for bridges that don't set their own. A bridge with a drop draws the last
    `drop` frames of the shot before it itself, so a pin there would be rendered and never shown: refused.
    sv: the source video as read_source gives it (None: none is wired). wired: is a sound wired into ref_audio,
    into ref_audio_2. A pin can name one ("audio", "audio 2"): that sound, from its start, is pinned from the
    pin's frame on (Add Guide's audio). It has "slot" None and "aud": 0 or 1, and takes no picture's frame.

    Sets p["fpins"] on every piece: [{"slot", "frame", "ref", "words"}] in frame order, "frame" counted in the
    shot as shown (0 = its first frame). A clip has "slot" None and "clip": (its first frame in the source video,
    how many frames), cut down the way Add Guide would cut it (1 frame, or 17k+5). Raises ValueError, before
    anything renders, for a picture that isn't plugged in, a frame outside the shot, and two pins on one frame.
    Returns one plan line per pinned shot."""
    from . import storyboard
    n_shots = sum(p["kind"] == "shot" for p in pieces)
    extra = storyboard.pins_by_shot(run_pins, n_shots)
    lines, left_out = [], []
    for i, p in enumerate(pieces):
        p["fpins"] = []
        if p["kind"] == "bridge":
            if p.get("pins"):
                raise ValueError(f"{p['name']}: a pin goes on a shot; a bridge is already held by its two shots")
            continue
        nm, ln, at = p["name"], p["frames"], {}
        nxt = bridge_at(pieces, i + 1)  # a hard cut after this shot: nothing re-makes its ending
        drop = (0 if nxt is None else int(nxt["drop"]) if "drop" in nxt else
                0 if nxt.get("ends") == "end" else int((nxt.get("hold_set") or hold)[1]))
        try:
            own = [x for x in storyboard.read_pins(p.get("pins")) if x["on"]]
        except ValueError as e:
            raise ValueError(f"{nm}: {e}")
        heard = {}
        for g in extra.get(p["si"], []) + own:
            slot, w, n, clip = storyboard.pin_slot(g), g["where"], 1, None
            if g["what"].startswith("audio"):  # a sound, from this frame on
                n_snd = int(g["what"].split()[-1]) if g["what"] != "audio" else 1
                loader = len(ref_sounds(refs_shape(shape)))   # with sounds in the media loader, the number is the loader's
                if loader:
                    if n_snd > loader:
                        raise ValueError(f"{nm}: {storyboard.pin_words(g)}: the media loader has {loader} sound(s)")
                    k, name = None, f"audio {n_snd}"
                else:   # the node's own two sounds: a picked video's, or wired by a job from before 12-12
                    k = n_snd - 1
                    name = ("the reference video's sound", "the source video's sound")[k] if k < 2 else ""
                    if k > 1 or not wired[k]:
                        raise ValueError(f"{nm}: {storyboard.pin_words(g)}: there is no such sound. Put it in the media "
                                         "loader; audio 1 is the loader's first sound")
                f = 0 if w == "first" else ln - 1 if w == "last" else w if w >= 0 else ln + w
                if not 0 <= f < ln:
                    raise ValueError(f"{nm}: {storyboard.pin_words(g)}: the shot is {ln} frames, 0 to {ln - 1}")
                if f in heard:
                    raise ValueError(f"{nm}: {heard[f]} and {name} are both pinned from frame {f}; one sound starts at a frame")
                heard[f] = name
                p["fpins"].append(dict({"slot": None, "frame": f, "ref": True,
                                        "words": f"{name} from " + ("the first frame" if f == 0 else f"frame {f}") + " on"},
                                       **({"laud": n_snd} if k is None else {"aud": k})))
                continue
            if slot is None:  # a clip out of the source video
                if sv is None:
                    raise ValueError(f"{nm}: {storyboard.pin_words(g)}: there is no source video: pick one on the node as the source video file")
                if not sv["on"]:
                    left_out.append(f"{nm}: source = off, so its pin of {storyboard.pin_words(g)} is left out")
                    continue
                s0 = g.get("start", 0)
                n = sv["n"] - s0 if g.get("frames") is None else g["frames"]
                if s0 >= sv["n"] or s0 + n > sv["n"]:
                    raise ValueError(f"{nm}: {storyboard.pin_words(g)}: the source video is {sv['n']} frames, 0 to {sv['n'] - 1}")
                n = 1 if n < 5 else (n - 5) // 17 * 17 + 5  # as Add Guide takes a clip: one frame, or 17k+5
                clip, who = (s0, n), ("frame" if n == 1 else "frames") + f" {s0}" + ("" if n == 1 else f"-{s0 + n - 1}") + " of the source video"
            else:
                who = f"picture {slot}"
                if slot not in loaded:
                    raise ValueError(f"{nm}: {storyboard.pin_words(g)}: there is no picture {slot} in the media loader")
            f = 0 if w == "first" else ln - n if w == "last" else w if w >= 0 else ln + w
            if not 0 <= f < ln or f + n > ln:
                raise ValueError(f"{nm}: {storyboard.pin_words(g)}: the shot is {ln} frames, 0 to {ln - 1}"
                                 + (f", and the clip is {n}" if n > 1 else ""))
            if f + n > ln - drop:
                raise ValueError(f"{nm}: {storyboard.pin_words(g)}: the bridge after this shot draws its last {drop} "
                                 f"frames itself{' (hold 22)' if (nxt.get('hold'), drop) == (22, 17) else ''}, so a pin there would never be "
                                 f"seen. Pin frame {ln - drop - n} or earlier, or use hold 5 on that bridge")
            for k in range(f, f + n):
                if k in at:
                    raise ValueError(f"{nm}: {at[k]} and {who} are both pinned at frame {k}"
                                     + (" (its first frame)" if k == 0 else " (its last frame)" if k == ln - 1 else "")
                                     + "; a frame holds one picture")
            at.update({k: who for k in range(f, f + n)})
            where = ("the first frame" if f == 0 else f"the last frame ({f})" if f == ln - 1 else f"frame {f}") if n == 1 else (
                f"frames {f}-{f + n - 1}" + (" (from its first frame)" if f == 0 else " (to its last frame)" if f + n == ln else ""))
            p["fpins"].append({"slot": slot, "frame": f, "ref": g["ref"], "words": f"{who} at {where}"})
            if clip:
                p["fpins"][-1]["clip"] = clip
        p["fpins"].sort(key=lambda g: g["frame"])
        if not p.get("final") and any(not g["ref"] for g in p["fpins"]):
            # a pinned picture that isn't also a reference, and words that still name it: the same refusal the
            # render would give, here, before anything renders (the storyboard box checks its own pieces)
            pics, _, _ = pick_media(p["media"], len(loaded), True, (True, True), nm)
            gone = {loaded.index(g["slot"]) for g in p["fpins"] if not g["ref"]}
            renumber_pictures(p["text"], [j for j in pics if j not in gone], len(loaded), nm)
        if p["fpins"]:
            lines.append(f"{nm} pins: " + ", ".join(g["words"] for g in p["fpins"]))
    return lines + left_out


# ---------------------------------------------------------------- the model kind
# H3 checkpoints come in two families that take their inputs through different Comfy nodes. `model kind` says
# which node builds every piece's conditioning:
#   reference   Reference to Video (ref2va checkpoints): the prompt points at pictures, a video and sounds by
#               tag. Pins go on through Add Guide. This is what nothing said means.
#   image       Image to Video (fl2va checkpoints): a prompt, and optionally a first and a last frame. A picture
#               pinned on the very first or the very last frame a piece renders goes in through that node's own
#               first_frame / last_frame (the first is stretched to the size, the last cropped to fit, and the
#               text encoder is shown both). Every other pin (another frame, a clip of the source video, a
#               sound) goes on through Add Guide as it does for reference. There are no references: wired
#               pictures that aren't pinned, the reference video, a sound that is a reference or that video's
#               own, RefMods and {still} are left out, with a line in the plan. A <Picture n>, <Video n> or
#               <Audio n> in a piece's words is refused. A copied sound, the source video (pins, continue,
#               edit), bridges, the keystone and the upscale pass work as they do for reference.
# The two families' checkpoints have the same weights by name and shape, so the kind can't be read off the model.

MODEL_KINDS = ("reference", "image")


def read_kind(value):
    v = "reference" if value in (None, "") else " ".join(str(value).lower().split())
    v = {"ref2va": "reference", "fl2va": "image"}.get(v, v)
    if v not in MODEL_KINDS:
        raise ValueError(f"model kind is reference (ref2va checkpoints) or image (fl2va checkpoints), not \"{value}\"")
    return v


def kind_roles(kind, roles):
    """What each sound is for once the model kind is counted: image has no references, so only a copied sound
    and the source video's own are left."""
    return list(roles) if kind != "image" else [r if r in ("copy", "clip") else None for r in roles]


def set_kind(pieces, kind, runup, loaded=(), has_video=False, roles=(None, None), has_mods=False):
    """model kind = image, settled on the pieces (after plan_pins): marks each picture pin that sits on the
    very first or very last frame its shot renders with "i2v": "first" | "last" (a later shot renders `runup`
    frames before the ones that are shown, so its first shown frame is not the render's first), refuses a
    reference tag in any piece's words, and returns the plan's lines: how those pins go in and what is left out.
    One place, so the Royale's plan reads it exactly as a take does. reference: nothing to do, no lines."""
    if kind != "image":
        return []
    lines, pinned = [], set()
    for i, p in enumerate(pieces):
        nm = p["name"]
        m = re.search(r"<(?:Picture|Video|Audio) \d+>", p["text"])
        if m:
            raise ValueError(f"{nm}: its words say {m.group(0)}, and model kind = image hands H3 no references "
                             "(Image to Video takes a prompt, a first frame and a last frame). Take the tag out, "
                             "pin the picture to the first or last frame, or use model kind = reference")
        lead = runup if (p["kind"] == "shot" and p["no"] > 1) else 0
        ways = []
        for g in p.get("fpins") or []:
            if g["slot"] is None:
                continue
            pinned.add(g["slot"])
            f = lead + g["frame"]
            if f == 0 and "first" not in [g2.get("i2v") for g2 in p["fpins"]]:
                g["i2v"] = "first"
                ways.append(f"picture {g['slot']} is Image to Video's first frame (stretched to the size)")
            elif f == p["frames"] + lead - 1:
                g["i2v"] = "last"
                ways.append(f"picture {g['slot']} is Image to Video's last frame (cropped to fit)")
        if ways:
            lines.append(f"{nm}: " + ", ".join(ways))
    out = [f"picture_{n}" for n in loaded if n not in pinned]
    if has_video:
        out.append("the reference video")
    out += [("the node's first sound", "the node's second sound")[k] + (" as a voice" if r == "reference" else " as the reference video's sound")
            for k, r in enumerate(roles) if r in ("reference", "source")]
    if has_mods:
        out.append("the RefMods")
    if any("{still}" in p["text"] for p in pieces):
        out.append("{still}")
    lines.insert(0, "model kind = image: every piece is built by Image to Video, which takes no references"
                 + (". Left out: " + ", ".join(out) if out else ""))
    return lines


# ---------------------------------------------------------------- the dials
# Settings that turn something H3 or Comfy already has. Each is None while nothing was said, and a value equal to
# the one it would have had anyway counts as nothing said, so it changes no piece and no cache name.
#   eta, s noise        the sampler's own two numbers. On er_sde they go through Comfy's ER-SDE sampler node (eta 0
#                       makes it a plain ODE and switches its noise off). On another sampler they are handed to
#                       it by name; a sampler that has no such number is refused.
#   pin hold            how clean H3 is shown the pictures it is handed: 0.999 is H3's own. Below it, that
#                       fraction of the picture and the rest noise. H3 keeps ONE number for every picture that
#                       rides in the conditioning, so it covers pins (Add Guide's and Image to Video's), a bridge
#                       held as keyframe guides, and reference pictures and videos alike. It does not touch what
#                       is held by a mask: a bridge's shared frames, the keystone, an edit.
#   pin hold sound      the same for sounds in the conditioning: a pinned sound, reference sounds. 1.0 is H3's own.
#                       A copied sound is held by a mask and isn't touched.
#   upscaler            what the upscale pass runs. 3d: the pack's 3D latent upscaler, then the polish steps on
#                       the whole piece (as always). 2d: its 2D upscaler and that upscaler's own model file, then
#                       the same polish. tiled: the 3D
#                       upscaler, then the pack's Split Upscale does the polish steps in tiles (512 px, in
#                       stretches of 73 frames) for sizes the card can't polish whole. That sampler makes its own
#                       masks, so tiled is for a single shot that isn't an edit; it also keeps the first stage's
#                       sound as it is.

PIN_HOLDS = (("pin hold", "minimax_visual_cond_noise_aug", 0.999), ("pin hold sound", "minimax_audio_cond_noise_aug", 1.0))
UPSCALERS = ("3d", "2d", "tiled")


def read_number(value, what, lo, hi):
    """None when nothing was said; else the number, checked."""
    if value in (None, ""):
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{what} is a number from {lo:g} to {hi:g}, not \"{value}\"")
    if not lo <= v <= hi:
        raise ValueError(f"{what} is from {lo:g} to {hi:g}, not {v:g}")
    return round(v, 6)


def read_holds(pin_hold=None, pin_hold_sound=None):
    """-> {conditioning key: value} for whichever was said and isn't H3's own number."""
    out = {}
    for (what, key, own), value in zip(PIN_HOLDS, (pin_hold, pin_hold_sound)):
        v = read_number(value, what, 0, 1)
        if v is not None and v != own:
            out[key] = v
    return out


def hold_lines(holds):
    out = []
    for what, key, own in PIN_HOLDS:
        if key in holds:
            out.append(f"{what} {holds[key]:g} (H3's own is {own:g}): every " + (
                "pinned and reference picture" if what == "pin hold" else "pinned and reference sound")
                + " is shown to H3 that clean; H3 has one number for pins and references alike")
    return out


def read_upscaler(value):
    v = "3d" if value in (None, "") else str(value).strip().lower()
    if v not in UPSCALERS:
        raise ValueError(f"upscaler is one of {' | '.join(UPSCALERS)}, not \"{value}\"")
    return v


def pick_upscaler(kind, file=None):
    """-> (the pack's upscaler node, the model file) for upscaler = 3d | 2d | tiled. The file has to be of the
    node's own build: a 3D file through the 2D node (or the other way round) loads without a word and gives noise
    (seen 12-04, in Comfy's own graph too). So it goes by the file's name: 2d needs one that says 2d, 3d and tiled
    one that says 3d or, failing that, one that doesn't say 2d."""
    import sys

    import nodes
    two = kind == "2d"
    node = nodes.NODE_CLASS_MAPPINGS.get("MinimaxH3LatentUpscalerNode2D" if two else "MinimaxH3LatentUpscaler3D")
    if node is None:
        raise ValueError("the upscale pass needs the Minimax H3 Latent Upscaler node pack")
    names = [m for m in sys.modules[node.__module__].scan_models() if not m.startswith("(")]
    if file not in (None, "", "auto"):  # the file picked on the node
        if file not in names:
            raise ValueError(f"upscale model {file} isn't in models/latent_upscale_models"
                             + (f" (there: {', '.join(names)})" if names else " (the folder is empty)"))
        return node, file
    if two:
        got = next((m for m in names if "2d" in m.lower()), None)
    else:
        got = next((m for m in names if "3d" in m.lower()), None) or next((m for m in names if "2d" not in m.lower()), None)
    if two and not hasattr(node, "execute"):
        raise ValueError("upscaler = 2d: this copy of the Minimax H3 Latent Upscaler pack has its first 2D node, which can't "
                         "load the pack's own 2D model. Update the pack (its 2D node was rewritten in November 2026)")
    if got is None:
        raise ValueError(f"upscaler = {kind} needs a {'2D' if two else '3D'} latent upscaler model in models/latent_upscale_models "
                         f"(a file with {'2d' if two else '3d'} in its name; the pack's own is minimax_h3_latent_upscaler_"
                         f"{'2d' if two else '3d'}_conv_v1_fp16.safetensors). "
                         + (f"There: {', '.join(names)}. " if names else "The folder is empty. ")
                         + "A file of the other build loads and gives noise, so it isn't used")
    return node, got


def check_tiled(upscaler, n_pieces, edit):
    """upscaler = tiled, checked before anything renders."""
    if upscaler != "tiled":
        return
    if n_pieces > 1:
        raise ValueError("upscaler = tiled is for a single shot: the tiled sampler makes its own masks, so a bridge "
                         "would lose the frames it holds of its two shots. Use 3d or 2d on a storyboard, or solo one shot")
    if edit:
        raise ValueError("upscaler = tiled can't be used on an edit: the tiled sampler makes its own masks, and the "
                         "edit's mask would be lost. Use 3d or 2d")


def sampler_dials(sampler_name, eta=None, s_noise=None):
    """-> {"eta": x, "s_noise": y}: only what was said and isn't the sampler's own number. Raises, in plain
    words, for a sampler that has no such setting."""
    said = {k: v for k, v in (("eta", read_number(eta, "eta", 0, 10)), ("s_noise", read_number(s_noise, "s noise", 0, 100)))
            if v is not None}
    if not said:
        return {}
    import inspect

    import comfy.k_diffusion.sampling as kd
    import comfy.samplers

    def own_of(name):
        if name == "er_sde":  # eta is the ER-SDE node's; the sampler itself only has s_noise
            return {"eta": 1.0, "s_noise": 1.0}
        fn = getattr(kd, f"sample_{name}", None)
        if fn is None:
            return {}
        ps = inspect.signature(fn).parameters
        return {k: float(ps[k].default) for k in ("eta", "s_noise") if k in ps and isinstance(ps[k].default, (int, float))}

    own = own_of(sampler_name)
    for k in said:
        if k not in own:
            have = [n for n in comfy.samplers.KSampler.SAMPLERS if k in own_of(n)]
            raise ValueError(f"the sampler {sampler_name} has no {k.replace('_', ' ')}. Samplers that do: {', '.join(have)}")
    return {k: v for k, v in said.items() if v != round(own[k], 6)}


def dialed_sampler(sampler_name, dials):
    """The sampler with its dials set (sampler_dials). On er_sde: Comfy's own ER-SDE node, as wired on a canvas."""
    import comfy.samplers
    if not dials:
        return comfy.samplers.sampler_object(sampler_name)
    if sampler_name == "er_sde":
        from comfy_extras.nodes_custom_sampler import SamplerER_SDE
        return SamplerER_SDE.execute("ER-SDE", 3, float(dials.get("eta", 1.0)), float(dials.get("s_noise", 1.0))).args[0]
    return comfy.samplers.ksampler(sampler_name, dict(dials))


# ---------------------------------------------------------------- the source video
# A video the take is built on, wired into source_video (the reference video, ref_video, is something else: a
# video the prompt points at as <Video 1>). `source` says what it is for:
#   off             not used. Pins that name it are left out, and so is a sound that belongs to it.
#   pins            used only where a pin names it: {"what": "source", "start": 10, "frames": 22, "where": 48}
#                   locks frames 10-31 of it onto frames 48-69 of a shot, as a clip (Comfy's Add Guide).
#   continue [N]    the take carries on from it: its last N frames (22 if not said; 5, 22, 39 ... 17k+5) are
#                   pinned from shot 1's first frame. Any other pins that name it still apply.
#   edit            video to video. Every piece starts from its own stretch of the source video (the source runs
#                   along the timeline from the first frame, as a copied sound does) and source_mask says what
#                   is made again: white is regenerated, the rest is held. The Fantastic pack's own builder makes
#                   the latent and the mask. The take's size is the source video's shape at the node's pixel
#                   count. After decoding, everything outside the mask is put back from the source's own frames
#                   ("paste", on unless "no paste"). Words after edit: grow 16 (widen the mask, source pixels),
#                   feather 0 (a soft edge), invert (regenerate everything but the masked thing), no paste.
#   nothing said    edit when a mask is wired; else pins when a pin names it; else continue.
# The source video's own sound is a sound wired into ref_audio or ref_audio_2 with its setting on source: with a
# source video wired, source means that video's soundtrack (with only a reference video wired it is that one's,
# as before). It goes where the source video goes: pinned with every clip of it (Add Guide's audio, from the
# clip's first frame on), and under an edit it is held the way a copied sound is, without being a reference.

SOURCE_MODES = ("off", "pins", "continue", "edit")


def read_source(value, video=None, mask=None):
    """The source setting as typed (or as JSON: {"mode": "edit", "grow": 24}) -> {"mode", "tail", "grow",
    "feather", "invert", "paste", "n", "on", "said"}. mode is None while nothing was said (set_source settles
    it). n: frames in the wired source video. None when no source video is wired and nothing asks for one."""
    d, words = {}, "" if value is None else value
    if isinstance(words, str) and words.strip()[:1] == "{":
        try:
            words = json.loads(words)
        except ValueError as e:
            raise ValueError(f"source isn't valid JSON: {e}")
    if isinstance(words, dict):
        d = {k: v for k, v in words.items() if k != "mode"}
        if set(d) - {"tail", "grow", "feather", "invert", "paste"}:
            raise ValueError(f"source: {sorted(set(d) - {'tail', 'grow', 'feather', 'invert', 'paste'})[0]!r} isn't one "
                             "of its settings (mode, tail, grow, feather, invert, paste)")
        words = str(words.get("mode", ""))
    t = str(words).lower().split()
    mode = t.pop(0) if t else None
    if mode is not None and mode not in SOURCE_MODES:
        raise ValueError(f"source is one of {' | '.join(SOURCE_MODES)}, not \"{value}\"")
    while t:
        k = t.pop(0)
        if mode == "continue" and re.fullmatch(r"\d+", k) and "tail" not in d:
            d["tail"] = int(k)
        elif mode == "edit" and k in ("grow", "feather") and t and re.fullmatch(r"\d+", t[0]):
            d[k] = int(t.pop(0))
        elif mode == "edit" and k == "invert":
            d["invert"] = True
        elif mode == "edit" and k == "no" and t and t[0] == "paste":
            t.pop(0)
            d["paste"] = False
        elif mode == "edit" and k == "paste":
            d["paste"] = True
        else:
            raise ValueError(f"source = {value}: \"{k}\" isn't understood. It is off, pins, continue 22, or edit "
                             "with any of: grow 16, feather 8, invert, no paste")
    out = {"mode": mode, "said": mode is not None, "tail": int(d.get("tail", 22)), "grow": int(d.get("grow", 16)),
           "feather": int(d.get("feather", 0)), "invert": bool(d.get("invert", False)),
           "paste": bool(d.get("paste", True))}
    if out["tail"] < 5 or (out["tail"] - 5) % 17:
        raise ValueError(f"source = continue {out['tail']}: a clip H3 carries on from is 5, 22, 39, 56 ... frames (17k+5)")
    if video is None:
        if mode not in (None, "off"):
            raise ValueError(f"source = {mode} needs a source video: pick one on the node as the source video file"
                             + (", or mark a clip for editing, with its mask, in the media loader" if mode == "edit" else ""))
        return None
    out["n"] = int(video.shape[0])
    if mode == "edit" and mask is None:
        raise ValueError("source = edit needs a mask: mark the clip for editing in the media loader and draw its mask "
                         "there (white is the area that is made again)")
    out["on"] = mode != "off"
    return out


def source_words(sv):
    """The setting written back as words, for the manifest and for a run started from a take."""
    if sv is None or sv["mode"] is None:
        return ""
    if sv["mode"] == "continue":
        return f"continue {sv['tail']}"
    if sv["mode"] == "edit":
        return "edit" + (f" grow {sv['grow']}" if sv["grow"] != 16 else "") + (f" feather {sv['feather']}" if sv["feather"] else "") + (
            " invert" if sv["invert"] else "") + ("" if sv["paste"] else " no paste")
    return sv["mode"]


def set_source(pieces, run_pins, sv, has_mask=False):
    """Settles what the source video is for when nothing was said, and for continue puts the clip on shot 1 as a
    pin. Call it on the whole timeline, before plan_pins. One place, so a plan made ahead of the render (the
    Royale's) reads it exactly as a take does. -> sv, settled (None stays None)."""
    from . import storyboard
    if sv is None:
        return None
    sv = dict(sv)
    if sv["mode"] is None:
        named = any(g["what"] == "source" and g["on"] for p in pieces if p["kind"] == "shot" for g in storyboard.read_pins(p.get("pins")))
        named = named or any(g["what"] == "source" and g["on"] for g in storyboard.read_pins(run_pins))
        sv["mode"] = "edit" if has_mask else "pins" if named else "continue"
    if sv["mode"] == "continue":
        if sv["n"] < sv["tail"]:
            raise ValueError(f"source = continue {sv['tail']}: the source video is {sv['n']} frames; it needs {sv['tail']}. "
                             + (f"Say continue {(sv['n'] - 5) // 17 * 17 + 5}" if sv["n"] >= 5 else "It needs at least 5"))
        pieces[0]["pins"] = storyboard.read_pins(pieces[0].get("pins")) + storyboard.read_pins(
            {"what": "source", "start": sv["n"] - sv["tail"], "frames": sv["tail"], "where": "first"})
    return sv


def check_edit(pieces, sv, mask, runup, total, roles=()):
    """An edit, checked before anything renders: the source video has to reach the end of the timeline, the
    mask has to mark something in every piece's stretch, and only one sound can be held. pieces: after set_holds
    (for layout)."""
    if sv is None or sv["mode"] != "edit":
        return
    if "copy" in roles and "clip" in roles:
        raise ValueError("an edit holds the source video's own sound (its setting is source) and copy holds "
                         "another: a take has one sound. Make one of them a reference, or switch it off")
    if sv["n"] < total:
        fit = (sv["n"] - 5) // 17 * 17 + 5
        raise ValueError(f"source = edit: the source video is {sv['n']} frames ({sv['n'] / FPS:.2f}s) and the video is "
                         f"{total} ({total / FPS:.2f}s). An edit can't run past its source: "
                         + (f"make it {fit} frames ({fit / FPS:.2f}s) or shorter" if sv["n"] >= MIN_LEN else "the source is too short to edit"))
    m = mask.reshape(-1, mask.shape[-2], mask.shape[-1])
    if m.shape[0] != 1 and m.shape[0] < total:
        raise ValueError(f"source = edit: the mask has {m.shape[0]} frames and the video is {total}. Give one mask per "
                         "frame of the source video, or a single mask for the whole clip")
    starts, _ = layout(pieces)
    for i, p in enumerate(pieces):
        lead = runup if (p["kind"] == "shot" and p["no"] > 1) else 0
        a = starts[i] - lead
        part = m if m.shape[0] == 1 else m[a:a + p["frames"] + lead]
        if not sv["invert"] and not bool((part > 0.5).any()):
            nm = p["name"]
            raise ValueError(f"source = edit: the mask is empty over {nm}'s frames ({a}-{a + part.shape[0] - 1} of the "
                             "source video), so nothing there would be made again")


# ---------------------------------------------------------------- the structure lock
#
# Comfy's Fun ControlNet for H3 (Apply MiniMax H3 Fun ControlNet): a model patch that is shown a control video
# (edges, a pose, depth) and steers the take along it, while the prompt and the references draw it.
#
#   control_video   frames made anywhere, wired in. They run along the timeline from frame 0, a later shot's
#                   run-up included, the way an edit's source video does; each piece is patched with its own stretch
#   the lock        with no control video wired, `lock = on` draws one from the source video: SAM3 tracks who is
#                   being replaced, the rest of the frame becomes a Canny edge drawing and the tracked person's
#                   grown silhouette is blanked out of it (rolling_core._build_control). The scene,
#                   the framing and the camera follow the source; the person is drawn freely
#   lock            off | on, then any of: strength 0.8, start 0.1, end 0.7 (the control net's own three numbers);
#                   and for a drawn lock: track "woman in red", grow 40, people 2
#   nothing said    on at strength 1 when a control video is wired; off when none is
#
# Comfy's node fits the control video to the latent it is asked about (resized, cropped about the centre), so
# the upscale pass is steered by the same stretch at its own size with nothing done here.

LOCK_PATCH = "minimax_h3_fun_controlnet_union_pruned_int8_convrot.safetensors"
LOCK_OWN = {"strength": 1.0, "start": 0.0, "end": 1.0, "track": "person", "grow": 40, "people": 2}
# kept across the reload each queue does: the last few control videos drawn, and the patch file
_LOCK_MEMO = globals().get("_LOCK_MEMO") or {}


def read_lock(value, control_video=None, source_video=None):
    """The lock setting against what is wired -> None (no control net on this take) or
    {"from": "wire" | "source", "strength", "start", "end", "track", "grow", "people"}."""
    said = {}
    if isinstance(value, dict):
        said = dict(value)
    else:
        text = " ".join(str(value or "").split())
        if text[:1] == "{":
            said = json.loads(text)
        elif text:
            rest = text
            m = re.search(r"\btrack\s+(\"[^\"]*\"|'[^']*'|\S+)", rest, re.I)
            if m:
                said["track"] = m.group(1).strip("\"'")
                rest = rest[:m.start()] + rest[m.end():]
            for key in ("strength", "start", "end", "grow", "people"):
                m = re.search(rf"\b{key}\s+(\S+)", rest, re.I)
                if m:
                    said[key] = m.group(1)
                    rest = rest[:m.start()] + rest[m.end():]
            rest = rest.lower().split()
            if rest and rest[0] in ("on", "off"):
                said["mode"] = rest.pop(0)
            if rest:
                raise ValueError(f"lock = {text}: \"{' '.join(rest)}\" isn't part of it. It is off or on, then any of: "
                                 "strength 0.8, start 0.1, end 0.7, track \"who\", grow 40, people 2")
    mode = str(said.pop("mode", "") or ("on" if said else "")).lower()
    if mode not in ("", "on", "off"):
        raise ValueError(f"lock is off or on, not \"{mode}\"")
    unknown = set(said) - set(LOCK_OWN)
    if unknown:
        raise ValueError(f"lock: {', '.join(sorted(unknown))} isn't one of its settings ({', '.join(LOCK_OWN)})")
    if mode == "off" or (not mode and control_video is None):
        return None
    lk = {"from": "wire" if control_video is not None else "source",
          "strength": read_number(said.get("strength", 1.0), "lock strength", 0, 10),
          "start": read_number(said.get("start", 0.0), "lock start", 0, 1),
          "end": read_number(said.get("end", 1.0), "lock end", 0, 1),
          "track": str(said.get("track") or LOCK_OWN["track"]).strip(),
          "grow": int(read_number(said.get("grow", 40), "lock grow", 0, 400)),
          "people": int(read_number(said.get("people", 2), "lock people", 1, 8))}
    if lk["start"] >= lk["end"]:
        raise ValueError(f"lock: start {lk['start']:g} has to come before end {lk['end']:g} (0 is the first step, 1 the last)")
    if lk["from"] == "wire" and any(k in said for k in ("track", "grow", "people")):
        raise ValueError("lock: track, grow and people shape the drawing the node makes from the source video, and a control "
                         "video is named (lock = video N), so nothing is drawn. Take the video out of the lock, or leave "
                         "those three out")
    if lk["from"] == "source" and source_video is None:
        raise ValueError("lock = on draws its control video from the source video, and there is none: pick a source video "
                         "file on the node, or name a control video of your own in the media loader (lock = video 3)")
    return lk if lk["strength"] else None


def lock_words(lk):
    """The lock as the words that set it; "" when there is none."""
    if lk is None:
        return ""
    out = ["on"] + [f"{k} {lk[k]:g}" for k in ("strength", "start", "end") if lk[k] != LOCK_OWN[k]]
    if lk["from"] == "source":
        out += [f"track \"{lk['track']}\""] * (lk["track"] != LOCK_OWN["track"]) + [
            f"{k} {lk[k]}" for k in ("grow", "people") if lk[k] != LOCK_OWN[k]]
    return " ".join(out)


def lock_line(lk, n_frames=None):
    """One plan line for a lock."""
    what = ("the control video" if lk["from"] == "wire" else
            f"an edge drawing of the source video with \"{lk['track']}\" tracked and blanked out (grown {lk['grow']} px, "
            f"up to {lk['people']})") + (f", {n_frames} frames" if n_frames else "")
    return (f"structure lock: {what}, strength {lk['strength']:g}"
            + ("" if (lk["start"], lk["end"]) == (0.0, 1.0) else f", steps {lk['start']:g} to {lk['end']:g} of the way")
            + "; each piece is steered by its own stretch")


def check_lock(lk, upscaler, upscale_pass):
    if lk is not None and upscale_pass and upscaler == "tiled":
        raise ValueError("upscaler = tiled polishes in tiles, and the control net would be shown the whole control video "
                         "squeezed into each tile: use 3d or 2d with a lock, or lock = off")


def lock_control(lk, control_video, source_video, preview_dir=None):
    """The control video a lock steers by -> (frames [N, H, W, 3], uint8 or float; the tracking's check list; the
    preview file, written in preview_dir, or output/h3_rolling). The last four drawn are kept, so the arms and takes
    of a run share them."""
    if lk["from"] == "wire":
        return control_video, "", None
    from . import rolling_core
    key = (_tensor_id(source_video), lk["track"], lk["grow"], lk["people"])
    drawn = _LOCK_MEMO.setdefault("drawn", {})
    if key not in drawn:
        while len(drawn) >= 4:  # the last few, so arms that draw it differently don't redraw it take by take
            drawn.pop(next(iter(drawn)))
        spec = {"track": lk["track"], "grow": lk["grow"], "max_objects": lk["people"], "preview_dir": preview_dir}
        ctrl, checks = rolling_core._build_control(source_video, spec)
        drawn[key] = ((ctrl[..., :3].clamp(0, 1) * 255).round().to(torch.uint8), checks, spec.get("preview_file"))
    return drawn[key]


def lock_patch():
    """The control net's own weights, loaded once and kept."""
    if _LOCK_MEMO.get("patch_name") != LOCK_PATCH:
        from comfy_extras.nodes_model_patch import ModelPatchLoader
        import folder_paths
        if LOCK_PATCH not in folder_paths.get_filename_list("model_patches"):
            raise ValueError(f"the structure lock needs {LOCK_PATCH} in models/model_patches")
        _LOCK_MEMO.update(patch=ModelPatchLoader().load_model_patch(LOCK_PATCH)[0], patch_name=LOCK_PATCH)
    return _LOCK_MEMO["patch"]


def layout(pieces):
    """Start frame of every piece, and the total. A bridge starts hold + drop frames before its left shot
    ends (it holds `hold` frames and re-makes the shot's last `drop`) and ends `hold` frames into its right
    shot. Every bridge carries its own hold and drop. On a side a bridge doesn't hold (its "hin" / "hout" is
    0), and between two shots in a row, nothing is shared: the next piece starts on the next frame."""
    starts, pos = [], 0
    for i, p in enumerate(pieces):
        if i:
            q = pieces[i - 1]
            pos = starts[-1] + q["frames"]
            if p["kind"] == "bridge":    # placed against the shot before it
                pos -= p.get("hin", p.get("hold", PIN)) + p.get("drop", 0)
            elif q["kind"] == "bridge":  # a shot, placed against the bridge before it
                pos -= q.get("hout", q.get("hold", PIN))
        starts.append(pos)
    return starts, starts[-1] + pieces[-1]["frames"]


def frame_label(n, pieces, starts):
    """(text, color) for the top-left label of global frame n. Shot frames win where pieces overlap."""
    for i, p in enumerate(pieces):
        if p["kind"] != "shot":
            continue
        s, ln = starts[i], p["frames"]
        before, after = bridge_at(pieces, i - 1), bridge_at(pieces, i + 1)
        h_in = before.get("hout", before.get("hold", PIN)) if before else 0
        hold = after.get("hin", after.get("hold", PIN)) if after else 0
        drop = after.get("drop", 0) if after else 0
        if s <= n < s + ln - drop:  # its last `drop` frames are shown as the bridge's
            k, f = p["no"], n - s + 1
            if f <= h_in:
                return f"SHOT {k}  f {f}/{ln} = BRIDGE {before['no']} end pin", (255, 255, 0)
            if f > ln - drop - hold:
                return f"SHOT {k}  f {f}/{ln} = BRIDGE {after['no']} start pin", (255, 255, 0)
            return f"SHOT {k}  f {f}/{ln}", (255, 255, 255)
    for i, p in enumerate(pieces):
        s, ln = starts[i], p["frames"]
        if p["kind"] == "bridge" and s <= n < s + ln:
            return f"BRIDGE {p['no']}  f {n - s + 1}/{ln}  FREE", (255, 165, 0)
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
#                   needs no file name), width, height, ref_image_size, the sampler, the sigmas; and, only when
#                   said and not the default: the sampler's eta / s noise, pin hold / pin hold sound
#   its own         kind, words as sent, frames rendered (run-up included), seed, its pictures, the reference video
#                   and where its stretch starts, the reference sound, the still's source render
#   when used       RefMods and their strengths; cond_tag (what the caller knows that the objects don't show: the
#                   RefMod picture count, a trimmed LoRA's sound share); audio copy / source and the sound's
#                   stretch; pins (frame and picture; for a clip of the source video its frames themselves, and
#                   its sound and where the stretch starts); an edit (the piece's own stretch of the source video
#                   and of the mask, grow, feather, invert; a held source sound counts as a copied one). Paste and
#                   the source setting's name are not in it: paste happens after decoding
#   a bridge        how it holds (mask / keyframe, hold, drop), both neighbours' fingerprints, the next shot's run-up
#   a later shot    the keystone's source, when the keystone is on
#   second stage    the first stage's fingerprint, the upscaler model, size and sigmas, its seed, and the
#                   neighbours' (or the keystone's) second-stage fingerprints; the upscaler when it isn't 3d
# A place picture (place_frame) is named the same way: every "every piece" entry, plus its words, frames, seed,
# pictures, RefMods and cond_tag.

CACHE_VERSION = 3  # 3: every LoRA patch is read, and the Royale names its model file and LoRAs. 2: the text encoder
# and the VAEs joined `common`. Pieces named under an older number are never found again;
# nothing here deletes them (they leave as the cache fills). Emptying the folder is a step of moving to v2.


def _fp(*parts):
    import hashlib
    return hashlib.sha1(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()


def _tensor_id(t):
    import hashlib
    if getattr(t, "file_id", None):  # a video picked on the Royale box: its file and stretch, not every frame read
        return t.file_id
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
    for k in pk:  # every patched layer, not a sample: a LoRA on a few layers, or its strength, must never go unseen
        h.update(str(k).encode())
        _feed(h, patches[k])
    # model_options carries more than it looks: Comfy's ModelSamplingMiniMaxH3 writes both shifts into
    # transformer_options, which is how a video or audio shift reaches every piece's and place's fingerprint
    _feed(h, getattr(model, "model_options", {}))
    _feed(h, sorted(str(k) for k in (getattr(model, "object_patches", {}) or {})))
    return h.hexdigest()


def sampler_id(sampler, sampler_name):
    import hashlib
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
    return royale_config.cache_dir("pieces")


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


def cache_put(fp, v, a, budget=None):
    d = _cache_dir()
    budget = float(royale_config.load()["cache_gb"]) * 2**30 if budget is None else budget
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
# Two sounds can be wired in, ref_audio and ref_audio_2. `audio` says what the first is for, `audio 2` the second:
#   generate    (audio only) H3 makes the sound; the first sound, if one is wired, isn't used.
#   off         (audio 2 only) the second sound isn't used.
#   reference   a voice to imitate (an <Audio n> in the prompt); it isn't copied.
#   source      the reference video's own soundtrack: each piece gets the stretch that goes with its stretch of
#               the video, paired with it.
#   copy        this sound is the take's sound. Each piece gets its stretch of it (the sound starts at the
#               video's first frame), VAE-encoded into its audio latent and locked, so the sampler keeps it and
#               draws the picture to fit. This is Seed Hunter's "<Audio 1> is Forced" group, through the same two
#               core nodes. The stretch is also a reference for the piece unless its media leaves that sound out.
#               Where the sound has run out, H3 makes the rest.
# One sound at most is copy and one at most is source, so a voice to imitate can ride beside a video's own sound
# or beside a sound that is copied. The tags, when a piece has all of it: the video's soundtrack is <Audio 1>
# (Comfy labels it ahead of its video), then the reference and copied sounds in the order of their inputs, then
# RefMod voices. A piece that lacks one of them has the tags in its words renumbered (sound_words).
# `sound` (on / off) is separate from all of that: whether the finished file gets a sound stream. It changes no
# piece and no cache name. `audio = silent` is the old word for generate with sound off.

AUDIO_MODES = ("generate", "reference", "source", "copy")
AUDIO_2_MODES = ("off", "reference", "source", "copy")
SOUND_MIN = 0.25  # seconds: a shorter leftover of the sound isn't worth encoding and is treated as its end


def read_audio(value):
    """What the first sound is for. (silent is read by read_sound_setting: it is two settings.)"""
    v = "generate" if value in (None, "") else str(value).strip().lower()
    if v not in AUDIO_MODES:
        raise ValueError(f"audio is one of {' | '.join(AUDIO_MODES)}, not \"{value}\"")
    return v


def read_audio_2(value, wired=False):
    """What the second sound is for. Nothing said: a reference when one is wired (a wired sound always was)."""
    if value in (None, ""):
        return "reference" if wired else "off"
    v = str(value).strip().lower()
    if v not in AUDIO_2_MODES:
        raise ValueError(f"audio 2 is one of {' | '.join(AUDIO_2_MODES)}, not \"{value}\"")
    return v


def read_onoff(value, what="sound"):
    if isinstance(value, bool):
        return value
    v = str(value).strip().lower()
    if v not in ("on", "off", "true", "false", "yes", "no", "1", "0"):
        raise ValueError(f"{what} is on or off, not \"{value}\"")
    return v in ("on", "true", "yes", "1")


def read_sound_setting(audio, sound=None):
    """(audio, sound) as typed -> (what the first sound is for, does the file get sound). audio = silent is
    generate with the sound off; a `sound` that is given outright wins over that."""
    on = True
    if str(audio).strip().lower() == "silent":
        audio, on = "generate", False
    if sound not in (None, ""):
        on = read_onoff(sound)
    return read_audio(audio), on


def node_sound(audio, sound, has_sound):
    """The node's settings -> (what the first sound is for, does the file get sound). With nothing said in
    `audio`, a wired sound is a reference."""
    if audio in (None, ""):
        audio = "reference" if has_sound else "generate"
    return read_sound_setting(audio, sound)


def sound_roles(audio, audio_2, has_1, has_2, has_video, has_source=False):
    """What each wired sound is for, checked -> [first, second], each None (not used), "reference", "source",
    "copy", or "clip": the source video's own sound (the setting is source, and a source video is wired; see
    "the source video"). Raises in plain words when a setting has nothing wired for it or the two can't both
    be had."""
    a1, a2 = read_audio(audio), read_audio_2(audio_2, has_2)
    if a1 != "generate" and not has_1:
        raise ValueError(f"audio = {a1} is about the reference video's own sound, and there is none: pick a reference video "
                         "file that has sound (a sound in the media loader is handed over, pinned or copied from the storyboard)")
    if a2 != "off" and not has_2:
        raise ValueError(f"audio 2 = {a2} is about the source video's own sound, and there is none: pick a source video "
                         "file that has sound, or mark a clip with sound for editing in the media loader")
    if a1 == a2 == "copy":
        raise ValueError("audio = copy and audio 2 = copy: a take has one sound, so only one of the two can be copied")
    if a1 == a2 == "source":
        raise ValueError("audio = source and audio 2 = source: the reference video has one soundtrack")
    if "source" in (a1, a2) and not (has_video or has_source):
        raise ValueError("audio" + (" 2" if a2 == "source" else "") + " = source is a video's own soundtrack, "
                         "and no ref_video or source_video is wired")
    if has_source:  # with a source video wired, source is that video's sound
        a1, a2 = ("clip" if a == "source" else a for a in (a1, a2))
    return [None if a1 == "generate" else a1, None if a2 == "off" else a2]


def sound_media(roles):
    """The media names of the sounds a piece is handed as references of their own (the storyboard box lists them)."""
    return [("audio", "audio_2")[k] for k, r in enumerate(roles) if r in ("reference", "copy")]


def sound_order(roles, has_video, auds=None, video=True):
    """Which sound each <Audio n> is, in order, for a piece that is handed the sounds in `auds` (None: every one)
    and the video or not. The video's soundtrack comes first, as Comfy labels it; then the references."""
    out = [k for k, r in enumerate(roles) if r == "source" and has_video and video]
    return out + [k for k, r in enumerate(roles) if r in ("reference", "copy") and (auds is None or k in auds)]


def sound_words(text, roles, has_video, auds, video, ended, where, voices=0):
    """A piece's words with its sound tags renumbered. The words name sounds as they are numbered when a piece
    has all of them (sound_order); H3 numbers them among the ones the piece is handed, and RefMod voices after
    those. A tag for a sound the piece's own media list leaves out is refused, as a picture's is. A tag for the
    copied sound in a piece that starts after that sound has ended (ended) is let through pointing at nothing:
    it gets the number after the last sound the piece has (voices = how many RefMod voices follow), which with
    no other sound is the tag as typed."""
    full, mine = sound_order(roles, has_video), sound_order(roles, has_video, auds, video)
    if mine == full:
        return text
    pos = {full.index(k) + 1: n + 1 for n, k in enumerate(mine)}

    def sub(m):
        n = int(m.group(1))
        if n > len(full):  # a RefMod voice: numbered after the sounds this piece has
            return f"<Audio {n - len(full) + len(mine)}>"
        if n not in pos:
            k = full[n - 1]
            name = "the node's first sound" if k == 0 else "the node's second sound"
            if roles[k] == "copy" and ended:
                return f"<Audio {len(mine) + voices + 1}>"
            raise ValueError(f"{where}: its words say <Audio {n}> ({name}) and this piece's media leaves that "
                             + ("video" if roles[k] == "source" else "sound") + " out")
        return f"<Audio {pos[n]}>"

    return re.sub(r"<Audio (\d+)>", sub, text)


def sound_lines(roles, has, has_video, sound=True, sv=None, pinned=(), tags=True, after=0):
    """The plan's words for the sound settings, one phrase each. sv: the source video, settled (set_source).
    pinned: the sounds (0, 1) a pin names. tags: False for model kind = image, where no sound has an <Audio n>."""
    full = sound_order(roles, has_video)
    out = []
    for k, r in enumerate(roles):
        name = "the node's first sound" if k == 0 else "the node's second sound"
        tag = f"<Audio {full.index(k) + 1 + after}>" if k in full else ""   # after: how many loader sounds come first
        if r == "reference":
            out.append(f"{name} is {tag}, a voice to imitate")
        elif r == "source":
            out.append(f"{name} is the reference video's own sound: each piece gets it for its stretch of the video, as {tag}")
        elif r == "copy":
            out.append(f"{name} is copied: held from the first frame, the picture drawn to fit it"
                       + (f"; each piece's stretch is its {tag}" if tags else ""))
        elif r == "clip":
            out.append(f"{name} is the source video's own sound: " + (
                "source = off, so it isn't used" if sv is None or not sv["on"] else
                "held under the edit from the first frame" if sv["mode"] == "edit" else
                "pinned with each clip of the source video, from the clip's first frame"))
        elif has[k] and k not in pinned:
            out.append(f"the sound wired into {name} isn't used")
        if has[k] and k in pinned:
            out.append(f"{name} is pinned from a frame on (see the pins)")
    if not sound:
        out.append("sound off: the pieces are the same, and the file has no sound")
    return out


def sound_left(sound, f0):
    """Is there still (SOUND_MIN or more of) this sound at video frame f0?"""
    return sound["waveform"].shape[-1] - round(f0 / FPS * sound["sample_rate"]) >= SOUND_MIN * sound["sample_rate"]


def check_sound_words(pieces, roles, sounds, has_video, n_pics, runup, shape=None):
    """The refusal sound_words makes (a tag for a sound the piece's media list leaves out), for a plan drawn up
    ahead of the render (the Royale's). pieces: after set_holds."""
    starts, _ = layout(pieces)
    cp = next((k for k, r in enumerate(roles) if r == "copy"), None)
    for i, p in enumerate(pieces):
        where = p["name"]
        _, video, auds = pick_media(p["media"], n_pics, has_video, [x is not None for x in sounds], where)
        ended = cp is not None and not sound_left(sounds[cp], starts[i] - (runup if (p["kind"] == "shot" and i > 0) else 0))
        auds = [k for k in auds if roles[k] in ("reference", "copy") and not (k == cp and ended)]
        all_sound_words(p["text"], roles, has_video, auds, video, ended, where, 0, shape, pick_refs(p["media"], shape, where))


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
                 audio_2=None, ref_audio_2=None, sound=None, volume=None,
                 upscale_pass=False, upscale_megapixels=1.5, upscale_steps=2, upscale_denoise=0.4,
                 frame_labels=False, pictures=(), ref_video=None, ref_audio=None,
                 solo=None, extra_notes=(), hold=(PIN, 0), piece_cache=None, stream_to=None, report=None,
                 keystone=False, mods=None, stack_pictures="every 4th", cond_tag=None, progress=None,
                 same_seed=False, frame_pins=None, source_video=None, source_mask=None, source=None,
                 model_kind=None, eta=None, s_noise=None, pin_hold=None, pin_hold_sound=None, upscaler=None,
                 control_video=None, lock=None, upscale_model=None, runup=17, bridge_color=True,
                 names_only=False, refs=None):
    # runup: frames every shot after the first renders ahead of the ones that are shown (0 or a multiple of 17).
    # bridge_color: ease each bridge's free frames onto the colours of its two shots, after decoding.
    # pin_mode: how a bridge holds its shots, mask or keyframe (read_bridge_method).
    # control_video, lock: a control video for Comfy's Fun ControlNet, and its setting. See "the structure lock" above.
    # eta, s_noise, pin_hold, pin_hold_sound, upscaler: see "the dials" above. None = nothing said.
    # model_kind: reference | image, which Comfy node builds every piece's conditioning. See "the model kind" above.
    # source_video, source_mask, source: a video the take is built on, the mask of an edit, and what the video is
    # for (off | pins | continue N | edit ...). See "the source video" above.
    # audio: generate | reference | source | copy, what ref_audio is for. audio_2: off | reference | source | copy,
    # what ref_audio_2 is for. sound: on / off, whether the file gets sound. See "sound" above.
    # frame_pins: the run's pins (storyboard.read_pins has the form), for a timeline handed over as data. A
    # timeline the storyboard box built already carries them on its shots, and gets None here. See plan_pins.
    # same_seed: every piece that has no seed of its own renders on the run's seed (no counting up per piece).
    # progress: a function handed a dict as the take moves along: once {"event": "pieces", "pieces": [...],
    # "upscale": bool} before anything renders (each piece with "cached": [first stage, upscale] already in the cache), then {"piece": i, "stage": "lo" | "hi", "state": "rendering" |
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
    # piece_cache: None = on, False = render everything fresh and save nothing.
    # stream_to: write the finished video straight to this mp4 (what comes back is then the small proxy).
    # report: a dict that is filled with what was made (frames, size, file, pieces, what came from the cache).
    # names_only: render nothing, return each piece's cache names: {"upscale", "cache": on or off, "pieces": [{"name",
    # "kind", "frames", "render", "lo", "hi"}]}. What it costs is what a take does before its first piece renders.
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
    from comfy_extras.nodes_minimax_h3 import MiniMaxH3ImageToVideo, MiniMaxH3ReferenceToVideo

    NT = comfy.nested_tensor.NestedTensor
    tag = "[H3 Rolling Timeline]"
    audio, sound = read_sound_setting(audio, sound)
    sounds = [ref_audio, ref_audio_2]
    sv = read_source(source, source_video, source_mask)
    roles = sound_roles(audio, audio_2, ref_audio is not None, ref_audio_2 is not None, ref_video is not None,
                        source_video is not None)
    audio_2 = {None: "off", "clip": "source"}.get(roles[1], roles[1])
    kind = read_kind(model_kind)
    image = kind == "image"
    dials = sampler_dials(sampler_name, eta, s_noise)
    holds = read_holds(pin_hold, pin_hold_sound)
    up_kind = read_upscaler(upscaler)
    had_video, had_mods, wired_roles = ref_video is not None, bool(mods), roles
    # refs: the videos and sounds out of the media loader (see "videos and sounds out of the media loader")
    refs = refs if refs and (refs.get("videos") or refs.get("sounds")) else None
    shape = refs_shape(refs)
    if image:  # no references: see set_kind for the plan's line about what is left out
        roles, ref_video, mods = kind_roles(kind, roles), None, None
    cp = next((k for k, r in enumerate(roles) if r == "copy"), None)   # which sound is the take's own, if one is
    src = next((k for k, r in enumerate(roles) if r == "source"), None)
    clip_k = next((k for k, r in enumerate(roles) if r == "clip"), None)  # which is the source video's own sound
    pin_mode = read_bridge_method(pin_mode)
    runup = int(runup)
    if runup % 17 or runup < 0:
        raise ValueError(f"runup {runup}: it has to be a multiple of 17 frames (H3's block size) so the pins line up")
    pieces, notes = parse_timeline(timeline, prompt, beat, shot_frames, bridge_frames)
    keystone = set_keystone(pieces, keystone)
    notes = list(extra_notes) + notes
    slot_at = [n + 1 for n, x in enumerate(pictures) if x is not None]  # loaded picture k is slot slot_at[k]
    P = len(pieces)
    N = sum(p["kind"] == "shot" for p in pieces)
    hold, drop, pin_mode = set_holds(pieces, hold, pin_mode)
    sv = set_source(pieces, frame_pins, sv, source_mask is not None)
    edit = sv is not None and sv["mode"] == "edit"
    # the sound that is held from the first frame: a copied one, or under an edit the source video's own
    hk = cp if cp is not None else clip_k if edit else None
    copied = sounds[hk] if hk is not None else None
    def ref_sound(n, where):
        """The media loader's sound n, by its own numbering (ref_sounds)."""
        items = ref_sounds(shape)
        if not refs or not 1 <= n <= len(items):
            raise ValueError(f"{where}: audio {n} is asked for and the media loader has " + (f"{len(items)} sound(s)" if items else "no sounds"))
        kind_, j = items[n - 1]
        return refs["tracks"][j] if kind_ == "t" else refs["sounds"][j]

    def snd_key(x):
        return [_tensor_id(x["waveform"]), x["sample_rate"]]

    pin_lines = plan_pins(pieces, frame_pins, slot_at, sv=sv, wired=[x is not None for x in sounds], shape=shape)
    pin_lines += set_kind(pieces, kind, runup, slot_at, had_video, wired_roles, had_mods)
    for i, p in enumerate(pieces):
        if p["kind"] == "bridge":
            need, why = p["hin"] + p["hout"] + p["drop"] + 5, f"holds {p['hold']} frames at " + (
                "each end" if p["hin"] and p["hout"] else "one end") + (f" and re-makes {p['drop']}" if p["drop"] else "")
        else:
            before, after = bridge_at(pieces, i - 1), bridge_at(pieces, i + 1)
            h_in = before["hout"] if before else 0
            h_out, d_out = (after["hin"], after["drop"]) if after else (0, 0)
            need, why = h_in + h_out + d_out, "gives its bridges " + " + ".join(str(x) for x in (h_in, h_out, d_out) if x) + " frames"
        if p["frames"] < need:
            nm = p["name"]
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
    for i, p in enumerate(pieces):
        p["lead"] = runup if (p["kind"] == "shot" and i > 0) else 0  # its name, number and seed place: see number()
        p["render"] = p["frames"] + p["lead"]
        # The reference video is read as a source as long as the whole timeline, looping if it is shorter:
        # each piece gets the frames that fall where it sits (its run-up included). A looping motion
        # reference (a run cycle) then drives every piece at one pace and in step with its neighbours.
        p["vstart"] = (starts[i] - p["lead"]) % ref_video.shape[0] if ref_video is not None else 0
        # copy: the sound runs along the timeline from its first frame, so a piece's stretch starts where its
        # render does (a later shot's run-up included) and joins line up with the neighbours' stretches
        p["astart"] = starts[i] - p["lead"]
        # what is held as this piece's sound, and where in it the piece's render starts (p["cat"], in frames): the
        # sound copied by setting, along the timeline; or a sound out of the media loader that the storyboard
        # copies, along the whole take the same way ("take") or into one shot from the sound's own start ("shot",
        # the shot's hidden run-up left silent ahead of it)
        p["cps"], p["cat"], p["cpid"] = copied, p["astart"], None
        own = p.get("copy")
        if own and not image:
            if copied is not None:
                raise ValueError(f"{p['name']}: the storyboard copies audio {own['audio']} into it, and "
                                 + ("a sound is already copied by the audio setting" if cp is not None else
                                    "an edit already holds the source video's own sound") + ": a piece has one sound")
            snd = ref_sound(own["audio"], p["name"])
            if own.get("from") == "take":
                p["cps"], p["cpid"] = snd, [snd_key(snd), "take"]
            else:
                quiet = torch.zeros(snd["waveform"].shape[:-1] + (round(p["lead"] / FPS * snd["sample_rate"]),),
                                    dtype=snd["waveform"].dtype)
                p["cps"], p["cat"] = {"waveform": torch.cat([quiet, snd["waveform"]], -1), "sample_rate": snd["sample_rate"]}, 0
                p["cpid"] = [snd_key(snd), "shot", p["lead"]]
        p["snd"] = sound_slice(p["cps"], p["cat"], p["render"]) if p["cps"] is not None else None

    ve = None
    if edit:
        # the take's size is the source video's shape at the node's pixel count (never enlarged), as the Fantastic
        # pack sizes an edit; every piece is the same size because every piece is cut from the one video
        check_edit(pieces, sv, source_mask, runup, F, roles)
        ve = rolling_refmods.video_edit()
        w, h, _ = ve.budget_size(source_video.shape[2], source_video.shape[1], w, h)
        if keystone:
            keystone = any(p.update(key=False) for p in pieces)
            notes.append("keystone: left off, an edit already holds every shot to the source video")

    lk = read_lock(lock, control_video, source_video)
    check_lock(lk, up_kind, upscale_pass)
    ctrl = lock_checks = lock_preview = None
    if lk is not None:
        ctrl, lock_checks, lock_preview = lock_control(lk, control_video, source_video)
        if ctrl.shape[0] < F:
            notes.append(f"structure lock: the control video is {ctrl.shape[0]} frames and the take is longer; its last "
                         "frame is held from there on")

    def ctrl_part(p):
        """The stretch of the control video that goes with this piece, held on its last frame past its end."""
        idx = torch.arange(p["astart"], p["astart"] + p["render"]).clamp(0, ctrl.shape[0] - 1)
        seg = ctrl[idx][..., :3]
        return seg.float() / 255 if seg.dtype == torch.uint8 else seg

    cur = {"i": None}  # the piece being rendered: sample() asks model_of for its model

    def model_of(i):
        """The model piece i is sampled with: under a lock, a copy patched with the control net and the piece's own
        stretch of the control video (Comfy's own Apply node); otherwise the model as handed in."""
        if lk is None or i is None:
            return model
        from comfy_extras.nodes_minimax_h3 import MiniMaxH3FunControlNetApply
        out = MiniMaxH3FunControlNetApply.execute(model=model, model_patch=lock_patch(), vae=vae, strength=lk["strength"],
                                                  start_percent=lk["start"], end_percent=lk["end"],
                                                  control_video=ctrl_part(pieces[i]))
        return (getattr(out, "args", None) or out.result)[0]

    def fitted(snd, f0, n):
        """The sound from video frame f0, n frames of it, at the audio VAE's rate and a whole number of latents
        long, or None where it has ended. Comfy's VAE encode crops whatever isn't a whole number of latents (800
        samples at 32 kHz) off BOTH ends of what it is given, so a stretch of an odd length would lose up to 12 ms
        from its front and play that much early (measured: a 56-frame shot, 4.2 ms). So the stretch is brought to
        the VAE's rate here and filled out to whole latents: with the sound that follows it where there is some,
        with silence where the sound has ended."""
        import comfy.audio
        rate = int(getattr(audio_vae, "audio_sample_rate", 32000))
        hop = int(getattr(audio_vae, "downscale_ratio", 800))
        more = sound_slice(snd, f0, n + math.ceil(hop / rate * FPS) + 1)
        if more is None:
            return None
        wf, sr = more["waveform"], more["sample_rate"]
        if sr != rate:
            wf = comfy.audio.resample(wf, sr, rate)
        wf = wf[..., :-(-round(n / FPS * rate) // hop) * hop]
        if wf.shape[-1] % hop:
            wf = torch.nn.functional.pad(wf, (0, hop - wf.shape[-1] % hop))
        return {"waveform": wf, "sample_rate": rate}

    def mask_part(p):
        """The stretch of the edit's mask that goes with this piece: [frames, H, W]."""
        m = source_mask.reshape(-1, source_mask.shape[-2], source_mask.shape[-1]).float()
        return m.expand(p["render"], -1, -1) if m.shape[0] == 1 else m[p["astart"]:p["astart"] + p["render"]]

    def name(i):
        return pieces[i]["name"]

    def pin_of(i):
        """How bridge i holds its ends.
        mask: the ends it holds are the shots' real latents, written in and locked (exact frames, plain cuts).
        keyframe: as guide clips only; the bridge draws its own copy and the joins are crossfades."""
        return pieces[i]["pin"] or pin_mode

    def joint(i):
        """How piece i meets what is already placed: (the frames they share, the bridge's method), or None where
        nothing is shared: the first piece, a shot straight after a shot, the side of a bridge that isn't held."""
        if i == 0:
            return None
        if pieces[i]["kind"] == "bridge":
            return (pieces[i]["hin"], pin_of(i)) if pieces[i]["hin"] else None
        q = bridge_at(pieces, i - 1)
        return (q["hout"], pin_of(i - 1)) if q and q["hout"] else None

    pics = [p for p in pictures if p is not None]
    looks = {k: sum(1 for m, _ in mods or () if m.kind == k) for k in ("image", "video")}
    for i, p in enumerate(pieces):
        piece_media(p, name(i), len(pics), slot_at, had_video, [x is not None for x in sounds], roles, cp,
                    copied is not None and p["cps"] is copied and p["snd"] is None, image, sum(1 for m, _ in mods or () if m.kind == "audio"),
                    ref_video is not None, i > 0, shape)
        for g in p["fpins"]:
            if "aud" in g or "laud" in g:  # a sound from this frame on: as much of it as the shot has left
                g["snd"] = fitted(sounds[g["aud"]] if "aud" in g else ref_sound(g["laud"], name(i)), 0, p["render"] - p["lead"] - g["frame"])
                if g["snd"] is None:
                    raise ValueError(f"{name(i)}: {g['words']}: that sound is under {SOUND_MIN:g} seconds long")
                continue
            if g.get("clip"):  # a clip of the source video, and its stretch of that video's sound when one is wired
                g["snd"] = fitted(sounds[clip_k], *g["clip"]) if clip_k is not None and not edit else None

    # Solo: only one piece of the timeline is rendered (a bridge brings its two shots). The piece keeps its
    # place in the whole timeline (seed, run-up, slice of the reference video), so what it renders is exactly
    # what the full run would, and the full run then finds it in the piece cache.
    solo_line = ""
    if solo is not None and 0 <= solo < P:
        on_bridge = pieces[solo]["kind"] == "bridge"
        a, b = (solo - 1, solo + 1) if on_bridge else (solo, solo)
        solo_line = f"solo: only {name(solo)} of the {P} pieces" + (" (with its two shots)" if on_bridge else "")
        if any(p["still"] for p in pieces[a:b + 1]):
            solo_line += "; {still} isn't available in a solo run and was left out"
        pieces = pieces[a:b + 1]
        for p in pieces:
            p["still"] = False
        P = len(pieces)
        N = sum(p["kind"] == "shot" for p in pieces)
        starts, F = layout(pieces)
        # the plan lists the pins of the pieces this run makes, not of the whole storyboard
        pin_lines = [f"{p['name']} pins: " + ", ".join(g["words"] for g in p["fpins"]) for p in pieces if p["fpins"]] + [
            x for x in pin_lines if image and (x.startswith("model kind") or x.split(":")[0] in [p["name"] for p in pieces])]
    use_still = any(p["still"] for p in pieces)
    refmod_encoder = rolling_refmods.encoder() if mods is not None else None
    if mods:
        notes.append("RefMods, with all the media: " + "; ".join(
            rolling_refmods.tags(mods, len(pics), (ref_video is not None) + shape["videos"],
                                 len(sound_order(roles, ref_video is not None)) + len(ref_sounds(shape)))))
    if refs and not image:
        nm = refs.get("names") or {}
        vn, sn = nm.get("videos") or [], nm.get("sounds") or []
        said = [f"<Video {v + 1}> = {vn[v] if v < len(vn) else 'video ' + str(v + 1)}" for v in range(shape["videos"])]
        said += [f"<Audio {n + 1}> = " + ((vn[j] if j < len(vn) else f"video {j + 1}") + "'s soundtrack" if k == "t" else
                                           (sn[j] if j < len(sn) else f"sound {j + 1}")) for n, (k, j) in enumerate(ref_sounds(shape))]
        notes.append("from the media loader, each handed to H3 whole: " + "; ".join(said))
    keystone = any(p["key"] for p in pieces)
    if keystone and pieces[0]["gi"] != 0:
        keystone = any(p.update(key=False) for p in pieces)
        solo_line += "; the keystone needs shot 1 and was left out of this solo run"
    keystone_clash(pieces, runup)
    keyed_shots = [p["no"] for p in pieces if p["key"]]
    if keystone and not runup:
        notes.append("keystone with no lead-in: a shot that gets it opens on shot 1's first frame, in view")

    upscaler, up_model, tiler = None, None, None
    if upscale_pass:
        upscaler, up_model = pick_upscaler(up_kind, upscale_model)
        check_tiled(up_kind, P, edit)
        if up_kind == "tiled":
            tiler = [nodes.NODE_CLASS_MAPPINGS.get(n) for n in ("MMH3SplitUpscale", "MMH3TemporalSplitParamsV10", "MMH3SpatialSplitParamsV10")]
            if None in tiler:
                raise ValueError("upscaler = tiled needs the Split Upscale nodes of the Minimax H3 Latent Upscaler pack, and this copy of it has none")

    def ts(f):
        return f"{f / FPS:.2f}s"

    rows = []
    for i, p in enumerate(pieces):
        s, ln = starts[i], p["frames"]
        row = f"  {name(i)}: frames {s}-{s + ln - 1} ({ts(s)}, {ln} frames)"
        if p["kind"] == "bridge":
            row += f", free {s + p['hin']}-{s + ln - p['hout'] - 1}"
            if (p["hold"], p["drop"] if p["hin"] else drop) != (hold, drop):
                row += f" | holds {p['hold']}" + (f", re-makes the last {p['drop']} of the shot before" if p["drop"] else "")
            if not p["hout"]:
                row += f" | holds {name(i - 1)} only: a hard cut to {name(i + 1)}"
            if not p["hin"]:
                row += f" | holds {name(i + 1)} only: a hard cut in from {name(i - 1)}"
            if pin_of(i) != pin_mode:
                row += " | holds its shots " + ("as keyframe guides" if pin_of(i) != "mask" else "as their own frames")
        elif i and pieces[i - 1]["kind"] == "shot":
            row += f" | a hard cut from {name(i - 1)}"
        if p["media"] not in (None, "all"):
            got = [f"picture_{j + 1}" for j in p["pics"]] + ["video"] * p["video"] + [("audio", "audio_2")[k] for k in p["auds"]]
            row += f" | media: {', '.join(got) or 'none'}"
        if p.get("copy") and p["cps"] is not None:
            row += f" | audio {p['copy']['audio']} is copied into it" + (", along the take" if p["copy"].get("from") == "take" else ", from its start")
        if p["cps"] is not None and (p["snd"] is None or p["snd"]["waveform"].shape[-1] < round(p["render"] / FPS * p["cps"]["sample_rate"]) - 1):
            row += (" | the copied sound " if cp is not None or p.get("copy") else " | the source video's sound ") + ("has ended: H3 makes this piece's" if p["snd"] is None else
                                             f"ends {p['snd']['waveform'].shape[-1] / p['cps']['sample_rate']:.2f}s into this piece: H3 makes the rest")
        if p["seed"] is not None:
            row += f" | seed {p['seed']}"
        rows.append(row)
    shot_lens = sorted({p["frames"] for p in pieces if p["kind"] == "shot"})
    bridge_lens = sorted({p["frames"] for p in pieces if p["kind"] == "bridge"})
    B = P - N  # bridges; the other joins between shots are hard cuts
    plan = (f"{N} shot(s) of {'/'.join(map(str, shot_lens))} frames"
            + (f" + {B} bridge(s) of {'/'.join(map(str, bridge_lens))} frames" if B else "")
            + (f" + {N - 1 - B} hard cut(s)" if N - 1 - B else "")
            + f" at {w}x{h} -> {F} frames ({F / FPS:.2f}s)"
            # how a bridge grips its two shots. Not called pins: a pin is a picture locked onto a frame (plan_pins)
            + (f" | each bridge holds {hold} frames of the shot on each side"
               + ("" if pin_mode == "mask" else ", as keyframe guides") if B else "")
            + (f" | each bridge re-makes the last {drop} frames of the shot before it" if drop and B else "")
            + (f" | lead-in: every shot after the first renders {runup} extra frames at its start that aren't shown"
               if runup and P > 1 else "")
            + (" | a frame of shot 1 is an extra picture for every later piece whose prompt says {still}"
               if use_still else "")
            + (" | keystone: shot 1's first frame is locked into frame 0 of "
               + ("every later shot" if len(keyed_shots) == N - 1 else "shot " + ", ".join(map(str, keyed_shots))) if keystone else "")
            + (f" | same seed: every piece renders on seed {seed}" if same_seed and P > 1 else "")
            + ("" if sv is None else " | source = off: the source video isn't used" if not sv["on"] else
               f" | an edit of the source video at {w}x{h}: each piece starts from its own stretch of it, the mask's white is made again"
               + (f" (grown {sv['grow']} px" + (f", feather {sv['feather']}" if sv["feather"] else "") + (", inverted" if sv["invert"] else "") + ")")
               + (", and the rest is put back from the source's own frames" if sv["paste"] else ", and the rest is held, not put back")
               if edit else f" | carries on from the source video: its last {sv['tail']} frames are pinned from shot 1's first frame"
               if sv["mode"] == "continue" else "")
            + "".join(" | " + x for x in sound_lines(roles, [x is not None for x in sounds], ref_video is not None, sound, sv,
                                                     {g["aud"] for p in pieces for g in p["fpins"] if "aud" in g}, tags=not image,
                                                     after=len(ref_sounds(shape))))
            + (f" | upscale to {upscale_megapixels} MP with {up_model}" + (", polished in tiles" if up_kind == "tiled" else "")
               + f", {upscale_steps} steps @ {upscale_denoise}" if upscaler else "")
            + (" | sampler " + ", ".join(f"{k.replace('_', ' ')} {v:g}" for k, v in dials.items()) if dials else "")
            + "".join(" | " + x for x in hold_lines(holds))
            + ("" if lk is None else " | " + lock_line(lk, ctrl.shape[0])) + "\n" + "\n".join(([f"  {solo_line}"] if solo_line else []) + rows
                                                       + ["  " + x for x in pin_lines] + ["  note: " + n for n in notes]))
    if lock_checks:
        plan += "\n  " + lock_checks.replace("\n", "\n  ") + (f"\n  lock preview: {lock_preview}" if lock_preview else "")
    if not names_only:
        print(f"{tag} {plan}")

    model_sampling = model.get_model_object("model_sampling")
    sigmas = comfy.samplers.calculate_sigmas(model_sampling, scheduler, steps).cpu()
    sampler = dialed_sampler(sampler_name, dials)
    up_sigmas = None
    if upscaler:
        total = max(upscale_steps, int(upscale_steps / max(upscale_denoise, 1e-3)))
        up_sigmas = comfy.samplers.calculate_sigmas(model_sampling, "linear_quadratic", total).cpu()[-(upscale_steps + 1):]

    # ---- fingerprints (see "the piece cache" above)
    use_cache = royale_config.size("cache_gb") > 0 if piece_cache is None else bool(piece_cache)
    common = None
    if use_cache:
        try:
            common = [CACHE_VERSION, model_id(model), weights_id(clip), weights_id(vae), weights_id(audio_vae),
                      w, h, ref_image_size, sampler_id(sampler, sampler_name), [round(float(x), 6) for x in sigmas]]
            # the dials, only when one was said: a sampler built with them is fingerprinted by its function's name
            # alone, and the holds are two numbers on the conditioning
            if dials:
                common.append(["sampler dials", sorted(dials.items())])
            if holds:
                common.append(["holds", sorted(holds.items())])
            pic_ids = [_tensor_id(p) for p in pics]
            vid_id = _tensor_id(ref_video) if ref_video is not None else None
            aud_ids = [[_tensor_id(x["waveform"]), x["sample_rate"]] if x is not None else None for x in sounds]
            snd_id = lambda x: [_tensor_id(x["waveform"]), x["sample_rate"]] if x is not None else None
            ref_ids = ({"v": [_tensor_id(v) for v in refs["videos"]], "t": [snd_id(t) for t in refs["tracks"]],
                        "s": [snd_id(x) for x in refs["sounds"]]} if refs else None)
            up_parts = ([upscale_megapixels, up_model, [round(float(x), 6) for x in up_sigmas]] if upscaler else None)
            if upscaler and up_kind != "3d":
                up_parts.append(up_kind)
            mod_ids = ([[_tensor_id(m.latent), m.kind, round(float(x), 4)] for m, x in mods] if mods is not None else None)
            for p in pieces:  # the source video by the frames a piece actually uses, so another video with those frames is a hit
                for g in p["fpins"]:
                    if g.get("clip"):
                        g["cid"] = _tensor_id(source_video[g["clip"][0]:g["clip"][0] + g["clip"][1]])
                if lk is not None:  # by the frames the piece is steered with, wherever they came from
                    p["ctl"] = _tensor_id(ctrl_part(p))
                if edit:
                    p["eid"] = [_tensor_id(source_video[p["astart"]:p["astart"] + p["render"]]), _tensor_id(mask_part(p))]
        except Exception as e:
            print(f"{tag} piece cache off for this run: couldn't fingerprint the inputs ({e})")
            use_cache = False
            plan += f"\n  note: the piece cache is off for this take: the inputs couldn't be fingerprinted ({e})"

    def seeds(i):
        own, g = pieces[i]["seed"], pieces[i]["si"]
        if own is not None:
            s = int(own)  # own seed: same prompt + same seed = the same clip
        elif same_seed:
            s = seed
        elif pieces[i]["kind"] == "shot":
            s = seed + g
        else:
            s = seed + 50000 + g
        return s, s + 100000

    def resolved(p, with_the_still):
        """The words and the number of pictures this piece is actually handed."""
        return sent_words(p, len(pics), ref_video is not None, looks, with_the_still)

    fps = {}

    def fingerprint(i, still_from=None):
        """(lo, hi) fingerprints of piece i. still_from = the fingerprint of the render the still was cut from."""
        pieces[i]["sent_text"] = resolved(pieces[i], still_from is not None)[0]   # for the report: the words as handed over
        if not use_cache:
            fps[i] = (None, None)
            return
        p = pieces[i]
        text, _ = resolved(p, still_from is not None)
        s_lo, s_hi = seeds(i)
        lo = [p["kind"], common, text, p["render"], s_lo, [pic_ids[j] for j in p["pics"]],
              [vid_id, p["vstart"]] if p["video"] else None, [aud_ids[k] for k in p["auds"]] or None,
              still_from if p["still"] else None]
        if mod_ids is not None:
            lo += ["refmods", mod_ids]
        if any(p["refs"]):   # the loader's videos (each with its paired sound or without) and sounds this piece is handed
            lo += ["loader", [[ref_ids["v"][v], ref_ids["t"][v] if v in p["refs"][1] else None] for v in p["refs"][0]],
                   [ref_ids["s"][j] for j in p["refs"][2]]]
        if cond_tag:
            lo += ["cond", cond_tag]
        if p["cps"] is not None and p["snd"] is not None:  # the sound itself and which stretch of it this piece holds
            lo += ["copy", aud_ids[hk] if p["cpid"] is None else p["cpid"], p["cat"], "whole latents"]
        if src is not None and p["video"]:  # the stretch is the video's, already above
            lo += ["source", aud_ids[src]]
        if image:  # the same model and words through the other node are another piece
            lo += ["kind", "image"]
        if p["fpins"]:  # which frame of the render, and the picture itself; the size is in `common`
            lo += ["pins", [[p["lead"] + g["frame"], "sound", aud_ids[g["aud"]]] if "aud" in g else
                            [p["lead"] + g["frame"], "sound", snd_key(ref_sound(g["laud"], p["name"]))] if "laud" in g else
                            [p["lead"] + g["frame"], pic_ids[g["pic"]]] + ([g["i2v"]] if g.get("i2v") else []) if not g.get("clip") else
                            [p["lead"] + g["frame"], "clip", g["cid"], [aud_ids[clip_k], g["clip"][0]] if g["snd"] is not None else None]
                            for g in p["fpins"]]]
        if lk is not None:  # a model patch: the model's own fingerprint is taken before it goes on
            lo += ["control", LOCK_PATCH, p["ctl"], lk["strength"], lk["start"], lk["end"]]
        if edit:  # the stretch and its mask, and how the mask is shaped. The size is in `common`; paste comes after decoding
            lo += ["edit", p["eid"], sv["grow"], sv["feather"], sv["invert"]]
        bridge = p["kind"] == "bridge"
        if bridge:  # the shots it holds; a side that is a hard cut has no say in what the bridge renders
            fa, fb = fps[i - 1] if p["hin"] else ("cut", "cut"), fps[i + 1] if p["hout"] else ("cut", "cut")
            lo += [pin_of(i), fa[0], fb[0]] + ([pieces[i + 1]["lead"]] if p["hout"] and pieces[i + 1]["lead"] else [])
            if (p["hold"], p["drop"]) != (PIN, 0):
                lo += ["hold", p["hold"], p["drop"]]
        elif p["key"]:
            lo += ["keystone", fps[0][0]]
        lo = _fp(*lo)
        hi = None
        if upscaler:
            hi = [lo, up_parts, s_hi]
            if bridge:
                hi += [fa[1], fb[1]]
            elif p["key"]:
                hi += [fps[0][1]]
            hi = _fp(*hi)
        fps[i] = (lo, hi)

    def cached(i):
        lo, hi = fps[i]
        return cache_has(lo) and (not upscaler or cache_has(hi))

    # every piece's cache names before anything renders: shots first, then bridges (a bridge's includes its two
    # shots'). The still is identified by the render it was cut from, shot 1, so its name is known now too and a
    # cached shot 1 gives the same still fingerprint every run.
    pasting = edit and sv["paste"]
    fingerprint(0)
    still_from = (([fps[0][0], "pasted"] if pasting else fps[0][0]) if use_cache else "the still") if use_still else None
    for i in [k for k in range(1, P) if pieces[k]["kind"] == "shot"] + [k for k in range(P) if pieces[k]["kind"] == "bridge"]:
        fingerprint(i, still_from)
    if names_only:
        return {"upscale": bool(upscaler), "cache": use_cache,
                "pieces": [{"name": name(i), "kind": p["kind"], "frames": p["frames"], "render": p["render"],
                            "lo": fps[i][0], "hi": fps[i][1]} for i, p in enumerate(pieces)]}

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
        if image:  # a prompt, and the pictures pinned on the render's first and last frame, if any
            ends = {g["i2v"]: pics[g["pic"]][:1] for g in p["fpins"] if g.get("i2v")}
            return MiniMaxH3ImageToVideo.execute(clip=clip, vae=vae, prompt=p["text"], width=w, height=h, length=p["render"],
                                                 first_frame=ends.get("first"), last_frame=ends.get("last")).args
        images = [pics[j] for j in p["pics"]]
        if p["still"] and still is not None:
            images = images + [still]
        words = resolved(p, still is not None)[0]
        video = (ref_video[[(p["vstart"] + t) % ref_video.shape[0] for t in range(p["render"])]] if p["video"] else None)
        voices = [p["snd"] if k == cp else sounds[k] for k in p["auds"]]  # a copied sound: this piece's stretch of it
        track = (sound_slice(sounds[src], p["vstart"], p["render"], ref_video.shape[0])
                 if src is not None and video is not None else None)
        # the loader's come first, whole; then the reference video's stretch and the node's own sounds
        rv, rt, rs = p["refs"]
        videos = [refs["videos"][v] for v in rv] + ([video] if video is not None else [])
        tracks = [refs["tracks"][v] if v in rt else None for v in rv] + ([track] if video is not None else [])
        voices = [refs["sounds"][j] for j in rs] + voices
        if refmod_encoder is not None:
            cond, ref_map, latent = refmod_encoder.encode(
                clip, words, width=w, height=h, length=p["render"],
                ref_image_size=ref_image_size, mods=list(mods), vae=vae, audio_vae=audio_vae,
                stack_pictures="all" if stack_pictures == "all" else "every 4th",
                references={"pictures": images, "videos": videos,
                            "video_audios": tracks if any(t is not None for t in tracks) else [],
                            "audios": voices})
            if not p.get("map_shown"):
                p["map_shown"] = True
                print(f"{tag} {p['name']} reads its references as: " + " | ".join(ref_map.splitlines()))
            return cond, latent
        out = MiniMaxH3ReferenceToVideo.execute(
            clip=clip, prompt=words, width=w, height=h, length=p["render"],
            ref_image_size=ref_image_size, vae=vae, audio_vae=audio_vae,
            ref_images={f"ref_image_{j + 1}": im for j, im in enumerate(images)} or None,
            ref_videos={f"ref_video_{j + 1}": v for j, v in enumerate(videos)} or None,
            ref_video_audios={f"ref_video_audio_{j + 1}": t for j, t in enumerate(tracks) if t is not None} or None,
            ref_audios={f"ref_audio_{j + 1}": v for j, v in enumerate(voices)} or None)
        return out.args

    def sample(cond, latent_samples, sig, noise_seed, mask=None):
        if holds:  # one place: after Add Guide, Image to Video, a keyframe bridge and the RefMod encoder alike
            cond = node_helpers.conditioning_set_values(cond, holds)
        guider = Guider_Basic(model_of(cur["i"]))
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
        ends = [g for g in p["fpins"] if g.get("i2v")]
        v = samples.unbind()[0]
        if ends and (v.shape[4] * 16, v.shape[3] * 16) != (w, h):
            # the upscale pass: Image to Video made its first and last frame at the first stage's size, and a
            # keyframe has to be the size of the latent it is for. The same two pictures, fitted the same way
            # (first stretched, last cropped), at this size, in the order Image to Video lists them
            kfs = list(cond[0][1]["minimax_keyframes"])
            for n, way in enumerate(x for x in ("first", "last") if any(g["i2v"] == x for g in ends)):
                g = next(g for g in ends if g["i2v"] == way)
                img = comfy.utils.common_upscale(pics[g["pic"]][:1, ..., :3].movedim(-1, 1), v.shape[4] * 16, v.shape[3] * 16,
                                                 "lanczos", "disabled" if way == "first" else "center").movedim(1, -1)
                kfs[n] = dict(kfs[n], latent=vae.encode(img))
            cond = node_helpers.conditioning_set_values(cond, {"minimax_keyframes": kfs})
        for g in p["fpins"]:
            if g.get("i2v"):  # already in the conditioning: Image to Video put it there
                continue
            if "aud" in g or "laud" in g:  # a sound alone
                kw = {"audio": g["snd"], "audio_vae": audio_vae}
            elif g.get("clip"):  # a clip of the source video; with its own stretch of sound when that is wired
                kw = {"image": source_video[g["clip"][0]:g["clip"][0] + g["clip"][1]]}
                if g["snd"] is not None:
                    kw.update(audio=g["snd"], audio_vae=audio_vae)
            else:
                kw = {"image": pics[g["pic"]][:1]}
            cond = MiniMaxH3AddGuide.execute(positive=cond, latent={"samples": samples}, vae=vae,
                                             frame_idx=p["lead"] + g["frame"], **kw).args[0]
        return cond

    def edit_mask(i):
        """What an edit makes again in piece i, on the latent grid: [1, 1, T, h, w], 1 = regenerated. The pack's
        own function, the one its builder and its Edit Composite both use."""
        p = pieces[i]
        if "emask" not in p:
            obj, _ = ve.shape(mask_part(p), p["render"], source_video.shape[2], source_video.shape[1], sv["grow"],
                              sv["invert"], 0)
            p["emask"] = ve.cell_mask(obj, None, source_video.shape[2], source_video.shape[1], w, h, sv["invert"],
                                      sv["feather"])[0]
        return p["emask"]

    def based(i, samples, big=False):
        """An edit: the piece starts from its own stretch of the source video instead of an empty latent, with the
        mask as its noise mask, so the sampler makes the white area again and keeps the rest (the Fantastic pack's
        Video Edit Latent, called through its own builder). For the upscale pass (big) the first stage's result is
        already that, upscaled; it gets the same mask at its own size, so what was held stays held.
        -> (samples, mask); (samples, None) when the take isn't an edit."""
        if not edit:
            return samples, None
        p = pieces[i]
        v0, a0 = samples.unbind()[:2]
        if big:
            m = torch.nn.functional.interpolate(edit_mask(i)[0].float(), size=v0.shape[-2:], mode="nearest")[None]
            return samples, NT((m.to(v0), torch.ones_like(a0)))
        video, vmask, _, _, _ = ve.build_latent(vae, source_video[p["astart"]:p["astart"] + p["render"]], mask_part(p),
                                                sv["grow"], None, None, w, h, feather=sv["feather"], invert=sv["invert"])
        if video.shape != v0.shape:
            raise ValueError(f"{p['name']}: the source video's stretch encodes to {tuple(video.shape)} and the piece is "
                             f"{tuple(v0.shape)}")
        return NT((video.to(v0), a0)), NT((vmask.to(v0), torch.ones_like(a0)))

    def pasted(i, imgs, at=0):
        """An edit, after decoding: everything outside the mask is the source video's own frames again, brought to
        the take's size, so only the area that was made again has been through the VAE. The edge is the latent
        cells' own (16 px, bilinear) plus 8 px of blur, as the pack's Edit Composite does it. imgs: the piece's
        decoded frames from its frame `at` on; changed in place."""
        from comfy.ldm.minimax.model import FRAME_PER_TOKEN
        p, F_ = pieces[i], torch.nn.functional
        cells = edit_mask(i)[0, 0].float()
        latent_of = [t for t in range(cells.shape[0]) for _ in range(FRAME_PER_TOKEN[t % 5])]
        hh, ww = imgs.shape[1], imgs.shape[2]
        dev = comfy.model_management.get_torch_device()
        latent_of = latent_of[at:]
        for j in range(0, min(imgs.shape[0], len(latent_of)), 16):
            k = min(imgs.shape[0], len(latent_of), j + 16)
            a = F_.interpolate(cells[latent_of[j:k]].to(dev)[:, None], size=(hh, ww), mode="bilinear", align_corners=False)
            a = F_.avg_pool2d(a, (1, 9), stride=1, padding=(0, 4), count_include_pad=False)
            a = F_.avg_pool2d(a, (9, 1), stride=1, padding=(4, 0), count_include_pad=False).movedim(1, -1)
            s = source_video[p["astart"] + at + j:p["astart"] + at + k, ..., :3].to(dev).float().movedim(-1, 1)
            if s.shape[-2:] != (hh, ww):
                small = hh * ww < s.shape[-2] * s.shape[-1]
                s = (F_.interpolate(s, size=(hh, ww), mode="area") if small else
                     F_.interpolate(s, size=(hh, ww), mode="bicubic", align_corners=False).clamp(0, 1))
            imgs[j:k] = (a * imgs[j:k].to(dev) + (1 - a) * s.movedim(1, -1)).cpu()
        return imgs

    def sounded(i, samples, mask=None):
        """audio = copy: the piece's stretch of the sound, VAE-encoded, replaces the audio stream of its starting
        latent and is masked 0, so the sampler keeps it. Comfy's own VAE Encode Audio and Concat AV Latent do the
        work (Seed Hunter's forced-audio group); Concat trims a stretch that is too long and leaves the tail of a
        short one free for H3 to fill. Whatever mask the picture already has (a bridge's held frames, the
        keystone) is kept. On a bridge the stretch takes the place of the neighbours' held sound as far as it
        reaches (it is the same sound); past its end the bridge keeps what it was already holding of its
        neighbours. Done again for the upscale pass, which would otherwise re-make the sound."""
        p = pieces[i]
        if p["cps"] is None or p["snd"] is None:
            return samples, mask
        if "snd_lat" not in p:
            # the stretch at the VAE's rate, a whole number of latents long (see fitted). Concat trims the extra latent
            p["snd_lat"] = VAEEncodeAudio.execute(vae=audio_vae, audio=fitted(p["cps"], p["cat"], p["render"])).args[0]["samples"]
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
        if up_kind == "2d":  # the 2D node, its megapixels mode and its own defaults (sharpness 1, 32-frame chunks)
            res = upscaler.execute(latent={"samples": video_lat}, model_name=up_model,
                                   mode={"mode": "megapixels", "megapixels": upscale_megapixels}, align=32,
                                   force_unload=True, device="cuda", precision="fp16", sharpness=1,
                                   temporal_chunking={"temporal_chunking": "chunked", "chunk_frames": 32})
            res = getattr(res, "args", None) or res.result
            return NT((res[0]["samples"], audio_lat))
        res = upscaler.execute(latent={"samples": video_lat}, model_name=up_model,
                               mode={"mode": "megapixels", "megapixels": upscale_megapixels}, align=32,
                               enable_temporal_chunking=True, force_unload=True, device="cuda", precision="fp16")
        res = getattr(res, "args", None) or res.result
        return NT((res[0]["samples"], audio_lat))

    def polish(cond, big, noise_seed, mask):
        """The second stage's steps: on the whole piece, or (upscaler = tiled) in tiles through the pack's Split
        Upscale with its own two param nodes at their defaults. That sampler makes its own masks and keeps the
        sound it is given; check_tiled has refused the takes where a mask of ours would be lost."""
        if tiler is None:
            return sample(cond, big, up_sigmas, noise_seed, mask)
        from comfy_extras.nodes_custom_sampler import Noise_RandomNoise
        split, t_par, s_par = tiler
        if holds:
            cond = node_helpers.conditioning_set_values(cond, holds)
        out = split.execute(latent={"samples": big}, conditioning=cond, model=model, noise=Noise_RandomNoise(noise_seed),
                            sampler=sampler, sigmas=up_sigmas,
                            temporal_split_param=t_par.execute(73, 22, 0.999, "22", 24).args[0],
                            spatial_split_param=s_par.execute(512, 512, 0.25, 0.50, 256, 1.0).args[0])
        timing["secs"] = None
        return out.args[0]["samples"].to(comfy.model_management.intermediate_device())

    def held(samples, a_lat, a_len, b_lat, bl, lead=0, hd=(PIN, 0), mask=None, ends=(True, True)):
        """mask pins: the left shot's last 5 frames and the right shot's first 5 written straight into the
        bridge's own starting latent and masked 0, so the sampler keeps them and they decode as the shots'
        own frames (roycho87's Geiru Context / Anchoring method, here into a piece nothing is rendered from).
        ends: (hold the left shot, hold the right shot); a side that isn't held is left free, picture and sound."""
        v, a = [t.clone() for t in samples.unbind()[:2]]
        av, aa = a_lat.unbind()[:2]
        bv, ba = b_lat.unbind()[:2]
        # mask: what the piece already has (an edit's); the held frames are locked on top of it
        mv, ma = (torch.ones_like(v), torch.ones_like(a)) if mask is None else [t.clone() for t in mask.unbind()[:2]]
        hold, drop = hd
        n = video_latent_t(hold)
        t = v.shape[2]
        nh = round(hold * FRAME_RESCALE)
        if ends[0]:
            d = drop // 17 * 5  # latents at the left shot's end that the bridge re-makes instead of holding
            e = av.shape[2] - d
            v[:, :, :n] = av[:, :, e - n:e].to(v)
            mv[:, :, :n] = 0
            a0 = round((a_len - drop - hold) * FRAME_RESCALE)
            src = aa[..., a0:a0 + nh]
            k0 = min(src.shape[-1], a.shape[-1])
            a[..., :k0] = src[..., :k0].to(a)
            ma[..., :k0] = 0
        if ends[1]:
            o = lead // 17 * 5  # latents in the right shot's run-up
            v[:, :, t - n:] = bv[:, :, o:o + n].to(v)
            mv[:, :, t - n:] = 0
            b0 = round(FRAME_RESCALE * (bl - hold))
            ao = round(lead * FRAME_RESCALE)
            k1 = max(0, min(nh, a.shape[-1] - b0, ba.shape[-1] - ao))
            if k1:
                a[..., b0:b0 + k1] = ba[..., ao:ao + k1].to(a)
                ma[..., b0:b0 + k1] = 0
        return NT((v, a)), NT((mv, ma))

    def keyed(samples, src, mask=None):
        """The keystone: src's first frame (its one-frame latent 0) written into this latent's frame 0 and masked 0."""
        v, a = [t.clone() for t in samples.unbind()[:2]]
        mv, ma = (torch.ones_like(v), torch.ones_like(a)) if mask is None else [t.clone() for t in mask.unbind()[:2]]
        v[:, :, :1] = src.unbind()[0][:, :, :1].to(v)
        mv[:, :, :1] = 0
        return NT((v, a)), NT((mv, ma))

    first = {}

    def pins(cond, a_lat, a_len, b_lat, bl, bridge_audio_t, lead=0, ends=(True, True)):
        """keyframe pins: the same latents passed as H3 keyframe guides; the bridge draws its own copy.
        ends: (guide from the left shot, guide to the right shot)."""
        av, aa = a_lat.unbind()[:2]
        bv, ba = b_lat.unbind()[:2]
        n = video_latent_t(PIN)
        a0 = round((a_len - PIN) * FRAME_RESCALE)
        kfs = list(cond[0][1].get("minimax_keyframes", []))
        if ends[0]:
            kfs.append({"resolved_frame_index": 0, "latent": av[:, :, -n:].clone(),
                        "audio_latent": aa[..., a0:a0 + na].clone()})
        if ends[1]:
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
        cur["i"] = i
        fresh = fresh_lo = False
        lo = load(f_lo)
        if lo is None:
            cond, latent = enc()
            tell(piece=i, stage="lo", state="rendering")
            cond = guided(i, cond, latent["samples"])
            start, mask = based(i, latent["samples"])
            if pieces[i]["key"]:
                start, mask = keyed(start, first["lo"], mask)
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
                big, mask = based(i, big, True)
                if pieces[i]["key"]:
                    big, mask = keyed(big, first["hi"], mask)
                big, mask = sounded(i, big, mask)
                hi = polish(cond, big, s_hi, mask)
                keep(f_hi, hi)
                fresh = True
                _mark(f"{name(i)} upscale+polish")
                tell(piece=i, stage="hi", state="done", seconds=timing["secs"])
        used["rendered" if fresh_lo else "upscaled" if fresh else "cached"].append(name(i))
        return {"i": i, "lo": lo, "hi": hi, "len": pieces[i]["frames"], "rlen": pieces[i]["render"], "lead": pieces[i]["lead"]}

    def render_bridge(i, enc, a, b):
        f_lo, f_hi = fps[i]
        s_lo, s_hi = seeds(i)
        cur["i"] = i
        bl = pieces[i]["frames"]
        masked = pin_of(i) == "mask"
        hd = (pieces[i]["hold"], pieces[i]["drop"])
        ends = (bool(pieces[i]["hin"]), bool(pieces[i]["hout"]))
        fresh = fresh_lo = False
        lo = load(f_lo)
        if lo is None:
            cond, latent = enc()
            tell(piece=i, stage="lo", state="rendering")
            if masked:
                start, mask = based(i, latent["samples"])
                start, mask = sounded(i, *held(start, a["lo"], a["rlen"], b["lo"], bl, b["lead"], hd, mask, ends))
                lo = sample(cond, start, sigmas, s_lo, mask)
            else:
                at = latent["samples"].unbind()[1].shape[-1]
                start, mask = sounded(i, *based(i, latent["samples"]))
                lo = sample(pins(cond, a["lo"], a["rlen"], b["lo"], bl, at, b["lead"], ends), start, sigmas, s_lo, mask)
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
                    big, mask = sounded(i, *held(big, a["hi"], a["rlen"], b["hi"], bl, b["lead"], hd, based(i, big, True)[1], ends))
                    hi = sample(cond, big, up_sigmas, s_hi, mask)
                else:
                    at = latent["samples"].unbind()[1].shape[-1]
                    big, mask = sounded(i, *based(i, big, True))
                    hi = sample(pins(cond, a["hi"], a["rlen"], b["hi"], bl, at, b["lead"], ends), big, up_sigmas, s_hi, mask)
                keep(f_hi, hi)
                fresh = True
                _mark(f"{name(i)} upscale+polish")
                tell(piece=i, stage="hi", state="done", seconds=timing["secs"])
        used["rendered" if fresh_lo else "upscaled" if fresh else "cached"].append(name(i))
        return {"i": i, "lo": lo, "hi": hi, "len": bl}

    def decode(r, paste=True):
        samples = r["hi"] if r["hi"] is not None else r["lo"]
        imgs = nodes.VAEDecode().decode(vae, {"samples": samples})[0].float().cpu()
        aud = vae_decode_audio(audio_vae, {"samples": samples})
        wf, sr = aud["waveform"].float().cpu(), aud["sample_rate"]
        if pasting and paste and r.get("i") is not None:
            imgs = pasted(r["i"], imgs)
        lead = r.get("lead", 0)
        if lead:
            imgs, wf = imgs[lead:], wf[..., round(lead / FPS * sr):]
        return imgs, wf, sr

    st = {"sink": None, "audio": None, "sr": None, "stamped": 0}

    def place(i, r, dec=None):
        nm, s = name(i), starts[i]
        j = joint(i)  # None: nothing shared with what is placed (the first piece, a hard cut): no blend, in picture or sound
        fade = PIN if j and j[1] != "mask" else 0  # masked pins decode as the same frames: plain cuts
        imgs, wf, sr = dec if dec is not None else decode(r)
        _mark(f"{nm} decode")
        if st["sink"] is None:
            hh, ww = imgs.shape[1], imgs.shape[2]
            st["sink"] = FrameSink(F, (hh, ww), stream_to or _stream_path({}, F, hh, ww))
            st["sr"] = sr
            st["audio"] = torch.zeros((1, wf.shape[1], round(F / FPS * sr)), dtype=torch.float32)
        seg = imgs[:max(0, min(imgs.shape[0], r["len"], F - s))]
        if j:
            m = min(j[0], seg.shape[0])
            d = (st["sink"].get(s, s + m) - seg[:m].float()).abs().mean(dim=(1, 2, 3)) * 255
            print(f"{tag} join {nm} @ {s}: mean abs diff over the {m} shared frames "
                  f"{' '.join(f'{x:.2f}' for x in d.tolist())} (0-255)")
        st["sink"].place(1 if fade else 0, s, seg, fade)
        del imgs, seg
        out = st["audio"]
        spf = st["sr"] / FPS
        a0 = round(s * spf)
        want = max(0, min(round(r["len"] * spf), out.shape[-1] - a0))
        seg_a = wf[..., :want]
        if seg_a.shape[-1] < want:
            seg_a = torch.nn.functional.pad(seg_a, (0, want - seg_a.shape[-1]))
        ab = min(max(round(fade * spf), round(0.05 * st["sr"])), want) if j else 0
        if ab:
            ramp = torch.linspace(0, 1, ab + 2)[1:-1]
            out[..., a0:a0 + ab] = out[..., a0:a0 + ab] * (1 - ramp) + seg_a[..., :ab] * ramp
        out[..., a0 + ab:a0 + want] = seg_a[..., ab:]

    def colorfix(i, br_dec, b_imgs):
        """Ease the bridge's free frames onto the real frames at both ends: a per-channel quantile curve where the
        free part starts (vs the left shot's frames just before it) and one where it ends (vs the right shot's
        first frames), blended linearly across the free part. Takes out the brightness step where free frames
        meet pinned ones. An end the bridge doesn't hold is a hard cut to another picture: no ease at that end,
        and the other end's fades out toward it."""
        imgs = br_dec[0]
        hin, hout = pieces[i]["hin"], pieces[i]["hout"]
        b0, f0, f1, k = starts[i], hin, pieces[i]["frames"] - hout, 3
        qs = torch.linspace(0, 1, 65)

        def curve(src, ref):
            src = src[:, ::4, ::4].reshape(-1, 3).float()
            ref = ref[:, ::4, ::4].reshape(-1, 3).float()
            return [(torch.quantile(src[:, ch], qs).numpy(), torch.quantile(ref[:, ch], qs).numpy()) for ch in range(3)]

        # an edit that pastes: the shots' frames are already pasted and the bridge's aren't yet (the paste comes
        # after the ease, so the source's own pixels are never eased). The curves compare like with like.
        like = (lambda x, at: pasted(i, x.clone(), at)) if pasting else (lambda x, at: x)
        ca = curve(like(imgs[f0:f0 + k], f0), st["sink"].get(b0 + f0 - k, b0 + f0)) if hin else None
        cb = curve(like(imgs[f1 - k:f1], f1 - k), b_imgs[:k]) if hout else None
        same = [(qs.numpy(), qs.numpy())] * 3  # a curve that changes nothing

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

        ca, cb = sane(ca, "first free") if ca else same, sane(cb, "last free") if cb else same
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

    color = bool(bridge_color)

    tell(event="pieces", upscale=bool(upscaler),
         pieces=[{"name": name(i), "kind": p["kind"], "frames": p["frames"], "render": p["render"],
                  "cached": [cache_has(fps[i][0]), bool(upscaler) and cache_has(fps[i][1])]}
                 for i, p in enumerate(pieces)])

    # shot 1: from the pictures alone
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
        # (an edit that pastes: from the pasted frames in both cases, and the pieces' cache name says so)
        src = dec0[0] if prev["hi"] is None else decode({"i": 0, "lo": prev["lo"], "hi": None})[0]
        mid = src.shape[0] // 2
        still = src[mid:mid + 1].clone()
        del src
        plan += f"\n  the still = frame {mid} of shot 1"
    place(0, prev, dec0)
    del dec0

    # every later piece that has to be rendered is encoded now, in one go, so the text encoder comes back
    # only once. Pieces coming from the cache aren't encoded at all.
    enc, seen = {}, {}
    for i in range(1, P):
        p = pieces[i]
        if use_cache and cached(i):
            continue
        key = (p["text"], p["render"], tuple(p["pics"]), p["vstart"] if p["video"] else None, tuple(p["auds"]),
               p["astart"] if cp is not None and cp in p["auds"] else None,
               tuple((g["i2v"], g["pic"]) for g in p["fpins"] if g.get("i2v")))
        if key not in seen:  # pieces with the same words, length and media (the same stretch of the video) share one encode
            seen[key] = encode(p, still)
            _mark(f"encode piece {i + 1}/{P}")
        enc[i] = seen[key]

    def get_enc(i):
        if i not in enc:  # the cache file went away between the check and the render
            enc[i] = encode(pieces[i], still)
        return enc[i]

    # each later shot, with the bridge before it when there is one (a shot straight after a shot: a hard cut)
    for i in [k for k in range(1, P) if pieces[k]["kind"] == "shot"]:
        comfy.model_management.throw_exception_if_processing_interrupted()
        cur = render_shot(i, lambda: get_enc(i))
        if pieces[i - 1]["kind"] != "bridge":
            place(i, cur)
            print(f"{tag} rendered {name(i)}/{N}, a hard cut from {name(i - 1)}")
            settle(starts[i + 1] if i < P - 1 else F)
            prev = cur
            continue
        br = render_bridge(i - 1, lambda: get_enc(i - 1), prev, cur)
        if color:
            cur_dec = decode(cur)
            jt = joint(i)  # the shot waits while its bridge is decoded and eased: held small, its seam frames as they are
            cur_dec = (st["sink"].hold(cur_dec[0], max(3, PIN, jt[0] if jt else 0)),) + tuple(cur_dec[1:])
            br_dec = colorfix(i - 1, decode(br, paste=False), cur_dec[0])
            if pasting:
                br_dec = (pasted(i - 1, br_dec[0]),) + tuple(br_dec[1:])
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
    final_audio = {"waveform": st["audio"], "sample_rate": st["sr"]} if sound else None
    frames_out = st["sink"].finish(final_audio, read_volume(volume))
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
        report.update({"lock": lock_words(lk), "lock_preview": lock_preview, "dials": dict(dials), "holds": {w: holds[k] for w, k, _ in PIN_HOLDS if k in holds}, "upscaler": up_kind, "model_kind": kind, "audio": audio, "audio_2": audio_2, "sound": bool(sound), "source": source_words(sv), "frames": F, "width": st["sink"].W, "height": st["sink"].H, "path": st["sink"].path, "used": used,
                       "pieces": [{"name": name(i), "kind": p["kind"], "start": starts[i], "frames": p["frames"],
                                   "hold": p.get("hold"), "hin": p.get("hin"), "hout": p.get("hout"),
                                   # what this piece was handed (the results page's per-piece view)
                                   "sent": {"words": p.get("sent_text") or resolved(p, False)[0],
                                            "pictures": [j + 1 for j in p["pics"]], "still": bool(p.get("still")),
                                            "video": bool(p.get("video")), "sounds": len(p.get("auds") or []),
                                            # out of the media loader, by its numbers: videos, and sounds (ref_sounds)
                                            "loader_videos": [v + 1 for v in p["refs"][0]],
                                            "loader_sounds": [n + 1 for n, (k, j) in enumerate(ref_sounds(shape))
                                                              if j in p["refs"][1 if k == "t" else 2]],
                                            "rendered": p["render"], "runup": p.get("lead", 0),
                                            "keystone": bool(p.get("key"))},
                                   "pins": [{"frame": g["frame"], "sound": ("ref_audio", "ref_audio_2")[g["aud"]]} if "aud" in g else
                                            {"frame": g["frame"], "sound": f"audio {g['laud']}"} if "laud" in g else
                                            {"frame": g["frame"], "picture": g["slot"]} if not g.get("clip") else
                                            {"frame": g["frame"], "source": list(g["clip"])} for g in p["fpins"]]}
                                  for i, p in enumerate(pieces)]})
    return frames_out, final_audio, plan


# ---------------------------------------------------------------- a place drawn by H3 itself

PLACE_FRAMES = 73  # 3 seconds


def place_frame(model, clip, vae, audio_vae, words, width, height, steps, sampler_name, scheduler, seed,
                ref_image_size, pictures=(), mods=None, stack_pictures="every 4th", cond_tag=None,
                frames=PLACE_FRAMES, model_kind=None, eta=None, s_noise=None,
                pin_hold=None, pin_hold_sound=None):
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
                  w, h, ref_image_size, sampler_name,
                  [steps, scheduler], words, frames, int(seed),
                  [_tensor_id(p) for p in pics],
                  [[_tensor_id(m.latent), m.kind, round(float(x), 4)] for m, x in mods] if mods is not None else None,
                  stack_pictures, cond_tag, *(["kind", "image"] if read_kind(model_kind) == "image" else []),
                  *([["dials", sorted(sampler_dials(sampler_name, eta, s_noise).items()), sorted(read_holds(pin_hold, pin_hold_sound).items())]]
                    if sampler_dials(sampler_name, eta, s_noise) or read_holds(pin_hold, pin_hold_sound) else []))
    except Exception as e:  # the same failure turns the piece cache off in run_timeline; here it means: draw it again
        print(f"{tag} place: couldn't fingerprint the inputs ({e}); drawing it fresh, and it won't be found again")
        key = _fp("place, not fingerprinted", time.time(), words, int(seed))
    d = royale_config.cache_dir("places")
    royale_config.trim_days(d, royale_config.size("places_keep_days"))
    path = os.path.join(d, key + ".png")
    info = {"cached": os.path.exists(path), "seconds": None, "file": path}
    if not info["cached"]:
        t0 = time.time()
        out, _, _ = run_timeline(
            model, clip, vae, audio_vae, {"pieces": [{"kind": "shot", "frames": frames, "prompt": words}]}, words, "",
            frames, frames, w, h, steps, sampler_name, scheduler, int(seed), ref_image_size, sound=False,
            pictures=list(pictures), keystone=False, mods=mods,
            stack_pictures=stack_pictures, cond_tag=cond_tag, model_kind=model_kind, eta=eta, s_noise=s_noise,
            pin_hold=pin_hold, pin_hold_sound=pin_hold_sound)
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
