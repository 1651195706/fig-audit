"""Read-only structural probes. Never extract archives or follow image URLs."""
import hashlib
import json
from urllib.parse import unquote
from .pdf_text import inspect_license_pdf
import re
import struct
import zipfile
import zlib
import xml.etree.ElementTree as ET
from pathlib import Path

MIB = 1024 * 1024
XML_LIMIT = 12 * MIB
FILE_LIMIT = 128 * MIB
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_bytes(path, limit=FILE_LIMIT):
    path = Path(path)
    if not path.is_file() or path.stat().st_size > limit:
        raise ValueError(f"Missing, non-regular or oversized file: {path.name}")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("File exceeds byte budget")
    return data


def file_hash(path):
    return digest(read_bytes(path))


def xml(data):
    # Accept only UTF-8 so alternate encodings cannot conceal a DTD.
    if len(data) > XML_LIMIT or b"\0" in data:
        raise ValueError("Oversized XML or unsupported encoding")
    text = data.decode("utf-8-sig")
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b", text, re.I):
        raise ValueError("Unsafe XML: DTD/entity forbidden")
    parser = ET.XMLPullParser(events=("start", "end"))
    count = depth = 0
    root = None
    for pos in range(0, len(text), 16384):
        parser.feed(text[pos:pos + 16384])
        for event, node in parser.read_events():
            if event == "start":
                if root is None:
                    root = node
                count += 1
                depth += 1
                if depth > 96 or count > 100000:
                    raise ValueError("XML complexity limit")
            else:
                depth -= 1
    parser.close()
    return root


def normalized(node, skip=(), preserve=False):
    """Namespace-expanded names, sorted attributes, ignore indentation only."""
    if node in skip:
        return ()
    preserve = preserve or local(node) in ("text", "tspan", "t", "style")
    def content(value):
        return value if value and (preserve or value.strip()) else ""
    return (node.tag, sorted(node.attrib.items()), content(node.text),
            [(normalized(child, skip, preserve), content(child.tail)) for child in node])


def local(node):
    return node.tag.rsplit("}", 1)[-1]


def xml_hash(node, skip=()):
    return digest(repr(normalized(node, skip)).encode())


def inspect_png(path):
    data = read_bytes(path)
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Invalid PNG signature")
    info = {"sha256": digest(data), "dpi": None, "warnings": []}
    pos = 8
    image = hashlib.sha256()
    found = False
    while pos + 12 <= len(data):
        size, tag = struct.unpack_from(">I4s", data, pos)
        end = pos + 8 + size
        if end + 4 > len(data) or zlib.crc32(data[pos + 4:end]) != struct.unpack_from(">I", data, end)[0]:
            raise ValueError("PNG truncation or CRC error")
        body = data[pos + 8:end]
        if pos == 8 and tag != b"IHDR":
            raise ValueError("Expected IHDR")
        if tag == b"IHDR":
            if pos != 8 or size != 13:
                raise ValueError("Invalid IHDR")
            info["width"], info["height"] = struct.unpack_from(">II", body)
            if not info["width"] or not info["height"]:
                raise ValueError("Invalid PNG dimensions")
        if tag == b"pHYs" and size == 9:
            x, y, unit = struct.unpack(">IIB", body)
            if unit == 1:
                info["dpi"] = [round(v * 0.0254, 4) for v in (x, y)]
        if tag not in (b"tEXt", b"iTXt", b"zTXt", b"tIME", b"pHYs", b"eXIf"):
            image.update(data[pos:end])
        found |= tag == b"IDAT"
        pos = end + 4
        if tag == b"IEND" and not size and found and pos == len(data):
            info["image_sha256"] = image.hexdigest()
            return info
    raise ValueError("Incomplete PNG")


def _image_modes(nodes, folder):
    images = []
    for node in nodes:
        if local(node) != "image":
            continue
        ref = (node.get("href") or node.get("{http://www.w3.org/1999/xlink}href") or "").strip()
        images.append("missing" if not ref else "embedded" if ref.lower().startswith("data:")
                      else "internal" if ref.startswith("#") else "external")
        if images[-1] == "external" and not re.match(r"^(?:[\w+.-]+:|/|\\)", ref):
            target = unquote(re.split(r"[?#]", ref)[0])
            try:
                resolved = (folder / target).resolve()
                if resolved.is_relative_to(folder) and not resolved.is_file():
                    images[-1] = "broken external"
            except (OSError, ValueError, RuntimeError):
                images[-1] = "broken external"
    return images


def _image_warnings(images):
    return [f"SVG {mode} image reference #{i} / 请核查图像链接"
            for i, mode in enumerate(images, 1) if mode in ("external", "missing", "broken external")]


def inspect_svg(path):
    data = read_bytes(path, XML_LIMIT)
    root = xml(data)
    if local(root) != "svg":
        raise ValueError("Expected SVG root")
    info = {k: root.get(k) for k in ("width", "height", "viewBox")}
    folder = Path(path).resolve().parent
    info["metadata"] = svg_metadata(root)
    info["source_tool"] = "Inkscape" if any("inkscape" in k for n in root.iter() for k in n.attrib) else ""
    if info["metadata"].get("scene"):
        info["source_tool"] = "fig-audit"
    if not info["source_tool"] and b"inkscape" in data[:4096].lower():
        info["source_tool"] = "Inkscape"
    groups = []
    parents = {child: node for node in root.iter() for child in node}
    texts = paths = 0
    nodes = []
    for node in root.iter():
        kind = local(node)
        texts += kind == "text"
        paths += kind == "path"
        if kind == "g":
            label = node.get("{http://www.inkscape.org/namespaces/inkscape}label")
            if node.get("id") or label:
                if len(groups) >= 1024:
                    raise ValueError("Too many SVG groups")
                nodes.append(node)
                modes = _image_modes(node.iter(), folder)
                live_text = sum(local(n) == "text" for n in node.iter())
                paths_in_group = sum(local(n) == "path" for n in node.iter())
                ancestors = []
                parent = parents.get(node)
                while parent is not None and parent is not root:
                    ancestors.append((parent.tag, sorted(parent.attrib.items())))
                    parent = parents.get(parent)
                groups.append({"id": node.get("id"), "label": label, "sha256": xml_hash(node),
                               "top_level": parents.get(node) is root, "metadata": svg_metadata(node),
                               "ancestors_sha256": digest(repr(ancestors).encode()),
                               "text_count": live_text, "path_count": paths_in_group,
                               "text_hint": "live text" if live_text else "paths only?" if paths_in_group else "no text",
                               "images": modes, "warnings": _image_warnings(modes)})
    # Images outside named groups may affect every panel.
    grouped_images = {child for node in nodes for child in node.iter() if local(child) == "image"}
    shared_images = _image_modes((n for n in root.iter() if n not in grouped_images), folder)
    info["shared_images"] = shared_images
    images = _image_modes(root.iter(), folder)
    warnings = _image_warnings(images)
    info.update(sha256=digest(data), normalized_sha256=xml_hash(root),
                shared_sha256=xml_hash(root, set(nodes)), groups=groups, images=images,
                text_count=texts, path_count=paths,
                text_hint="live text" if texts else "paths only?" if paths else "no text",
                warnings=warnings)
    return info


def _check_directory(path):
    """Bound central-directory allocation before ZipFile builds its entry list."""
    size = path.stat().st_size
    if not path.is_file() or size > FILE_LIMIT:
        raise ValueError("Oversized or non-regular PPTX")
    with path.open("rb") as stream:
        stream.seek(max(0, size - 65557))
        tail = stream.read()
    pos = tail.rfind(b"PK\x05\x06")
    if pos < 0 or pos + 22 > len(tail):
        raise ValueError("Invalid ZIP directory")
    _, disk, start, count, total, length, offset, comment = struct.unpack_from("<4s4H2IH", tail, pos)
    if (disk or start or count != total or total > 2048 or length > 2 * MIB
            or pos + 22 + comment != len(tail) or offset + length + 22 + comment != size):
        raise ValueError("Unsupported or oversized ZIP directory")


def _members(archive):
    members = archive.infolist()
    if len(members) > 2048:
        raise ValueError("Too many ZIP entries")
    total, names = 0, set()
    for entry in members:
        name = entry.filename
        if (name != entry.orig_filename or "\\" in name or ":" in name or name in names
                or any(p in ("", ".", "..") for p in name.rstrip("/").split("/"))):
            raise ValueError("Unsafe or duplicate ZIP path")
        names.add(name)
        total += entry.file_size
        if (total > FILE_LIMIT or entry.file_size > 48 * MIB or
                entry.file_size > max(MIB, 200 * entry.compress_size)
                or entry.flag_bits & 1 or entry.compress_type not in (0, 8)):
            raise ValueError("Unsafe ZIP size, compression or encryption")
    return names


def _target(target):
    parts = [] if target.startswith("/") else ["ppt", "slides"]
    if "\\" in target or ":" in target:
        raise ValueError("Unsafe relationship target")
    for part in target.split("/"):
        if part == "..":
            if not parts:
                raise ValueError("Relationship escapes package")
            parts.pop()
        elif part not in (".", ""):
            parts.append(part)
    return "/".join(parts)


def _picture(pic, rels, media, warnings):
    blip = pic.find(".//" + A + "blip")
    rid = blip.get(REL + "embed") if blip is not None else None
    name = rels.get(rid)
    if name not in media or (blip is not None and blip.get(REL + "link")):
        warnings.append("Unresolved or linked PPTX picture / 外链或缺少嵌入图片")
    geometry = {}
    for tag in ("off", "ext", "srcRect"):
        node = pic.find(".//" + A + "xfrm/" + A + tag) if tag != "srcRect" else pic.find(".//" + A + tag)
        geometry[tag] = dict(node.attrib) if node is not None else {}
    return {"relationship": rid, "media": name, "media_sha256": media.get(name),
            "geometry": geometry}


def inspect_pptx(path):
    path = Path(path)
    _check_directory(path)
    warnings, pictures, slide_hashes = [], [], {}
    with zipfile.ZipFile(path) as archive:
        names = _members(archive)

        def part(name):
            if archive.getinfo(name).file_size > XML_LIMIT:
                raise ValueError("Oversized XML part")
            return xml(archive.read(name))

        media = {n: digest(archive.read(n)) for n in sorted(names)
                 if n.startswith("ppt/media/") and not n.endswith("/")}
        core = xml_hash(part("docProps/core.xml")) if "docProps/core.xml" in names else None
        slides = sorted(n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n))
        if not slides:
            raise ValueError("No slide XML found")
        relationships = {}
        for name in sorted(names):
            if re.fullmatch(r"ppt/slides/_rels/[^/]+\.rels", name):
                targets = {}
                for link in part(name):
                    rid = link.get("Id")
                    if not rid or rid in targets:
                        raise ValueError("Invalid relationship ID")
                    targets[rid] = (None if link.get("TargetMode") == "External"
                                    else _target(link.get("Target", "")))
                relationships[name] = targets
        for slide in slides:
            root = part(slide)
            rels = relationships.get("ppt/slides/_rels/" + Path(slide).name + ".rels", {})
            slide_hashes[slide] = xml_hash(root)
            for index, pic in enumerate(root.iter(P + "pic")):
                entry = _picture(pic, rels, media, warnings)
                entry.update(slide=slide, index=index)
                pictures.append(entry)
        if not pictures:
            warnings.append("No supported PPTX pictures / 无可核对的图片对象")
        other = {n: digest(archive.read(n)) for n in sorted(names)
                 if n not in slides and n not in media and not n.startswith("docProps/")
                 and not n.endswith("/")}
        props = {n: digest(archive.read(n)) for n in sorted(names) if n.startswith("docProps/")}
    return {"sha256": file_hash(path), "pictures": pictures, "media": media,
            "core_sha256": core, "properties": props, "slides": slide_hashes,
            "other_parts_sha256": digest(repr(other).encode()), "warnings": warnings}


INSPECT = {"png": inspect_png, "svg": inspect_svg, "pptx": inspect_pptx}
PROBE_ERRORS = (OSError, ValueError, ET.ParseError, zipfile.BadZipFile, zlib.error,
                RuntimeError, EOFError, struct.error)


def cc_license(value):
    """Recognize only explicit versions. Do not substitute current catalog terms."""
    match = re.search(r"https?://(?:www\.)?creativecommons\.org/(?:licenses/(by(?:-sa)?)/([34]\.0)|publicdomain/zero/1\.0)(?=/|[\s?#]|$)", value, re.I)
    if match:
        return "CC " + match[1].upper() + " " + match[2] if match[1] else "CC0"
    match = re.fullmatch(r"CC[ -]BY([ -]SA)?[ -]([34]\.0)", value.strip(), re.I)
    if match:
        return "CC BY" + ("-SA" if match[1] else "") + " " + match[2]
    return "CC0" if value.strip().upper() == "CC0" else ""


def svg_metadata(root):
    """Only read direct metadata blocks for this scope. Avoid dc:title in a creator."""
    blocks = [n for n in root if local(n) == "metadata"]
    for block in blocks:
        if block.get("id") == "fa-ledger" or block.get("data-plate-panel"):
            try:
                ledger = json.loads(block.text or "")
            except (ValueError, RecursionError) as exc:
                raise ValueError("Malformed scene metadata") from exc
            if (not isinstance(ledger, dict) or ledger.get("schema") != "fig-audit.scene/1"
                    or not isinstance(ledger.get("assets"), list)):
                raise ValueError("Unsupported scene metadata")
            for a in ledger["assets"]:
                if (not isinstance(a, dict) or any(not isinstance(a.get(k,""), str) for k in
                        ("name","author","license","url","source","notice"))):
                    raise ValueError("Invalid scene asset")
            return {"scene": True, "assets": ledger["assets"], "hints": ["fig-audit"], "fields": {}}
    fields = {"creator": [], "title": [], "source": [], "rights": [], "license": []}
    hints = []
    for block in blocks:
        creator_nodes = {n for c in block.iter() if local(c) == "creator" for n in c.iter()}
        for n in block.iter():
            name = local(n)
            if name not in fields:
                continue
            if name == "title" and n in creator_nodes:
                continue
            value = " ".join(" ".join(n.itertext()).split())[:1024]
            ref = next((v for k, v in n.attrib.items() if k.split("}")[-1] == "resource"), "")
            for item in (value, ref[:1024]):
                if item and item not in fields[name] and len(fields[name]) < 16:
                    fields[name].append(item)
        hints.append(" ".join(block.itertext())[:2048])
    text = " ".join(hints + [v for values in fields.values() for v in values])
    sources = [label for label, pattern in (("Bioicons", "bioicons"), ("Servier", "servier"),
               ("NIH BioArt", r"\bNIH\b|bioart|niaid"), ("SciDraw", "scidraw"), ("BioRender", "biorender"),
               ("BioGDP", "biogdp"), ("Figdraw", "figdraw")) if re.search(pattern, text, re.I)]
    licenses = sorted({cc_license(v) for v in fields["license"] + fields["rights"] + hints if cc_license(v)})
    url = next((v for v in fields["source"] if re.match(r"https?://", v, re.I)), "")
    source = " / ".join(sources) or " ".join(fields["source"])
    assets = []
    if any(fields.values()) or sources or licenses:
        assets.append(dict(name=" / ".join(fields["title"]), author=", ".join(fields["creator"]),
                           source=source, url=url, license=licenses[0] if len(licenses) == 1 else "",
                           modified=None, provenance="extracted_from_svg_metadata",
                           needs_human_confirmation=True, rights=" ".join(fields["rights"]),
                           license_candidates=licenses))
    return {"fields": fields, "assets": assets, "hints": sources}
