"""Refresh the wheel's offline metadata after changing the Pages catalogs."""
import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ("bioicons-index", "phylopic-index", "templates")


def pack():
    data = {f: json.loads((ROOT / "docs" / (f + ".json")).read_bytes()) for f in FILES}
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    (ROOT / "src/fig_audit/canvas.json.gz").write_bytes(gzip.compress(raw, mtime=0))


if __name__ == "__main__":
    pack()
