"""Bounded extraction of simple PDF text operators, without executing PDF content."""
import datetime
import hashlib
import re
import zlib
from pathlib import Path

MIB = 1024 * 1024
STREAM = re.compile(rb"(?<!\w)stream[ \t]*\r?\n")
TOKEN = re.compile(rb"""\((?:\\[\s\S]|[^\\()]){0,8192}\)|<[0-9a-fA-F\s]{1,8192}>|Tj|TJ|['"]|\[|\]""")
FIELDS = ("license_id", "source_url", "issued_date", "figure_title")


def _decode(token):
    if token.startswith(b"<"):
        data = bytes.fromhex(token[1:-1].decode("ascii"))
    else:
        def escape(match):
            v = match[1]
            if v.isdigit() and all(c < 56 for c in v):
                return bytes([int(v, 8) % 256])
            return {b"n": b"\n", b"r": b"\n", b"t": b"\t", b"\n": b"", b"\r\n": b""}.get(v, v)
        data = re.sub(rb"\\([0-7]{1,3}|\r\n|[\s\S])", escape, token[1:-1])
    return data.decode("utf-16" if data.startswith((b"\xfe\xff", b"\xff\xfe")) else "utf-8", "replace")


def _lines(data):
    # Only collect strings consumed by text-show operators in a BT/ET block.
    inside = False
    items = []
    for match in re.finditer(rb"\b(?:BT|ET)\b|" + TOKEN.pattern, data):
        token = match[0]
        if token in (b"BT", b"ET"):
            inside = token == b"BT"
            items = []
        elif inside:
            if token.startswith((b"(", b"<")):
                items.append(_decode(token))
            elif token == b"[":
                items = []
            elif token != b"]":
                yield "".join(items).strip()
                items = []


def _streams(data, issues):
    budget = 4 * MIB
    pos = 0
    for _ in range(128):
        match = STREAM.search(data, pos)
        if not match:
            return
        start = match.end()
        end = data.find(b"endstream", start)
        if end < 0:
            issues.add("malformed_stream")
            return
        header = data[max(pos, match.start()-8192):match.start()]
        header = header[header.rfind(b"<<"):] if b"<<" in header else b""
        pos = end + 9
        if not header or re.search(rb"/Subtype\s*/Image\b", header):
            continue
        raw = data[start:end]
        if b"/Filter" in header:
            if not re.search(rb"/Filter\s*(?:/FlateDecode\b|\[\s*/FlateDecode\s*\])", header):
                issues.add("unsupported_filter")
                continue
            limit = min(budget, 2*MIB, len(raw)*100)
            inflater = zlib.decompressobj()
            try:
                raw = inflater.decompress(raw, limit+1)
            except zlib.error:
                issues.add("invalid_flate")
                continue
            if len(raw) > limit or not inflater.eof:
                issues.add("stream_limit")
                return
        if len(raw) > min(budget, 2*MIB):
            issues.add("stream_limit")
            return
        budget -= len(raw)
        yield raw
    issues.add("stream_limit")


def _date(value):
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d", "%B %d, %Y", "%b %d, %Y",
                "%d %B %Y", "%d %b %Y"):
        try:
            return datetime.datetime.strptime(value.strip(), fmt).date().isoformat()
        except ValueError:
            continue
    return ""


def _fields(text):
    # Keep field boundaries intact. A blank label cannot consume the next label.
    def find(pattern):
        m = re.search(pattern.replace(r"\s*", r"[ \t]*"), text, re.I | re.M)
        return m[1].strip() if m else ""
    date = find(r"^(?:date issued|issue[d]? date|issued(?: on)?|date of issue|license date)\s*[:\-]?\s*([^\n]{1,40})")
    created = find(r"^(?:creation date|created(?: on)?|date created)\s*[:\-]?\s*([^\n]{1,40})")
    link = find(r"(?<![\w@./-])((?:https?://)?(?:[\w-]+\.)*biorender\.com/[^\s<>]{1,500})")
    if not link:
        link = find(r"^(?:source url|license url|publication link|figure url|url)\s*:\s*(https?://[^\s<>]{1,500})")
    return dict(license_id=find(r"^(?:agreement|licen[cs]e|publication license|license agreement)\s*(?:id|number|no\.?|#)\s*[:#]?\s*([\w./-]{1,120})"),
                source_url=link.rstrip(".,;)"), issued_date=_date(date), creation_date=_date(created),
                figure_title=find(r"^(?:figure title|figure name|title of figure)\s*:\s*([^\n]{1,500})"),
                license_type=next((name + " publication" for name in ("BioRender", "BioGDP", "Figdraw")
                                   if re.search(r"\b" + name + r"\b", text, re.I)), ""))


def inspect_license_pdf(path):
    path = Path(path)
    result = dict.fromkeys(FIELDS + ("creation_date", "license_type", "sha256"), "")
    issues = set()
    if not path.is_file():
        issues.add("unreadable")
    elif path.stat().st_size > 16*MIB:
        issues.add("file_limit")
        # Bound parsing separately from a streaming fingerprint.
        if path.stat().st_size <= 128*MIB:
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(65536), b""):
                    digest.update(chunk)
            result["sha256"] = digest.hexdigest()
    else:
        with path.open("rb") as stream:
            data = stream.read(16*MIB + 1)
        result["sha256"] = hashlib.sha256(data).hexdigest()
        if not data.startswith(b"%PDF-") or len(data) > 16*MIB:
            issues.add("unsupported_file")
        elif b"/Encrypt" in data:
            issues.add("encrypted")
        else:
            lines = []
            try:
                for raw in _streams(data, issues):
                    lines.extend(line for line in _lines(raw) if line)
            except ValueError:
                issues.add("invalid_text")
            result.update(_fields("\n".join(lines)))
            if not result["creation_date"]:
                stamp = re.search(rb"/CreationDate\s*\((?:D:)?(\d{8})", data)
                if stamp:
                    result["creation_date"] = _date(stamp[1].decode())
            if not lines:
                issues.add("no_readable_text")
    missing = [k for k in FIELDS if not result[k]]
    readable = any(result[k] for k in FIELDS + ("creation_date",))
    status = "partial" if readable else "unreadable"
    if not missing and not issues:
        status = "extracted"
    result.update(extraction_status=status, extraction_issues=sorted(issues),
                  needs_human_confirmation=True, provenance="extracted_from_pdf",
                  todos=["[TODO: verify " + k + "]" for k in missing])
    return result
