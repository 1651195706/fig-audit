"""Local JSON workspaces. Session IDs are portable between CLI and stdio processes."""
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import asdict
from datetime import datetime, timezone
import fcntl
import hashlib
import html
import json
import os
from pathlib import Path
import re
import tempfile
import uuid

from . import cc0_catalog, manifest, visual_lint
from .citation import draft
from .composer import catalog, compose_scene
from .diff import preflight
from .plate import PRESETS
from .scene import SceneSpec, text, number
from .templates import build_template, TEMPLATES, _fit
from .themes import THEMES

OPS = ("add_node","update_node","move_node","remove_node","add_edge","update_edge",
       "remove_edge","set_theme","set_title","insert_cc0_asset")


def studio_catalog(workspace_dir="."):
    data = catalog()
    data.update(templates=list(TEMPLATES),presets=PRESETS,operations=OPS,
                packs=sorted(cc0_catalog.registered(workspace_dir)),
                pack_assets=[a for a in cc0_catalog.search(base_dir=workspace_dir)["assets"]
                             if a["component"].startswith("cc0:")])
    return data


def _write(path, content):
    if path.is_symlink():
        raise ValueError("Symlink output rejected")
    tmp = None
    try:
        with tempfile.NamedTemporaryFile("w",encoding="utf-8",dir=path.parent,delete=False) as stream:
            tmp=Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        tmp.replace(path)
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)


def _save(path, state):
    _write(path, json.dumps(state, ensure_ascii=False, allow_nan=False, separators=(",",":")))


@contextmanager
def _session(session_id):
    path = Path(session_id)
    if not path.is_absolute() or path.is_symlink() or not re.fullmatch(r"studio-[0-9a-f]{32}\.json",path.name):
        raise ValueError("Invalid session ID")
    # Lock the directory inode so replacing a JSON file cannot invalidate the lock.
    handle = os.open(path.parent,os.O_RDONLY)
    try:
        fcntl.flock(handle,fcntl.LOCK_EX)
        state = json.loads(path.read_text(encoding="utf-8"))
        if state.get("schema")!="fig-audit.studio/1" or state.get("session_id")!=str(path.resolve()):
            raise ValueError("Session location or format mismatch")
        yield path,state
    finally:
        os.close(handle)


def _render(scene, base):
    obj = SceneSpec.from_dict(scene)
    for n in obj.nodes:
        if n.component=="external_svg" and not (base/n.file_path).resolve().is_relative_to(base):
            raise ValueError("Keep local SVG inputs in the workspace")
    return compose_scene(obj,base)


def _sha(svg):
    return hashlib.sha256(svg.encode("utf-8")).hexdigest()


def _view(state):
    return dict(session_id=state["session_id"],scene=state["scene"],template_name=state["template_name"],
                params=state["params"],head=len(state["history"]),
                generation=state["generation"],svg_sha256=state["svg_sha256"])


def create_session(workspace_dir, mode="blank", template_name=None, params=None, theme=None):
    base=Path(workspace_dir).expanduser().resolve()
    params={} if params is None else deepcopy(params)
    if not isinstance(params,dict):
        raise ValueError("params must be an object")
    if mode=="template":
        if not template_name:
            raise ValueError("template_name required")
        scene=build_template(template_name,params,theme)
    elif mode=="blank":
        if theme:
            params["theme"]=theme
        scene=SceneSpec.from_dict(params)
    else:
        raise ValueError("Expected blank or template")
    data=asdict(scene)
    for i,e in enumerate(data["edges"]):
        if not e["id"]:
            e["id"]=f"edge-{i+1}"
    svg,_=_render(data,base)
    base.mkdir(parents=True,exist_ok=True)
    path=base/("studio-"+uuid.uuid4().hex+".json")
    state=dict(schema="fig-audit.studio/1",session_id=str(path),scene=data,history=[],
               template_name=template_name if mode=="template" else None,
               params=params if mode=="template" else {},generation=0,svg_sha256=_sha(svg))
    _save(path,state)
    return _view(state)


def get_session(session_id):
    with _session(session_id) as (_,state):
        return _view(state)


def _commit(path,state,data):
    svg,_=_render(data,path.parent)
    state.update(scene=asdict(SceneSpec.from_dict(data)),generation=state["generation"]+1,svg_sha256=_sha(svg))
    _save(path,state)
    return _view(state)


def _operation(data,op):
    if not isinstance(op,dict) or op.get("op") not in OPS:
        raise ValueError("Unsupported operation")
    kind=op["op"]
    if kind=="set_title":
        title = text(op["title"])
        data["title"]=title
        for n in data["nodes"]:
            if n["id"]=="heading" and n["component"]=="label_box":
                if n.get("width") and n.get("height"):
                    n["label"],n.setdefault("style_overrides",{})["font_size"]=_fit(title,n["width"]-8,n["height"]-4,36)
                else:
                    n["label"]=title
        return
    if kind=="set_theme":
        old,new=THEMES[data["theme"]],THEMES[op["theme"]]
        for n in data["nodes"]:
            for key,val in n.get("style_overrides",{}).items():
                for role,color in old.items():
                    if val==color:
                        n["style_overrides"][key]=new[role]
                        break
        data["theme"]=op["theme"]
        return
    what = "edge" if kind.endswith("edge") else "node"
    items=data[what+"s"]
    fields={k:v for k,v in op.items() if k!="op"}
    if kind.startswith("add_") or kind=="insert_cc0_asset":
        obj=deepcopy(op.get(what,fields))
        if kind=="insert_cc0_asset":
            if "asset" in obj:
                obj["component"]=obj.pop("asset")
            if not obj.get("component","").startswith("cc0:"):
                raise ValueError("Use a registered cc0:pack/id")
        if not obj.get("id"):
            raise ValueError("New objects need a stable id")
        if any(row["id"]==obj["id"] for row in items):
            raise ValueError("Duplicate id")
        items.append(obj)
        return
    key=op["id"]
    item=next((v for v in items if v["id"]==key),None)
    if item is None:
        raise ValueError("Unknown "+what+" "+key)
    if kind.startswith("remove_"):
        items.remove(item)
        if what=="node":
            data["edges"]=[e for e in data["edges"] if all(e[k].split(":")[0]!=key for k in ("from_node","to_node"))]
            for n in data["nodes"]:
                if n.get("attached_to")==key:
                    n["attached_to"]=""
    elif kind=="move_node":
        if not any(k in op for k in ("x","y","dx","dy")):
            raise ValueError("Movement requires coordinates")
        for k in ("x","y"):
            if k in op and "d"+k in op:
                raise ValueError("Choose relative or absolute coordinates")
            item[k]=op.get(k,item.get(k,0)+number(op.get("d"+k,0)))
    else:
        changes=op.get("changes",op.get("patch",{k:v for k,v in fields.items() if k!="id"}))
        if not isinstance(changes,dict) or "id" in changes or not changes:
            raise ValueError("Expected changes without id")
        item.update(deepcopy(changes))


def _check_generation(state,expected):
    if expected is not None and (type(expected)!=int or state["generation"]!=expected):
        raise ValueError("Head changed. Reload before editing.")


def apply_ops(session_id, ops, expected_generation=None):
    if not isinstance(ops,list) or not 1<=len(ops)<=1000:
        raise ValueError("Expected 1–1000 operations")
    with _session(session_id) as (path,state):
        _check_generation(state,expected_generation)
        data=deepcopy(state["scene"])
        try:
            for op in ops:
                _operation(data,op)
                if op["op"]=="set_title" and state["template_name"]:
                    state["params"]["title"]=data["title"]
        except (KeyError,TypeError,AttributeError) as exc:
            raise ValueError("Invalid edit: "+str(exc)) from exc
        return _commit(path,state,data)


def restyle(session_id,params,theme,expected_generation=None):
    """Refresh template labels in place, keeping user positions and additional nodes."""
    with _session(session_id) as (path,state):
        _check_generation(state,expected_generation)
        data=deepcopy(state["scene"])
        if theme not in THEMES or not isinstance(params,dict):
            raise ValueError("Invalid theme or parameters")
        _operation(data,dict(op="set_theme",theme=theme))
        if state["template_name"]:
            previous=build_template(state["template_name"],state["params"],theme)
            old_labels={n.id:n.label for n in previous.nodes}
            fresh=build_template(state["template_name"],params,theme)
            data["title"]=fresh.title
            nodes={n.id:n for n in fresh.nodes}
            for n in data["nodes"]:
                key=n["id"]
                if key not in nodes:
                    continue
                if (key=="heading" or key.startswith("caption-")) and nodes[key].label!=old_labels[key]:
                    n["label"]=nodes[key].label
                    n["style_overrides"]["font_size"]=nodes[key].font_size
                elif key=="step-2" and state["template_name"]=="drug_mechanism_pathway":
                    n["component"]=nodes[key].component
            state["params"]=deepcopy(params)
        else:
            _operation(data,dict(op="set_title",title=params.get("title","")))
        return _commit(path,state,data)


def _append(state,label,restored_from=None):
    rev=dict(revision=len(state["history"])+1,label=text(label),timestamp=datetime.now(timezone.utc).isoformat(),
             scene=deepcopy(state["scene"]),params=deepcopy(state["params"]),svg_sha256=state["svg_sha256"])
    if restored_from is not None:
        rev["restored_from"]=restored_from
    state["history"].append(rev)
    return rev


def _rev(state,revision):
    if type(revision)!=int or not 1<=revision<=len(state["history"]):
        raise ValueError("Unknown revision")
    return state["history"][revision-1]


def snapshot(session_id,label=""):
    with _session(session_id) as (path,state):
        svg,_=_render(state["scene"],path.parent)
        if _sha(svg)!=state["svg_sha256"]:
            raise ValueError("Rendered content changed since edit. Verify external assets.")
        record=_append(state,label)
        _save(path,state)
        return record


def list_snapshots(session_id):
    with _session(session_id) as (_,state):
        return [{k:v for k,v in r.items() if k!="scene"} for r in state["history"]]


def rollback(session_id, revision):
    with _session(session_id) as (path,state):
        old=_rev(state,revision)
        if _sha(_render(old["scene"],path.parent)[0])!=old["svg_sha256"]:
            raise ValueError("Snapshot inputs changed. Restore the original external assets first.")
        if (state["history"][-1]["scene"]!=state["scene"] or
                state["history"][-1]["params"]!=state["params"]):
            _append(state,"Before rollback")
        state.update(scene=deepcopy(old["scene"]),params=deepcopy(old["params"]),svg_sha256=old["svg_sha256"],generation=state["generation"]+1)
        rev=_append(state,"Rollback to "+str(revision),revision)
        _save(path,state)
        return dict(_view(state),revision=rev["revision"],restored_from=revision)


def diff_snapshots(session_id,rev_a,rev_b):
    with _session(session_id) as (_,state):
        a,b=(_rev(state,i)["scene"] for i in (rev_a,rev_b))
    result=dict(rev_a=rev_a,rev_b=rev_b,moved_nodes=[],bbox_deltas={})
    for kind in ("nodes","edges"):
        left,right=({r["id"]:r for r in obj[kind]} for obj in (a,b))
        result["added_"+kind]=sorted(right.keys()-left.keys())
        result["removed_"+kind]=sorted(left.keys()-right.keys())
        changes={}
        for key in sorted(left.keys() & right.keys()):
            x,y=left[key],right[key]
            if kind=="nodes" and (x["x"],x["y"])!=(y["x"],y["y"]):
                result["moved_nodes"].append(dict(id=key,dx=y["x"]-x["x"],dy=y["y"]-x["y"]))
            if x!=y:
                changes[key]=dict(before=x,after=y)
        result["changed_"+kind]=changes
    s,t=SceneSpec.from_dict(a),SceneSpec.from_dict(b)
    for group,table in s.bounding_boxes().items():
        other=t.bounding_boxes()[group]
        result["bbox_deltas"][group]={}
        for key in sorted(table.keys()|other.keys()):
            first,last=table.get(key),other.get(key)
            if first!=last:
                delta={k:last[k]-first[k] for k in first} if first and last else None
                result["bbox_deltas"][group][key]=dict(before=first,after=last,delta=delta)
    routes=[{e.id:scene.route(e) for e in scene.edges} for scene in (s,t)]
    result["rerouted_edges"]={k:dict(before=routes[0][k],after=routes[1][k])
        for k in sorted(routes[0].keys() & routes[1].keys()) if routes[0][k]!=routes[1][k]}
    result["canvas_changes"]={k:[a[k],b[k]] for k in a if k not in ("nodes","edges") and a[k]!=b[k]}
    return result


def lint_session(session_id,preset=None,print_width_mm=None,auto_nudge=False,apply=False,expected_generation=None):
    with _session(session_id) as (path,state):
        _check_generation(state,expected_generation)
        if not auto_nudge:
            if apply:
                raise ValueError("apply requires auto_nudge")
            return visual_lint.lint_scene(state["scene"],preset,print_width_mm,path.parent)
        result=visual_lint.auto_nudge(state["scene"],preset,print_width_mm,path.parent)
        if apply and result["moves"]:
            _commit(path,state,result["scene"])
        result.update(applied=bool(apply and result["moves"]),generation=state["generation"])
        return result


def export_bundle(session_id,out_dir="bundle"):
    with _session(session_id) as (path,state):
        base=path.parent
        out=(base/out_dir).resolve()
        if not out.is_relative_to(base):
            raise ValueError("Output outside workspace")
        svg,ledger=_render(state["scene"],base)
        if _sha(svg)!=state["svg_sha256"]:
            raise ValueError("Rendered content changed. Check external sources.")
        title=state["scene"]["title"] or "Figure 1"
        panel=dict(panel_id="figure.svg",figure_id=title,file_path="figure.svg",format="svg",
                   source_tool="fig-audit",assets=ledger["assets"])
        obj=manifest.validate(dict(schema_version=1,panels=[panel],license_records=[],
               manuscript=dict(revision_label="Head "+str(state["generation"]),target_journal="")))
        preview=('<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                 '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
                 '<title>'+html.escape(title)+'</title><style>body{max-width:1500px;margin:3vw auto;background:#edf2f3}'
                 'body>svg{width:100%;height:auto;background:white}</style></head><body>'+svg+'</body></html>')
        files={"figure.svg":svg,"preview.html":preview,"manifest.json":manifest.dump(obj)}
        out.mkdir(parents=True,exist_ok=True)
        protected={(base/n["file_path"]).resolve() for n in state["scene"]["nodes"] if n["component"]=="external_svg"}
        names=list(files)+["attribution_draft.md","preflight.json","scene.json"]
        if any((out/name).is_symlink() or (out/name).resolve() in protected for name in names):
            raise ValueError("Unsafe export target")
        for name,body in files.items():
            _write(out/name,body)
        report=preflight(out/"manifest.json")
        _write(out/"attribution_draft.md",draft(report))
        _write(out/"preflight.json",manifest.dump(report))
        # Plate sources resolve external paths beside the exported scene file.
        portable=deepcopy(state["scene"])
        for node in portable["nodes"]:
            if node["component"]=="external_svg":
                node["file_path"]=os.path.relpath(base/node["file_path"],out)
        _write(out/"scene.json",manifest.dump(portable))
        return dict(files={name:str(out/name) for name in names},summary=report["summary"],
                    svg_sha256=state["svg_sha256"],generation=state["generation"])


def history(session_id,action,label="",revision=None,rev_a=None,rev_b=None):
    if action=="snapshot":
        return snapshot(session_id,label)
    if action=="list":
        return dict(snapshots=list_snapshots(session_id),**get_session(session_id))
    if action=="diff":
        return diff_snapshots(session_id,rev_a,rev_b)
    if action=="rollback":
        return rollback(session_id,revision)
    raise ValueError("Unknown history action")
