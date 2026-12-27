"""Check both archives and the installed console scripts from a clean directory."""
import base64
import csv
import email
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
import zipfile

modules = {str(p.relative_to("src")): p.read_bytes() for p in Path("src/fig_audit").glob("*.py")}
wheel, = Path("dist").glob("*.whl")
sdist, = Path("dist").glob("*.tar.gz")
private = b"/" + b"Users/"
with zipfile.ZipFile(wheel) as archive:
    assert archive.testzip() is None
    files = {n: archive.read(n) for n in archive.namelist() if not n.endswith("/")}
    assert modules and {n: data for n, data in files.items() if n.endswith(".py")} == modules
    prefix, = [n[:-8] for n in files if n.endswith(".dist-info/METADATA")]
    meta = email.message_from_bytes(files[prefix + "METADATA"])
    version = meta["Version"]
    assert meta["Name"] == "fig-audit" and meta["License-Expression"] == "MIT"
    assert meta["Requires-Python"] == ">=3.9" and not meta.get_all("Requires-Dist")
    assert files["fig_audit/canvas.json.gz"] == Path("src/fig_audit/canvas.json.gz").read_bytes()
    assert all((n in modules or n == "fig_audit/canvas.json.gz" or n.startswith(prefix)) and private not in data for n, data in files.items())
    records = list(csv.reader(io.StringIO(files[prefix + "RECORD"].decode())))
    assert {row[0] for row in records} == set(files)
    for name, digest, size in records:
        if name != prefix + "RECORD":
            data = files[name]
            expected = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
            assert digest == "sha256=" + expected and int(size) == len(data)
    print(wheel, wheel.stat().st_size, "bytes,", len(modules), "modules, RECORD OK")
    print(files[prefix + "entry_points.txt"].decode())

with tarfile.open(sdist) as archive:
    sources = {}
    for entry in archive:
        if entry.isfile():
            name = entry.name.split("/", 1)[1]
            assert not name.startswith(("build/", "dist/", "examples/preflight/", "demo_out/", "preflight_out/"))
            assert "LAUNCH_DRAFTS" not in name and "curve_diff" not in name
            sources[name] = archive.extractfile(entry).read()
            assert private not in sources[name]
    assert all(sources["src/" + n] == data for n, data in modules.items())
    print(sdist, sdist.stat().st_size, "bytes,", len(sources), "files, sources OK")

with tempfile.TemporaryDirectory(dir="dist") as cwd:
    def run(command, *args, request=""):
        return subprocess.check_output([command, *args], cwd=cwd, input=request, text=True, timeout=30)

    assert len(json.loads(run("fig-audit", "components", "--list"))["components"]) == 36
    rpc = "".join(json.dumps(dict(jsonrpc="2.0", method=m, id=i, params={})) + "\n"
                  for i, m in enumerate(("initialize", "tools/list")))
    info, tools = map(json.loads, run("fig-audit-mcp", request=rpc).splitlines())
    assert info["result"]["serverInfo"]["version"] == version
    assert len(tools["result"]["tools"]) == 12
    print("Installed CLI and MCP OK", version)
