"""Manifest v1. File paths are relative to the JSON file."""
from copy import deepcopy
import json
import re
from pathlib import Path

from .inspectors import INSPECT, XML_LIMIT, read_bytes, inspect_svg, inspect_license_pdf, PROBE_ERRORS


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def relative(path, base):
    parts = path.parts
    for index, value in enumerate(base.parts):
        if index == len(parts) or parts[index] != value:
            break
    else:
        index = len(base.parts)
    return Path(*([".."] * (len(base.parts) - index)), *parts[index:]).as_posix()


def license_records(directory, base):
    folder = Path(directory).resolve()
    if not folder.is_dir():
        raise ValueError("Expected a licenses directory")
    records = []
    for path in sorted(folder.rglob("*")):
        if path.suffix.lower() != ".pdf" or path.is_symlink() or not path.is_file():
            continue
        try:
            record = inspect_license_pdf(path)
        except OSError:
            record = dict(extraction_status="unreadable", needs_human_confirmation=True,
                          todos=["[TODO: verify PDF manually]"])
        # The internal record key is not a claim about the agreement ID.
        record.update(record_id=path.relative_to(folder).as_posix(), file_path=relative(path, base),
                      covers_panels=[])
        records.append(record)
    return records


def scan(root, base=None, licenses=None):
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError("Expected a figure directory")
    panels = []
    for path in sorted(root.rglob("*")):
        fmt = path.suffix.lower().lstrip(".")
        if fmt in INSPECT and path.is_file() and not path.is_symlink():
            key = path.relative_to(root).as_posix()
            panel = dict(panel_id=key, figure_id=path.stem, file_path=relative(path, base or root),
                         format=fmt, source_tool="", plan_tier="", assets=[])
            if fmt == "svg":
                try:
                    info = inspect_svg(path)
                except PROBE_ERRORS as exc:
                    panel["scan_warning"] = str(exc)[:160]
                else:
                    panel.update(source_tool=info["source_tool"], assets=info["metadata"]["assets"],
                                 needs_human_confirmation=True)
                    if info["metadata"].get("scene"):
                        # Layers belong to one composition, not independent manuscript panels.
                        panel.pop("needs_human_confirmation")
                        panels.append(panel)
                        continue
                    groups = [g for g in info["groups"] if g["top_level"]]
                    selectors = [g["id"] or g["label"] for g in groups]
                    if groups and len(set(selectors)) == len(groups):
                        for group, selector in zip(groups, selectors):
                            panels.append(dict(panel, panel_id=key + "#" + selector, svg_group=selector,
                                               assets=deepcopy(group["metadata"]["assets"] or panel["assets"])))
                        continue
            panels.append(panel)
    return {"schema_version": 1, "manuscript": {"target_journal": "", "revision_label": root.name},
            "panels": panels, "license_records": license_records(licenses, base or root) if licenses else []}


def init_manifest(directory, out, licenses=None):
    out = Path(out).absolute()
    if out.suffix.lower() != ".json":
        raise ValueError("Choose a .json manifest path")
    obj = scan(directory, out.parent.resolve(), licenses)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as stream:
        stream.write(dump(obj))
    return obj


def _strings(obj, fields, required=()):
    if not isinstance(obj, dict):
        raise ValueError("Expected a JSON object")
    for field in fields.split():
        value = obj.setdefault(field, "")
        if not isinstance(value, str) or "\x00" in value:
            raise ValueError("Expected a string for " + field)
        obj[field] = value.strip()
    for field in required:
        if not obj[field]:
            raise ValueError("Missing " + field)


def _array(obj, field):
    items = obj.setdefault(field, [])
    if not isinstance(items, list):
        raise ValueError("Expected array: " + field)
    return items


def normalize_asset(asset):
    _strings(asset, "name source license author url notice")
    if asset.get("modified") is not None and not isinstance(asset["modified"], bool):
        raise ValueError("modified must be true, false or null")
    return asset


def validate(obj):
    if not isinstance(obj, dict) or obj.get("schema_version", 1) != 1 or "panels" not in obj:
        raise ValueError("Expected a v1 manifest with panels")
    _strings(obj.setdefault("manuscript", {}), "target_journal revision_label")
    ids, records = set(), set()
    for p in _array(obj, "panels"):
        _strings(p, "panel_id figure_id file_path format source_tool plan_tier svg_group",
                 ("panel_id", "file_path"))
        if p["panel_id"] in ids:
            raise ValueError("Duplicate panel_id: " + p["panel_id"])
        ids.add(p["panel_id"])
        if "ai_generated" in p and not isinstance(p["ai_generated"], bool):
            raise ValueError("ai_generated must be a boolean declaration")
        p["format"] = (p["format"] or Path(p["file_path"]).suffix).lower().lstrip(".")
        if p["format"] not in INSPECT:
            raise ValueError("Unsupported format: " + p["format"])
        for asset in _array(p, "assets"):
            normalize_asset(asset)
    for r in _array(obj, "license_records"):
        _strings(r, "record_id file_path sha256 license_type issued_date source_url", ("record_id",))
        if r["record_id"] in records:
            raise ValueError("Duplicate record_id")
        records.add(r["record_id"])
        if r["sha256"] and not re.fullmatch("[a-fA-F0-9]{64}", r["sha256"]):
            raise ValueError("Invalid SHA-256 for " + r["record_id"])
        if any(not isinstance(i, str) or i not in ids for i in _array(r, "covers_panels")):
            raise ValueError("Unknown covered panel in " + r["record_id"])
    for item in list(obj["panels"]) + list(obj["license_records"]) + [a for p in obj["panels"] for a in p["assets"]]:
        if not isinstance(item.get("needs_human_confirmation", False), bool):
            raise ValueError("Invalid confirmation state")
    return obj


def load(source):
    if isinstance(source, tuple):
        obj, root = source
        return validate(obj), Path(root).resolve()
    path = Path(source).resolve()
    if path.is_dir():
        if not (path / "manifest.json").exists():
            return validate(scan(path)), path
        path /= "manifest.json"
    return validate(json.loads(read_bytes(path, XML_LIMIT).decode("utf-8-sig"))), path.parent
