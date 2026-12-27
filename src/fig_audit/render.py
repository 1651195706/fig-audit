"""Offline HTML. Only fixed rulebook URLs become clickable."""
from .diff import LABELS, presentation
LABELS = dict(LABELS, no_flags="未触发提示", technical_review="技术核查", inspection_error="解析失败")
from .manifest import dump

CSS = """
*{box-sizing:border-box}body{margin:0;background:#f4f6f8;color:#192e3f;font:16px/1.6 system-ui,sans-serif;overflow-wrap:anywhere}
main{max-width:1180px;margin:auto;padding:34px 4% 70px}header{background:#112f42;color:white;padding:28px;border-radius:18px}
h1{line-height:1.2;margin:12px 0;font-size:clamp(1.5rem,4vw,2.25rem)}h2{margin:36px 0 10px;font-size:1.22rem}
.kicker{font:600 13px monospace;letter-spacing:1px;color:#8de4cc}p{margin:8px 0}nav{display:flex;flex-wrap:wrap;gap:14px;margin-top:16px}
a{color:#00665f;text-underline-offset:3px}nav a{color:#b4eee3}small{display:block;color:#506174}
section,article,table,textarea,.card{background:white;border:1px solid #dbe3e9;border-radius:12px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:9px;margin:14px 0}
.card{padding:12px;font-size:14px}.card b{display:block;font-size:27px;line-height:1.2}
table{border-spacing:0;width:100%;table-layout:fixed}td,th{padding:14px;text-align:left;vertical-align:top}
th{font-size:14px}td{border-top:1px solid #dbe3e9}td:first-child{font-weight:600}th:first-child{width:18%}th:nth-child(2){width:25%}
ul{padding-left:19px;margin:0}li+li{margin-top:7px}.badge{display:inline-block;background:#e0f2ef;color:#07544e;border-radius:6px;padding:3px 8px;margin:2px;font-size:13px}
.warn{background:#fff0d9;color:#803b04}details{margin:8px 0}summary{cursor:pointer;font-weight:600;color:#00665f}
pre,code,textarea{white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.55 ui-monospace,monospace}pre{background:#f4f6f8;padding:10px}
section,article{padding:16px;margin:10px 0}textarea{width:100%;height:320px;padding:18px;color:inherit}
@media(max-width:760px){main{padding:14px}header{padding:19px}thead{display:none}table,tr,td,tbody{display:block;width:100%}td{border:0;padding:6px 14px}tr{padding:12px 0;border-top:1px solid #dbe3e9}tr:first-child{border:0}.grid{grid-template-columns:1fr 1fr}}
"""


def esc(value):
    return str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def evidence(item):
    blocks = []
    for side, info in item["evidence"].items():
        if not info:
            continue
        blocks.append("<b>" + ("Submission / 投稿" if "panel" in item else side) + " · " + esc(item[side]["file_path"]) + "</b>")
        if "pictures" in info:
            for pic in info["pictures"]:
                geo = pic["geometry"]
                blocks.append(f'<p>{esc(pic["slide"])} #{pic["index"]+1} · {esc(pic["media"])}</p>'
                              f'<code>SHA-256 {esc(pic["media_sha256"])}</code>'
                              f'<small>Position 位置 · {esc(geo["off"])}<br>Size 尺寸 · {esc(geo["ext"])}'
                              f'<br>Crop 裁切 · {esc(geo["srcRect"])}</small>')
        elif "width" in info:
            blocks.append(f'<p>{esc(info["width"])} × {esc(info["height"])} · '
                          + esc(info.get("text_hint", str(info.get("dpi")) + " DPI")) + "</p>")
        blocks.append("<pre>" + esc(dump(info)) + "</pre>")
    current = item.get("v2") or item.get("v1")
    blocks.append("<b>Sources / 申报来源</b><pre>" + esc(dump(current["assets"])) + "</pre>")
    return "<details><summary>Evidence / 检查证据</summary>" + "".join(blocks) + "</details>"


def row(item):
    tags = []
    for key in item["statuses"]:
        cls = "badge warn" if key in list(LABELS)[4:] and key != "no_flags" else "badge"
        tags.append(f'<span class="{cls}">{key.replace("_", " ")} · {LABELS[key]}</span>')
    reasons = "".join("<li>" + esc(f["reason"]) + "</li>" for f in item["findings"])
    reasons += "".join("<li>" + esc(w) + "</li>" for w in item["warnings"])
    p = item["v2"] or item["v1"]
    records = " → ".join(", ".join(side) or "—" for side in item["records"].values())
    return (f'<tr><td>{esc(p["figure_id"])} · {esc(p["panel_id"])}<small>{esc(p["format"].upper())}'
            f' · {esc(p["source_tool"])}<br>{esc(p["file_path"])}</small></td><td>{"".join(tags)}'
            f'<small>Records / 凭证<br>{esc(records)}</small></td><td><ul>{reasons}</ul>'
            + evidence(item) + "</td></tr>")


def render(result, draft):
    single = result.get("mode") == "preflight"
    result = presentation(result)
    heading = "Submission preflight / 投稿预检" if single else "Figure revision review / 图件修订核对"
    subhead = "Inspection / 技术与许可核查" if single else "Revision diff / 修订差异"
    hint = ("Counts overlap. Verify all extracted fields. / 计数可重叠，请核实自动提取项。" if single else
            "Counts overlap. Unchanged refers to inspected content only. / 同一面板可有多项提示，未变仅指已检查的内容。")
    meta = result["manuscript"]
    sample = ("<p>Synthetic example · Placeholder licenses / 合成示例，凭证仅供演示</p>"
              if any(m.get("synthetic") is True for m in meta.values()) else "")
    route = " → ".join(esc(m["revision_label"] or "?") + " · " + esc(m["target_journal"] or "?")
                       for m in meta.values())
    cards = "".join(f'<div class="card"><b>{count}</b>{LABELS[key]}<small>{key.replace("_"," ")}</small></div>'
                    for key, count in result["summary"].items())
    rows = "".join(row(p) for p in result["panels"])
    if not rows:
        rows = '<tr><td colspan="3">No panels supplied / 无面板可核对</td></tr>'
    records = []
    for side, items in result["license_records"].items():
        for r in items:
            side = "Submission / 投稿" if single else side
            records.append(f'<details><summary>{side} · {esc(r["record_id"])} · {esc(r["issued_date"])} · '
                           + esc(", ".join(r["covers_panels"]) or "Unassigned / 未关联") + "</summary><pre>" + esc(dump(r)) + "</pre></details>")
    policies = []
    for name, rule in result["rules"].items():
        links = " · ".join(f'<a rel="noreferrer" href="{esc(url)}">Source {i+1} / 原文</a>'
                           for i, url in enumerate(rule["urls"]))
        policies.append(f'<article><b>{esc(name)}</b><p>{esc(rule["message"])}</p>{links}</article>')
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>fig-audit · {route}</title><style>{CSS}</style></head><body><main>
<header><div class="kicker">FIG-AUDIT / RESEARCH PREVIEW 0.2</div>
<h1>{heading}</h1><p>{route}</p>{sample}
<nav><a href="#panels">Panels 面板</a><a href="#records">Records 凭证</a>
<a href="#draft">Credits 署名</a><a href="#rules">Policies 政策</a></nav></header>
<h2>{len(result["panels"])} panels / 面板</h2>
<small>{hint}</small>
<div class="grid">{cards}</div>
<section><b>Scope / 范围</b><p>Structural comparison and declared sources only. No AI detection, legal advice, clearance or publication guarantee. Verify licenses, links and journal rules manually.</p>
仅比对文件结构与申报来源，不鉴定 AI，不提供法律意见、授权批准或发表保证。请人工核实凭证、链接和期刊要求。</section>
<h2 id="panels">{subhead}</h2>
<p>For PPTX, expand evidence to compare media hashes, geometry (EMU), crop (1/1000 %) and properties. / 展开证据查看媒体指纹、位置、裁切及文档属性。</p>
<table><thead><tr><th>Panel 面板</th><th>Change &amp; flags 差异与提示</th><th>Review 复核依据</th></tr></thead><tbody>{rows}</tbody></table>
<h2 id="records">Shared records / 共享凭证</h2><section>{"".join(records) or "None supplied / 未提供"}</section>
<h2 id="draft">Attribution draft / 署名草稿</h2><p>Resolve TODOs before copying. Select all inside the box. / 核对待办后，在框内全选复制。</p>
<textarea readonly aria-label="Attribution draft">{esc(draft)}</textarea>
<h2 id="rules">Policy notes / 政策摘要 · {result["as_of"]}</h2>
<small>Offline snapshot. Links require a connection. / 离线快照，点击原文需联网。</small>{"".join(policies)}
</main></body></html>"""
