"""Headless SVG assembly. No renderer, font lookup or remote asset resolution."""
import json
import math
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from . import manifest
from .components import REGISTRY, PROVENANCE, STANDARD, draw_component, element, fmt
from .inspectors import xml, read_bytes, digest, local, svg_metadata, XML_LIMIT
from .scene import SceneSpec, ID, EDGES, lines, advance, measure
from .themes import THEMES

SVG = "http://www.w3.org/2000/svg"


def catalog():
    return dict(components={key: dict(size=entry["size"], ports=entry["ports"]) for key,entry in REGISTRY.items()},
                themes=THEMES, provenance=PROVENANCE, connectors=EDGES, external_svg={"ports": STANDARD})


# No CSS rules, scripts, animation, images, hyperlinks, <use> recursion or foreign namespaces.
TAGS = set("svg g path rect line polyline polygon ellipse circle defs linearGradient radialGradient stop title desc text tspan clipPath marker".split())
ATTRS = set(("id d x y x1 y1 x2 y2 dx dy width height r rx ry cx cy fx fy points transform viewBox "
             "preserveAspectRatio fill stroke stroke-width fill-opacity stroke-opacity opacity fill-rule "
             "stroke-dasharray stroke-linecap stroke-linejoin font-size font-family font-weight text-anchor "
             "gradientTransform gradientUnits offset stop-color stop-opacity clip-path clipPathUnits "
             "marker-start marker-end marker-mid refX refY markerWidth markerHeight orient markerUnits "
             "textLength lengthAdjust baseline-shift").split())
PAINT = {"fill", "stroke", "stop-color"}


def embed(parent, node, base, data=None, strict=False):
    path = base / node.file_path
    if path.suffix.lower() != ".svg":
        raise ValueError("Expected an external .svg file")
    if data is None:
        data = read_bytes(path, XML_LIMIT)
    root = xml(data)
    if strict:
        from .cc0_catalog import check_terms
        check_terms(root)
    if root.tag not in ("svg", "{"+SVG+"}svg"):
        raise ValueError("Expected SVG root")
    ids = {}
    gradients = set()
    references = {}
    for item in root.iter():
        key = item.get("id")
        if key is not None:
            if key in ids or not ID.fullmatch(key):
                raise ValueError("Invalid external ID")
            ids[key] = f"fa-ext-{len(node.id)}-{node.id}-{key}"
            references[key] = local(item)
            if local(item) in ("linearGradient", "radialGradient"):
                gradients.add(key)
    if root.get("viewBox"):
        bounds = [float(s) for s in re.split(r"[\s,]+",root.get("viewBox").strip())]
    else:
        bounds = [0,0]+[float(root.get(k,"100").removesuffix("px")) for k in ("width","height")]
    if len(bounds)!=4 or not all(math.isfinite(v) for v in bounds) or min(bounds[2:])<=0:
        raise ValueError("Invalid external SVG viewport")

    def copy(item, dest):
        tag = local(item)
        if tag == "metadata":
            return
        if tag not in TAGS or item.tag not in (tag, "{"+SVG+"}"+tag):
            raise ValueError("Unsupported external element: "+tag)
        attrs = dict(item.attrib)
        for declaration in attrs.pop("style","").split(";"):
            if declaration.strip():
                k,sep,v = declaration.partition(":")
                if not sep or k.strip() not in ATTRS or k.strip()=="id":
                    raise ValueError("Unsafe SVG style")
                attrs[k.strip()] = v.strip()
        target = ET.SubElement(dest, tag)
        for k,v in sorted(attrs.items()):
            if k in ("href","{http://www.w3.org/1999/xlink}href"):
                if tag not in ("linearGradient","radialGradient") or not v.startswith("#") or v[1:] not in gradients:
                    raise ValueError("Unsafe gradient reference")
                target.set("href", "#"+ids[v[1:]])
                continue
            if k.startswith("{") or k in ("version","class","role") or k.startswith(("data-","aria-")):
                continue
            if k not in ATTRS:
                raise ValueError("Unsupported external attribute: "+k)
            if k == "id":
                v = ids[v]
            elif k in ("clip-path", "marker-start", "marker-mid", "marker-end") and v != "none":
                ref = re.fullmatch(r"url\(#([A-Za-z_][\w.-]*)\)",v)
                expected = "clipPath" if k=="clip-path" else "marker"
                if not ref or references.get(ref[1]) != expected:
                    raise ValueError("Unsafe external reference")
                v = "url(#"+ids[ref[1]]+")"
            elif k in PAINT:
                ref = re.fullmatch(r"url\(#([A-Za-z_][\w.-]*)\)",v)
                if ref and ref[1] in gradients:
                    v = "url(#"+ids[ref[1]]+")"
                elif not re.fullmatch(r"(?:#[0-9a-fA-F]{3,8}|[a-zA-Z]+|rgba?\([0-9.,% ]+\))",v):
                    raise ValueError("Unsafe external paint")
            elif re.search(r"url\s*\(|[\\;{}@]|/\*",v,re.I):
                raise ValueError("Unsafe external attribute")
            target.set(k,v)
        if tag in ("text","tspan","title","desc"):
            target.text = item.text
        for child in item:
            copy(child,target)
        target.tail = item.tail
        return target

    viewport = copy(root,parent)
    viewport.attrib.update(x="0",y="0",width=fmt(node.width),height=fmt(node.height),
                           viewBox=" ".join(map(fmt,bounds)),preserveAspectRatio="xMidYMid meet")
    info = svg_metadata(root)
    assets = list(info["assets"])
    for group in root.iter():
        if local(group)=="g":
            assets.extend(svg_metadata(group)["assets"])
    result = []
    for asset in assets or [{}]:
        merged = dict(name=path.stem, source="", author="", license="", url="", notice="", modified=None)
        for key in tuple(merged):
            if key in node.provenance:
                merged[key] = node.provenance[key]
        for key,value in asset.items():
            if value not in ("",None):
                merged[key] = value
        merged.update(node_id=node.id, component="external_svg", original=False, sha256=digest(data),
                      needs_human_confirmation=True, provenance="extracted_from_svg_metadata" if asset else "user_supplied")
        result.append(merged)
    return result


def markers(defs, colors):
    for style in EDGES:
        marker = element(defs,"marker",id="fa-"+style,viewBox="0 0 14 16",markerWidth=14,markerHeight=16,
                         markerUnits="userSpaceOnUse",refX=12,refY=8,orient="auto-start-reverse")
        if style=="inhibition":
            element(marker,"path",d="M12 1V15",fill="none",stroke=colors["accent"],stroke_width=3.4)
        elif style=="binding":
            element(marker,"circle",cx=9,cy=8,r=3.6,fill=colors["line"])
        else:
            element(marker,"path",d="M1 2L13 8L1 14L4 8Z",fill=colors["line"])


def typography(parent, center, label, sublabel, size, colors):
    _,height = measure(label,sublabel,size)
    y = center[1]-height/2
    for pieces, font, width in lines(label,sublabel,size):
        x = center[0]-width/2
        line = element(parent,"text",x=x,y=y+font*1.06,font_size=font,
                       font_weight=600 if size==font else 400,fill=colors["ink" if size==font else "muted"])
        for content,shift in pieces:
            scale = font*.72 if shift else font
            length = advance(content,scale)
            element(line,"tspan",x=x,font_size=scale,baseline_shift=shift or None,
                    textLength=length,lengthAdjust="spacingAndGlyphs").text=content
            x += length
        y += font*1.45


def draw_edge(layer, edge, key, route, colors):
    group = element(layer,"g",id=key,data_style=edge.style)
    def point(p):
        return " ".join(map(fmt,p))
    ctrl = route["control"]
    d = "M"+point(route["start"])+(" Q"+point(ctrl)+" " if ctrl else " L")+point(route["end"])
    marker = "url(#fa-"+edge.style+")"
    element(group,"path",d=d,fill="none",stroke=colors["accent" if edge.style=="inhibition" else "line"],
            stroke_width=2.5,stroke_dasharray="8 6" if edge.style=="translocation" else None,
            marker_end=marker,marker_start=marker if edge.style=="binding" else None)
    if edge.label:
        x,y = route["midpoint"]
        w,h = measure(edge.label,"",14)
        element(group,"rect",x=x-w/2-10,y=y-h/2-3.5,width=w+20,height=h+7,rx=(h+7)/2,
                fill=colors["paper"],stroke=colors["muted"],stroke_width=.85)
        typography(group,(x,y),edge.label,"",14,colors)


def compose_scene(scene, base_dir="."):
    """Return (SVG string, structured ledger). Inputs are never mutated."""
    if isinstance(scene,dict):
        scene = SceneSpec.from_dict(scene)
    colors = THEMES[scene.theme]
    root = ET.Element("svg",xmlns=SVG,version="1.1",width=fmt(scene.width)+scene.unit,
                      height=fmt(scene.height)+scene.unit,viewBox=f"0 0 {fmt(scene.width)} {fmt(scene.height)}")
    root.set("font-family","Arial, Helvetica, sans-serif")
    element(root,"title").text=scene.title
    metadata = element(root,"metadata",id="fa-ledger")
    defs = element(root,"defs")
    markers(defs,colors)
    background = scene.background or colors["paper"]
    if background not in ("none","transparent"):
        element(root,"rect",width=scene.width,height=scene.height,fill=background)
    layers = {name:element(root,"g",id=name,data_layer=name) for name in scene.layers}
    boxes = scene.bounding_boxes()
    assets = []
    for n in scene.nodes:
        layer = layers[n.layer]
        transform = f"translate({fmt(n.x)} {fmt(n.y)}) rotate({fmt(n.rotation)} {fmt(n.width/2)} {fmt(n.height/2)})"
        group = element(layer,"g",id=n.id,transform=transform,data_component=n.component)
        if n.component.startswith("cc0:"):
            from .cc0_catalog import resolve
            path, data, asset = resolve(n.component, Path(base_dir))
            from dataclasses import replace
            embed(group, replace(n, component="external_svg", file_path=str(path)), Path(base_dir), data)
            records = [dict(asset, node_id=n.id, component=n.component, modified=False,
                            original=False, provenance="local_cc0_pack")]
        elif n.component=="external_svg":
            records = embed(group,n,Path(base_dir),strict=scene.cc0_only)
        else:
            draw_component(group,defs,n,colors)
            records = [dict(PROVENANCE,node_id=n.id,component=n.component,name=n.component,
                            url="https://creativecommons.org/publicdomain/zero/1.0/",modified=False)]
        if scene.cc0_only:
            from .cc0_catalog import enforce
            enforce(records, n.id)
        assets.extend(manifest.normalize_asset(record) for record in records)
        group.set("data-provenance",str(len(assets)-len(records)))
        if n.label or n.sublabel:
            palette = {**colors,**n.style_overrides}
            if n.is_label:
                typography(group,(n.width/2,n.height/2),n.label,n.sublabel,n.font_size,palette)
            else:
                b = boxes["labels"][n.id]
                caption = element(layer,"g",id="fa-caption-"+n.id)
                typography(caption,(b["x"]+b["width"]/2,b["y"]+b["height"]/2),
                           n.label,n.sublabel,n.font_size,palette)
    for i,edge in enumerate(scene.edges):
        draw_edge(layers[edge.layer],edge,edge.id or f"fa-edge-{i}",scene.route(edge),colors)
    ledger = dict(schema="fig-audit.scene/1",title=scene.title,theme=scene.theme,assets=assets,boxes=boxes)
    metadata.text=json.dumps(ledger,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)
    svg = ET.tostring(root,encoding="unicode")
    # Enforce our inspector's own file and complexity limits on the final artifact.
    xml(svg.encode("utf-8"))
    return svg,ledger


def render_scene_svg(scene, base_dir="."):
    return compose_scene(scene,base_dir)[0]


def compose_file(scene_path, out, manifest_path=None):
    path, out = Path(scene_path), Path(out)
    scene = SceneSpec.from_dict(json.loads(read_bytes(path,XML_LIMIT).decode("utf-8-sig")))
    if out.suffix.lower()!=".svg" or (manifest_path and Path(manifest_path).suffix.lower()!=".json"):
        raise ValueError("Expected .svg output and optional .json manifest")
    inputs = {path.resolve()} | {(path.parent/n.file_path).resolve() for n in scene.nodes if n.component=="external_svg"}
    for target in [out]+([Path(manifest_path)] if manifest_path else []):
        if target.is_symlink() or target.resolve() in inputs:
            raise ValueError("Cannot overwrite an input or symlink")
    return write_scene(scene, out, manifest_path, path.parent)


def write_scene(scene, out, manifest_path=None, base_dir="."):
    out = Path(out)
    if out.suffix.lower() != ".svg" or (manifest_path and Path(manifest_path).suffix.lower() != ".json"):
        raise ValueError("Expected SVG and optionally JSON output")
    if out.is_symlink() or (manifest_path and Path(manifest_path).is_symlink()):
        raise ValueError("Refusing symlink output")
    svg,ledger = compose_scene(scene,base_dir)
    if manifest_path:
        dest = Path(manifest_path)
        panel = dict(panel_id=out.name,figure_id=scene.title or out.stem,
                     file_path=manifest.relative(out.resolve(),dest.parent.resolve()),
                     format="svg",source_tool="fig-audit",assets=ledger["assets"])
        obj = manifest.validate(dict(schema_version=1,manuscript=dict(revision_label="R0",target_journal=""),
                                     panels=[panel],license_records=[]))
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(svg,encoding="utf-8")
    if manifest_path:
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_text(manifest.dump(obj),encoding="utf-8")
    return dict(svg=str(out),manifest=str(manifest_path) if manifest_path else None,
                nodes=len(scene.nodes),edges=len(scene.edges),sha256=digest(svg.encode("utf-8")))
