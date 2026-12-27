"""Exact pairing, file evidence and independent provenance findings."""
import re
from pathlib import Path

from . import manifest, policy, __version__
from .inspectors import INSPECT, PROBE_ERRORS, file_hash, _image_warnings

LABELS = {"unchanged": "未变", "metadata_only": "仅元数据",
          "layout_or_crop_changed": "布局或裁切变化", "media_replaced": "图像内容变化",
          "source_missing": "来源缺失", "license_review_required": "许可待核",
          "unmatched_needs_human": "需人工核对"}
MANUAL = "unmatched_needs_human"


def valid_date(value):
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", value):
        return False
    y, m, d = map(int, value.split("-"))
    leap = y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)
    return y > 0 and 1 <= m <= 12 and 1 <= d <= (31, 28 + leap, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[m-1]


def record_info(r, root):
    issues, actual = [], None
    if r["file_path"]:
        try:
            actual = file_hash(root / r["file_path"])
        except PROBE_ERRORS:
            pass
    if r.get("needs_human_confirmation"):
        issues.append("Check extracted PDF fields and coverage / 确认凭证字段及覆盖")
    if not actual:
        issues.append("Record unavailable / 凭证不可读")
    elif r["sha256"] and actual != r["sha256"].lower():
        issues.append("Declared SHA-256 mismatch / 声明哈希不符")
    if not valid_date(r["issued_date"]):
        issues.append("Missing or invalid date / 日期缺失或无效")
    if not r["license_type"] or not r["source_url"]:
        issues.append("Check record type and link / 补查类型和链接")
    return dict(r, actual_sha256=actual, issues=issues)


class Revision:
    def __init__(self, source):
        obj, self.root = manifest.load(source)
        self.meta = obj["manuscript"]
        self.panels = {p["panel_id"]: p for p in obj["panels"]}
        self.records = [record_info(r, self.root) for r in obj["license_records"]]
        self.files = {}

    def covered(self, pid):
        return [r for r in self.records if pid in r["covers_panels"]]

    def inspect(self, panel):
        if not panel:
            return None
        path, fmt = panel["file_path"], panel["format"]
        if path not in self.files:
            try:
                if Path(path).suffix.lower() != "." + fmt:
                    raise ValueError("File suffix disagrees with format")
                self.files[path] = INSPECT[fmt](self.root / path)
            except PROBE_ERRORS as exc:
                self.files[path] = {"error": type(exc).__name__ + " · " + str(exc).replace(str(self.root), ".")[:180]}
        info = self.files[path]
        evidence = {k: v for k, v in info.items() if k != "groups"}
        if fmt == "svg" and "error" not in info:
            key = panel["svg_group"] or panel["panel_id"]
            groups = [g for g in info["groups"] if key in (g["id"], g["label"])]
            shared = sum(p["file_path"] == path for p in self.panels.values()) > 1
            if len(groups) == 1:
                evidence["group"] = groups[0]
                for field in ("text_count", "path_count", "text_hint"):
                    evidence[field] = groups[0][field]
                evidence["images"] = groups[0]["images"] + info["shared_images"]
                evidence["warnings"] = _image_warnings(evidence["images"])
            elif groups or shared or panel["svg_group"]:
                evidence["error"] = "Ambiguous or missing SVG group / 组名缺失或重复"
        return evidence


def compare(fmt, a, b, add):
    if a["sha256"] == b["sha256"] and (fmt != "svg" or a.get("group") == b.get("group")):
        return "unchanged", False
    if fmt == "png":
        if a["image_sha256"] == b["image_sha256"]:
            return "metadata_only", False
        return "media_replaced", True
    if fmt == "svg":
        if bool(a.get("group")) != bool(b.get("group")):
            add(MANUAL, "SVG selector no longer matches / 组映射变化")
            return MANUAL, True
        if a.get("group"):
            context_changed = (a["shared_sha256"] != b["shared_sha256"] or
                               a["group"]["ancestors_sha256"] != b["group"]["ancestors_sha256"])
            if context_changed:
                add(MANUAL, "Shared SVG context changed / 共享定义或画布变化")
            if a["group"]["sha256"] != b["group"]["sha256"]:
                return "media_replaced", True
            if context_changed:
                return MANUAL, True
            return "unchanged", False
        if a["normalized_sha256"] == b["normalized_sha256"]:
            return "metadata_only", False
        return "media_replaced", True
    left, right = a["pictures"], b["pictures"]
    def values(pics, field):
        return [p[field] for p in pics]
    moved = values(left, "geometry") != values(right, "geometry")
    swapped = values(left, "media_sha256") != values(right, "media_sha256")
    if [(p["slide"], p["index"]) for p in left] != [(p["slide"], p["index"]) for p in right]:
        add(MANUAL, "Picture count or slide assignment changed / 图片数量或所属页变化")
        return MANUAL, True
    if swapped:
        if moved:
            add("layout_or_crop_changed", "Geometry also changed / 几何信息也变化")
        return "media_replaced", True
    if moved:
        return "layout_or_crop_changed", True
    if any(a[k] != b[k] for k in ("slides", "media", "other_parts_sha256")):
        add(MANUAL, "Unclassified slide, media or package edits / 其他幻灯片、媒体或包内容变化")
        return MANUAL, True
    return "metadata_only", False


def panel_result(first, second, pid, transfer):
    old, new = first.panels.get(pid), second.panels.get(pid)
    a, b = first.inspect(old), second.inspect(new)
    prior, records = first.covered(pid), second.covered(pid)
    findings = []
    warnings = []

    def add(code, reason, rule=None):
        finding = dict(code=code, reason=reason, rule=rule)
        if finding not in findings:
            findings.append(finding)

    for label, item in (("v1", a), ("v2", b)):
        if item:
            if "error" in item:
                add(MANUAL, label + " · " + item["error"])
            for warning in item.get("warnings", []):
                if warning.startswith("SVG external"):
                    warnings.append(label + " · " + warning + " (unverified / 未验证)")
                elif warning.startswith(("SVG missing", "SVG broken")):
                    add("source_missing", label + " · " + warning)
                else:
                    add(MANUAL, label + " · " + warning)
    change, edited = MANUAL, False
    if not old or not new:
        add(MANUAL, "Only in / 仅见于 " + ("v2" if new else "v1"))
    elif any(old[k] != new[k] for k in ("file_path", "format", "svg_group")):
        add(MANUAL, "Path, format or selector changed. Confirm pairing / 路径、格式或组名变化，请确认配对")
        edited = True
    elif "error" not in a and "error" not in b:
        change, edited = compare(new["format"], a, b, add)
    else:
        edited = True
    if new:
        policy.review(new, old, records, prior, edited, transfer, add)
    else:
        add("source_missing", "Panel absent from revision / 新版清单缺此面板")
    flags = list(dict.fromkeys(f["code"] for f in findings))
    return {"panel_id": pid, "figure_id": (new or old)["figure_id"], "format": (new or old)["format"],
            "change": change, "flags": flags, "statuses": list(dict.fromkeys([change] + flags)),
            "findings": findings, "warnings": warnings, "v1": old, "v2": new, "evidence": {"v1": a, "v2": b},
            "records": {"v1": [r["record_id"] for r in prior], "v2": [r["record_id"] for r in records]}}


def audit(v1, v2):
    first, second = Revision(v1), Revision(v2)
    transfer = first.meta["target_journal"] != second.meta["target_journal"]
    ids = sorted(first.panels.keys() | second.panels.keys())
    panels = [panel_result(first, second, key, transfer) for key in ids]
    return {"version": __version__, "mode": "audit", "as_of": policy.AS_OF, "rules": policy.RULES,
            "manuscript": {"v1": first.meta, "v2": second.meta}, "journal_changed": transfer,
            "license_records": {"v1": first.records, "v2": second.records},
            "summary": {k: sum(k in p["statuses"] for p in panels) for k in LABELS},
            "panels": panels}

def preflight(source):
    revision = Revision(source)
    rows = []
    for pid, panel in revision.panels.items():
        info = revision.inspect(panel)
        records = revision.covered(pid)
        findings = []

        def add(code, reason, rule=None):
            findings.append(dict(code=code, reason=reason, rule=rule))

        if "error" in info:
            add("inspection_error", info["error"])
        else:
            for message in info.get("warnings", []):
                add("technical_review", message)
            if isinstance(panel.get("plate"),dict):
                info["plate"] = panel["plate"]
                dpi = panel["plate"].get("effective_dpi")
                if isinstance(dpi,(float,int)) and dpi<299.5:
                    add("technical_review", "Effective print resolution below 300 DPI / 排版后有效分辨率低于 300 DPI")
            if panel["format"] == "png":
                if not info["dpi"] or not all(info["dpi"]):
                    add("technical_review", "No usable physical DPI / 未提供可用的物理分辨率")
                elif min(info["dpi"]) < 299.5:
                    add("technical_review", "Below 300 DPI hint. Check final print size / 低于参考值 300 DPI，请核对印刷尺寸")
            if panel["format"] == "svg":
                if not info["viewBox"] and not (info["width"] and info["height"]):
                    add("technical_review", "Missing SVG bounds / 缺少画布尺寸")
                if info["path_count"] and not info["text_count"]:
                    add("technical_review", "Paths without live text. Check label editability / 仅见路径，请检查标注可编辑性")
        policy.review(panel, None, records, [], False, False, add)
        flags = list(dict.fromkeys(f["code"] for f in findings))
        rows.append(dict(panel_id=pid, figure_id=panel["figure_id"], format=panel["format"],
                         panel=panel, evidence=info, records=[r["record_id"] for r in records],
                         findings=findings, flags=flags, statuses=flags or ["no_flags"]))
    keys = ("no_flags", "technical_review", "inspection_error", "source_missing", "license_review_required")
    unassigned = [r["record_id"] for r in revision.records if not r["covers_panels"]]
    return dict(version=__version__, mode="preflight", as_of=policy.AS_OF, rules=policy.RULES,
                manuscript=revision.meta, license_records=revision.records, unassigned_records=unassigned,
                panels=rows, summary={k: sum(k in p["statuses"] for p in rows) for k in keys})


def presentation(result):
    """One report template for both modes. Never synthesize a comparison revision."""
    if result.get("mode") != "preflight":
        return result
    rows = [dict(p, v2=p["panel"], warnings=[], records={"submission": p["records"]},
                 evidence={"v2": p["evidence"]}) for p in result["panels"]]
    return dict(result, panels=rows, manuscript={"v2": result["manuscript"]},
                license_records={"v2": result["license_records"]})
