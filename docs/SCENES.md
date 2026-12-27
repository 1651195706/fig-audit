# Stage 1 · Editable SVG scenes / 可编辑场景

From the project root, use Python 3.9 or newer. The renderer writes UTF-8 text, never launches a GUI and uses no network, font files or third-party packages.

在项目根目录用 Python 3.9 或更高版本运行。渲染器仅生成 UTF-8 文本，无需界面、联网、字体文件或第三方包。

```sh
PYTHONPATH=src python3 -m fig_audit components --list
PYTHONPATH=src python3 -m fig_audit compose --scene examples/showcase_pathway.json --out examples/showcase_pathway.svg --manifest examples/showcase_manifest.json
PYTHONPATH=src python3 -m fig_audit preflight --input examples/showcase_manifest.json --out-dir preflight_out
```

[Editable example](../examples/showcase_pathway.svg) · [Source JSON](../examples/showcase_pathway.json) · [Audit manifest](../examples/showcase_manifest.json)

The illustration is a conceptual example with independent pathways and arbitrary sizes. Connections are drawing instructions. Validate scientific interpretation and final typography separately.

示例画的是独立的概念路径，尺寸不按比例。连线仅表示绘图指令，科学含义与最终排版需另行复核。

## Minimal scene / 最小场景

```json
{
  "canvas": {"width": 550, "height": 240, "theme": "biopastel", "unit": "px", "title": "Interaction"},
  "nodes": [
    {"id": "target", "component": "enzyme", "x": 40, "y": 64, "label": "Enzyme"},
    {"id": "drug", "component": "small_molecule", "x": 405, "y": 48, "label": "Ligand"},
    {"id": "ion", "component": "label_box", "x": 200, "y": 142,
     "label": "Ca^{2+}\nH_{2}O", "style_overrides": {"font_size": 19}}
  ],
  "edges": [
    {"id": "bind", "from_node": "drug:left", "to_node": "target:active_site", "style": "binding", "label": "Binding"}
  ]
}
```

- Canvas properties may also be top-level. Choose `px`, `mm`, `cm`, `in` or `pt`. Canvas numbers also define the SVG viewBox. The optional background accepts #RRGGBB or `transparent`. Themes are `biopastel`, `nature_crisp`, `cell_contrast` and `print_gray`.
- Default paint order is `background`, `compartments`, `molecules`, `connectors`, `annotations`. Override with an ordered list of layer IDs. Nodes precede edges within the same layer. IDs are unique across the document. The prefix `fa-` is reserved.
- Node coordinates are the upper left of the unrotated frame. Rotation is clockwise in degrees about its center. Ordinary captions sit upright below the rotated frame. Badges and label boxes rotate with their text. Omit width and height for automatic label sizing. Use real line breaks, `_{...}`, `^{...}` and optional `sublabel`.
- `style_overrides` accepts theme roles in #RRGGBB, `font_size`, `stroke_width` for default outlines in local units, `fill` for gradient surfaces and `stroke` for outlines. Label boxes also accept `radius` in scene units. Membrane `curvature` ranges from −65 to 65 in percent of frame height. Width drives lipid repetition.
- Ports in the catalog use a 0–100 local grid. Explicit anchors rotate with the node. Omitted ports minimize Euclidean distance among the four side midpoints. Named custom anchors and center are explicit only. Styles include `activation`, `inhibition`, `translocation`, `binding` and `catalysis`. A signed `curve` offsets the quadratic control point along the local normal in scene units. The pill sits at t = 0.5. Choose bends manually to route around obstacles.
- SVG documents may contain up to 400 scene nodes, 800 edges and 32 layers, subject to the existing XML size, depth and element limits.

画布可放在顶层或 canvas 内。图层按数组顺序绘制。节点的 x、y 是旋转前的左上角，围绕中心顺时针旋转。普通标题保持水平，徽标和文本框随节点旋转。上下标使用花括号。省略端口时只在四边中点间选最近组合，自定义端口从目录查阅。曲率参数控制膜弯曲，连线的 curve 控制二次曲线控制点偏移。需要人工指定绕行，当前不做全局避障。

## Python API and structural geometry / 结构几何

```python
import json
from pathlib import Path
from fig_audit.scene import SceneSpec, NodeSpec, EdgeSpec
from fig_audit.composer import render_scene_svg, compose_scene

path = Path("examples/showcase_pathway.json")
scene = SceneSpec.from_dict(json.loads(path.read_text(encoding="utf-8")))
svg = render_scene_svg(scene, base_dir=path.parent)
before = scene.route(scene.edges[0])
scene.nodes[5].x += 8
svg, ledger = compose_scene(scene, base_dir=path.parent)
after = scene.route(scene.edges[0])
boxes = scene.bounding_boxes()
```

`nodes`, `labels` and `edge_labels` map IDs to x/y/width/height in canvas coordinates. Bounds are analytic axis-aligned enclosures of rotated design frames, text layout rectangles and edge pills. The layout uses explicit span advances and line heights. Ink, stroke bleed, font substitution, marker extents and actual text outlines can differ. These are inputs for later linting. A new render reevaluates ports and labels from current node positions.

边界框是节点设计框、文本排版矩形和连线标签底框的轴对齐包围框。文本设定了字宽与行高。未测量实际字体墨迹、描边外扩、箭头外扩和编辑器字体替换。移动后重新渲染即可更新端口与标签。

## External SVG and provenance / 外部 SVG 与来源

Use `{"id":"art","component":"external_svg","file_path":"art.svg","x":30,"y":20}`. Paths are relative to the scene file or Python base directory. Use only artwork you are entitled to use. Supply a flat `provenance` object with name, author, source, url, license and modified to fill gaps. Embedded values take priority. External records retain SHA-256 and require human review. A blank license stays unknown.

Imports admit basic paths, shapes, groups, text and local gradients. The importer rebuilds allowed elements, scopes IDs and rejects DTDs, entities, scripts, event handlers, images, external paint, arbitrary CSS, use references and unsupported effects. Expand complex sources into plain paths first. No SVG is loaded from a URL.

Each built-in instance has its own source row in the ledger. Internal artwork uses the [CC0 dedication](../ARTWORK.md). The [MIT license](../LICENSE) covers code. Each scene is one audit panel. A JSON ledger under SVG metadata supports directory scanning without mistaking layers for panels. It is editable information, not signed evidence. The manifest stores paths relative to its own directory. Keep the source JSON for revisions. Re-importing edited SVG cannot reconstruct the graph.

外部素材路径相对场景文件或 Python 指定的根目录。只导入有权使用的作品。可用 provenance 补缺，原文件内已有字段优先。仅支持安全的基础矢量子集，外部文件保留指纹并提示人工核对。内置图形逐节点留存来源。一个场景对应一个审计面板，图内台账可编辑，不能用作签名凭证。请保存原始 JSON 以供修订，手改后的 SVG 无法自动还原场景图。
