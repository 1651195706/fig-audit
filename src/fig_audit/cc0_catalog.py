"""Offline allowlisted SVG packs. Checksums track bytes, not ownership."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from .components import REGISTRY, PROVENANCE
from .composer import embed, SVG
from .inspectors import digest, read_bytes, XML_LIMIT, xml, local
from .scene import NodeSpec

REGISTRY_FILE = ".fig-audit-packs.json"
LOCK = "cc0_pack.json"
ACTIVE = {}
ALLOWED = {"cc-0": "CC0-1.0", "cc0-1.0": "CC0-1.0", "public domain": "Public Domain"}


def license_name(value):
    return ALLOWED.get(str(value).strip().casefold())


def enforce(records, context):
    for record in records:
        value = record.get("license","")
        # The stage 1 SVG inspector labels a verified CC0 1.0 URL as CC0.
        if value == "CC0" and record.get("license_candidates")==["CC0"]:
            record["license"]="CC0-1.0"
        normalized = license_name(record.get("license"))
        if not normalized or len(record.get("license_candidates",[]))>1:
            raise ValueError(f"{context}: license_not_allowed ({value or 'unknown'})")
        record["license"] = normalized
    if not records:
        raise ValueError(f"{context}: license_not_allowed (unknown)")


def _key(value):
    key = re.sub(r"[^a-zA-Z0-9_-]+", "-", str(value)).strip("-")
    if not key or len(key) > 100:
        raise ValueError("invalid_id")
    return key


def _json(path):
    return json.loads(read_bytes(path, XML_LIMIT).decode("utf-8-sig"))


def _save(path, data):
    if path.is_symlink():
        raise ValueError("symlink_output")
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True)+"\n", encoding="utf-8")


def _filename(s):
    return re.sub(r"\.+svg$", ".svg", s.casefold())


def _resolve_file(row, root, names):
    supplied = row.get("file_path") or row.get("path") or row.get("filename") or row.get("file")
    name = str(supplied or row.get("name") or row.get("id") or "")
    if not name or "\\" in name or ":" in name or Path(name).is_absolute() or ".." in Path(name).parts:
        raise ValueError("unsafe_path")
    if not name.lower().endswith(".svg"):
        name += ".svg"
    candidates = names.get(_filename(Path(name).name), [])
    if "/" in name:
        candidates = [p for p in candidates if _filename(p.relative_to(root).as_posix()) == _filename(name)]
    else:
        for field in ("category", "author"):
            value = str(row.get(field,"")).casefold()
            matches = [p for p in candidates if value in [part.casefold() for part in p.relative_to(root).parts[:-1]]]
            if matches:
                candidates = matches
            elif value and any(len(p.relative_to(root).parts)>=4 for p in candidates):
                raise ValueError("missing_file")
    if len(candidates) != 1:
        raise ValueError("ambiguous_path" if candidates else "missing_file")
    path = candidates[0]
    if not path.resolve().is_relative_to(root) or path.is_symlink():
        raise ValueError("unsafe_path")
    return path


def check_terms(doc):
    for el in doc.iter():
        if local(el).lower() in ("script","foreignobject") or any(k.lower().startswith("on") for k in el.attrib):
            raise ValueError("unsafe_svg")
        if local(el).lower() in ("license","rights"):
            s = " ".join(list(el.itertext())+list(el.attrib.values())).strip().lower()
            if local(el).lower()=="license" and not (license_name(s) or s=="cc0" or
                    re.fullmatch(r"https?://(?:www\.)?creativecommons\.org/publicdomain/zero/1\.0/?",s)):
                raise ValueError("license_not_allowed: conflicting_metadata")
            if re.search(r"licenses/by|cc[ -]?by|all rights reserved|commercial|proprietary|unknown|\b(?:mit|bsd)\b",s):
                raise ValueError("license_not_allowed: conflicting_metadata")


def _check_svg(data, path):
    check_terms(xml(data))
    temp = ET.Element("g")
    probe = NodeSpec("pack","external_svg",file_path=path.name)
    assets = embed(temp, probe, path.parent, data)
    if any(a["license"] and a["license"] not in ("CC0","Public Domain","CC0-1.0") for a in assets):
        raise ValueError("license_not_allowed: conflicting_metadata")
    safe = temp[0]
    safe.set("xmlns",SVG)
    # Preserve source aspect ratio rather than the temporary probe viewport.
    _,_,w,h = safe.get("viewBox").split()
    safe.set("width",w)
    safe.set("height",h)
    return ET.tostring(safe,encoding="utf-8")


def import_bioicons_cc0_index(index_path, icons_root, out_pack_dir):
    rows = _json(Path(index_path))
    if isinstance(rows,dict):
        rows = rows.get("icons", rows.get("assets"))
    if not isinstance(rows,list):
        raise ValueError("Expected an icons.json array or icons/asset list")
    root, out = Path(icons_root).resolve(),Path(out_pack_dir).resolve()
    if not root.is_dir() or root.is_relative_to(out):
        raise ValueError("Choose a source folder and a separate pack directory")
    pack = _key(out.name)
    names = defaultdict(list)
    for path in sorted(root.rglob("*")):
        if path.suffix.lower() != ".svg" or not path.is_file() or path.is_relative_to(out):
            continue
        parts = path.relative_to(root).parts[:-1]
        if any(re.match(r"^(?:cc-by|by-sa|mit$|bsd|commercial|unknown|nc$)",s,re.I) for s in parts):
            continue
        names[_filename(path.name)].append(path)
    out.mkdir(parents=True,exist_ok=True)
    entries, rejected = [], []
    used = set()
    for i,row in enumerate(rows):
        row = row if isinstance(row,dict) else {}
        raw = str(row.get("license",""))
        license = license_name(raw)
        try:
            if not license:
                raise ValueError("license_not_allowed")
            source = _resolve_file(row,root,names)
            key = _key(row.get("id") or row.get("name") or source.stem)
            if key.casefold() in used:
                raise ValueError("duplicate_id")
            data = read_bytes(source,XML_LIMIT)
            clean = _check_svg(data,source)
            checksum = digest(clean)
            dest = out / (key+"-"+checksum[:16]+".svg")
            if dest.is_symlink() or (dest.exists() and read_bytes(dest,XML_LIMIT)!=clean):
                raise ValueError("output_conflict")
            if not dest.exists():
                with dest.open("xb") as stream:
                    stream.write(clean)
            used.add(key.casefold())
            entries.append(dict(id=key, name=str(row.get("name") or key), author=str(row.get("author") or ""),
                                category=str(row.get("category") or ""), source=str(row.get("source") or pack),
                                license=license, url=str(row.get("url") or ""), file_path=dest.name,
                                sha256=checksum, source_sha256=digest(data),
                                source_file=source.relative_to(root).as_posix()))
        except (ValueError, OSError, ET.ParseError) as exc:
            reason = str(exc).split(": ")[-1]
            if not re.fullmatch("[a-z_]+",reason):
                reason = "unsafe_svg"
            rejected.append(dict(index=i,name=str(row.get("name","")),license=raw,reason=reason))
    lock = dict(schema="fig-audit.cc0/1",pack=pack,assets=entries)
    _save(out/LOCK,lock)
    ACTIVE[pack] = out/LOCK
    return dict(pack=pack,lockfile=str(out/LOCK),accepted=len(entries),rejected=len(rejected),
                reasons=dict(Counter(r["reason"] for r in rejected)),
                rejected_licenses=dict(Counter(r["license"] or "unknown" for r in rejected)),
                rejections=rejected,assets=entries)


def _checked(lock, record):
    if not isinstance(record,dict) or record.get("license") not in ALLOWED.values():
        raise ValueError("license_not_allowed")
    key = _key(record["id"])
    path = lock.parent/record["file_path"]
    if (key!=record["id"] or path.suffix.lower()!=".svg" or path.is_symlink()
            or path.parent.resolve()!=lock.parent.resolve()):
        raise ValueError("unsafe_path")
    data = read_bytes(path,XML_LIMIT)
    if digest(data) != record.get("sha256"):
        raise ValueError("checksum_mismatch")
    _check_svg(data,path)
    return path,data


def _load(path):
    pack = _json(path)
    if (not isinstance(pack,dict) or pack.get("schema")!="fig-audit.cc0/1" or
            not isinstance(pack.get("assets"),list) or _key(pack["pack"])!=pack["pack"]):
        raise ValueError("invalid_pack")
    if len({a["id"].casefold() for a in pack["assets"]})!=len(pack["assets"]):
        raise ValueError("duplicate_id")
    return pack


def registered(base_dir="."):
    result = {}
    for folder in (Path.cwd(),Path(base_dir).resolve()):
        index = folder/REGISTRY_FILE
        if index.is_file():
            result.update({k:folder/v for k,v in _json(index).items()})
    result.update(ACTIVE)
    return result


def register_cc0(path, base_dir="."):
    path = Path(path).resolve()
    lock = path/LOCK if path.is_dir() else path
    obj = _load(lock)
    for asset in obj["assets"]:
        _checked(lock,asset)
    index = Path(base_dir).resolve()/REGISTRY_FILE
    registry = _json(index) if index.exists() else {}
    registry[obj["pack"]] = str(lock)
    _save(index,registry)
    ACTIVE[obj["pack"]] = lock
    return dict(pack=obj["pack"],count=len(obj["assets"]),registry=str(index))


def resolve(ref,base_dir="."):
    pack,key = ref[4:].split("/",1)
    root = Path(base_dir).resolve()
    lock = registered(root).get(pack,root/pack/LOCK)
    obj = _load(lock)
    if obj["pack"]==pack:
        for item in obj["assets"]:
            if item["id"]==key:
                path,data = _checked(lock,item)
                return path,data,{k:item.get(k,"") for k in ("name","author","license","source","url","sha256","source_sha256")}
    raise ValueError("Unknown CC0 component "+ref)


def search(query="",base_dir="."):
    rows = [dict(PROVENANCE,component=key,name=key) for key in REGISTRY]
    for name,path in sorted(registered(base_dir).items()):
        obj = _load(path)
        if obj["pack"]!=name:
            raise ValueError("Pack ID mismatch")
        for asset in obj["assets"]:
            _checked(path,asset)
            rows.append(dict(asset,component="cc0:"+name+"/"+asset["id"]))
    tokens = query.casefold().split()
    items = [row for row in rows if all(word in " ".join(str(v) for v in row.values()).casefold() for word in tokens)]
    return dict(count=len(items),assets=items)
