"""Headless structural checks. Work in scene units until a print width is supplied."""
from collections import Counter
from copy import deepcopy
from dataclasses import asdict
from itertools import combinations
import math

from .composer import compose_scene
from .plate import PRESETS
from .scene import SceneSpec, lines, number
from .policy import unknown

MEMBRANES = {"phospholipid_bilayer", "cell_membrane_arc"}
RECEPTORS = {"gpcr", "rtk_dimer", "ion_channel"}


def _intersect(a, b):
    return all(min(a[k]+a[s], b[k]+b[s])-max(a[k], b[k]) > 1e-7
               for k,s in (("x","width"), ("y","height")))


def _exempt(a, b):
    if a.layer != b.layer or a.layer == "background":
        return True
    if a.attached_to == b.id or b.attached_to == a.id:
        return True
    for x,y in ((a,b),(b,a)):
        if x.component in MEMBRANES and y.component in RECEPTORS:
            return True
        if x.component=="badge" and not y.is_label and x.width*x.height < y.width*y.height:
            return True
        if x.layer=="compartments" and x.component=="label_box" and not (x.label or x.sublabel):
            return True
    return False


def _outside(box, scene):
    return any(box[k]<-1e-7 or box[k]+box[s]>limit+1e-7 for k,s,limit in
               (("x","width",scene.width),("y","height",scene.height)))


def curve_bounds(route):
    """Quadratic extrema occur at endpoints or a zero of the derivative."""
    result = {}
    for axis,(coord,span) in enumerate((("x","width"),("y","height"))):
        a,b = route["start"][axis],route["end"][axis]
        values = [a,b]
        if route["control"]:
            c = route["control"][axis]
            if a-2*c+b:
                t = (a-c)/(a-2*c+b)
                if 0<t<1:
                    values.append(a*(1-t)**2 + 2*c*t*(1-t) + b*t*t)
        result[coord] = min(values)
        result[span] = max(values)-min(values)
    return result


def _width(preset, width_mm):
    if width_mm is not None:
        return number(width_mm, .001)
    if not preset or preset=="slide_16_9":
        return None
    if preset not in PRESETS:
        raise ValueError("Unknown print preset")
    return PRESETS[preset]


def lint_scene(scene_spec, preset=None, print_width_mm=None, base_dir=".", assets=None):
    scene = SceneSpec.from_dict(scene_spec) if isinstance(scene_spec,dict) else scene_spec
    mm = _width(preset, print_width_mm)
    frames = scene.bounding_boxes()
    findings = []

    def flag(code, *ids, **details):
        findings.append(dict(code=code, ids=list(ids), **details))

    def font(key, label, sublabel, size):
        sizes = [base*(.72 if shift else 1) for pieces,base,_ in lines(label,sublabel,size)
                 for content,shift in pieces if content]
        if mm and sizes:
            size=min(sizes)
            pt = size*mm*72/(scene.width*25.4)
            if pt<6-1e-9:
                flag("small_print_font", key, pt=round(pt,4), minimum_pt=6)

    for a,b in combinations(scene.nodes,2):
        if not _exempt(a,b) and _intersect(frames["nodes"][a.id],frames["nodes"][b.id]):
            flag("node_overlap",a.id,b.id)
    labels = {**frames["labels"],**frames["edge_labels"]}
    for (a,r),(b,s) in combinations(labels.items(),2):
        if _intersect(r,s):
            flag("label_overlap",a,b)
    for kind,items in frames.items():
        for key,box in items.items():
            if _outside(box,scene):
                flag("canvas_clip",key,kind=kind,bounds=box)
    for node in scene.nodes:
        font(node.id,node.label,node.sublabel,node.font_size)
        if node.provenance.get("needs_human_confirmation"):
            flag("unconfirmed_provenance",node.id)
        if "license" in node.provenance and unknown(str(node.provenance["license"] or "")):
            flag("missing_license",node.id)
    for i,edge in enumerate(scene.edges):
        key = edge.id or f"fa-edge-{i}"
        box = curve_bounds(scene.route(edge))
        if _outside(box,scene):
            flag("canvas_clip",key,kind="arrow",bounds=box)
        if edge.label:
            font(key,edge.label,"",14)
    if assets is None:
        assets = compose_scene(scene,base_dir)[1]["assets"]
    for a in assets:
        for condition,code in ((unknown(a["license"]),"missing_license"),
                               (a.get("needs_human_confirmation") or unknown(a["source"]),"unconfirmed_provenance")):
            if condition and dict(code=code, ids=[a["node_id"]]) not in findings:
                flag(code,a["node_id"])
    return dict(count=len(findings),counts=dict(Counter(i["code"] for i in findings)),
                issues=findings,print_width_mm=mm)


def auto_nudge(scene_spec, preset=None, print_width_mm=None, base_dir=".", margin=6, spacing=8, max_steps=64):
    """Greedy bounded separation. Only accept a move that reduces sibling conflicts."""
    scene = SceneSpec.from_dict(scene_spec) if isinstance(scene_spec,dict) else deepcopy(scene_spec)
    margin,spacing = number(margin,0),number(spacing,0)
    assets = compose_scene(scene,base_dir)[1]["assets"]
    before = lint_scene(scene,preset,print_width_mm,base_dir,assets)
    original = {n.id:(n.x,n.y) for n in scene.nodes}
    by_id = {n.id:n for n in scene.nodes}
    current = before
    # Limit candidate searches as well as accepted moves on dense, unsatisfiable layouts.
    remaining = 2048
    for _ in range(min(max_steps,64)):
        boxes = scene.bounding_boxes()
        best = None
        for issue in current["issues"]:
            if issue["code"]!="node_overlap":
                continue
            if not remaining:
                break
            remaining -= 1
            a,b = issue["ids"]
            candidates=[]
            for key,other in ((b,a),(a,b)):
                n = by_id[key]
                if n.attached_to or any(o.attached_to==key for o in scene.nodes):
                    continue
                r,s = boxes["nodes"][key], boxes["nodes"][other]
                neighbors = [o for o in scene.nodes if o.id!=key and not _exempt(n,o)]
                conflicts = sum(_intersect(r,boxes["nodes"][o.id]) for o in neighbors)
                for axis,span,limit in (("x","width",scene.width),("y","height",scene.height)):
                    for dest in (s[axis]+s[span]+spacing,s[axis]-r[span]-spacing):
                        if dest < margin or dest+r[span]>limit-margin:
                            continue
                        rect = dict(r,**{axis:dest})
                        for k,w,cap in (("x","width",scene.width),("y","height",scene.height)):
                            rect[k]=max(margin,min(rect[k],cap-margin-rect[w]))
                        if any(rect[k]<margin or rect[k]+rect[w]>cap-margin for k,w,cap in
                               (("x","width",scene.width),("y","height",scene.height))):
                            continue
                        gain = conflicts - sum(_intersect(rect,boxes["nodes"][o.id]) for o in neighbors)
                        if gain>0:
                            dx,dy = rect["x"]-r["x"],rect["y"]-r["y"]
                            candidates.append((-gain,math.hypot(dx,dy),key,dx,dy))
            for _,_,key,dx,dy in sorted(candidates):
                n = by_id[key]
                old = n.x,n.y
                n.x,n.y=n.x+dx,n.y+dy
                try:
                    check = lint_scene(scene,preset,print_width_mm,base_dir,assets)
                except ValueError:
                    n.x,n.y=old
                    continue
                if (check["count"] < current["count"] and
                        check["counts"].get("canvas_clip",0)<=current["counts"].get("canvas_clip",0)):
                    best=check
                    break
                n.x,n.y=old
            if best:
                break
        if not best:
            break
        current=best
    moves = [dict(id=n.id,dx=n.x-original[n.id][0],dy=n.y-original[n.id][1],x=n.x,y=n.y)
             for n in scene.nodes if original[n.id]!=(n.x,n.y)]
    return dict(scene=asdict(scene),moves=moves,before=before,after=current,
                before_count=before["count"],after_count=current["count"])
