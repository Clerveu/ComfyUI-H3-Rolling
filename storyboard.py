"""The storyboard box: plain text in, a timeline for rolling_timeline out.

Nothing typed means nothing added. Every layer below is optional, and a missing one never raises and never
leaves a placeholder, an empty section or a half-built line in what H3 receives.

1. Just a prompt (the prompt box). Sent as typed, with every loaded picture, to every piece.

2. Pieces, in the storyboard box.  >  starts a shot,  ~  starts a bridge. A shot straight after a shot is a
   hard cut, in picture and sound. A bridge sits between two shots. Everything up to the next marker is
   that piece's text, line breaks or not. If the prompt has {beat} in it the text goes there; if it doesn't,
   the text goes on the end; with no prompt at all the text is the prompt.

3. Settings: bare lowercase words right after the marker, before the text.
     7s  or  158f    length (seconds snap to the nearest length H3 can make: 17k+5 frames, at least 22)
     image 3         hand picture_3 to this piece and every piece after it
     -image 2        stop handing picture_2 over, from this piece on
     video 2         the same for the media loader's videos, by its numbers: hand video 2 over (with its paired
     -video 2        soundtrack, when it has one) / stop
     audio 4         and for its sounds: a paired soundtrack or a sound on its own, as the loader numbers them.
     -audio 4        Each is handed to H3 whole; the prompt says what it is for. Three videos and three sounds a piece
     take 2          another roll of this piece (a different seed); take 1 is the normal one. Take N is the
                     seed the piece would have had + 7919 x (N - 1), which is not the piece any other seed of a
                     Royale run renders (short of 9 seeds and 82 shots at once)
     seed 5001       this exact seed for this piece
     solo            render only this piece (a bridge brings its two shots)
   On a shot only:
     pin image 3 first       lock picture_3 onto this shot's first frame
     pin image 3 last        ... its last frame
     pin image 3 frame 48    ... its frame 48 (the shot's first frame is 0; -1 is the last)
     pin source first        the source video, as a clip, starting on this shot's first frame (last: ending on its
                             last frame; frame 48: starting there). A stretch of it is a pin given as JSON
     pin audio 4 frame 48    the media loader's sound 4 (<Audio 4>), from its start, pinned from this shot's frame 48 on
                             (Comfy's Add Guide: H3 is steered to it from there; pin audio = pin audio 1)
     copy audio 4            the media loader's sound 4 is this shot's sound, the recording itself, from the shot's
                             first frame: written into the shot before H3 renders and locked, the picture drawn to
                             fit it. A sound longer than the shot is cut at its end; after a shorter one H3 makes
                             the rest. Above the first piece, on a line of its own: the take's sound, along the
                             whole of it, each piece holding its own stretch
   A pin holds one frame; whether the picture is also handed over as a reference is still "image 3" / "-image 3".
   On a bridge only:
     hold 5          this bridge holds 5 frames of each neighbour
     hold 22         ... 22 frames of each neighbour, starting 17 frames before the shot's end and drawing
                     that ending itself (carries pace across the join)
   Without it a bridge uses the node's bridge_hold setting. It applies to that one bridge only.
     hold start      this bridge holds the shot before it only, and ends on a hard cut to the next shot
     hold end        ... the shot after it only: a hard cut in from the shot before
   Without either a bridge holds both. Goes with hold 5 / hold 22 (hold 22 hold end).
   On a shot after the first only:
     keystone on     this shot gets the keystone (shot 1's first frame locked into its hidden first frame)
     keystone off    this shot doesn't
   Without it the shot follows the node's keystone switch.

4. Image descriptions, above the first piece.
     image 1: <Subject 1> is the clown woman from the multi-view sheet <Picture>.
       keep: her appearance and clothing from <Picture>
     image 2, 3, 4: <Subject 2> is the lecture room in <Picture>.
     start: image 1, image 2
   For each piece the node writes one subject_definitions line and one retention_analysis line per described
   image that piece has, with the picture numbers filled in. An image with no description is just handed
   over. "keep:" left off = "as shown in <Picture N>". "start:" left off = every loaded picture.

<Picture N> typed by hand always means picture_N; it is rewritten to the number H3 will know that picture by
in each piece. A tag for a picture a piece doesn't have is reported in the plan and left alone.

{still} in the prompt is the frame the node cuts from shot 1 and hands to every later piece (rolling_timeline
does that part). {still 2} is the same thing with a stand-in: shot 1 is handed picture_2 where the still will
be, and every later piece gets the still there and is never handed picture_2.
"""
import re

try:
    from .royale_fields import FPS
except ImportError:  # read on its own, outside the pack
    from royale_fields import FPS
MIN_LEN = 22
# 'take N' on a piece: the seed it would have had (the run's seed + its place) + TAKE_STEP x (N - 1). A Royale run's
# own takes are 1000 apart, so a step of 1000 made 'take 2' in the first take the very piece the second take
# renders. 7919 = 8 x 1000 - 81, so take 2 of shot j is the seed of shot j - 81 eight Royale seeds on: out of reach
# until a run has 9 seeds and 82 shots at once, and even then the two pieces would need the same words and media.
TAKE_STEP = 7919

MARK = re.compile(r"(?m)(?:^[ \t]*|(?<=[ \t]))([>~])(?=[ \t\r\n]|$)|^[ \t]*([>~])")
SETTINGS = [
    ("pin", re.compile(r"\[?pin\s+(?:image\s+(\d+)|(source|audio(?:\s*\d+)?))\s+(first|last|frame\s+-?\d+)\]?(?=[\s,]|$)")),
    ("copy", re.compile(r"\[?copy\s+audio\s+(\d+)\]?(?=[\s,]|$)")),
    ("seconds", re.compile(r"\[?(\d+(?:\.\d+)?)s\]?(?=[\s,]|$)")),
    ("frames", re.compile(r"\[?(\d+)f\]?(?=[\s,]|$)")),
    ("image", re.compile(r"\[?([+-]?)image\s+(\d+)\]?(?=[\s,]|$)")),
    ("video", re.compile(r"\[?([+-]?)video\s+(\d+)\]?(?=[\s,]|$)")),
    ("audio", re.compile(r"\[?([+-]?)audio\s+(\d+)\]?(?=[\s,]|$)")),
    ("take", re.compile(r"\[?take\s+(\d+)\]?(?=[\s,]|$)")),
    ("seed", re.compile(r"\[?seed\s+(\d+)\]?(?=[\s,]|$)")),
    ("solo", re.compile(r"\[?solo\]?(?=[\s,]|$)")),
    ("hold", re.compile(r"\[?hold\s+(5|22)\]?(?=[\s,]|$)")),
    ("ends", re.compile(r"\[?hold\s+(start|end)\]?(?=[\s,]|$)")),
    ("keystone", re.compile(r"\[?keystone\s+(on|off)\]?(?=[\s,]|$)")),
]
IMAGE_LINE = re.compile(r"(?i)^\s*images?\s+(\d+(?:\s*,\s*(?:images?\s+)?\d+)*)\s*:\s*(.*)$")
REF_LINE = re.compile(r"(?i)^\s*(video|audio)s?\s+(\d+(?:\s*,\s*(?:(?:video|audio)s?\s+)?\d+)*)\s*:\s*(.*)$")
COPY_LINE = re.compile(r"(?i)^\s*copy\s+audio\s+(\d+)\s*$")
KEEP_LINE = re.compile(r"(?i)^\s*keep\s*:\s*(.*)$")
START_LINE = re.compile(r"(?i)^\s*start\s*:\s*(.*)$")
STILL_N = re.compile(r"\{still (\d+)\}")


def nearest_length(frames):
    """The closest length H3 can make (17k+5), at least 22."""
    k = max(1, round((frames - 5) / 17))
    return 17 * k + 5


def ref_sounds(shape):
    """The media loader's sounds in its own numbering: the soundtracks paired with its videos, in the videos'
    order ("t", video), then the sounds on their own ("s", sound). shape: {"videos": n, "tracks": [bool], "sounds": n}."""
    return [("t", v) for v, t in enumerate(shape["tracks"]) if t] + [("s", j) for j in range(shape["sounds"])]


def parse(text):
    """Storyboard text -> {"images": {n: {"desc", "keep"}}, "videos": {...}, "audios": {...} (the same for the media
    loader's videos and sounds), "start": [n] or None, "start_refs": {"video": [n], "audio": [n]} (with a start
    line), "pieces": [...], "notes": [...]}."""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    marks = list(MARK.finditer(text))
    header = text[:marks[0].start()] if marks else text
    notes, images, start = [], {}, None
    described, start_refs = {"video": {}, "audio": {}}, {"video": [], "audio": []}
    copy_take = None   # "copy audio N" above the first piece: that sound is the take's, along the whole of it

    cur, last = None, None  # the entries being written, and which of their fields the last line went to
    for line in header.split("\n"):
        if not line.strip():
            continue
        m = IMAGE_LINE.match(line)
        if m:
            cur = {"desc": m.group(2).strip(), "keep": None}
            last = "desc"
            for n in re.findall(r"\d+", m.group(1)):
                images[int(n)] = cur
            continue
        m = REF_LINE.match(line)
        if m:
            cur = {"desc": m.group(3).strip(), "keep": None}
            last = "desc"
            for n in re.findall(r"\d+", m.group(2)):
                described[m.group(1).lower()][int(n)] = cur
            continue
        m = COPY_LINE.match(line)
        if m:
            copy_take, cur = int(m.group(1)), None
            continue
        m = KEEP_LINE.match(line)
        if m:
            if cur is None:
                notes.append("a \"keep:\" line with no \"image N:\" line above it was ignored")
            else:
                cur["keep"] = m.group(1).strip()
                last = "keep"
            continue
        m = START_LINE.match(line)
        if m:
            start, kind = [], "image"   # image 1, 2, video 1, audio 2: a bare number is one more of the kind before it
            for word, n in re.findall(r"(?i)(image|picture|video|audio)?s?\s*(\d+)", m.group(1)):
                kind = {"picture": "image"}.get(word.lower(), word.lower()) if word else kind
                (start if kind == "image" else start_refs[kind]).append(int(n))
            cur = None
            continue
        if cur is not None:  # a description or keep that runs onto another line
            cur[last] = (cur[last] + " " + line.strip()).strip()
        else:
            notes.append(f"storyboard line ignored (it is above the first > or ~ and isn't image, video, audio, keep, start or copy audio): "
                         f"{line.strip()[:60]!r}")

    pieces = []
    for j, m in enumerate(marks):
        body = text[m.end():marks[j + 1].start() if j + 1 < len(marks) else len(text)]
        p = {"kind": "shot" if (m.group(1) or m.group(2)) == ">" else "bridge", "add": [], "remove": []}
        while True:
            body = body.lstrip(" \t\r\n,")
            for key, rx in SETTINGS:
                s = rx.match(body)
                if not s:
                    continue
                if key == "pin":
                    p.setdefault("pins", []).append({"what": int(s.group(1)) if s.group(1) else s.group(2), "where": s.group(3)})
                elif key == "image":
                    p["remove" if s.group(1) == "-" else "add"].append(int(s.group(2)))
                elif key in ("video", "audio"):   # the media loader's, by its numbers: (kind, number, hand over or stop)
                    p.setdefault("refs", []).append((key, int(s.group(2)), s.group(1) != "-"))
                elif key == "solo":
                    p["solo"] = True
                elif key == "hold":
                    p["hold"] = [22, 17] if s.group(1) == "22" else [5, 0]
                elif key == "ends":
                    p["ends"] = s.group(1)
                elif key == "seconds":
                    p["seconds"] = float(s.group(1))
                elif key == "keystone":
                    p["keystone"] = s.group(1) == "on"
                else:
                    p[key] = int(s.group(1))
                body = body[s.end():]
                break
            else:
                break
        p["text"] = body.strip()
        pieces.append(p)
    return {"images": images, "videos": described["video"], "audios": described["audio"], "start": start,
            "start_refs": start_refs if start is not None else None, "copy": copy_take, "pieces": pieces, "notes": notes}


# ---------------------------------------------------------------- pins: a picture locked onto a frame of a shot

def read_pins(pins):
    """Pins as given (None, JSON text, one dict or a list of dicts) -> a list in one form:
    {"what": "picture 3", "where": "first" | "last" | <frame, negative from the end>, "ref": bool, "on": bool,
     "shot": <shot number> or None}.
    what: "picture 3", "picture_3", "image 3" or 3; or "source", a clip out of the source video, which also has
    "start" (the clip's first frame in the source video, 0 if not said) and "frames" (how many; None = all of
    it from there). A clip is pinned as a clip: where is the frame its first frame lands on, and "last" ends it
    on the shot's last frame. Or "audio" / "audio 2": the sound wired into ref_audio / ref_audio_2, from its
    start, pinned from that frame on. where: "first", "last", "first frame", "last frame",
    "frame 48", "48" or 48. ref: the pinned picture is also handed over as a reference picture (default yes).
    on: False = this pin is left out (an arm switched it off); it keeps its place in the list.
    shot: which shot of a storyboard; None = the last shot for "last" (the video's last frame), the first shot
    for anything else."""
    import json
    if pins is None or pins == "":
        return []
    if isinstance(pins, str):
        try:
            pins = json.loads(pins)
        except ValueError as e:
            raise ValueError(f"pins isn't valid JSON: {e}")
    if isinstance(pins, dict):
        pins = [pins]
    if not isinstance(pins, (list, tuple)):
        raise ValueError("pins is a list like [{\"what\": \"picture 1\", \"where\": \"first\"}]")
    out = []
    for n, p in enumerate(pins, 1):
        if not isinstance(p, dict) or "what" not in p or "where" not in p:
            raise ValueError(f"pin {n}: it needs \"what\" (picture 1) and \"where\" (first, last or a frame number)")
        what = " ".join(str(p["what"]).strip().lower().replace("_", " ").split())
        clip = what in ("source", "source video", "clip")
        snd = re.fullmatch(r"audio ?(\d+)?", what)
        m = re.fullmatch(r"(?:(?:picture|image) ?)?(\d+)", what)
        if not clip and not snd and (not m or int(m.group(1)) < 1):
            raise ValueError(f"pin {n}: \"what\" is a picture (picture 1, picture 2 ...), source, audio or audio 2, got {p['what']!r}")
        shot = p.get("shot")
        if shot is not None and (isinstance(shot, bool) or not isinstance(shot, int) or shot < 1):
            raise ValueError(f"pin {n}: \"shot\" is a shot number, 1 or more, got {shot!r}")
        for k in ("ref", "on"):
            if not isinstance(p.get(k, True), bool):
                raise ValueError(f"pin {n}: \"{k}\" is true or false, got {p[k]!r}")
        if snd:
            out.append({"what": "audio" if int(snd.group(1) or 1) <= 1 else f"audio {int(snd.group(1))}", "where": read_where(p["where"], f"pin {n}"),
                        "ref": True, "on": p.get("on", True), "shot": shot})
            continue
        if clip:
            start, frames = p.get("start", 0), p.get("frames")
            if isinstance(start, bool) or not isinstance(start, int) or start < 0:
                raise ValueError(f"pin {n}: \"start\" is a frame of the source video, 0 or more, got {start!r}")
            if frames is not None and (isinstance(frames, bool) or not isinstance(frames, int) or frames < 1):
                raise ValueError(f"pin {n}: \"frames\" is how many frames of the source video, 1 or more, got {frames!r}")
            out.append({"what": "source", "where": read_where(p["where"], f"pin {n}"), "ref": True,
                        "on": p.get("on", True), "shot": shot, "start": start, "frames": frames})
            continue
        out.append({"what": f"picture {int(m.group(1))}", "where": read_where(p["where"], f"pin {n}"),
                    "ref": p.get("ref", True), "on": p.get("on", True), "shot": shot})
    return out


def read_where(where, who="the pin"):
    """"first" / "last" / a frame number, from any of the ways it can be written."""
    if isinstance(where, bool):
        raise ValueError(f"{who}: \"where\" is first, last or a frame number")
    if isinstance(where, int):
        return where
    w = " ".join(str(where).lower().split())
    if w in ("first", "first frame"):
        return "first"
    if w in ("last", "last frame"):
        return "last"
    m = re.fullmatch(r"(?:frame )?(-?\d+)", w)
    if not m:
        raise ValueError(f"{who}: \"where\" is first, last or a frame number, got {where!r}")
    return int(m.group(1))


def pin_slot(pin):
    """The picture slot a pin names; None for a clip out of the source video or a sound."""
    return int(pin["what"].split()[-1]) if pin["what"].startswith("picture") else None


def pin_words(pin):
    w = pin["where"]
    what = pin["what"]
    if what == "source":
        s, n = pin.get("start", 0), pin.get("frames")
        what = "the source video" + (f" from its frame {s}" if s else "") + (f", {n} frame{'s' if n != 1 else ''}" if n else "")
    if what.startswith("audio"):
        return ("audio 1" if what == "audio" else what) + " from " + (f"the {w} frame" if isinstance(w, str) else f"frame {w}")
    return f"{what} at " + (f"{w} frame" if isinstance(w, str) else f"frame {w}")


def pins_by_shot(pins, n_shots):
    """Which shot each of the run's pins lands on -> {shot index (0-based): [pin, ...]}. Pins that are off are
    left out. A pin with no shot of its own: "last" is the last shot (the last frame of the video), anything
    else is on the first shot."""
    out = {}
    for n, p in enumerate(read_pins(pins), 1):
        if not p["on"]:
            continue
        k = p["shot"]
        if k is None:
            k = n_shots if p["where"] == "last" else 1
        if k > n_shots:
            raise ValueError(f"pin {n} ({pin_words(p)}): it is on shot {k} and there are {n_shots} shot(s)")
        out.setdefault(k - 1, []).append(p)
    return out


def _fill_beat(prompt, beat):
    """Put the beat where {beat} is. With no beat, {beat} goes and so does any line it leaves empty."""
    if "{beat}" not in prompt:
        if not beat:
            return prompt
        return (prompt + "\n" + beat) if prompt else beat
    if beat:
        return prompt.replace("{beat}", beat)
    out = []
    for line in prompt.split("\n"):
        if "{beat}" in line:
            line = re.sub(r"[ \t]{2,}", " ", line.replace("{beat}", "")).rstrip()
            if not line.strip():
                continue
        out.append(line)
    return "\n".join(out)


def _insert_under(text, header, lines, before=None):
    """Put lines under the section called header. If the prompt has no such section one is made: ahead of the
    section `before` if that exists, otherwise at the top."""
    block = "\n".join(lines)
    m = re.search(rf"(?mi)^[ \t]*{re.escape(header)}[ \t]*$", text)
    if m:
        return text[:m.end()] + "\n" + block + text[m.end():]
    made = f"{header}\n{block}"
    b = re.search(rf"(?mi)^[ \t]*{re.escape(before)}[ \t]*$", text) if before else None
    if b:
        return text[:b.start()] + made + "\n\n" + text[b.start():]
    return (made + "\n\n" + text) if text else made


def compose(prompt, beat, have, images, where, notes, refs=None):
    """The words one piece is sent. have = the picture slots this piece is handed, in order. refs: the media
    loader's videos and sounds this piece is handed, {"video": [n], "audio": [n], "all": (videos, sounds),
    "videos": described, "audios": described}; their tags stay as the loader numbers them, and the engine rewrites
    them to what H3 calls each in the piece (rolling_timeline.all_sound_words, video_words)."""
    pos = {slot: k + 1 for k, slot in enumerate(have)}
    text = _fill_beat((prompt or "").replace("\r\n", "\n").strip(), (beat or "").strip())

    def renumber(m):
        n = int(m.group(1))
        if n in pos:
            return f"<Picture {pos[n]}>"
        notes.append(f"{where}: the words mention <Picture {n}> and this piece isn't handed picture_{n}; "
                     "the tag was left as typed")
        return m.group(0)

    text = re.sub(r"<Picture (\d+)>", renumber, text)
    if "<Picture>" in text:
        notes.append(f"{where}: a <Picture> with no number is in the prompt or the piece's text; numbers are "
                     "only filled in inside \"image N:\" descriptions")

    defs, keeps = [], []
    for slot in have:
        d = images.get(slot)
        if not d or not d["desc"]:
            continue
        tag = f"<Picture {pos[slot]}>"
        defs.append(d["desc"].replace("<Picture>", tag))
        subject = re.search(r"<Subject \d+>", d["desc"])
        kept = (d["keep"] or "").replace("<Picture>", tag).strip()
        if kept.startswith("<"):  # a whole retention line typed by hand
            line = kept
        elif subject:
            line = f"{subject.group(0)} (throughout [Shot 1]): fully_preserved - {kept or 'as shown in ' + tag}"
        else:
            if kept:
                notes.append(f"{where}: image {slot} has a keep line and no <Subject N> in its description to hang "
                             "it on; no retention line was written for it")
            continue
        keeps.append(line if line[-1] in ".!?" else line + ".")
    for kind, word in (("video", "Video"), ("audio", "Audio")) if refs else ():
        mine = refs[kind]
        for n in sorted({int(x) for x in re.findall(rf"<{word} (\d+)>", text)}):
            if n <= refs["all"][kind == "audio"] and n not in mine:
                notes.append(f"{where}: the words mention <{word} {n}> and this piece isn't handed {kind} {n}; the tag "
                             "was left as typed")
        for n in mine:
            d = refs[kind + "s"].get(n)
            if not d:
                continue
            tag = f"<{word} {n}>"
            if d["desc"]:
                defs.append(d["desc"].replace(f"<{word}>", tag))
            kept = (d["keep"] or "").replace(f"<{word}>", tag).strip()
            if kept:   # only when typed: copy or reference, edit or structure are opposite instructions
                line = kept if kept.startswith("<") else tag + (" " if kept.startswith("(") else ": ") + kept
                keeps.append(line if line[-1] in ".!?" else line + ".")
    if defs:
        text = _insert_under(text, "subject_definitions:", defs)
    if keeps:
        if re.search(r"(?mi)^[ \t]*retention_analysis:[ \t]*$", text):
            text = _insert_under(text, "retention_analysis:", keeps)
        elif re.search(r"(?mi)^[ \t]*detailed_description:[ \t]*$", text):
            text = _insert_under(text, "retention_analysis:", keeps, before="detailed_description:")
        else:  # no sections of its own: straight after the definitions
            end = text.index(defs[-1]) + len(defs[-1])
            text = text[:end] + "\n\nretention_analysis:\n" + "\n".join(keeps) + text[end:]
    return text.strip()


MAX_LEN = 362  # the longest piece asked of H3 here: 15 seconds on its 17k+5 grid


def fill_shots(n, shot, bridge, hold=5, drop=0):
    """shots = 0: the pieces that fill a video of n frames. Shots of `shot` frames with a bridge of `bridge`
    frames between each pair (a bridge shares `hold` frames with each neighbour and re-makes the last `drop` of
    the shot before it), for as long as whole ones fit. What is left of the video then goes to one more bridge
    and a shorter last shot, or, when that shot would be too short to make, onto the end of the last shot. The
    take is never longer than the video, so the video never loops.
    -> ([{"kind", "frames"}, ...], the take's frames)."""
    def down(f):  # the longest length H3 can make that fits in f frames
        return 17 * ((int(f) - 5) // 17) + 5

    shot, bridge = nearest_length(shot), nearest_length(bridge)
    if n < shot:
        first = max(MIN_LEN, down(n))
        return [{"kind": "shot", "frames": first}], first
    gap = bridge - 2 * hold - drop   # what a bridge adds to the take
    lens, total = [shot], shot
    if gap > 0:
        while total + gap + shot <= n:
            lens.append(shot)
            total += gap + shot
        last = down(n - total - gap)
        if last >= max(MIN_LEN, 2 * hold + drop):
            lens.append(last)
            total += gap + last
    if lens[-1] == shot and total < n:
        longer = min(MAX_LEN, down(shot + n - total))
        total += longer - shot
        lens[-1] = longer
    pieces = []
    for k, f in enumerate(lens):
        if k:
            pieces.append({"kind": "bridge", "frames": bridge})
        pieces.append({"kind": "shot", "frames": f})
    return pieces, total


def build(storyboard, prompt, shots, seed, loaded, has_video=False, audios=(), beat="", pins=None, fill=None, refs=None):
    """Everything the node was given -> {"pieces": timeline pieces, "solo": piece index or None, "notes": [...]}.
    loaded = the picture slot numbers (1, 2 ...) that have a picture plugged in.
    audios = the media names of the sounds every piece is handed as references (rolling_timeline.sound_media).
    pins = the run's own pins (see read_pins). Each lands on its shot, beside any that shot's line names; a pin
    that says "ref": false takes its picture out of what that shot is handed as references.
    refs = the media loader's videos and sounds, {"videos": n, "tracks": [bool], "sounds": n}: which of them each
    piece is handed goes into its media as clip_N, track_N (video N's paired soundtrack) and sound_N."""
    sb = parse(storyboard)
    refs = refs if refs and (refs["videos"] or refs["sounds"]) else None
    ref_items = ref_sounds(refs) if refs else []
    notes, images = sb["notes"], sb["images"]
    raw = sb["pieces"]
    if not raw and int(shots) < 1 and fill:  # shots = 0 and a video to fill: as many as it takes
        made, total = fill_shots(fill["frames"], fill["shot"], fill["bridge"], fill.get("hold", 5), fill.get("drop", 0))
        raw = [dict(p, add=[], remove=[], text="") for p in made]
        n_made = sum(p["kind"] == "shot" for p in made)
        notes.append(f"shots = 0: {n_made} shot{'s' if n_made != 1 else ''} to fill the video ({fill['frames'] / FPS:.2f}s); the take is "
                     f"{total / FPS:.2f}s" + (f", the last shot {made[-1]['frames'] / FPS:.2f}s" if made[-1]["frames"] != nearest_length(fill["shot"]) else "")
                     + (f", and the video's last {fill['frames'] - total} frames are left out" if fill["frames"] > total else ""))
    if not raw:  # no pieces typed: the same words for every piece
        raw = []
        for k in range(max(1, int(shots))):
            if k:
                raw.append({"kind": "bridge", "add": [], "remove": [], "text": ""})
            raw.append({"kind": "shot", "add": [], "remove": [], "text": ""})
    for i, p in enumerate(raw):
        if p["kind"] == "bridge" and (i == 0 or raw[i - 1]["kind"] == "bridge"):
            raise ValueError(
                f"storyboard, piece {i + 1}: a bridge (~) " + ("opens the storyboard" if i == 0 else "straight after a bridge")
                + f". A bridge sits between two shots (>). It begins: {p['text'][:50]!r}")
    if raw[-1]["kind"] == "bridge":
        raise ValueError("storyboard: it ends on a bridge (~). A bridge needs a shot (>) after it to arrive at.")
    # names and seeds: shots count 1, 2, 3 ...; so do bridges. A piece's seed goes by the shots before it, so a
    # bridge turned into a hard cut (or back) leaves every other piece on the seed it had
    n_shots = n_bridges = 0
    for p in raw:
        if p["kind"] == "shot":
            n_shots += 1
            p["where"], p["si"] = f"shot {n_shots}", n_shots - 1
        else:
            n_bridges += 1
            p["where"], p["si"] = f"bridge {n_bridges}", n_shots - 1
    if not (prompt or "").strip() and not (beat or "").strip() and not any(p["text"] for p in raw) and not images:
        raise ValueError("there is nothing to send H3: the prompt box and the storyboard are both empty")

    run_pins = pins_by_shot(pins, n_shots)

    have = set(loaded)
    if sb["start"] is not None:
        missing = [n for n in sb["start"] if n not in have]
        if missing:
            notes.append("start: names " + ", ".join(f"image {n}" for n in missing) + " and nothing is plugged into "
                         + ("that slot" if len(missing) == 1 else "those slots"))
        have = {n for n in sb["start"] if n in have}
    for n in sorted(images):
        if n not in loaded:
            notes.append(f"image {n} has a description and nothing is plugged into picture_{n}")
    # the media loader's videos and sounds, by its numbers: every one, or what the start line names
    there = {"video": refs["videos"] if refs else 0, "audio": len(ref_items)}
    have_refs = {k: set(range(1, there[k] + 1)) for k in there}
    # a video the lock uses as its control video is handed over only where the storyboard names it
    have_refs["video"] -= {v + 1 for v in (refs.get("skip") or [])} if refs else set()
    if sb["start_refs"] is not None:
        for k in there:
            missing = [n for n in sb["start_refs"][k] if not 1 <= n <= there[k]]
            if missing:
                notes.append("start: names " + ", ".join(f"{k} {n}" for n in missing) + " and the media loader has "
                             + (f"{there[k]} of them" if there[k] else "none"))
            have_refs[k] = {n for n in sb["start_refs"][k] if 1 <= n <= there[k]}
    track_no = {v + 1: a + 1 for a, (kind, v) in enumerate(ref_items) if kind == "t"}   # video -> its soundtrack's number
    if sb["start_refs"] is None:   # a paired soundtrack goes with its video
        have_refs["audio"] -= {a for v, a in track_no.items() if v not in have_refs["video"]}
    if sb["start_refs"] is not None:   # a video comes with its paired soundtrack, on the start line as on a shot's
        have_refs["audio"] |= {track_no[n] for n in have_refs["video"] if n in track_no}

    # {still N}: picture_N stands in for the still in shot 1, and is dropped once the still exists
    words = [prompt or "", beat or ""] + [p["text"] for p in raw]
    named = {int(n) for w in words for n in STILL_N.findall(w)}
    if len(named) > 1:
        raise ValueError("{still N}: one picture stands in for the still, and the words name "
                         + " and ".join(f"{{still {n}}}" for n in sorted(named)))
    stand_in = named.pop() if named else None
    if stand_in is not None and stand_in not in loaded:
        notes.append(f"{{still {stand_in}}}: nothing is plugged into picture_{stand_in}, so it was read as a plain {{still}}")
        stand_in, no_stand_in = None, True
    else:
        no_stand_in = False
    if stand_in is not None:
        notes.append(f"{{still {stand_in}}}: picture_{stand_in} goes to shot 1 only; every later piece gets the "
                     "frame of shot 1 in its place")

    def still_words(text, first):
        if stand_in is not None:
            return STILL_N.sub(f"<Picture {stand_in}>" if first else "{still}", text or "")
        return STILL_N.sub("{still}", text or "") if no_stand_in else (text or "")

    pieces, solo = [], None
    for i, p in enumerate(raw):
        where = p["where"]
        for n in p["add"]:
            if n in loaded:
                have.add(n)
            else:
                notes.append(f"{where}: image {n} asked for and nothing is plugged into picture_{n}")
        for n in p["remove"]:
            have.discard(n)
        for kind, n, on in p.get("refs") or ():
            if not 1 <= n <= there[kind]:
                notes.append(f"{where}: {kind} {n} asked for and the media loader has " + (f"{there[kind]} of them" if there[kind] else "none"))
            elif on:
                have_refs[kind].add(n)
                if kind == "video" and n in track_no:   # a video comes with its paired soundtrack
                    have_refs["audio"].add(track_no[n])
                if kind == "audio" and ref_items[n - 1][0] == "t" and ref_items[n - 1][1] + 1 not in have_refs["video"]:
                    notes.append(f"{where}: audio {n} is video {ref_items[n - 1][1] + 1}'s soundtrack, and it goes with "
                                 "its video: this piece isn't handed that video")
            else:
                have_refs[kind].discard(n)
        my_videos = sorted(have_refs["video"])
        my_audio = [n for n in sorted(have_refs["audio"]) if ref_items[n - 1][0] == "s" or ref_items[n - 1][1] + 1 in have_refs["video"]]
        my_alone = [n for n in my_audio if ref_items[n - 1][0] == "s"]
        if len(my_videos) > 3 or len(my_alone) > 3:
            raise ValueError(f"{where} is handed " + (f"{len(my_videos)} videos (" + ", ".join(f"video {n}" for n in my_videos) + ")"
                                                      if len(my_videos) > 3 else f"{len(my_alone)} sounds (" + ", ".join(f"audio {n}" for n in my_alone) + ")")
                             + " and H3 takes 3 at a time. Say in the storyboard which the take starts with "
                             "(start: image 1, video 1, audio 2), then video 2 or -audio 1 on a shot's line to hand "
                             "one over or stop handing it over from there on")
        mine = set(have)
        if stand_in is not None:
            (mine.add if i == 0 else mine.discard)(stand_in)
        my_pins = []
        if p["kind"] == "shot":
            try:
                my_pins = list(run_pins.get(p["si"], [])) + read_pins(p.get("pins"))
            except ValueError as e:
                raise ValueError(f"{where}: {e}")
            for g in my_pins:
                if g["on"] and not g["ref"]:
                    n = pin_slot(g)
                    mine.discard(n)
                    # left as typed, the tag would point at whichever picture takes its number
                    if f"<Picture {n}>" in still_words(prompt, i == 0) + still_words(p["text"] or beat, i == 0):
                        raise ValueError(f"{where}: picture {n} is pinned with \"ref\": false, so this shot isn't handed "
                                         f"it as a reference, and its words still say <Picture {n}>. Take the tag out "
                                         "of the words, or let the pinned picture stay a reference")
        elif p.get("pins"):
            notes.append(f"{where}: a pin goes on a shot (>); on a bridge it does nothing")
        mine = sorted(mine)
        if len(mine) > 9:
            raise ValueError(f"{where} is handed {len(mine)} pictures (" + ", ".join(f"image {n}" for n in mine) + ") and H3 "
                             "takes 9 at a time. Say in the storyboard which pictures the take starts with "
                             "(start: image 1, image 2), then image 5 or -image 2 on a shot's line to hand one over "
                             "or stop handing it over from there on")
        out = {"kind": p["kind"], "final": True,
               "prompt": compose(still_words(prompt, i == 0), still_words(p["text"] or beat, i == 0), mine,
                                 images, where, notes,
                                 {"video": my_videos, "audio": my_audio, "all": (there["video"], there["audio"]),
                                  "videos": sb["videos"], "audios": sb["audios"]} if refs else None),
               "media": [f"picture_{loaded.index(n) + 1}" for n in mine]
                        + ["video"] * bool(has_video) + list(audios)
                        + [f"clip_{n}" for n in my_videos]
                        + [("track_%d" if ref_items[n - 1][0] == "t" else "sound_%d") % (ref_items[n - 1][1] + 1) for n in my_audio]}
        if not out["prompt"]:
            notes.append(f"{where} has no words (nothing after its marker and no prompt in the prompt box); H3 gets an empty prompt")
        if p.get("copy") is not None or sb["copy"] is not None:
            n_copy = p["copy"] if p.get("copy") is not None else sb["copy"]
            if not 1 <= n_copy <= there["audio"]:
                raise ValueError(f"{where}: copy audio {n_copy}: the media loader has " + (f"{there['audio']} sound(s)" if there["audio"] else "no sounds"))
            if p.get("copy") is not None and p["kind"] != "shot":
                notes.append(f"{where}: copy audio {n_copy} goes on a shot (>), or above the first piece for the whole take; on a bridge it does nothing")
            else:   # on a shot's line: that shot, from the sound's start. Above the first piece: along the whole take
                out["copy"] = {"audio": n_copy, "from": "shot" if p.get("copy") is not None else "take"}
        if my_pins:
            out["pins"] = [{k: g[k] for k in ("what", "where", "start", "frames") if k in g} for g in my_pins]
        if "frames" in p:
            out["frames"] = max(MIN_LEN, p["frames"])
        elif "seconds" in p:
            out["frames"] = nearest_length(max(MIN_LEN, round(p["seconds"] * FPS)))
        if "seed" in p:
            out["seed"] = p["seed"]
        elif p.get("take", 1) > 1:
            base = seed + p["si"] if p["kind"] == "shot" else seed + 50000 + p["si"]
            out["seed"] = base + (p["take"] - 1) * TAKE_STEP
        if "hold" in p:
            if p["kind"] == "bridge":
                out["hold"] = p["hold"]
            else:
                notes.append(f"{where}: \"hold\" is a bridge setting (it says how a ~ line grips its two shots); "
                             "on a shot it does nothing")
        if "ends" in p:
            if p["kind"] == "bridge":
                out["ends"] = p["ends"]
            else:
                notes.append(f"{where}: \"hold {p['ends']}\" is a bridge setting (which of its two shots a ~ line "
                             "holds); on a shot it does nothing")
        if "keystone" in p:
            if p["kind"] == "shot" and i > 0:
                out["keystone"] = p["keystone"]
            else:
                notes.append(f"{where}: \"keystone\" is for a shot after the first (it gets shot 1's first frame); "
                             "here it does nothing")
        if p.get("solo"):
            if solo is None:
                solo = i
            else:
                notes.append(f"{where}: a second \"solo\"; only the first one counts")
        pieces.append(out)
    return {"pieces": pieces, "solo": solo, "notes": notes}
