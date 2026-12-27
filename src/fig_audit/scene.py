"""Validated scene objects and renderer-independent layout geometry."""
from dataclasses import dataclass, field
import math
import re
import unicodedata
from typing import Dict, List, Optional, Tuple

from .components import REGISTRY, STANDARD
from .themes import THEMES

LAYERS = ("background", "compartments", "molecules", "connectors", "annotations")
EDGES = ("activation", "inhibition", "binding", "translocation", "catalysis")
ID = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,127}")
Point = Tuple[float, float]


def number(v, low=-100000, high=100000):
    if type(v) not in (int, float) or not low <= v <= high:
        raise ValueError(f"Invalid number {v!r}")
    return v


def color(value):
    if not isinstance(value, str) or not re.fullmatch(r"#[a-fA-F0-9]{6}", value):
        raise ValueError("Expected #RRGGBB color")
    return value


def text(value):
    if not isinstance(value, str) or len(value) > 4096 or re.search(r"[\x00-\x08\x0b-\x1f\ud800-\udfff\ufffe\uffff]", value):
        raise ValueError("Invalid text")
    return value


def runs(line):
    """Plain text, _{subscripts} and ^{superscripts}."""
    i = 0
    for m in re.finditer(r"([_^])\{([^{}]+)\}", line):
        if m.start() > i:
            yield line[i:m.start()], ""
        yield m[2], "sub" if m[1] == "_" else "super"
        i = m.end()
    if i < len(line):
        yield line[i:], ""


def advance(s, size):
    def units(c):
        if unicodedata.combining(c):
            return 0
        if unicodedata.east_asian_width(c) in ("W", "F"):
            return 1
        if c in " ilI.,:!|'":
            return .305
        if c in "mwMW@%":
            return .87
        return .655 if c.isupper() else .55
    return sum(units(c) for c in s)*size


def lines(label, sublabel, size):
    for value, scale in ((label, 1), (sublabel, .8)):
        if not value:
            continue
        for line in value.split("\n"):
            pieces = list(runs(line))
            width = sum(advance(s, size*scale*(.72 if k else 1)) for s,k in pieces)
            yield pieces, size*scale, max(width, 1)


def measure(label, sublabel, size):
    rows = list(lines(label, sublabel, size))
    return max((row[2] for row in rows), default=0), sum(row[1]*1.45 for row in rows)


@dataclass
class NodeSpec:
    id: str
    component: str
    x: float = 0
    y: float = 0
    width: Optional[float] = None
    height: Optional[float] = None
    rotation: float = 0
    label: str = ""
    sublabel: str = ""
    style_overrides: Dict = field(default_factory=dict)
    layer: str = ""
    provenance: Dict = field(default_factory=dict)
    file_path: str = ""
    attached_to: str = ""

    def __post_init__(self):
        if (self.component not in REGISTRY and self.component != "external_svg" and
                not re.fullmatch(r"cc0:[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+", self.component)):
            raise ValueError(f"Unknown component {self.component}")
        if not isinstance(self.style_overrides, dict) or not isinstance(self.provenance, dict):
            raise ValueError("Invalid style or provenance")
        for value in (self.x, self.y, self.rotation):
            number(value)
        text(self.label)
        text(self.sublabel)
        for k, v in self.style_overrides.items():
            if k in THEMES["biopastel"]:
                color(v)
            elif k in ("stroke", "fill"):
                if v != "none":
                    color(v)
            elif k == "radius":
                number(v, 0)
            elif k == "curvature":
                number(v, -65, 65)
            elif k in ("font_size", "stroke_width"):
                number(v, .05, 512 if k == "font_size" else 10)
            else:
                raise ValueError("Unsupported style " + k)
        if not self.layer:
            self.layer = "annotations" if self.is_label else "molecules"
        w, h = REGISTRY.get(self.component, {}).get("size", (100, 100))
        if self.is_label:
            tw, th = measure(self.label, self.sublabel, self.font_size)
            h = max(1.95*self.font_size, th+.65*self.font_size)
            w = max(h, tw+1.25*self.font_size)
        self.width = number(w if self.width is None else self.width, .01)
        self.height = number(h if self.height is None else self.height, .01)
        if self.is_label and self.width < .04*self.height:
            raise ValueError("Invalid label aspect ratio")
        if self.component == "external_svg" and not text(self.file_path):
            raise ValueError("external_svg requires file_path")

    @property
    def is_label(self):
        return self.component in ("label_box", "badge")

    @property
    def font_size(self):
        return self.style_overrides.get("font_size", 16)

    @property
    def center(self):
        return self.x+self.width/2, self.y+self.height/2

    def port(self, name):
        ports = REGISTRY.get(self.component, {}).get("ports", STANDARD)
        if name not in ports:
            raise ValueError(f"Unknown port {self.id}:{name}")
        u,v = ports[name]
        x,y = self.center
        dx,dy = (u/100-.5)*self.width, (v/100-.5)*self.height
        t = math.radians(self.rotation)
        return x+dx*math.cos(t)-dy*math.sin(t), y+dx*math.sin(t)+dy*math.cos(t)


@dataclass
class EdgeSpec:
    from_node: str
    to_node: str
    style: str = "activation"
    label: str = ""
    curve: Optional[float] = None
    id: str = ""
    layer: str = "connectors"

    def __post_init__(self):
        if self.style not in EDGES:
            raise ValueError("Unknown connector style")
        text(self.label)
        text(self.from_node)
        text(self.to_node)
        if self.curve is not None:
            number(self.curve)


def _parse(cls, obj):
    if isinstance(obj, cls):
        return obj
    if not isinstance(obj, dict):
        raise ValueError("Expected a scene object")
    try:
        return cls(**obj)
    except TypeError as exc:
        raise ValueError(str(exc)) from exc


@dataclass
class SceneSpec:
    width: float = 1200
    height: float = 800
    unit: str = "px"
    theme: str = "biopastel"
    title: str = ""
    background: str = ""
    layers: List[str] = field(default_factory=lambda: list(LAYERS))
    nodes: List[NodeSpec] = field(default_factory=list)
    edges: List[EdgeSpec] = field(default_factory=list)
    cc0_only: bool = False

    @classmethod
    def from_dict(cls, obj):
        if not isinstance(obj, dict) or not isinstance(obj.get("canvas", {}), dict):
            raise ValueError("Expected scene and canvas objects")
        data = dict(obj)
        canvas = data.pop("canvas", {})
        if data.keys() & canvas.keys():
            raise ValueError("Duplicate canvas properties")
        return _parse(cls, {**data, **canvas})

    def __post_init__(self):
        number(self.width, .01)
        number(self.height, .01)
        if type(self.cc0_only) is not bool:
            raise ValueError("cc0_only must be boolean")
        text(self.title)
        if self.theme not in THEMES or self.unit not in ("px", "mm", "cm", "in", "pt"):
            raise ValueError("Unknown theme or canvas unit")
        if self.background not in ("", "none", "transparent"):
            color(self.background)
        if not all(isinstance(v, (tuple,list)) for v in (self.nodes,self.edges,self.layers)):
            raise ValueError("Expected arrays for nodes, edges and layers")
        if len(self.nodes)>400 or len(self.edges)>800 or len(self.layers)>32:
            raise ValueError("Scene complexity limit")
        self.nodes = [_parse(NodeSpec, n) for n in self.nodes]
        self.edges = [_parse(EdgeSpec, e) for e in self.edges]
        ids = set()
        for name in list(self.layers)+[n.id for n in self.nodes]+[e.id for e in self.edges if e.id]:
            if not ID.fullmatch(text(name)) or name.startswith("fa-") or name in ids:
                raise ValueError(f"Invalid, reserved or duplicate ID {name}")
            ids.add(name)
        if any(o.layer not in self.layers for o in self.nodes+self.edges):
            raise ValueError("Layer missing in scene order")
        node_ids = {n.id for n in self.nodes}
        for n in self.nodes:
            if n.attached_to and (n.attached_to not in node_ids or n.attached_to==n.id):
                raise ValueError("Invalid attachment")
        for edge in self.edges:
            self.route(edge)

    def route(self, edge):
        index = {n.id:n for n in self.nodes}

        def candidates(ref):
            name, sep, port = ref.partition(":")
            if name not in index:
                raise ValueError("Unknown node " + name)
            return [index[name].port(p) for p in ([port] if sep else ("right","bottom","left","top"))]

        a,b = min(((a,b) for a in candidates(edge.from_node) for b in candidates(edge.to_node)),
                  key=lambda pair: math.dist(*pair))
        distance = math.dist(a,b)
        if distance < .00001:
            raise ValueError("Coincident connector endpoints")
        bend = edge.curve if edge.curve is not None else (distance*.22 if edge.style=="catalysis" else 0)
        mx,my = (a[0]+b[0])/2, (a[1]+b[1])/2
        ctrl = mx-bend*(b[1]-a[1])/distance, my+bend*(b[0]-a[0])/distance
        return dict(start=a, end=b, control=ctrl if bend else None,
                    midpoint=((ctrl[0]+mx)/2, (ctrl[1]+my)/2))

    def bounding_boxes(self):
        return bounding_boxes(self)


def rect(center, w, h, rotation=0):
    t = math.radians(rotation)
    c,s = abs(math.cos(t)), abs(math.sin(t))
    w,h = w*c+h*s, w*s+h*c
    return dict(x=center[0]-w/2, y=center[1]-h/2, width=w, height=h)


def bounding_boxes(scene):
    """Exact axis-aligned bounds of structural frames, not font glyph ink."""
    if isinstance(scene, dict):
        scene = SceneSpec.from_dict(scene)
    boxes = {"nodes": {}, "labels": {}, "edge_labels": {}}
    for n in scene.nodes:
        b = rect(n.center,n.width,n.height,n.rotation)
        boxes["nodes"][n.id] = b
        if n.label or n.sublabel:
            w,h = measure(n.label,n.sublabel,n.font_size)
            if n.is_label:
                boxes["labels"][n.id] = rect(n.center,w,h,n.rotation)
            else:
                boxes["labels"][n.id] = rect((n.center[0], b["y"]+b["height"]+6+h/2),w,h)
    for i,e in enumerate(scene.edges):
        if e.label:
            w,h = measure(e.label,"",14)
            boxes["edge_labels"][e.id or f"fa-edge-{i}"] = rect(scene.route(e)["midpoint"],w+20,h+7)
    return boxes
