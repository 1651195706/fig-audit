# fig-audit · BioFigure Studio & Compliance Engine

[Open BioFigure Studio / 打开网页版](https://1651195706.github.io/fig-audit/) · [Icon sources](docs/ICON_SOURCES.md) · [MCP setup](docs/MCP_SETUP.md) · [Agent skill](skills/biofig-studio/SKILL.md)

Build editable scientific illustrations in the browser, hand the project to an agent for structured edits, then check attribution, license records and revision changes before submission. The browser canvas requires no account or installation. The Python auditor and 12 stdio MCP tools run locally with the standard library.

在浏览器里拖拽绘图，用 `.biofig.json` 在人和智能体之间交接可编辑工程，投稿前再检查图源、授权材料和修订差异。网页无需安装或注册。Python 审计与 12 个 MCP 工具在本地运行。

## Browser canvas / 网页画布

| Feature / 功能 | What you can do / 用法 |
| --- | --- |
| **2,817 open scientific icons** | Switch between 2,804 Bioicons and 13 CC0 PhyloPic illustrations. Search in Chinese or English. Check the exact license and creator in Attribution. / 在两个图库间切换，中英文检索，按素材核对许可和署名。 |
| **5 editable templates** | Choose Adaptive Immune Response, Membrane Receptor Signaling, Virus Entry & Replication, Preclinical In Vivo Study or Tumor Microenvironment. Each card replaces the canvas in one undoable step. / 从模板开始，逐个调整图标、箭头、文字与画笔，支持撤销。 |
| **4 biological brushes** | Draw a lipid bilayer, DNA, RNA or vessel. Drag the midpoint to bend. Remap SVG hues while retaining HSL lightness. / 拖动控制点改变曲率，调节间距和粗细，智能换色保留明暗。 |
| **Export / 导出** | Save an editable offline SVG, 300/600 DPI PNG or a reusable `.biofig.json` project. Copy bilingual credits and verify changes and license obligations before publishing. / 导出可编辑矢量图、位图或工程，复制双语署名并人工核对。 |

To preview the checkout before publishing, run the following command and open [localhost](http://127.0.0.1:8766/) in a browser. Stop with Ctrl+C.

```sh
python3 -m http.server 8766 --bind 127.0.0.1 --directory docs
```

The browser requests catalog SVGs from the hosts in the [source notes](docs/ICON_SOURCES.md). Files you open stay in the browser. The latest draft is stored in this site's localStorage on this device. Choose **Restore draft** after refreshing. Storage limits, private browsing and clearing site data can prevent recovery. Save a project file for durable storage. Templates are illustrative starting points. Verify mechanisms and study details with the authors.

网页按需联网载入图标，打开的工程与本地文件不上传。刷新后点击**恢复上次草稿**。本机浏览器只存最近一份草稿，隐私模式、空间限制或清理网站数据可能影响恢复，请另存工程。模板是示意图，请按研究实际核对机制与实验设计。

### Agent handoff / 智能体交接

1. Search with `canvas_search_icons` and create a fresh file with `canvas_create_project`. The bridge uses local metadata and writes indexed references. / 搜索图标并创建工程，首次打开引用的图标时需要联网。
2. In the web canvas use **Export → Open .biofig.json**. Edit and save with **Export → Save .biofig.json** to embed loaded SVGs. / 在导出菜单打开工程，编辑后另存以嵌入图形。
3. Pass the saved path to `canvas_edit_project` without operations to inspect IDs and attribution. Send a batch of edits to the same tool. Reopen the updated file to review. / 先检查图层与署名，再批量编辑并重新打开。示例见 [Agent skill](skills/biofig-studio/SKILL.md)。

The Python `studio_*` tools below use a separate procedural scene format. Use `canvas_*` for browser projects. For a first-submission audit, export the SVG and review the manifest and any supporting records with `preflight`.

## Headless Studio / 无界面会话示例

Use a fresh project directory for each study. Run from the checkout with Python 3.9+ on macOS or Linux. The following shell session uses only Python and local files.

```sh
export PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1
sid=$(python3 -m fig_audit studio create --workspace .fig-audit-studio --template adc_mechanism --theme nature_crisp --params '{"bilingual":true}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["session_id"])')
python3 -m fig_audit studio snapshot --session "$sid" --label R0
python3 -m fig_audit studio edit --session "$sid" --expected-generation 0 --ops '[{"op":"move_node","id":"step-1","dx":4},{"op":"set_title","title":"ADC mechanism"}]'
python3 -m fig_audit studio lint --session "$sid" --preset nature_double --auto-nudge
python3 -m fig_audit studio snapshot --session "$sid" --label R1
python3 -m fig_audit studio diff --session "$sid" --rev-a 1 --rev-b 2
python3 -m fig_audit studio export --session "$sid" --out-dir candidate
python3 -m fig_audit studio rollback --session "$sid" --revision 1
python3 -m fig_audit studio list --session "$sid"
```

- `session_id` is the absolute path to one JSON file. Keep it and the original assets in place. `generation` counts head edits, `head` gives the latest numbered snapshot, starting at zero before the first snapshot. Rollback saves a dirty working copy and appends a restored revision. Snapshots store the full scene, UTC timestamp and rendered SVG SHA-256. History is append-only through the API. Anyone with file access can change the JSON. Local locking uses POSIX `flock`.
- 会话 ID 是 JSON 的绝对路径。保存原文件和外部素材。编辑代数与快照序号分开计数，回滚前会把未保存的改动也记入历史。快照记录完整场景、时间和指纹，不能防止人为篡改文件。
- `--params` and `--ops` accept inline JSON or a file path. A batch succeeds or fails as a unit. Use `add_node`, `update_node`, `move_node`, `remove_node`, `add_edge`, `update_edge`, `remove_edge`, `set_theme`, `set_title` or `insert_cc0_asset`. See the [skill](skills/biofig-studio/SKILL.md) for a working batch. Deleting a node also deletes connected edges.
- 批量操作先验证再写入。使用稳定的节点和连线 ID。`--expected-generation` 可以防止覆盖其他进程的新修改。CLI 与网页要共享会话，请使用同一个 `.fig-audit-studio` 目录。
- Geometry lint compares same-layer node frames, label boxes and quadratic arrow centerlines. Intended membrane attachments, background containers and explicit `attached_to` pairs are exempt. The physical check uses `font_size × width_mm × 72 / (canvas_width × 25.4)` and warns below 6 pt. Supply the final panel width with `--print-width-mm` or a print preset. No physical scale is assumed for slides. Font substitution, actual glyph ink, imported SVG internals, marker tips and stroke bleed need human review.
- 结构检查覆盖同层节点、文字框、箭头曲线及来源缺失。按成品面板实际宽度检查字号。微调默认只预览，在同一命令加 `--apply` 才会写入。算法最多尝试 64 轮，空间不足或复杂约束可能仍有重叠。请人工核对生物学关系与最终印刷效果。
- `--auto-nudge` previews bounded spacing adjustments. Repeat with `--apply` and the returned generation after review. Re-run lint and check residual issues. Export paths are relative to the workspace unless absolute and inside it. Choose a fresh output subdirectory to avoid replacing an earlier bundle.
- 导出包含 `figure.svg`、`preview.html`、`scene.json`、`manifest.json`、`attribution_draft.md` 和 `preflight.json`。拼版时使用 `scene.json`，保留外部源文件和已注册的素材包。可用 `preflight` 另生成完整 HTML 报告。导出成功不代表全部核对项通过。

**Stage 2 · Asset packs, templates and plates / 素材包、模板与拼版** — [Guide](docs/STAGE2.md) · [Plate preview](examples/publication_plate.html) · [Editable plate](examples/publication_plate.svg) · [Specification](examples/publication_plate.json)

Five configurable templates and six layout presets. The example includes an independent local chart with unresolved rights. / 五套可配置模板与六种版面预设。示例含一张权属待核的本地图表。

**Stage 1 · Headless figure composition / 无界面组图** — [Scene guide](docs/SCENES.md) · [Editable SVG](examples/showcase_pathway.svg) · [Original artwork terms](ARTWORK.md)

```sh
PYTHONPATH=src python3 -m fig_audit components --list
PYTHONPATH=src python3 -m fig_audit compose --scene examples/showcase_pathway.json --out examples/showcase_pathway.svg --manifest examples/showcase_manifest.json
```

36 procedural components, four themes and five connector styles. The exported manifest can go directly into preflight. / 36 个程序化组件、4 个主题和 5 种连线，导出的清单可直接预检。

**First submission?** Run a single-folder preflight or review extracted metadata in the local web UI. No previous revision required.

**首次投稿也可用。** 直接预检一个目录，或在本机网页核对自动提取的出处和凭证，无需旧稿。

**Which panels changed between R0 and R1, and do the source notes and publication records still match?** Compare author-supplied PNG, SVG and PPTX revisions locally after assembly across tools. Share the offline report with co-authors before resubmission or journal transfer.

**从初稿到返修，哪些面板改过，旧出处和发表凭证还能对应吗？** 在 BioRender、BioGDP、开放图库、Illustrator、Inkscape 和 PowerPoint 之间组图后，本地核对两版 PNG、SVG 和 PPTX。换刊或返修前，可将离线报告交给共同作者。

**No legal advice, rights clearance or publication guarantee. No AI detection.** The program reads declared information, structural evidence and record hashes. It cannot determine image origin, interpret the terms inside a PDF or decide if a publication is permitted.

**不提供法律意见、授权批准或发表保证，不鉴定 AI。** 只检查自行申报的信息、文件结构和凭证指纹，无法确定图像真实来源、解读 PDF 内条款或判定是否允许发表。

## Run the local auditor / 本地运行审计工具

Python 3.9+ standard library, no installation, external network, icon downloads or external services. Start in the project root. / 在项目根目录运行，仅需 Python 3.9+ 标准库，无需安装或联网。

```sh
PYTHONPATH=src python3 -m fig_audit demo --out-dir demo_out
PYTHONPATH=src python3 -m fig_audit preflight --input demo_out/fixtures/R0 --out-dir preflight_out
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m unittest discover -s tests -v
du -sh .
```

Version 0.3.0 ships two commands, `fig-audit` for the CLI and `fig-audit-mcp` for stdio MCP. Install a locally built wheel with `python3 -m pip install dist/fig_audit-0.3.0-py3-none-any.whl`. The examples use a source checkout. / 0.3.0 提供命令行与 MCP 双入口。下列示例直接使用源码目录。

`demo_out/fixtures/{R0,R1}` contains generated diagrams and a placeholder PDF with **no legal effect**. Re-running demo replaces its generated files. Use a dedicated output directory. Example names and `.invalid` links are fictitious. / 合成示例的 PDF 只是占位，所有示例署名及链接均为虚构。重复运行会覆盖同名示例文件，请使用专用目录。

| Demo panel / 面板 | Expected evidence / 应见证据 |
|---|---|
| 1A | Stable PNG, 320 × 180, about 300 DPI / 图像未变 |
| 1B, 1C | Same SVG. A stays stable with BY 3.0 and 4.0, B changes and has an external image and BY-SA / 共用 SVG，仅后者变化、有外链及相同方式共享提示 |
| 2A, 2B | Move, then crop in separate PPTX files, media hashes stable / 分别移动和裁切，媒体指纹不变 |
| 2C, 2D | Image swap vs document title only / 换图与只改文档标题 |
| S1, S2 | Renamed file held for confirmation, dropped credit flagged / 改名待配对，另一面板丢失出处 |

All nine current panels have a journal-transfer flag. One shared record covers 1A and 2A–2D. Only 2A–2C trigger the stale edit check. Counts overlap. / 换刊影响全部九个面板。1A 与 2A–2D 共用一份凭证，仅 2A–2C 另触发改图旧证复核。各项计数可重叠。

## Local web UI / 本地网页

```sh
PYTHONPATH=src python3 -m fig_audit ui
```

Open `http://127.0.0.1:8766/` manually. Use `--port 0` for an available port and read the printed URL. Only explicit `--open` requests browser launch. Ctrl+C closes the foreground server. No background service, remote access or CDN. The layout adapts to narrow browser windows. Loopback cannot serve a phone over Wi-Fi.

手动访问 `http://127.0.0.1:8766/`。端口冲突时用 `--port 0` 并查看输出地址。仅显式指定 `--open` 才会启动浏览器，按 Ctrl+C 停止。界面适合窄屏，回环地址不提供手机局域网访问。可将导出的离线报告另行传到手机。

**Studio / 绘图** — Create a blank or template session. Apply title, drug, target and palette changes, add components, select a node and update its coordinates or labels. Preview nudges before applying. Snapshot, restore or export from the same tab. Sessions and exports persist under `.fig-audit-studio/` in the launch directory. / 可从空白或模板开始，调整文字、主题和坐标，检查与预览微调，保存快照、回滚和导出。刷新后从会话下拉框重新打开。

**Preflight and R0 → R1 / 单稿与修订对比**

1. Choose a single submission or two revisions. Enter local folder or manifest paths and optional PDF directories, or load the synthetic demo. / 选择单稿或两版对比，填入本机目录或清单路径和可选 PDF 目录，也可直接载入合成示例。
2. Check your journal, panels, source tools, plan tiers and credits. A dash in Modified means unknown. Check each extracted entry against the original. Assign each record to all covered panels. / 核对期刊、面板、工具、档位和署名。“已修改”横线表示未知。按原件确认提取项，为每份凭证勾选全部覆盖面板。
3. Run, expand evidence in the embedded report and copy the bilingual draft. Download each manifest to its **original base directory** so relative paths resolve. Back up existing files first. Edits live in the tab until downloaded. Changing modes or reloading discards them. / 运行后展开报告证据并复制双语草稿。先备份旧清单，将下载的清单放回各自的原目录，以保持相对路径有效。编辑暂存在页面中，切换模式或刷新会清空，请先下载。

Use on a trusted machine with trusted manifests. The HTTP API can read local files with the process's permissions. It checks the exact loopback Host and supplied Origin, but other local programs can still call it. Preflight and diff tabs return reports in memory. The UI demo uses a temporary folder in the working directory until normal shutdown.

仅在可信机器上加载可信清单。接口检查本机 Host 和传入的 Origin，但本机其他进程仍可调用并按当前进程权限读文件。预检与对比页的报告在内存中返回。网页示例在工作目录生成临时文件，正常关闭后清理。

## Single submission and extraction / 单稿与自动提取

```sh
PYTHONPATH=src python3 -m fig_audit init --dir R0 --licenses proofs --out R0/manifest.json
PYTHONPATH=src python3 -m fig_audit preflight --input R0 --out-dir preflight_out
```

Omit `--licenses` if there are no PDFs. `preflight` accepts a directory or manifest and writes `preflight.json`, `report.html` and `attribution_draft.md`. The JSON separates technical review, inspection errors, missing sources and license review. `no_flags` means no implemented rule fired. The 300 DPI prompt is a heuristic. Confirm the actual print size and journal requirements.

没有凭证可省略 `--licenses`。单稿支持目录或清单，输出 JSON、离线报告和中英署名稿。技术提示、读取错误、来源缺失和许可复核分开统计。`no_flags` 仅表示未命中现有规则。300 DPI 是参考提示，需结合成图尺寸和期刊要求。

- SVG scans propose named outer groups as panels. They may be layers or decorations. A group's own metadata takes priority over document hints. Check creator, title, source, rights, exact CC URL and vendor hints. `provenance: extracted_from_svg_metadata` records the origin. `needs_human_confirmation` stays true until reviewed. Conflicting recognized versions require manual selection.
  SVG 扫描将命名外层组作为候选面板，可能包含装饰层。组内元数据优先。检查作者、标题、来源、权利、精确 CC 版本及平台提示。提取标记保留来源，确认前须人工核对。多个版本冲突时留空。
- PDF scanning reads simple text operators in plain and FlateDecode streams, with limits of 16 MiB input, 128 streams, 2 MiB per decoded stream, 4 MiB combined and 100× expansion. No OCR, encrypted content, custom font mapping or full PDF parser. Missing values stay blank with TODOs. `creation_date` is separate from `issued_date`. A filename-based `record_id` identifies a row even when the actual `license_id` is unknown. Review `extraction_status`, hash, fields and coverage separately. No automatic PDF-to-panel assignment.
  PDF 只尝试普通及 FlateDecode 文本流，输入限 16 MiB、128 个流，单流解码限 2 MiB，合计 4 MiB，压缩比限 100 倍。不做 OCR、解密或自定义字体映射。缺失字段留空并给出待办。创建日期不代替签发日期，文件名记录键不代替协议编号。逐项核对状态、指纹和字段，手工关联覆盖面板。
- Relative SVG image paths inside the SVG directory are checked for file existence. Absolute paths, parent escapes and remote links are flagged without loading their content. / 检查 SVG 所在目录内相对图片路径的存在性。绝对路径、越出目录的路径和远端链接仅提示，不读取目标内容。

## Your revisions / 使用自己的图件

Keep corresponding relative file paths in two independent folders. Generate starter files once, complete both manifests, then audit. / 两版分别存放，尽量保持相同的相对路径。首次生成空白清单，补齐两版信息后执行比对。

```sh
PYTHONPATH=src python3 -m fig_audit init --dir R0 --out R0/manifest.json
PYTHONPATH=src python3 -m fig_audit init --dir R1 --out R1/manifest.json
# Fill in the two manifests here / 在此补齐两版清单
PYTHONPATH=src python3 -m fig_audit audit --v1 R0 --v2 R1/manifest.json --out-dir review
```

- `init` recursively scans regular PNG/SVG/PPTX files. It skips symbolic links, creates one row per file or named outer SVG group and refuses to overwrite a manifest. It invents no assets or rights. / 递归扫描，每文件或 SVG 命名外层组一行，跳过符号链接，不覆盖旧清单，不猜测许可。
- A directory input uses its `manifest.json` if present. Without one, the scanner uses relative filenames plus optional group selectors as IDs. A supplied manifest is authoritative. Unlisted files are outside the audit. / 输入目录时优先用其中的清单，无清单则按相对文件名生成 ID。提供清单时仅核对列出的文件。
- `audit.json` holds declared inputs, independent findings, both sets of fingerprints, actual record hashes and dated rules. `report.html` is self-contained with expandable evidence. `attribution_draft.md` contains English and Chinese credits. Resolve TODOs and check actual platform citation wording. / JSON 保留证据，离线网页可展开详情，Markdown 提供中英署名草稿。使用前逐项完成待办，核对平台实际引用格式。
- A successful run means reports were written. Review flags, warnings, empty results and inspection errors separately. Repeated audits replace the three named outputs. Check filenames, attribution and record URLs for sensitive information before sharing. / 命令成功只表示已写报告，仍需查看提示、警告、空结果和解析错误。重复审计会覆盖三份输出，分享前检查文件名、署名及凭证网址的隐私。

## Manifest v1 / 清单结构

Paths resolve from the JSON file's parent. Use trusted local manifests and an output folder separate from source documents. / 路径以清单所在目录为基准。仅使用可信本地清单，输出目录与原始资料分开。

```json
{
  "schema_version": 1,
  "manuscript": {"target_journal": "Example Journal", "revision_label": "R1"},
  "panels": [
    {
      "panel_id": "F1-A", "figure_id": "Fig. 1", "file_path": "plate.svg",
      "format": "svg", "svg_group": "A", "source_tool": "Inkscape", "plan_tier": "Academic",
      "assets": [
        {"name": "Cell", "source": "BioRender", "license": "BioRender publication",
         "author": "Example Lab", "url": "https://example.invalid/cell", "modified": true},
        {"name": "Lung", "source": "Bioicons / Servier", "license": "CC BY 3.0",
         "author": "Example Author", "url": "https://example.invalid/lung", "modified": false}
      ]
    },
    {
      "panel_id": "F2-B", "figure_id": "Fig. 2", "file_path": "response.pptx",
      "format": "pptx", "source_tool": "PowerPoint", "plan_tier": "Academic",
      "assets": [
        {"name": "Cell", "source": "BioRender", "license": "BioRender publication",
         "author": "Example Lab", "url": "https://example.invalid/cell", "modified": false}
      ]
    }
  ],
  "license_records": [
    {"record_id": "BR-01", "file_path": "proof.pdf", "sha256": "",
     "covers_panels": ["F1-A", "F2-B"], "license_type": "BioRender publication",
     "issued_date": "2026-12-01", "source_url": "https://example.invalid/publication"}
  ]
}
```

- Unique `panel_id` across the manuscript. A figure can have many panels, a panel many assets and records, and a record many panels across figures. Copy an SVG row per panel and set `svg_group` to the exact group ID or Inkscape label. Without a selector, an exact panel ID match is used, otherwise a single row represents the whole SVG. / 面板 ID 须全稿唯一。支持一图多面板、一面板多素材或多证、多图共证。共用 SVG 时逐面板复制行并指定组 ID 或图层标签。未指定则先查同名面板 ID，单行无匹配时按整张 SVG 比对。
- A path, selector or format change requires human pairing even with the same ID. No fuzzy matching. With different IDs both sides remain visible. / 路径、选择器或格式变化须人工配对，绝不模糊匹配。不同 ID 的两端均保留。
- Use `modified` true/false, or null if unknown. Optional `notice` holds full notice text. Use panel-level `"ai_generated": true` for a declaration. Explicit AI labels in tool/source/license fields also prompt review. / 修改状态可填布尔值或 null，完整声明可放在素材的 `notice`。面板可主动申报 AI，工具、来源和许可中明确标注 AI 也会提示复核。
- Set the tier **at export**. Name the platform in `license_type` for mixed-platform panels. Supply the actual local record. Empty SHA-256 means compute only, otherwise provide 64 hex digits for verification. A record ID or date change alone cannot prove renewal. Same-day reissues, unreadable records, mismatches, missing links and unchanged hashes need review. Actual coverage, terms and link destinations remain manual. / 填导出时档位。混用平台时在许可类型中写明平台。提供本地文件，哈希留空则仅计算，填入 64 位十六进制可再校验。同日重签、凭证不可读、指纹不符、缺链接或改图后指纹不变均需核查。编号和日期本身不能证明更新，实际覆盖、条款及链接内容需人工确认。

## Reading the evidence / 证据边界

`change` captures the primary structural result. `flags` carries additional findings. `statuses` combines them without duplicates. / 主差异、附加提示及去重后的全部状态分别记录。

| Code | Meaning / 含义 |
|---|---|
| `unchanged` | Same inspected bytes or selected XML group / 所查字节或指定组未变 |
| `metadata_only` | Metadata, packaging or normalization differences only within this comparison / 所查范围仅见元数据、封装或规范化差异 |
| `layout_or_crop_changed` | Picture offset, extent or crop changed / 位置、尺寸或裁切变化 |
| `media_replaced` | PPTX media bytes or PNG/SVG content digest changed. Re-encoding can trigger it. / 媒体字节或图像内容摘要变化，重新编码也可能触发 |
| `source_missing` | Missing or dropped provenance, credits or coverage / 出处、署名或凭证覆盖缺失 |
| `license_review_required` | Check terms, revision records or journal compatibility / 复核条款、版本及期刊兼容性 |
| `unmatched_needs_human` | Unpaired, failed inspection or unclassified changes / 未配对、解析失败或尚不能分类 |

PNG checks IHDR, CRC and metric pHYs without decoding pixels. SVG compares sorted attributes and namespace-expanded XML. External images are never fetched. Text/path counts are hints. Shared style, nested transforms, referenced definitions, font substitution and linked content can change appearance independently of a group hash. PPTX is experimental, one deck per panel, matching ordinary embedded pictures by slide part and document order. Geometry is raw DrawingML in EMUs and crop units of 0.001%. Core title refers to document properties. Visible text, grouping, reorder, effects, external pictures and complex templates need manual inspection. No pixel rendering or commercial-file validation.

PNG 核对尺寸、CRC 和有物理单位的分辨率，不解码像素。SVG 按命名空间和排序后的属性计算摘要，不加载外链。文字与路径计数仅作提示。共享样式、嵌套变换、引用定义、字体替换和外链内容均可能改变视觉效果。PPTX 暂按一面板一文件、幻灯片部件和图片顺序核对常规嵌入图片。位置和尺寸使用 EMU，裁切单位为 0.001%。标题指文档属性。可见文字、组合、顺序、特效、外链和复杂模板须人工核查。未渲染像素或验证商业模板。

Limits include UTF-8 XML up to 12 MiB, no DTD/entities, file size and cumulative ZIP expansion up to 128 MiB, 2,048 archive entries, 48 MiB per member, bounded compression ratios and no archive extraction. Unsupported files can require manual review. These checks are not a security sandbox. / XML 限 UTF-8 和 12 MiB，拒绝 DTD 与实体声明。单文件及 ZIP 解压总量上限 128 MiB，最多 2,048 项、单项 48 MiB，限制压缩比，不解压落盘。超限须人工检查。请使用可信资料。

## Policy and positioning / 政策与定位

Snapshot **2026-12-27** in [policy.py](src/fig_audit/policy.py) and the report, based on supplied research notes. Links are references for manual checking, not live verification. Keep exact item licenses, especially CC BY 3.0 vs 4.0. Check BioRender export rights, external edits and regenerated OA links, individual NIH BioArt, Servier and SciDraw items, ShareAlike compatibility, MIT/BSD full notices, regional BioGDP terms and Figdraw citation rules. Elsevier's graphical-abstract prompt applies to its own policy. Unknown terms stay unresolved.

[规则表](src/fig_audit/policy.py)和报告使用 **2026-12-27** 本地研究材料快照。链接供人工回查，本次未联网核实。保留每项原许可，尤其不得将 CC BY 3.0 自动升级为 4.0。核对 BioRender 导出权、外部改图与新版 OA 链接、各图库逐项协议、相同方式共享、MIT/BSD 完整声明、BioGDP 地区协议与 Figdraw 引用规范。Elsevier 图形摘要提示只针对该出版方。未知条件须另查。

[FigSmith](https://github.com/jameshyojaelee/FigSmith) and [DrawPlotia](https://github.com/GPTchatly/DrawPlotia) cover adjacent assembly and attribution workflows. [FigureLint](https://github.com/coocoomaomao/FigureLint) covers publication checks and [ReproFig](https://github.com/Jay2owe/ReproFig) embeds provenance. This preview asks what changed **between two assembled revisions** and which declared records need attention. No exclusivity or parity claim.

FigSmith 和 DrawPlotia 涉及组图与署名，FigureLint 涉及投稿预检，ReproFig 涉及来源嵌入。本预览专注跨工具组图后的两版差异与关联凭证复核。未做竞品实测，不主张独家能力。

## MCP stdio / 本地调用

[Client configuration and smoke test / 客户端配置与验证](docs/MCP_SETUP.md) · [Agent workflow / 智能体工作流](skills/biofig-studio/SKILL.md)

Studio tools / 绘图工具 — `studio_catalog`, `studio_create_session`, `studio_edit_scene`, `studio_lint_scene`, `studio_history` and `studio_export_bundle`. The three audit tools remain available.

```sh
PYTHONPATH=src python3 -m fig_audit.mcp_server
```

One JSON-RPC 2.0 object per line. Start with `initialize`, then `notifications/initialized` and `tools/list`. Use trusted clients only. The server reads local paths and writes requested files with the process's permissions. No listener or authentication. / 每行一个请求，仅接入可信本地客户端。服务使用进程权限读写指定路径，不监听网络端口，不提供鉴权。

```json
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"lab","version":"1"}}}
{"jsonrpc":"2.0","method":"notifications/initialized"}
{"jsonrpc":"2.0","id":2,"method":"tools/list"}
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"init_manifest","arguments":{"dir":"R0","out":"R0/manifest.json","licenses":"proofs"}}}
{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"audit_revision","arguments":{"v1":"demo_out/fixtures/R0","v2":"demo_out/fixtures/R1","out_dir":"review"}}}
{"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"preflight_submission","arguments":{"input":"demo_out/fixtures/R0","out_dir":"preflight_out"}}}
```

## License / 许可

[MIT](LICENSE) covers the software. Third-party artwork and publication licenses retain their own terms. See [Contributing](CONTRIBUTING.md).
软件采用 MIT 许可。第三方图件和发表凭证另按原条款处理。详见[贡献说明](CONTRIBUTING.md)。
