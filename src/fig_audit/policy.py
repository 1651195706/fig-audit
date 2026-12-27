"""Local review prompts transcribed from the supplied research notes."""
import re

AS_OF = "2026-12-27"
BR = "https://help.biorender.com/hc/en-gb/articles/"
CC = "https://creativecommons.org/licenses/"
RULES = {}


def rule(key, message, *urls):
    RULES[key] = {"as_of": AS_OF, "message": message, "urls": list(urls)}


rule("BioRender", "Free trial and undergraduate plans lack journal rights. Check plan at export and author role. / 免费试用和本科档无期刊发表权，核对导出时方案与作者身份。",
     BR + "28577290921117-Publishing-BioRender-figures-in-a-journal-What-you-need-to-know")
rule("BioRender edits", "Regenerate the OA publication license and link after edits. Downgrading alone need not invalidate an existing license. / 修改后重新生成开放获取发表许可及链接，降级本身未必使旧证失效。",
     BR + "21282341238045-How-to-download-a-publication-license-for-open-access-resources")
rule("BioRender external", "Check the external editing/export workflow. Several panels or figures may share one export. PowerPoint edits may not sync back. / 核对外部编辑及导出流程，多面板或多图可共用凭证，PPT 修改未必回传。",
     BR + "17605449206045-Publication-license-guidelines-Editing-your-figure-outside-of-BioRender",
     BR + "17605429121309-Use-BioRender-in-PowerPoint")
rule("CC0", "Keep provenance. Check other rights even where credit is optional. / 保留来源，署名可选时仍核查其他权利。",
     "https://creativecommons.org/publicdomain/zero/1.0/")
rule("NIH BioArt", "Check each item's public domain or credit terms. / 逐项确认公有领域标注或署名条件。",
     "https://bioart.niaid.nih.gov/terms", "https://bioart.niaid.nih.gov/faqs")
for version in ("3.0", "4.0"):
    rule("CC BY " + version,
         "Credit creator and source, link the exact license, note changes and retain notices. / 列作者、来源、原版许可链接、修改及已有声明。",
         CC + "by/" + version + "/deed.en")
    rule("CC BY-SA " + version,
         "Check ShareAlike and publication compatibility for adaptations vs collections. / 区分改编和汇编，核对相同方式共享与出版协议兼容性。",
         CC + "by-sa/" + version + "/")
rule("Servier", "Current medical illustrations use BY 4.0. Preserve older item labels such as BY 3.0. / 当前医学插图库采用 BY 4.0，旧条目保留原标示版本。",
     "https://smart.servier.com/terms-of-use/", "https://github.com/duerrsimon/bioicons")
rule("SciDraw", "Verify item selection, CC0 or CC BY 4.0. / 按条目核对 CC0 或 CC BY 4.0。",
     "https://scidraw.io/terms")
rule("MIT", "Retain full copyright and license notice. Author alone is insufficient. / 保留完整版权与许可声明，仅署名不足。",
     "https://opensource.org/license/mit")
rule("BSD", "Check the exact variant and retain full copyright, license and disclaimer. / 核对版本，保留完整版权、条款及免责文本。",
     "https://opensource.org/license/bsd-2-clause", "https://opensource.org/license/bsd-3-clause")
rule("BioGDP", "Check region, template rights and actual publication export. / 核对地区、模板权利和实际发表凭证。",
     "https://biogdp.com/agreements?type=UserAgreement", "https://doi.org/10.1093/nar/gkae973")
rule("Figdraw", "Verify publication citation rules and restrictions on extraction and redistribution. / 确认发表引用、提取和再分发限制。",
     "https://www.figdraw.com/")
rule("AI / Elsevier", "Declared AI use only. Elsevier excludes general-purpose generative AI for graphical abstracts. Check figure type, journal and disclosures. / 仅据自行申报。Elsevier 图形摘要排除通用生成式 AI，按图类核对期刊与披露。",
     "https://www.elsevier.com/en-gb/about/policies-and-standards/generative-ai-policies-for-journals")
rule("Unknown", "Obtain the item terms and check the destination journal. / 补查逐项协议与目标期刊。")
PLATFORMS = ("BioRender", "BioGDP", "Figdraw")


def unknown(value):
    return value.strip().lower() in ("", "?", "unknown", "unspecified", "未知", "待确认")


def license_key(raw):
    name = re.sub(r"[\s_-]+", " ", raw.upper()).strip()
    if name in ("CC0", "CC 0", "CC0 1.0", "CC 0 1.0"):
        return "CC0"
    if name in ("PUBLIC DOMAIN", "ORIGINAL", "OWN WORK"):
        return "Original" if name != "PUBLIC DOMAIN" else "Public Domain"
    if re.fullmatch(r"CC BY( SA)? [34]\.0", name):
        return name.replace("BY SA", "BY-SA")
    if name.startswith("BSD"):
        return "BSD"
    if name == "MIT":
        return name
    for platform in PLATFORMS:
        if name.startswith(platform.upper()):
            return platform
    return "Unknown"


def notice_incomplete(asset):
    text = asset["notice"].strip().lower()
    if license_key(asset["license"]) != "MIT":
        return not text
    return not (("copyright" in text or "©" in text) and "permission" in text and "warranty" in text)


def platforms(panel):
    sources = [panel["source_tool"]]
    for asset in panel["assets"]:
        sources.extend([asset["source"], asset["license"]])
    return [p for p in PLATFORMS if any(p.lower() in s.lower() for s in sources)]


def review(panel, old, records, prior, edited, transfer, add):
    """Append independent findings. Never infer rights from a matching hash."""
    def check(message, key="Unknown"):
        add("license_review_required", message, key)

    def missing(message):
        add("source_missing", message, "Unknown")

    if panel.get("needs_human_confirmation"):
        check("Verify SVG grouping and provenance / 确认 SVG 分组与出处")
    if transfer:
        check("Target journal changed / 已换刊，复核投稿条件")
    if unknown(panel["source_tool"]) or not panel["assets"]:
        missing("Missing source tool or asset list / 缺少工具或素材清单")
        check(RULES["Unknown"]["message"])
    if old:
        names = [a["name"] for a in panel["assets"]]
        for a in old["assets"]:
            if a["name"] in names:
                names.remove(a["name"])
            else:
                missing("Prior asset no longer listed / 旧素材记录消失 · " + a["name"])
        if old["source_tool"] and old["source_tool"] != panel["source_tool"]:
            check("Source tool changed / 来源工具变化")
        if prior and not records:
            missing("Coverage dropped / 凭证覆盖消失")
            check("Recheck prior coverage / 重新核对旧凭证范围")

    declared = [panel["source_tool"]]
    for asset in panel["assets"]:
        label = asset["name"] or "?"
        if asset.get("needs_human_confirmation"):
            check(label + " · Verify extracted metadata / 核实提取的元数据")
        key = license_key(asset["license"])
        declared.extend([asset["source"], asset["license"]])
        required = ["name", "source", "license"]
        if key.startswith("CC BY"):
            required += ["author", "url"]
            if asset.get("modified") is None:
                missing(label + " · Check changes / 缺少修改说明")
        fields = [f for f in required if unknown(asset[f])]
        if fields:
            missing(label + " · Missing / 缺少 " + ", ".join(fields))
        if key == "Unknown" or unknown(asset["source"]):
            check(label + " · " + RULES["Unknown"]["message"])
        if "BY-SA" in key or "BY SA" in re.sub(r"[-_]", " ", asset["license"].upper()):
            check(label + " · " + RULES["CC BY-SA 4.0"]["message"], key if key in RULES else "Unknown")
        if key in ("MIT", "BSD"):
            check(label + " · " + RULES[key]["message"], key)
            if not asset["notice"] or asset["notice"] == asset["author"]:
                missing(label + " · Full notice missing / 缺完整声明")
            elif notice_incomplete(asset):
                check(label + " · Check MIT copyright, grant and warranty disclaimer / 核对完整 MIT 声明", key)
        if "bioart" in asset["source"].lower():
            check(label + " · " + RULES["NIH BioArt"]["message"], "NIH BioArt")
        if "scidraw" in asset["source"].lower() and key not in ("CC0", "CC BY 4.0"):
            check(label + " · " + RULES["SciDraw"]["message"], "SciDraw")
        if old:
            for before in old["assets"]:
                if before["name"] == asset["name"]:
                    if before["license"] != asset["license"] or before["source"] != asset["source"]:
                        check(label + " · License or source changed / 许可或来源变化")
                    if any(before[f] and not asset[f] for f in ("author", "url", "notice")):
                        missing(label + " · Credit information dropped / 原署名信息缺失")
    if panel.get("ai_generated") or any(re.search(r"\bai\b|generative ai|生成式|生成图", s.replace("_", " "), re.I) for s in declared):
        check(RULES["AI / Elsevier"]["message"], "AI / Elsevier")

    for r in records:
        if not r["actual_sha256"]:
            missing(r["record_id"] + " · Record unavailable / 缺少可读取的凭证")
        for issue in r["issues"]:
            check(r["record_id"] + " · " + issue)
    vendors = platforms(panel)
    if "BioRender" in vendors:
        tier = panel["plan_tier"].lower()
        if unknown(tier) or re.search(r"trial|free|undergrad|本科|试用|免费", tier):
            check("Check export tier / 核对导出档位 · " + RULES["BioRender"]["message"], "BioRender")
    for platform in vendors:
        if platform != "BioRender":
            check(RULES[platform]["message"], platform)
        linked = [r for r in records if applies(r, platform, vendors)]
        if not linked:
            missing(platform + " · No publication record / 缺发表凭证")
            check(platform + " · Verify coverage / 核对覆盖范围", platform)
    if edited:
        for vendor in vendors or ([None] if prior or records else []):
            before = [r for r in prior if applies(r, vendor, vendors)]
            after = [r for r in records if applies(r, vendor, vendors)]
            # Same-day reissues can be legitimate. Flag them for inspection.
            if not after or not before or any(
                    r["issues"] or any(b["issues"] or not b["actual_sha256"] or not b["issued_date"]
                                       or r["actual_sha256"] == b["actual_sha256"]
                                       or r["issued_date"] <= b["issued_date"] for b in before)
                    for r in after):
                message = "Edit with stale or unverified hash/date / 修图后凭证哈希或日期未更新或无法确认"
                if vendor == "BioRender":
                    check(message + " · " + RULES["BioRender edits"]["message"], "BioRender edits")
                else:
                    check((vendor or "") + " · " + message, vendor or "Unknown")
            elif vendor == "BioRender" and any(
                    r["source_url"] == b["source_url"] for r in after for b in before):
                check("Publication link unchanged. Verify it points to the edited version. / "
                      "发表链接未变，确认是否指向修改后的版本。", "BioRender edits")


def applies(record, platform, vendors):
    if not platform:
        return True
    ref = (record["license_type"] + " " + record["source_url"]).lower()
    return platform.lower() in ref or (len(vendors) == 1 and not any(p.lower() in ref for p in PLATFORMS))
