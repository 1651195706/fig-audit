"""Loopback only. Studio writes to a server-owned workspace, reports return in memory."""
import json
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from socketserver import TCPServer
from tempfile import TemporaryDirectory

from . import manifest, studio_session as studio
from .composer import render_scene_svg
from .cli import artifacts
from .demo import fixtures
from .diff import audit, preflight
from .web import PAGE

HOST = "127.0.0.1"


def load_folder(path, licenses=None, rescan=False):
    path = Path(path).expanduser().resolve()
    if rescan or (path.is_dir() and not (path / "manifest.json").is_file()):
        obj, root = manifest.scan(path), path
    else:
        obj, root = manifest.load(path)
    if licenses:
        paths = {(root / r["file_path"]).resolve() for r in obj["license_records"]}
        for record in manifest.license_records(Path(licenses).expanduser(), root):
            if (root / record["file_path"]).resolve() not in paths:
                obj["license_records"].append(record)
    return {"manifest": manifest.validate(obj), "root": str(root)}


def source(value):
    if isinstance(value, str) and value.strip():
        return Path(value).expanduser()
    if isinstance(value, dict) and isinstance(value.get("root"), str) and isinstance(value.get("manifest"), dict):
        return value["manifest"], value["root"]
    raise ValueError("Expected a folder, manifest path or loaded submission")


def studio_api(action, data, server):
    base=server.workspace
    if action=="catalog":
        return dict(studio.studio_catalog(base),
                    sessions=[str(p) for p in sorted(base.glob("studio-*.json")) if not p.is_symlink()])
    if action=="create":
        entry=studio.create_session(base,data.get("mode","blank"),data.get("template_name"),
                                    data.get("params"),data.get("theme"))
        sid=entry["session_id"]
    else:
        sid=data.get("session_id","")
        if not sid or Path(sid).parent!=base or Path(sid).resolve().parent!=base:
            raise ValueError("Session outside Studio workspace")
    if action=="edit":
        studio.apply_ops(sid,data.get("ops"),data.get("expected_generation"))
    elif action=="restyle":
        studio.restyle(sid,data.get("params",{}),data.get("theme"),data.get("expected_generation"))
    elif action=="snapshot":
        studio.snapshot(sid,data.get("label",""))
    elif action=="rollback":
        studio.rollback(sid,data.get("revision"))
    elif action=="diff":
        return studio.diff_snapshots(sid,data.get("rev_a"),data.get("rev_b"))
    elif action=="export":
        result=studio.export_bundle(sid,Path(sid).stem+"-bundle")
        result["files"]={name:Path(file).read_text(encoding="utf-8") for name,file in result["files"].items()}
        return result
    elif action not in ("open","create","lint","list"):
        raise KeyError(action)
    move=data.get("auto_nudge",False) if action=="lint" else False
    apply=data.get("apply",False) if action=="lint" else False
    if type(move)!=bool or type(apply)!=bool:
        raise ValueError("Use boolean nudge controls")
    result=studio.lint_session(sid,data.get("preset"),data.get("print_width_mm"),move,apply,
                              data.get("expected_generation") if action=="lint" else None)
    current=studio.get_session(sid)
    scene=result["scene"] if move else current["scene"]
    return dict(current,svg=render_scene_svg(scene,base),lint=result["after"] if move else result,
                nudge=result if move else None,snapshots=studio.list_snapshots(sid))


def handle_api(route, data, server):
    if route.startswith("/api/studio/"):
        return studio_api(route[len("/api/studio/"):],data,server)
    if route == "/api/init":
        path = data.get("dir") or data.get("input")
        if not isinstance(path, str) or not path.strip():
            raise ValueError("Enter a local directory or manifest / 请输入本地路径")
        return load_folder(path, data.get("licenses"), data.get("rescan", False))
    if route == "/api/demo":
        if server.demo is None:
            server.demo = TemporaryDirectory(prefix=".fig-ui-", dir=str(Path.cwd()))
            fixtures(server.demo.name)
        base = Path(server.demo.name) / "fixtures"
        return {"v1": load_folder(base / "R0"), "v2": load_folder(base / "R1")}
    if route == "/api/audit":
        result = audit(source(data.get("v1")), source(data.get("v2")))
    elif route == "/api/preflight":
        result = preflight(source(data.get("input", data)))
    else:
        raise KeyError(route)
    files = artifacts(result)
    return {"summary": result["summary"], "files": files}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def respond(self, status, value):
        page = isinstance(value, str)
        body = (value if page else json.dumps(value, ensure_ascii=False)).encode()
        self.send_response(status)
        self.send_header("Content-Type", ("text/html" if page else "application/json") + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; "
                         "style-src 'unsafe-inline'; img-src blob:; connect-src 'self'; frame-src 'self' about:; "
                         "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        host = f"{HOST}:{self.server.server_port}"
        ok = (self.headers.get_all("Host") == [host] and
              self.headers.get_all("Origin") in (None, ["http://" + host]))
        if not ok:
            self.respond(403, {"error": "Local Host and Origin required"})
        return ok

    def do_GET(self):
        if self.local():
            if self.path == "/":
                self.respond(200, PAGE)
            else:
                self.respond(404, {"error": "Unknown page"})

    def do_POST(self):
        if not self.local():
            return
        if self.headers.get_content_type() != "application/json" or self.headers.get("Transfer-Encoding"):
            return self.respond(415, {"error": "Expected JSON"})
        try:
            size = int(self.headers.get("Content-Length", -1))
            if size < 0 or size > 8 * 1024 * 1024:
                return self.respond(413, {"error": "Request size limit"})
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("Expected a JSON object")
            result = handle_api(self.path, data, self.server)
        except KeyError:
            return self.respond(404, {"error": "Unknown endpoint"})
        except (OSError, TypeError, ValueError, RuntimeError, OverflowError, SyntaxError, AttributeError) as exc:
            return self.respond(400, {"error": str(exc)[:300]})
        self.respond(200, result)


class LocalServer(HTTPServer):
    demo = None

    def server_bind(self):
        # HTTPServer's default getfqdn can perform a reverse lookup.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address

    def server_close(self):
        super().server_close()
        if self.demo:
            self.demo.cleanup()
            self.demo = None


def create_server(port=8766,workspace_dir=None):
    if not 0 <= port <= 65535:
        raise ValueError("Invalid port")
    workspace=Path(workspace_dir) if workspace_dir is not None else Path.cwd()/".fig-audit-studio"
    if workspace.is_symlink():
        raise ValueError("Symlink workspace rejected")
    server=LocalServer((HOST, port), Handler)
    server.workspace=workspace.resolve()
    return server


def run(port=8766, open_browser=False):
    with create_server(port) as server:
        url = f"http://{HOST}:{server.server_port}/"
        print(url, " · Ctrl+C to stop / 按 Ctrl+C 停止", flush=True)
        if open_browser:
            import webbrowser
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
