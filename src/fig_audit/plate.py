"""Journal plate layout in CSS pixels. Print widths use 96 CSS px per inch."""
import base64
from copy import deepcopy
import html
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from . import manifest
from .cc0_catalog import enforce
from .citation import draft
from .components import element, fmt
from .composer import compose_scene, embed, SVG
from .diff import preflight
from .inspectors import xml, digest, read_bytes, inspect_png, XML_LIMIT, local
from .scene import ID, NodeSpec, SceneSpec, number, text
from .templates import build_template, _fit

PRESETS = {"nature_single":89, "nature_double":183, "cell_single":85,
           "cell_double":174, "science_double":184, "slide_16_9":1280}
PX_PER_MM = 96 / 25.4


def letter(i):
    name = ""
    while True:
        i,r = divmod(i,26)
        name = chr(65+r)+name
        if i==0:
            return name
        i -= 1


def grid(spec):
    preset = spec.get("preset","nature_double")
    if preset not in PRESETS:
        raise ValueError("Unknown plate preset")
    slide = preset=="slide_16_9"
    width = PRESETS[preset] * (1 if slide else PX_PER_MM)
    rows,cols = spec.get("rows",2),spec.get("cols",2)
    if any(type(v)!=int or not 1<=v<=32 for v in (rows,cols)):
        raise ValueError("Invalid grid dimensions")
    gap = number(spec.get("gap",12),0)
    margin = number(spec.get("margin",8),0)
    cw = (width-2*margin-gap*(cols-1))/cols
    height = 720 if slide else number(spec.get("height_mm",
                  (2*margin+rows*(cw*.55+33)+gap*(rows-1))/PX_PER_MM),1,2000)*PX_PER_MM
    ch = (height-2*margin-gap*(rows-1))/rows
    if cw<42 or ch<50:
        raise ValueError("Insufficient space for grid")
    used,layout = set(),[]
    for i,p in enumerate(spec["panels"]):
        r,c = p.get("row",i//cols),p.get("col",i%cols)
        h,w = p.get("row_span",1),p.get("col_span",1)
        if (any(type(v)!=int for v in (r,c,h,w)) or min(r,c)<0 or min(h,w)<1 or r+h>rows or c+w>cols):
            raise ValueError("Panel outside grid")
        cells = {(y,x) for y in range(r,r+h) for x in range(c,c+w)}
        if cells & used:
            raise ValueError("Overlapping grid cells")
        used.update(cells)
        layout.append((margin+c*(cw+gap),margin+r*(ch+gap),w*cw+(w-1)*gap,h*ch+(h-1)*gap))
    return width,height,("px" if slide else "mm"),layout


def _isolate(root,prefix):
    """Namespace all IDs and local references, including IDs nested inside SVG viewports."""
    mapping = {}
    for el in root.iter():
        el.tag = local(el)
        if "id" in el.attrib:
            old = el.get("id")
            if old in mapping:
                raise ValueError("Duplicate SVG ID")
            mapping[old] = prefix+old
            el.set("id",mapping[old])
    def replace(m):
        if m[1] not in mapping:
            raise ValueError("Missing SVG reference")
        return "url(#"+mapping[m[1]]+")"
    for el in root.iter():
        for k,v in el.attrib.items():
            if k=="href" and v.startswith("#"):
                if v[1:] not in mapping:
                    raise ValueError("Missing gradient reference")
                el.set(k,"#"+mapping[v[1:]])
                continue
            el.set(k,re.sub(r"url\(#([^)]+)\)",replace,v))


def _source(panel, base, index, theme, strict):
    kind = panel.get("source_type")
    path = panel.get("file_path",panel.get("path",panel.get("source","")))
    evidence = {"source_type":kind}
    if kind in ("template","scene"):
        folder = base
        if kind=="template":
            name = panel.get("template",panel.get("name",path))
            params = panel.get("params",{})
            scene = build_template(name,params,panel.get("theme",params.get("theme",theme)))
            evidence["template"] = name
        else:
            source = panel.get("scene",path)
            if isinstance(source,str):
                folder = (base/source).parent
                source = json.loads(read_bytes(base/source,XML_LIMIT))
            scene = SceneSpec.from_dict(source)
            if panel.get("theme"):
                scene.theme = panel["theme"]
        scene.cc0_only = scene.cc0_only or strict
        svg,ledger = compose_scene(scene,folder)
        root = xml(svg.encode())
        for child in list(root):
            if local(child)=="metadata":
                root.remove(child)
        assets = ledger["assets"]
        sw,sh = scene.width,scene.height
        evidence["scene_sha256"] = digest(svg.encode())
    elif kind in ("svg","external_svg"):
        tmp = ET.Element("g")
        node = NodeSpec("plot","external_svg",file_path=path,provenance=panel.get("provenance",{}))
        assets = embed(tmp,node,base,strict=strict)
        root = tmp[0]
        sw,sh = map(float,root.get("viewBox").split()[2:])
        evidence.update(sha256=assets[0]["sha256"],filename=Path(path).name)
        for asset in assets:
            if not asset["source"]:
                asset["source"] = panel.get("source_tool","")
            if not asset["name"]:
                asset["name"] = Path(path).stem
    elif kind=="png":
        png = inspect_png(base/path)
        data = read_bytes(base/path, 8*1024*1024)
        if png["sha256"]!=digest(data):
            raise ValueError("PNG changed during assembly")
        sw,sh = png["width"],png["height"]
        root = ET.Element("svg",viewBox=f"0 0 {sw} {sh}")
        element(root,"image",x=0,y=0,width=sw,height=sh,
                href="data:image/png;base64,"+base64.b64encode(data).decode("ascii"))
        asset = dict(name=Path(path).stem,source=panel.get("source_tool",""),license="",modified=False)
        asset.update(panel.get("provenance",{}))
        assets = [dict(asset,sha256=png["sha256"])]
        evidence.update(png)
        evidence["filename"] = Path(path).name
    else:
        raise ValueError("Unknown source_type")
    _isolate(root,f"p{index}-")
    for extra in panel.get("assets",[]):
        if extra not in assets:
            assets.append(deepcopy(extra))
    return root,sw,sh,[manifest.normalize_asset(a) for a in assets],evidence


def _scale_bar(parent, settings, x, y, width, height, scale):
    length = number(settings["length_px"],.001)*scale
    label = text(settings.get("label",""))
    if length>width-16 or height<40:
        raise ValueError("Scale bar outside panel")
    color = "#111111" if settings.get("dark") else "#ffffff"
    x,y = x+width-8,y+height-8
    element(parent,"path",d=f"M{fmt(x-length)} {fmt(y)}H{fmt(x)}",stroke=color,stroke_width=2.5)
    if label:
        label,size=_fit(label,width-16,16,10)
        element(parent,"text",x=x,y=y-6,font_size=size,fill=color,text_anchor="end").text=label


def compose_plate(spec, base_dir=".", svg_path="plate.svg", manifest_dir=None):
    base = Path(base_dir).resolve()
    dest = Path(manifest_dir or base).resolve()
    if not isinstance(spec,dict) or not isinstance(spec.get("panels"),list) or not spec["panels"]:
        raise ValueError("Expected a nonempty panels list")
    if type(spec.get("cc0_only",False)) is not bool:
        raise ValueError("cc0_only must be boolean")
    width,height,unit,layout = grid(spec)
    factor = PX_PER_MM if unit=="mm" else 1
    root = ET.Element("svg",xmlns=SVG,width=fmt(width/factor)+unit,height=fmt(height/factor)+unit,
                      viewBox=f"0 0 {fmt(width)} {fmt(height)}")
    root.set("font-family","Arial, Helvetica, sans-serif")
    title = text(spec.get("title","Figure 1"))
    element(root,"title").text = title
    element(root,"rect",width=width,height=height,fill="#ffffff")
    rows,warnings,records = [],[],deepcopy(spec.get("license_records",[]))
    for i,(panel,(x,y,w,h)) in enumerate(zip(spec["panels"],layout)):
        tag = letter(i)
        pid = text(panel.get("panel_id",panel.get("id",tag)))
        if not ID.fullmatch(pid):
            raise ValueError("Invalid panel ID")
        group_id = "panel-"+tag
        data,sw,sh,assets,info = _source(panel,base,i,spec.get("theme","biopastel"),spec.get("cc0_only",False))
        if spec.get("cc0_only"):
            enforce(assets,pid)
        group = element(root,"g",id=group_id,transform=f"translate({fmt(x)} {fmt(y)})")
        caption = text(panel.get("caption",""))
        header = 23
        element(group,"text",x=1,y=16,font_size=17,font_weight=700,fill="#172f42").text=tag
        if caption:
            label,size = _fit(caption,w-32,header-2,12)
            if "\n" in label:
                raise ValueError("Caption too long")
            element(group,"text",x=28,y=15,font_size=size,font_weight=600,fill="#365566").text=label
        element(group,"path",d="M0 21H"+fmt(w),stroke="#c5d3da",stroke_width=.8)
        scale = min(w/sw,(h-header)/sh)
        dw,dh = sw*scale,sh*scale
        dx,dy = (w-dw)/2,header+(h-header-dh)/2
        data.attrib.update(x=fmt(dx),y=fmt(dy),width=fmt(dw),height=fmt(dh),preserveAspectRatio="xMidYMid meet")
        group.append(data)
        if panel["source_type"]=="png":
            info["effective_dpi"] = 96/scale if unit=="mm" else None
            if unit=="mm" and info["effective_dpi"]<299.5:
                warnings.append(dict(panel_id=pid,reason="low_effective_dpi"))
            if panel.get("scale_bar"):
                _scale_bar(group,panel["scale_bar"],dx,dy,dw,dh,scale)
        info["frame"] = dict(x=x,y=y,width=w,height=h)
        info["content"] = dict(x=x+dx,y=y+dy,width=dw,height=dh)
        row = dict(panel_id=pid,figure_id=spec.get("figure_id",title),file_path=str(svg_path),
                   format="svg",svg_group=group_id,source_tool=panel.get("source_tool","fig-audit"),
                   plan_tier=panel.get("plan_tier",""),assets=assets,plate=info)
        if "ai_generated" in panel:
            row["ai_generated"]=panel["ai_generated"]
        for record in deepcopy(panel.get("license_records",[])):
            record.setdefault("covers_panels",[pid])
            records.append(record)
        rows.append(row)
        element(group,"metadata",data_plate_panel=pid).text=json.dumps(
            dict(schema="fig-audit.scene/1",assets=assets),sort_keys=True,ensure_ascii=False,separators=(",",":"))
    combined = {}
    for r in records:
        if r.get("file_path"):
            r["file_path"]=manifest.relative((base/r["file_path"]).resolve(),dest)
        key = r["record_id"]
        if key in combined:
            old=combined[key]
            if any(old.get(k)!=r.get(k) for k in (old.keys()|r.keys())-{"covers_panels"}):
                raise ValueError("Conflicting records for "+key)
            old["covers_panels"]=list(dict.fromkeys(old["covers_panels"]+r["covers_panels"]))
        else:
            combined[key]=r
    obj=manifest.validate(dict(schema_version=1,manuscript=deepcopy(spec.get("manuscript",{})),
                               panels=rows,license_records=list(combined.values()),warnings=warnings))
    svg=ET.tostring(root,encoding="unicode")
    xml(svg.encode())
    return svg,obj


def write_plate(spec_path,out,manifest_path=None,html_path=None):
    path,out = Path(spec_path).resolve(),Path(out)
    spec = json.loads(read_bytes(path,XML_LIMIT))
    dest = Path(manifest_path or out.with_name("manifest.json"))
    credits = dest.with_name("attribution_draft.md")
    outputs = [out,dest,credits]+([Path(html_path)] if html_path else [])
    if (not all(p.suffix.lower()==ext for p,ext in zip(outputs,(".svg",".json",".md",".html")))
            or len({p.resolve() for p in outputs})!=len(outputs) or any(p.is_symlink() for p in outputs)):
        raise ValueError("Invalid output paths")
    protected={path}
    for p in spec["panels"]:
        for key in ("file_path","scene","path","source"):
            if isinstance(p.get(key),str):
                protected.add((path.parent/p[key]).resolve())
    for owner in [spec]+spec["panels"]:
        for record in owner.get("license_records",[]):
            if record.get("file_path"):
                protected.add((path.parent/record["file_path"]).resolve())
    if any(p.resolve() in protected for p in outputs):
        raise ValueError("Cannot overwrite a source")
    rel=manifest.relative(out.resolve(),dest.parent.resolve())
    svg,obj=compose_plate(spec,path.parent,rel,dest.parent)
    for p in outputs:
        p.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(svg,encoding="utf-8")
    dest.write_text(manifest.dump(obj),encoding="utf-8")
    report=preflight(dest)
    credits.write_text(draft(report),encoding="utf-8")
    if html_path:
        title=html.escape(spec.get("title","Figure 1"))
        preview = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>{title}</title><style>body{{background:#edf2f4;color:#234;font:16px system-ui;margin:4vw auto;max-width:1180px;padding:0 2vw}}
main{{padding:2%;background:white;box-shadow:0 4px 24px #1232}}main>svg{{width:100%;height:auto;display:block}}
pre{{white-space:pre-wrap;overflow-wrap:anywhere}}</style></head>
<body><h1>{title}</h1><main>{svg}</main><details><summary>Attribution / 署名</summary>
<pre>{html.escape(draft(report))}</pre></details></body></html>"""
        Path(html_path).write_text(preview,encoding="utf-8")
    return dict(files=[str(p) for p in outputs],summary=report["summary"],warnings=obj["warnings"])
