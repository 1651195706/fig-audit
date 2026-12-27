"""Local biofig/1 documents. Catalog IDs resolve in the browser, never via MCP network I/O."""
import gzip
from importlib.resources import files
import json
import math
import os
from functools import lru_cache
from pathlib import Path
import re
import secrets
import tempfile
from urllib.parse import quote

BRUSHES = {"bilayer_brush": ("#2389ac", 48, 14), "dna_brush": ("#525bc2", 48, 100),
           "vessel_brush": ("#bd4059", 64, 88), "rna_brush": ("#108d81", 34, 80)}
LINE = {"arrow", *BRUSHES}
OPS = ("add_icon", "add_brush", "add_arrow", "add_text", "move", "recolor",
       "remove", "group", "ungroup", "set_text", "set_title")
BASE = dict(r=0, fx=1, fy=1, opacity=1, hidden=False, locked=False,
            stroke="#264966", fill="#dcf2f1", sw=3, dash=False)
MARKS = ("arrow", "tbar", "dot", "none")


@lru_cache(maxsize=1)
def data():
    return json.loads(gzip.decompress(files(__package__).joinpath("canvas.json.gz").read_bytes()))


@lru_cache(maxsize=1)
def catalog():
    bio = data()["bioicons-index"]
    root = "https://github.com/duerrsimon/bioicons/blob/" + bio["commit"] + "/static/icons/"
    rows = {}
    for i in bio["icons"]:
        rows[i["id"]] = dict(i, source="Bioicons", url=root + quote(i["path"]))
    for i in data()["phylopic-index"]["icons"]:
        key = len(rows) + 1
        rows[key] = dict(i, id=key, source="PhyloPic", category="Model_organisms", path=i["url"])
    return rows


def _license(value):
    if value == "cc-0":
        return "CC0"
    if value.startswith("cc-"):
        name, version = value[3:].rsplit("-", 1)
        return f"CC {name.upper()} {version}"
    return value.upper()


def _norm(value):
    return re.sub(r"[-_ ]+", " ", value.lower().strip())


def canvas_search_icons(query="", category="", license="", limit=30, offset=0):
    if not 1 <= limit <= 100 or offset < 0:
        raise ValueError("Use limit 1–100 and nonnegative offset")
    aliases = data()["bioicons-index"]["aliases"]
    terms = [aliases.get(t, t).split() for t in query.lower().split()]
    filt = _norm("cc0" if license.lower() == "cc0-1.0" else license)
    found = []
    for item in catalog().values():
        if category and _norm(item["category"]) != _norm(category):
            continue
        label = _norm(_license(item["license"]))
        if filt and filt not in (label, _norm(item["license"])) and not (
                filt == "cc by" and label in ("cc by 3.0", "cc by 4.0")):
            continue
        text = _norm(" ".join(item.get(k, "") for k in ("name", "author", "category", "keywords", "source")))
        if all(any(_norm(t) in text for t in group) for group in terms):
            found.append(item)
    return dict(total=len(found), offset=offset, icons=found[offset:offset+limit])


def _id():
    return "n%d-%d" % (secrets.randbits(32), secrets.randbits(32))


def _num(v):
    if type(v) not in (float, int) or not math.isfinite(v) or abs(v) > 1e7:
        raise ValueError("Invalid coordinate or size")
    return v


def _color(value):
    if not isinstance(value, str) or not re.fullmatch("#[a-fA-F0-9]{6}", value):
        raise ValueError("Use a six-digit hex color")
    return value


def _add(spec):
    kind = spec["type"]
    n = dict(BASE, id=_id(), type=kind, r=spec.get("r", 0))
    if kind in LINE:
        n.update({k: spec[k] for k in ("x1", "y1", "x2", "y2")})
        n["bend"] = spec.get("bend", 0)
        if kind == "arrow":
            n.update(sw=spec.get("sw", 4), label=spec.get("label", ""), head=spec.get("head", "arrow"),
                     tail=spec.get("tail", "none"), dash=spec.get("dash", False))
        else:
            c, w, p = BRUSHES[kind]
            n.update(stroke=c, thickness=spec.get("thickness", w), period=spec.get("period", p))
        n["stroke"] = _color(spec.get("color", spec.get("stroke", n["stroke"])))
    elif kind in ("text", "asset"):
        n.update(x=spec["x"], y=spec["y"])
        if kind == "asset":
            key = spec["icon_id"]
            if type(key) is not int or key not in catalog():
                raise ValueError("Unknown icon_id")
            i = catalog()[key]
            asset = {k: i[k] for k in ("source", "name", "author", "url", "path")}
            asset["license"] = _license(i["license"])
            size = spec.get("size", 175)
            n.update(icon_id=key, asset=asset, w=spec.get("w", size), h=spec.get("h", size))
            if "tint" in spec or "color" in spec:
                n["tint"] = _color(spec.get("color", spec.get("tint")))
        else:
            n.update(font="Arial", fs=spec.get("fs", 32), bold=spec.get("bold", False),
                     italic=False, align="middle", fill=_color(spec.get("color", spec.get("fill", "#19334a"))))
            _text(n, spec["text"])
    else:
        raise ValueError("Unknown brush or object type")
    return n


def _text(n, value):
    if not isinstance(value, str):
        raise ValueError("Expected text")
    if n["type"] == "text":
        fs = _num(n["fs"])
        lines = value.split("\n")
        n.update(text=value, w=max(32, max(map(len, lines))*fs*.58+10),
                 h=len(lines)*fs*1.22+6, measure=True)
    elif n["type"] in ("arrow", "badge", "pill"):
        n["label"] = value
    else:
        raise ValueError("Select a text object or label")


def _walk(items, depth=0):
    if depth > 32 or not isinstance(items, list):
        raise ValueError("Invalid group depth or members")
    for n in items:
        yield n
        if "children" in n:
            yield from _walk(n["children"], depth+1)


def _validate(doc):
    if (doc.get("schema") != "biofig/1" or type(doc.get("preset")) is not int or
            doc["preset"] not in range(5) or not isinstance(doc.get("title"), str)):
        raise ValueError("Expected biofig/1 document")
    ids = set()
    for n in _walk(doc["items"]):
        key, kind = n["id"], n["type"]
        if not re.fullmatch(r"n\d+-\d+", key) or key in ids or len(ids) >= 1500:
            raise ValueError("Invalid ID, duplicate or too many objects")
        ids.add(key)
        dims = ["x1", "y1", "x2", "y2", "bend"] if kind in LINE else ["x", "y", "w", "h"]
        for k in ["r", "fx", "fy", "opacity", "sw", *dims]:
            _num(n[k])
        for k in ("w", "h", "fs", "scale", "period", "thickness"):
            if k in n and _num(n[k]) <= 0:
                raise ValueError("Size must be positive")
        if kind not in {*LINE, "asset", "group", "text", "rect", "ellipse", "badge", "pill"}:
            raise ValueError("Unknown object")
        if kind == "group" and (len(n["children"]) < 2 or "scale" not in n):
            raise ValueError("Invalid group")
        if kind == "arrow" and (n["head"] not in MARKS or n["tail"] not in MARKS):
            raise ValueError("Invalid arrow marker")
        if kind == "asset" and not (n.get("svg") or n.get("png")):
            i = catalog().get(n.get("icon_id"))
            if not i or n["asset"]["path"] != i["path"]:
                raise ValueError("Invalid catalog reference")


def _move(n, dx, dy):
    for suffix in ("1", "2") if n["type"] in LINE else ("",):
        n["x"+suffix] += dx
        n["y"+suffix] += dy


def _bounds(n):
    if n["type"] in LINE:
        x, y = (n["x1"]+n["x2"])/2, (n["y1"]+n["y2"])/2
        pad = abs(n["bend"]) + n.get("thickness", n["sw"])/2
        a, b = abs(n["x1"]-x)+pad, abs(n["y1"]-y)+pad
    else:
        x, y = n["x"], n["y"]
        c, s = abs(math.cos(math.radians(n["r"]))), abs(math.sin(math.radians(n["r"])))
        a, b = (n["w"]*c+n["h"]*s)/2, (n["h"]*c+n["w"]*s)/2
    return x-a, y-b, x+a, y+b


def _group(items, ids):
    selected = [n for n in items if n["id"] in ids]
    if len(selected) < 2 or len(selected) != len(ids):
        raise ValueError("Group distinct top-level IDs")
    l, t, r, b = zip(*map(_bounds, selected))
    x, y = (min(l)+max(r))/2, (min(t)+max(b))/2
    for n in selected:
        _move(n, -x, -y)
    group = dict(BASE, id=_id(), type="group", children=selected, x=x, y=y,
                 w=max(r)-min(l), h=max(b)-min(t), scale=1)
    items[items.index(selected[-1])] = group
    items[:] = [n for n in items if n["id"] not in ids]


def _ungroup(group):
    s, fx, fy = group["scale"], group["fx"], group["fy"]
    theta = math.radians(group["r"])
    for n in group["children"]:
        n["opacity"] *= group["opacity"]
        for suffix in ("1", "2") if n["type"] in LINE else ("",):
            x, y = n["x"+suffix]*fx*s, n["y"+suffix]*fy*s
            n["x"+suffix] = group["x"] + x*math.cos(theta)-y*math.sin(theta)
            n["y"+suffix] = group["y"] + x*math.sin(theta)+y*math.cos(theta)
        if n["type"] in LINE:
            n["bend"] *= s*fx*fy
        else:
            n["r"] = group["r"]+fx*fy*n["r"]
            n["fx"] *= fx
            n["fy"] *= fy
        for k in ("w", "h", "scale", "sw", "fs", "thickness", "period"):
            if k in n:
                n[k] *= s
    return group["children"]


def _apply(doc, op):
    action, items = op["op"], doc["items"]
    if action == "set_title":
        doc["title"] = op["text"]
    elif action == "group":
        _group(items, op["ids"])
    elif action in ("add_icon", "add_text", "add_arrow", "add_brush"):
        kind = action[4:]
        if kind == "brush":
            kind = op["brush"]
            if kind not in BRUSHES:
                raise ValueError("Unknown brush")
        items.append(_add(dict(op, type="asset" if kind == "icon" else kind)))
    else:
        n = next((item for item in items if item["id"] == op.get("id")), None)
        if not n:
            raise ValueError("Unknown top-level object ID. Ungroup first to edit a child.")
        if action == "move":
            dx, dy = _num(op.get("dx", 0)), _num(op.get("dy", 0))
            for k in ("x", "y"):
                if k in op:
                    pos = n[k] if k in n else (n[k+"1"]+n[k+"2"])/2
                    if k == "x":
                        dx = _num(op[k])-pos
                    else:
                        dy = _num(op[k])-pos
            _move(n, dx, dy)
        elif action == "recolor":
            for child in _walk([n]):
                kind = child["type"]
                if kind == "group":
                    continue
                if op["color"].lower() == "original" and kind == "asset":
                    child.pop("tint", None)
                else:
                    child["tint" if kind == "asset" else "stroke" if kind in LINE else "fill"] = _color(op["color"])
        elif action == "set_text":
            _text(n, op["text"])
        elif action == "remove":
            items.remove(n)
        elif action == "ungroup" and n["type"] == "group":
            i = items.index(n)
            items[i:i+1] = _ungroup(n)
        else:
            raise ValueError("Invalid canvas operation")


def _path(path):
    p = Path(path).expanduser()
    if not p.name.endswith(".biofig.json") or p.is_symlink():
        raise ValueError("Choose a regular .biofig.json file")
    return p


def _summary(n):
    out = {k: v for k, v in n.items() if k not in ("children", "svg", "png", "asset")}
    if "children" in n:
        out["children"] = [_summary(c) for c in n["children"]]
    return out


def _finish(path, doc, write=True, create=False):
    _validate(doc)
    rows = list(_walk(doc["items"]))
    credits = [dict(n["asset"], node_id=n["id"], modified=bool(n.get("tint") or n["asset"].get("modified")))
               for n in rows if n["type"] == "asset"]
    if write:
        raw = json.dumps(doc, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
            tmp = Path(temp.name)
            try:
                temp.write(raw.encode())
                temp.close()
                if create:
                    os.link(tmp, path)
                else:
                    os.replace(tmp, path)
            finally:
                tmp.unlink(missing_ok=True)
    return dict(path=str(path.absolute()), title=doc["title"], count=len(doc["items"]),
                preset=doc["preset"], items=[_summary(n) for n in doc["items"]], attribution=credits)


def canvas_create_project(path, template="blank", title=None):
    """Create a fresh canvas without replacing an existing file."""
    layout = {"title": "Untitled figure", "items": []} if template == "blank" else data()["templates"][template]
    doc = dict(schema="biofig/1", preset=0, title=title or layout["title"], w=1280, h=720,
               width=1280, height=720, unit="px", items=[_add(spec) for spec in layout["items"]])
    return _finish(_path(path), doc, create=True)


def canvas_edit_project(path, ops=None):
    """Omit ops to inspect. Commit a batch only after every operation succeeds."""
    path = _path(path)
    doc = json.loads(path.read_bytes())
    _validate(doc)
    for op in ops or []:
        _apply(doc, op)
    return _finish(path, doc, write=bool(ops))
