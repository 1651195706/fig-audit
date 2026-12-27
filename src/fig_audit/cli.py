"""Source-tree and console entry points."""
import argparse
import json
import sys
from pathlib import Path

from .citation import draft
from .demo import fixtures
from .diff import audit, preflight
from .manifest import dump, init_manifest
from .render import render


def artifacts(result):
    text = draft(result)
    return {result["mode"] + ".json": dump(result), "report.html": render(result, text),
            "attribution_draft.md": text}


def write_reports(result, out_dir, *inputs):
    output = Path(out_dir)
    output.mkdir(parents=True, exist_ok=True)
    files = artifacts(result)
    for name in files:
        path = output / name
        if path.is_symlink() or path.resolve() in [Path(p).resolve() for p in inputs]:
            raise ValueError("Unsafe output path: " + name)
    for name, content in files.items():
        (output / name).write_text(content, encoding="utf-8")
    return {"summary": result["summary"], "files": [str(output / name) for name in files]}


def audit_revision(v1, v2, out_dir):
    return write_reports(audit(v1, v2), out_dir, v1, v2)


def preflight_submission(input, out_dir):
    return write_reports(preflight(input), out_dir, input)


def _studio_parser(commands):
    subs = commands.add_parser("studio").add_subparsers(dest="action",required=True)
    create=subs.add_parser("create")
    create.add_argument("--workspace-dir","--workspace",required=True)
    create.add_argument("--mode",choices=["blank","template"])
    create.add_argument("--template","--template-name")
    create.add_argument("--params",default="{}")
    create.add_argument("--theme")
    for action in ("edit","lint","snapshot","list","diff","rollback","export"):
        sub=subs.add_parser(action)
        sub.add_argument("--session-id","--session",required=True)
        if action=="edit":
            sub.add_argument("--ops",required=True)
            sub.add_argument("--expected-generation",type=int)
        elif action=="lint":
            sub.add_argument("--preset")
            sub.add_argument("--expected-generation",type=int)
            sub.add_argument("--print-width-mm",type=float)
            sub.add_argument("--auto-nudge",action="store_true")
            sub.add_argument("--apply",action="store_true")
        elif action=="snapshot":
            sub.add_argument("--label",default="")
        elif action=="diff":
            sub.add_argument("--rev-a",type=int,required=True)
            sub.add_argument("--rev-b",type=int,required=True)
        elif action=="rollback":
            sub.add_argument("--revision",type=int,required=True)
        elif action=="export":
            sub.add_argument("--out-dir",default="bundle")


def _studio_call(args):
    from . import studio_session as studio

    def read(value):
        return json.loads(value if value.lstrip().startswith(("{","[")) else Path(value).read_text(encoding="utf-8"))
    opts = vars(args).copy()
    action = opts.pop("action")
    opts.pop("command")
    if action=="create":
        return studio.create_session(args.workspace_dir,args.mode or ("template" if args.template else "blank"),
                                     args.template,read(args.params),args.theme)
    if action=="edit":
        return studio.apply_ops(args.session_id,read(args.ops),args.expected_generation)
    if action=="lint":
        return studio.lint_session(**opts)
    if action=="export":
        return studio.export_bundle(**opts)
    return studio.history(action=action,**opts)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="fig-audit", description="Offline research preview 0.2")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, options in (("init", ["dir", "out"]), ("audit", ["v1", "v2", "out-dir"]),
                          ("demo", ["out-dir"]), ("preflight", ["input", "out-dir"]), ("ui", [])):
        sub = commands.add_parser(name)
        for opt in options:
            sub.add_argument("--" + opt, required=True)
        if name == "init":
            sub.add_argument("--licenses")
        if name == "ui":
            sub.add_argument("--port", type=int, default=8766)
            sub.add_argument("--open", action="store_true")
    compose = commands.add_parser("compose")
    compose.add_argument("--scene", required=True)
    compose.add_argument("--out", required=True)
    compose.add_argument("--manifest")
    commands.add_parser("components").add_argument("--list", action="store_true", required=True)
    assets = commands.add_parser("assets").add_subparsers(dest="action",required=True)
    assets.add_parser("list")
    assets.add_parser("search").add_argument("query")
    register = assets.add_parser("register-cc0")
    register.add_argument("--pack",required=True)
    importer = assets.add_parser("import-bioicons-cc0")
    importer.add_argument("--index",required=True)
    importer.add_argument("--icons-root",required=True)
    importer.add_argument("--out-pack-dir","--out",required=True)
    templates = commands.add_parser("template").add_subparsers(dest="action",required=True)
    templates.add_parser("list")
    generate = templates.add_parser("render")
    generate.add_argument("name")
    generate.add_argument("--params")
    generate.add_argument("--theme")
    generate.add_argument("--out",required=True)
    generate.add_argument("--manifest")
    plate = commands.add_parser("plate")
    plate.add_argument("--spec",required=True)
    plate.add_argument("--out",required=True)
    plate.add_argument("--manifest")
    plate.add_argument("--html")
    _studio_parser(commands)
    args = parser.parse_args(argv)
    try:
        if args.command == "ui":
            from .ui import run
            run(args.port, args.open)
            return 0
        if args.command == "studio":
            response = _studio_call(args)
        elif args.command == "assets":
            from . import cc0_catalog as catalog
            if args.action == "import-bioicons-cc0":
                response = catalog.import_bioicons_cc0_index(args.index,args.icons_root,args.out_pack_dir)
                response["registration"] = catalog.register_cc0(response["lockfile"])
            elif args.action == "register-cc0":
                response = catalog.register_cc0(args.pack)
            else:
                response = catalog.search(getattr(args,"query",""))
        elif args.command == "template":
            from .templates import TEMPLATES, render_template
            if args.action == "list":
                response = {"templates":list(TEMPLATES)}
            else:
                raw = args.params or "{}"
                params = json.loads(raw if raw.lstrip().startswith("{") else Path(raw).read_text(encoding="utf-8"))
                response = render_template(args.name,args.out,params,args.theme,args.manifest)
        elif args.command == "plate":
            from .plate import write_plate
            response = write_plate(args.spec,args.out,args.manifest,args.html)
        elif args.command == "compose":
            from .composer import compose_file
            response = compose_file(args.scene, args.out, args.manifest)
        elif args.command == "components":
            from .composer import catalog
            response = catalog()
        elif args.command == "init":
            data = init_manifest(args.dir, args.out, args.licenses)
            response = {"manifest": args.out, "panels": len(data["panels"]),
                        "license_records": len(data["license_records"])}
        elif args.command == "preflight":
            response = preflight_submission(args.input, args.out_dir)
        else:
            pair = fixtures(args.out_dir) if args.command == "demo" else (args.v1, args.v2)
            response = audit_revision(*pair, args.out_dir)
        print(dump(response), end="")
        return 0
    except (ValueError, OSError, RuntimeError, TypeError, OverflowError, SyntaxError, KeyError, AttributeError) as exc:
        print(dump({"error":str(exc)}), file=sys.stderr)
        return 1
