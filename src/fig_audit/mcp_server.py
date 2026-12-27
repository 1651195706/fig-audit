"""Newline-delimited stdio MCP. Trusted local clients only."""
import json
import sys

from . import __version__, studio_session as studio
from . import biofig_bridge as canvas
from .cli import audit_revision, preflight_submission
from .manifest import dump, init_manifest


def tool(name, description, fields):
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "additionalProperties": False,
                            "properties": {key: {"type": "string", "minLength": 1} for key in fields},
                            "required": fields}}


TOOLS = [tool("init_manifest", "Scan local files and create a new JSON manifest.", ["dir", "out"]),
         tool("audit_revision", "Compare two local revisions and write three reports.", ["v1", "v2", "out_dir"]),
         tool("preflight_submission", "Inspect one submission and write three reports.", ["input", "out_dir"])]
TOOLS[0]["inputSchema"]["properties"]["licenses"] = {"type": "string", "minLength": 1}
STUDIO = {}
STRING = {"type":"string","minLength":1}
INT = {"type":"integer"}
BOOL = {"type":"boolean"}


def add_studio(name, fn, description, required, **fields):
    STUDIO[name] = fn
    spec = tool(name,description,required)
    spec["inputSchema"]["properties"].update(fields)
    TOOLS.append(spec)


add_studio("studio_catalog",studio.studio_catalog,"List components, ports, templates, themes, presets and local packs.",
           [],workspace_dir=STRING)
add_studio("studio_create_session",studio.create_session,"Create a persistent session. Reuse the returned absolute session_id.",
           ["workspace_dir"],mode=dict(STRING,enum=["blank","template"]),template_name=dict(STRING,enum=list(studio.TEMPLATES)),
           params={"type":"object"},theme=dict(STRING,enum=list(studio.THEMES)))
add_studio("studio_edit_scene",studio.apply_ops,
           "Atomic edits. Supply node/edge objects with stable ids, id and changes for updates, x/y or dx/dy for moves.",
           ["session_id","ops"],expected_generation=INT,
           ops={"type":"array","minItems":1,"maxItems":1000,"items":{"type":"object","required":["op"],
                "properties":{"op":dict(STRING,enum=list(studio.OPS)), "id":STRING,
                    "node":{"type":"object"}, "edge":{"type":"object"}, "changes":{"type":"object"},
                    "theme":STRING,"title":{"type":"string"}, "asset":STRING,
                    **{k:{"type":"number"} for k in ("x","y","dx","dy")}}}})
add_studio("studio_lint_scene",studio.lint_session,"Inspect geometry and optional print size. auto_nudge previews unless apply is true.",
           ["session_id"],preset=dict(STRING,enum=list(studio.PRESETS)),print_width_mm={"type":"number"},
           auto_nudge=BOOL,apply=BOOL,expected_generation=INT)
add_studio("studio_history",studio.history,"snapshot(label), list current scene and revisions, diff(rev_a, rev_b), rollback(revision).",
           ["session_id","action"],action=dict(STRING,enum=["snapshot","list","diff","rollback"]),
           label={"type":"string"},revision=INT,rev_a=INT,rev_b=INT)
add_studio("studio_export_bundle",studio.export_bundle,"Write SVG, preview, manifest, credits, preflight JSON and scene inside workspace.",
           ["session_id"],out_dir=STRING)


add_studio("canvas_search_icons", canvas.canvas_search_icons,
           "Search Bioicons and PhyloPic metadata offline. Use result id as icon_id. Limit 1–100.",
           [], query={"type":"string"}, category=STRING, license=STRING, limit=INT, offset=INT)
add_studio("canvas_create_project", canvas.canvas_create_project,
           "Create a new editable .biofig.json file. Catalog references load on first browser open.",
           ["path"], template=dict(STRING,enum=["blank", *canvas.data()["templates"]]), title=STRING)
CANVAS_OP = {
    "type":"object", "required":["op"], "additionalProperties":False,
    "properties":{
        "op":dict(STRING,enum=list(canvas.OPS)), "id":STRING, "icon_id":INT,
        "ids":{"type":"array","items":STRING,"minItems":2,"maxItems":1500},
        "brush":dict(STRING,enum=list(canvas.BRUSHES)), "text":{"type":"string"},
        "label":{"type":"string"}, "head":dict(STRING,enum=list(canvas.MARKS)),
        "tail":dict(STRING,enum=list(canvas.MARKS)), "color":STRING, "bold":BOOL, "dash":BOOL,
        **{k:{"type":"number"} for k in ("x","y","x1","x2","y1","y2","dx","dy","size",
                                         "r","fs","sw","bend","thickness","period")}
    }}
add_studio("canvas_edit_project", canvas.canvas_edit_project,
           "Inspect if ops omitted. Atomic edits by top-level id. Center x,y for add_icon (icon_id,size) "
           "or add_text (text,fs). Endpoints x1,y1,x2,y2 for add_brush (brush) or add_arrow. "
           "Move by dx,dy. Group ids. Colors #RRGGBB or original for icons. Returns summary and credits.",
           ["path"], ops={"type":"array","minItems":0,"maxItems":1000,"items":CANVAS_OP})


def valid(value,schema):
    kind=schema["type"]
    if not isinstance(value,{"object":dict,"array":list,"string":str,"number":(int,float),
                             "integer":int,"boolean":bool}[kind]):
        return False
    if kind in ("number","integer") and isinstance(value,bool):
        return False
    if "enum" in schema and value not in schema["enum"]:
        return False
    if kind=="object":
        props=schema.get("properties",{})
        return (set(schema.get("required",[]))<=set(value)
                and (schema.get("additionalProperties",True) or set(value)<=set(props))
                and all(valid(value[k],props[k]) for k in value.keys() & props.keys()))
    if kind=="array":
        return schema["minItems"]<=len(value)<=schema["maxItems"] and all(valid(v,schema["items"]) for v in value)
    return kind!="string" or len(value.strip())>=schema.get("minLength",0)


VERSIONS = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")


def error(code, message):
    return {"error": {"code": code, "message": message}}


def dispatch(method, params):
    if not isinstance(params, dict):
        return error(-32602, "Expected named parameters")
    if method == "initialize":
        requested = params.get("protocolVersion")
        result = {"protocolVersion": requested if requested in VERSIONS else VERSIONS[-1],
                  "capabilities": {"tools": {}}, "serverInfo": {"name": "fig-audit", "version": __version__}}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        name, args = params.get("name"), params.get("arguments",{})
        schema = next((t["inputSchema"] for t in TOOLS if t["name"] == name), None)
        if not schema or not valid(args,schema):
            return error(-32602, "Invalid tool or arguments")
        try:
            if name in STUDIO:
                payload = STUDIO[name](**args)
            elif name == "init_manifest":
                obj = init_manifest(args["dir"], args["out"], args.get("licenses"))
                payload = {"manifest": args["out"], "panels": len(obj["panels"])}
            elif name == "preflight_submission":
                payload = preflight_submission(**args)
            else:
                payload = audit_revision(**args)
            result = {"content": [{"type": "text", "text": dump(payload)}], "isError": False}
        except (ValueError, OSError, RuntimeError, TypeError, KeyError, SyntaxError, AttributeError, OverflowError) as exc:
            result = {"content": [{"type": "text", "text": str(exc)}], "isError": True}
    else:
        return error(-32601, "Method not found")
    return {"result": result}


def serve(source, sink):
    for line in source:
        response = {"jsonrpc": "2.0", "id": None}
        try:
            req = json.loads(line)
            if (not isinstance(req, dict) or req.get("jsonrpc") != "2.0"
                    or not isinstance(req.get("method"), str)
                    or type(req.get("id")) not in (str, int, type(None))):
                response.update(error(-32600, "Invalid request"))
            elif "id" not in req:
                continue
            else:
                response["id"] = req["id"]
                response.update(dispatch(req["method"], req.get("params", {})))
        except (ValueError, RecursionError):
            response.update(error(-32700, "Parse error"))
        except Exception:
            response.update(error(-32603, "Internal error"))
        print(json.dumps(response), file=sink, flush=True)


def main():
    serve(sys.stdin, sys.stdout)


if __name__ == "__main__":
    main()
