"""Writes workflows/H3_Rolling_Royale.json from the nodes as a running Comfy serves them, so the shipped workflow
can't drift from the node: every socket, and every setting at its default, is read from /api/object_info.

    python workflows/make.py                         a Comfy on this machine, port 8188
    python workflows/make.py http://192.168.1.5:8188
    python workflows/make.py http://192.168.1.5:8188 --install    also puts it in that Comfy's own workflow list,
                                                                  as H3_Rolling_Royale, over the one of that name

That Comfy needs this pack and the Fantastic H3 Prompt Builder pack (its Media Loader, Reference Splitter and
RefMod Stack are in the workflow). Run it again after any change to the Royale node's inputs or to royale_fields.py."""
import json, os, sys, urllib.request

ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
URL = (ARGS[0] if ARGS else "http://127.0.0.1:8188").rstrip("/")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "H3_Rolling_Royale.json")
WIDGET_TYPES = ("INT", "FLOAT", "STRING", "BOOLEAN", "COMBO")
OWN_WIDGETS = ("H3_ROYALE_SETTINGS", "H3_ROYALE_WORDS", "H3_ROYALE_HOWTO")  # drawn by web/h3_royale_node.js, saved as one value each

# (key, node type, title, pos, size, widget values). None as widget values: filled in below.
NODES = [
    ("clip", "CLIPLoader", "H3 text encoder", [1063, 1568], [270, 106], ["qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors", "minimax", "default"]),
    ("vae", "VAELoader", "Video VAE", [1367, 1565], [270, 58], ["minimax_h3_video_vae_int8_convrot.safetensors"]),
    ("audio_vae", "VAELoader", "Audio VAE", [1367, 1675], [270, 58], ["minimax_h3_audio_vae_fp32.safetensors"]),
    ("words", "H3RoyaleWords", None, [40, 66], [725, 556], [{"prompt": "", "storyboard": ""}]),
    ("royale", "H3RollingRoyale", None, [780, 60], [900, 1434], None),
    ("media", "MiniMaxH3MediaLoader", None, [41, 666], [697, 594], ["[]", None, None, ""]),
    ("split", "MiniMaxH3ReferenceSplitter", None, [783, 1564], [245, 366], None),
    ("howto", "H3RoyaleHowTo", None, [1720, 60], [960, 1328], None),   # the cheat sheet, read from the pack each time
    ("storyhow", "H3StoryboardHowTo", None, [-620, 60], [640, 1192], None),   # the storyboard guide, left of the Words box
    ("refmods", "MiniMaxH3RefModStack", None, [43, 1303], [693, 702], ['{"picks":[],"budget":0}', ""]),
]
# (from node, its output, to node, its input)
WIRES = [("clip", "CLIP", "royale", "clip"), ("vae", "VAE", "royale", "vae"), ("audio_vae", "VAE", "royale", "audio_vae"),
         ("words", "prompt", "royale", "prompt"), ("words", "storyboard", "royale", "storyboard"),
         ("media", "references", "split", "references"), ("refmods", "mods", "royale", "mods"),
         ("split", "video_1", "royale", "ref_video"), ("split", "video_audio_1", "royale", "ref_audio"),
         ("split", "audio_1", "royale", "ref_audio_2"),
         ("media", "references", "royale", "references")]   # every picture in the loader, any number of them


def info(node):
    try:
        return json.loads(urllib.request.urlopen(f"{URL}/api/object_info/{node}", timeout=20).read())[node]
    except Exception as e:
        sys.exit(f"{node}: the Comfy at {URL} doesn't have this node ({e})")


def sockets(d):
    """A node's inputs as the workflow file lists them: wires, and the two widgets this pack draws itself."""
    out = []
    for part in ("required", "optional"):
        for name, spec in (d["input"].get(part) or {}).items():
            t, opts = spec[0], (spec[1] if len(spec) > 1 else {})
            if t in OWN_WIDGETS:
                out.append({"name": name, "type": t, "widget": {"name": name}, "link": None})
            elif isinstance(t, str) and (t not in WIDGET_TYPES or opts.get("forceInput")):
                out.append({"name": name, "type": t, "link": None})
    return out


def main():
    defs = {key: info(kind) for key, kind, *_ in NODES}
    fields = defs["royale"]["input"]["required"]["settings"][1]["panel"]["fields"]
    settings = {f["key"]: f["default"] for f in fields}
    settings["model"] = ""  # the served default is the first model file on that machine; the reader picks their own
    nodes, ids = [], {}
    for n, (key, kind, title, pos, size, values) in enumerate(NODES, 1):
        d = defs[key]
        ids[key] = n
        node = {"id": n, "type": kind, "pos": pos, "size": size, "flags": {}, "order": n - 1, "mode": 0,
                "inputs": sockets(d),
                "outputs": [{"name": name, "type": t if isinstance(t, str) else "COMBO", "links": None}
                            for name, t in zip(d["output_name"], d["output"])],
                "properties": {"Node name for S&R": kind}}
        if title:
            node["title"] = title
        if key == "royale":
            values = [settings]
        if values is not None:
            node["widgets_values"] = values
        nodes.append(node)
    by = {n["id"]: n for n in nodes}
    links = []
    for a, out_name, b, in_name in WIRES:
        src, dst = by[ids[a]], by[ids[b]]
        o = next((i for i, x in enumerate(src["outputs"]) if x["name"] == out_name), None)
        s = next((i for i, x in enumerate(dst["inputs"]) if x["name"] == in_name), None)
        if o is None or s is None:
            sys.exit(f"{a}.{out_name} -> {b}.{in_name}: " + ("no such output" if o is None else "no such input") + " on the node as served")
        lid = len(links) + 1
        links.append([lid, src["id"], o, dst["id"], s, src["outputs"][o]["type"]])
        src["outputs"][o]["links"] = (src["outputs"][o]["links"] or []) + [lid]
        dst["inputs"][s]["link"] = lid
    flow = {"id": "00000000-0000-4000-8000-0000000000a1", "revision": 0, "last_node_id": len(nodes), "last_link_id": len(links),
            "nodes": nodes, "links": links, "groups": [], "config": {}, "extra": {"ds": {"scale": 0.9, "offset": [0, 0]}}, "version": 0.4}
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(flow, f, indent=1)
        f.write("\n")
    print(f"{OUT}: {len(nodes)} nodes, {len(links)} wires, {len(settings)} settings at their defaults")
    if "--install" in sys.argv:
        req = urllib.request.Request(f"{URL}/api/userdata/workflows%2FH3_Rolling_Royale.json?overwrite=true",
                                     data=json.dumps(flow).encode("utf-8"), method="POST", headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=20).read()
        print(f"and in the workflow list of the Comfy at {URL}, as H3_Rolling_Royale")


main()
