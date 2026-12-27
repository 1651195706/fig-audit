# Studio icon sources · 图标来源

Browser probe on 2026-12-28 (Asia/Shanghai). The Studio loads the selected SVG
on demand and embeds the sanitized vector geometry in saved projects. The
two library sources have separate search scopes.

| Source | Evidence | Included |
| --- | --- | ---: |
| Bioicons | Existing pinned index at `30f1dd71314bf99d22668318769e5f91834660ee`. Licenses vary per asset. | 2,804 |
| PhyloPic | Build 564, explicit [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). 13 of 16 candidates passed Chrome fetch, wildcard CORS, sanitization and image decoding. | 13 |
| NIH BioArt | [Human Infant](https://bioart.niaid.nih.gov/bioart/985), SVG file IDs [2474659](https://bioart.niaid.nih.gov/api/bioarts/985/files/2474659) and [2474664](https://bioart.niaid.nih.gov/api/bioarts/985/files/2474664). Both returned HTTP 200 without an Access-Control-Allow-Origin header. | 0 |
| SciDraw | The first 32 [results with a CC0 query](https://scidraw.io/api/v1/drawings/?license=cc0) all reported cc-by. One [mouse SVG](https://scidraw.io/files/mouse_fRZ60gP.svg) returned 200 without an Access-Control-Allow-Origin header. | 0 |

For PhyloPic, the artwork UUID in each [catalog URL](phylopic-index.json)
identifies the corresponding record at
`https://api.phylopic.org/images/{uuid}?build=564`. Check the license link,
attribution and vector file on each record. Three candidates (one mouse
and two nematodes) passed a command-line GET with an Origin header but
failed browser CORS and were excluded.

Run `node scripts/verify_canvas.mjs preview.png` from the checkout to recheck
every included PhyloPic SVG with a fresh Chrome profile. Results describe
these URLs at the time of testing. Availability and response headers can change.

在图标库的来源菜单中切换 Bioicons 和 PhyloPic。新增的 13 个图标均有逐条 CC0
许可记录，并通过浏览器跨域加载和解码测试。其余候选未收录。上述抽检只适用于
所测地址，不能据此推断整个网站的授权或跨域配置。
