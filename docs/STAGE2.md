# Offline assets, templates and plates / 本地素材、模板与拼版

Use the source tree from the project root. Run `export PYTHONPATH=src` before the examples. Python 3.9+ is sufficient. No online registry, fonts, browser or third-party modules are required.

在项目根目录设置 `export PYTHONPATH=src` 后运行示例。只需要 Python 3.9 及以上版本。无须安装依赖、下载素材或启动浏览器。

## Local CC0 packs / 本地开放素材包

```sh
python3 -m fig_audit assets list
python3 -m fig_audit assets search cell
python3 -m fig_audit assets import-bioicons-cc0 --index local/icons.json --icons-root local/icons --out-pack-dir packs/lab
python3 -m fig_audit assets register-cc0 --pack packs/lab/cc0_pack.json
python3 -m fig_audit assets search lab
```

Import consumes a local JSON array or an object containing `icons` or `assets`. For a custom local directory, supply the same minimal index. The optional path is relative to the icons root.

导入本地数组或含 icons、assets 数组的对象。自建目录也可提供相同结构的索引。可选路径相对图标根目录。

```json
[
  {"id":"cell_01","name":"Sample cell","path":"cells/sample.svg","author":"Example Lab","license":"cc-0","category":"Cells"}
]
```

Only `cc-0`, `CC0-1.0` and `Public Domain` are accepted in index entries, case-insensitively. The first two are stored as `CC0-1.0`. A local declaration is evidence supplied by the user. Confirm ownership and other applicable rights independently. An unlicensed file is never admitted based on its folder name. The index lookup handles case and one or more dots before svg. Ambiguous files, conflicting embedded license signals, invalid paths, unsafe SVG, unsupported features and duplicate IDs produce per-entry rejections. Inspect the JSON summary even on exit code 0. Tests use synthetic directory layouts. No live Bioicons library was downloaded or validated.

索引仅接受以上三种写法，不区分大小写。许可依据来自本地声明，仍需自行核实权属及其他权利。目录名不能代替许可。大小写和扩展名前多余的点可自动匹配，冲突、多解、无效路径及不安全内容按条拒绝。即使命令成功也请核对 JSON 中的拒绝统计。测试使用合成目录，未下载或验证完整 Bioicons 库。

The CLI importer registers the pack automatically. Use register-cc0 separately for an existing locked pack. Import creates sanitized SVG copies and `cc0_pack.json` in the destination. The lock records original and cleaned SHA-256 values. Pack IDs derive from the output directory name. Registration stores local paths in the current project's ignored `.fig-audit-packs.json`. Keep those paths and locks trusted. The Python importer registers its result in memory. Use `register_cc0(pack_dir, project_dir)` for persistence. A hash mismatch blocks rendering.

CLI 导入会自动注册，已有锁文件的包可单独注册。输出目录名生成包名。清理后的图形与双指纹锁文件写入目标目录，本地注册表不纳入版本管理。Python 导入默认在进程内生效。再次使用时核对文件指纹，锁文件本身也需可信。

```json
{"cc0_only":true,"nodes":[{"id":"cell","component":"cc0:lab/cell_01","x":20,"y":40}]}
```

The catalog is always restricted. Set `cc0_only` on a scene or plate to extend the restriction to direct inputs. Mixed plates allow properly attributed non-CC0 inputs, retain review prompts and preserve exact license versions. An original local chart without a declared license still needs review. Neither a checksum nor a clean preflight proves publication rights.

目录始终受限。场景和拼版设置 cc0_only 后也限制直接输入。混合模式保留各素材原许可版本及人工复核提示。原始图表无许可声明时，仍需核实。指纹和预检结果不能证明发表权。

## Templates / 模板

```sh
python3 -m fig_audit template list
python3 -m fig_audit template render drug_mechanism_pathway --params '{"drug_name":"Compound X","receptor":"RTK","inhibitor":true,"bilingual":true}' --theme nature_crisp --out pathway.svg --manifest pathway.json
```

| Name | Diagram / 示意图 |
|---|---|
| drug_mechanism_pathway | Ligand or inhibitor, GPCR or RTK, cascade, nucleus / 受体通路 |
| lnp_mrna_delivery | Particle, uptake, release, translation, expression / 核酸递送 |
| adc_mechanism | Antibody conjugate, tumor receptor, uptake, lysosome, payload / 抗体偶联药物 |
| animal_dosing_timeline | Conceptual study timeline with optional compact layout / 研究时间线 |
| wetlab_assay_workflow | Plate, treatment, incubation, readout, illustrative trace / 检测流程 |

Pass inline JSON or a JSON file to `--params`. The Python builder `build_template(name, params, theme)` returns a mutable `SceneSpec`. Customize title, theme, drug_name, target_name and steps. Steps replace labels from the first fixed slot onward. Supply up to four labels for the receptor diagram or five elsewhere. A bilingual label can be `{"en":"Drug","zh":"药物"}` or `"Drug|药物"`. Set language to en, zh or bilingual. Longer labels wrap and shrink within the frame. Oversized values fail explicitly. The templates are conceptual. They provide no dosing parameters, measured data or validated mechanisms.

可传入 JSON 文本或路径。steps 从第一格开始替换文字，受体模板最多四格，其他模板五格。支持中英文字典或竖线分隔的双语文字，按框宽换行和缩放。无法容纳会报错。模板只作概念示意，不提供给药参数、实测数据或机制验证。

## Journal plate / 期刊拼版

```sh
python3 -m fig_audit plate --spec examples/publication_plate.json --out examples/publication_plate.svg --manifest examples/publication_plate_manifest.json --html examples/publication_plate.html
python3 -m fig_audit preflight --input examples/publication_plate_manifest.json --out-dir plate_review
```

See [the reproducible spec](../examples/publication_plate.json). Indices are zero-based. Each panel uses row, col, row_span and col_span. Order in the panels array determines the letter. The supplied column presets set width only. They are design inputs, without live journal-policy verification. Print units use 96 SVG units per inch and 25.4 mm per inch. Set height_mm for print height. Gap and margin are in SVG units. Slide dimensions are fixed.

[示例规格](../examples/publication_plate.json)使用从 0 开始的行列索引，字母按数组顺序排列。栏宽来自指定参数，未联网核对投稿规则。印刷高度可设置 height_mm，间隔及边距按 SVG 用户单位计算。幻灯片尺寸固定。

| Preset | Width |
|---|---|
| nature_single / nature_double | 89 / 183 mm |
| cell_single / cell_double | 85 / 174 mm |
| science_double | 184 mm |
| slide_16_9 | 1280 × 720 px |

- `source_type: template` uses template and params. `scene` uses an inline scene or scene JSON path. `svg` and `png` use file_path. Paths resolve beside the plate spec. External paths in a scene JSON resolve beside that scene.
- Supply panel provenance, source_tool and plan_tier as applicable. Use license_records at plate or panel level. Use explicit covers_panels on shared plate records. Identical panel records with the same ID merge their coverage. Paths to records are rebased beside the output manifest. Keep that manifest for review. Raw SVG cannot recover all linked record details.
- PNGs are embedded as data URIs. Source pixels and pHYs metadata are recorded independently from print DPI, computed from the fitted size. Supply a calibrated scale_bar such as `{"length_px":50,"label":"20 μm","dark":true}` only when the source calibration is known. The program cannot infer physical sample sizes. PNG embedding allows up to 8 MiB per image, subject to the overall 12 MiB SVG limit.
- External SVG uses an allowlisted subset. The composer prefixes IDs and rewrites local gradient, clip path and marker references. Convert unsupported effects to basic shapes. The HTML preview embeds the actual plate with a restrictive content policy. It needs no connection.
- With no explicit manifest path, manifest.json is written beside the SVG. The bilingual attribution_draft.md is always written beside the manifest. Choose a dedicated output folder to avoid overwriting generated reports.
- The example uses a byte-identical copy of the local curve-diff IC50 chart. D spans both columns. Its unverified author, URL and license stay blank. Its data are independent of the illustrative diagrams. It is outside the [built-in CC0 dedication](../ARTWORK.md). Review before any redistribution.

模板可传参数，场景可内联或指定文件，SVG 与 PNG 使用 file_path。凭证可放在总表或各面板内，合并相同编号的共享覆盖。请保留导出的清单。PNG 内嵌并分别记录像素、原始 DPI 和印刷有效 DPI。比例尺须有原始标定依据。外部 SVG 仅接受受支持的安全子集。预览 HTML 离线可读。未指定清单时在 SVG 旁生成 manifest.json，双语署名稿和清单放在一起。示例 D 面板是本地 curve-diff 图表的逐字节副本，数据与前三个概念图相互独立，不属于内置 CC0 图库，分发前请确认作者、链接和许可。
