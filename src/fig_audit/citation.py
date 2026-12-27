"""Attribution drafts from declared information only."""
import re

from .components import PROVENANCE
from .diff import presentation
from .policy import RULES, license_key, platforms, applies, unknown, notice_incomplete


def field(value, name):
    if unknown(value):
        return "[TODO: verify " + name + "]"
    return re.sub(r"([\\\[\]*<>~])", r"\\\1", " ".join(value.splitlines()))


def draft(result):
    result = presentation(result)
    panels = [p["v2"] for p in result["panels"] if p["v2"]]
    output = ["# Attribution draft / 署名草稿", ""]
    if result["manuscript"]["v2"].get("synthetic") is True:
        output += ["> Synthetic example only. / 合成示例，不能用于实际投稿。", ""]
    for zh in (False, True):
        lines, notes = [], []
        for panel in panels:
            pid = panel["panel_id"]
            title = field(panel["figure_id"], "figure") + " · " + field(pid, "panel")
            lines.append("**" + title + "**")
            if unknown(panel["source_tool"]):
                lines.append("- [TODO: verify source tool]")
            if panel.get("ai_generated"):
                lines.append("- [TODO: verify AI disclosure, tool, version and permitted use]")
            vendors = platforms(panel)
            if not panel["assets"]:
                lines.append("- [TODO: verify assets, authors, sources and licenses]")
            builtin_credited = False
            for asset in panel["assets"]:
                if (all(asset.get(k) == v for k, v in PROVENANCE.items())
                        and not asset.get("needs_human_confirmation") and not asset.get("notice")):
                    if not builtin_credited:
                        prefix = "内置矢量图形来自" if zh else "Built-in vectors from the "
                        lines.append("- " + prefix + PROVENANCE["author"] + " (CC0-1.0, "
                                     + RULES["CC0"]["urls"][0] + ").")
                        builtin_credited = True
                    continue
                if asset.get("needs_human_confirmation"):
                    lines.append("- [TODO: verify extracted SVG attribution]")
                key = license_key(asset["license"])
                license_text = field(asset["license"], "license")
                if key.startswith("CC") and key in RULES:
                    license_text += " (" + RULES[key]["urls"][0] + ")"
                if key == "Unknown" and not license_text.startswith("[TODO:"):
                    license_text += " [TODO: verify exact license and version]"
                modified = asset.get("modified")
                if modified is None:
                    verb = "[TODO: verify modifications]"
                elif zh:
                    verb = "经修改" if modified else "未修改"
                else:
                    verb = "Adapted" if modified else "Unmodified"
                parts = [field(asset["name"], "asset name"), field(asset["author"], "author"),
                         field(asset["source"], "source"), field(asset["url"], "source URL"),
                         license_text, verb]
                lines.append("- " + ("，" if zh else ", ").join(parts) + ("。" if zh else "."))
                if asset["notice"] or key in ("MIT", "BSD"):
                    notice = field(asset["notice"], "full copyright and license notice")
                    if asset["notice"] and key in ("MIT", "BSD") and notice_incomplete(asset):
                        notice += " [TODO: verify full copyright and license notice]"
                    notes.append("- " + title + " · " + notice)
            for vendor in vendors:
                records = [r for r in result["license_records"]["v2"]
                           if pid in r["covers_panels"] and applies(r, vendor, vendors)]
                links = [field(r["source_url"], "publication link") for r in records]
                text = ("部分素材使用 " + vendor + " 制作。" if zh else "Created in part with " + vendor + ". ")
                text += " ".join(links) or "[TODO: verify publication link]"
                if any(f["code"] == "license_review_required" and f["rule"] in (vendor, "BioRender edits", None)
                       for item in result["panels"] if item["panel_id"] == pid for f in item["findings"]):
                    text += " [TODO: verify current publication license and citation]"
                notes.append("- " + title + " · " + text)
            lines.append("")
        output += ["## 图注" if zh else "## Figure Legend", ""] + (lines or ["[TODO: verify panels]", ""])
        output += ["## 致谢" if zh else "## Acknowledgements", ""] + (
            notes or ["[TODO: verify additional acknowledgements]"]) + [""]
    return "\n".join(output)
