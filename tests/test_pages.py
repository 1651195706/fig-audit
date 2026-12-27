"""GitHub Pages regression checks, offline and without a DOM dependency."""
import base64
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

from collections import Counter
import hashlib
import runpy

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


class Page(HTMLParser):
    """Require explicit nesting for this page, including all non-void tags."""
    def __init__(self):
        super().__init__()
        self.stack = []
        self.ids = set()
        self.meta = {}
        self.tabs = []
        self.doctype = ""

    def handle_decl(self, decl):
        self.doctype = decl.lower()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if len(attrs) != len(a):
            raise AssertionError("Repeated attribute on " + tag)
        if tag not in "meta link input hr img br".split():
            self.stack.append(tag)
        if tag == "meta":
            self.meta[a.get("name", a.get("http-equiv"))] = a.get("content")
        if "id" in a:
            if a["id"] in self.ids:
                raise AssertionError("Duplicate ID " + a["id"])
            self.ids.add(a["id"])
        if "data-tab" in a:
            self.tabs.append(a["data-tab"])
        for attr in ("src", "href", "action", "srcset", "poster"):
            if attr in a and not a[attr].startswith(("data:", "#")):
                if not re.fullmatch(r"[\w.-]+", a[attr]) or not (DOCS/a[attr]).is_file():
                    raise AssertionError("Missing local resource " + a[attr])

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop() != tag:
            raise AssertionError("Mismatched tag " + tag)


def unpack(encoded):
    data = iter(base64.b64decode(encoded, validate=True))
    output = bytearray()
    for code in data:
        if code < 128:
            for _ in range(code + 1):
                output.append(next(data))
        else:
            distance = next(data)*256 + next(data)
            if not 1 <= distance <= len(output):
                raise AssertionError("Bad gallery backreference")
            for _ in range(code - 124):
                output.append(output[-distance])
    return bytes(output)


# Public site and gallery originals live in the checkout, outside the PyPI archive.
@unittest.skipIf((ROOT / "PKG-INFO").exists() and not (DOCS / "index.html").exists(),
                 "Pages assets are excluded from the source distribution")
class PagesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = (DOCS / "index.html").read_text(encoding="utf-8")

        cls.review = (DOCS / "review.html").read_text()
        cls.catalog = json.loads((DOCS / "bioicons-index.json").read_bytes())

    def test_embedded_gallery_matches_python_files(self):
        for stem in ("publication_plate", "showcase_pathway"):
            with self.subTest(stem=stem):
                payload = re.search('const ' + stem + '="([^"]+)";', self.review)[1]
                svg = unpack(payload)
                self.assertEqual(svg, (ROOT / "examples" / (stem + ".svg")).read_bytes())
                root = ET.fromstring(svg)
                if stem == "publication_plate":
                    self.assertEqual(root.get("width"), "183mm")
                for element in root.iter():
                    for key, value in element.attrib.items():
                        if key.endswith("href"):
                            self.assertTrue(value.startswith(("#", "data:")))

    def test_studio_and_review_assets(self):
        self.assertTrue((DOCS / ".nojekyll").is_file())
        for text, tabs in [(self.page, ["icons", "templates", "shapes", "layers"]),
                           (self.review, ["gallery", "preflight"])]:
            parser = Page()
            parser.feed(text)
            parser.close()
            self.assertEqual(parser.doctype, "doctype html")
            self.assertEqual(parser.stack, [])
            self.assertIn("width=device-width", parser.meta["viewport"])
            self.assertEqual(parser.tabs, tabs)
            self.assertNotIn("../", text)
            self.assertTrue(set(tabs) <= parser.ids)
        for key in ("crypto.subtle.digest", "FileReader", "navigator.clipboard", "CC BY 3.0", "CC BY 4.0"):
            self.assertIn(key, self.review)
        self.assertNotIn("const shapes=", self.page)
        self.assertNotRegex(self.page, r'id="[xy]"')

    def test_pinned_index_integrity(self):
        # Digest of the exact records checked against the full upstream tree.
        self.assertEqual(hashlib.sha256((DOCS / "bioicons-index.json").read_bytes()).hexdigest(),
                         "075b17395a18a09d739ecab8240803bb14afc5b1af53f8b76c3b7db3bb8680d0")
        self.assertEqual(self.catalog["commit"], "30f1dd71314bf99d22668318769e5f91834660ee")
        items = self.catalog["icons"]
        self.assertEqual(len(items), 2804)
        self.assertEqual([i["id"] for i in items], list(range(1, 2805)))
        self.assertEqual(len({i["path"] for i in items}), 2804)
        self.assertEqual(len({i["category"] for i in items}), 37)
        self.assertEqual(Counter(i["license"] for i in items), {
            "cc-0":465, "cc-by-3.0":1375, "cc-by-4.0":883, "cc-by-sa-3.0":4,
            "cc-by-sa-4.0":35, "bsd":3, "mit":39})
        for item in items:
            self.assertEqual(set(item), {"id","name","category","author","license","path"})
            self.assertTrue(item["path"].startswith(item["license"]+"/"))
            self.assertNotIn("..", item["path"].split("/"))
            self.assertTrue(item["path"].endswith(".svg"))

    def test_index_rebuild_and_failure_modes(self):
        build = runpy.run_path(str(ROOT / "scripts/build_bioicons_index.py"))["build"]
        rows = self.catalog["icons"]
        records = [{k:v for k,v in i.items() if k not in ("id","path")} for i in rows]
        tree = dict(sha=self.catalog["commit"], truncated=False,
                    tree=[dict(type="blob",path="static/icons/"+i["path"]) for i in reversed(rows)])
        self.assertEqual(self.catalog, build(records, tree))
        for suffix in ("ewaoz/Yeast_new.svg", "lung-lobes..svg", "血浆.drawio.svg", "fly_fertlized_egg_3.5h.svg"):
            self.assertTrue(any(i["path"].endswith(suffix) for i in rows))
        for bad in (dict(tree, truncated=True), dict(tree, sha="main"),
                    dict(tree, tree=tree["tree"][1:]), dict(tree, tree=tree["tree"]*2)):
            with self.assertRaises(ValueError):
                build(records, bad)

    def test_search_aliases_have_real_hits(self):
        rows = self.catalog["icons"]
        for key in "细胞 膜 抗体 受体 小鼠 病毒 蛋白 核酸 器官 实验器材 肿瘤 免疫 药".split():
            words = self.catalog["aliases"][key].split()
            self.assertTrue(any(w in (i["name"]+" "+i["category"]).lower()
                                for w in words for i in rows), key)

    def test_canvas_and_export_wiring(self):
        page = Page()
        page.feed(self.page)
        app, canvas, export = [(DOCS / (module + ".js")).read_text()
                               for module in ("app","canvas","export")]
        self.assertIn(self.catalog["commit"], app)
        self.assertLess(app.index("cdn.jsdelivr.net/gh"), app.index("raw.githubusercontent.com"))
        for item in ("IntersectionObserver", "AbortController", "application/x-bioicon",
                     ".biofig.json", "validProject", "cc-by-3.0", "cc-by-4.0"):
            self.assertIn(item, app)
        for item in ("onpointermove", "setPointerCapture", "oncontextmenu", "marquee",
                     "snapMove", "rotate", "bend", "editText", "Nature Single", "A4 Landscape"):
            self.assertIn(item, canvas)
        for item in ("cleanSVG", "inlineArtwork", "XMLSerializer", "fa-ledger", "pHYs", "canvas.toBlob"):
            self.assertIn(item, export)
        self.assertFalse(set(re.findall(r"\$\('([\w-]+)'\)", app+canvas)) - page.ids -
                         {"copy","close","more"})
        self.assertIn("pointer-events", (DOCS/"app.css").read_text())
        self.assertIn("@media(max-width:900px)", (DOCS/"app.css").read_text())

    def test_phylopic_cc0_snapshot_and_csp(self):
        raw = (DOCS / "phylopic-index.json").read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         "90aeb7dbf4f3dbc2caf99fd755aef9839da38cfb14d04965f8469cb1cd3fadc6")
        extra = json.loads(raw)
        self.assertEqual(extra["source"], "PhyloPic")
        self.assertEqual(extra["license_url"], "https://creativecommons.org/publicdomain/zero/1.0/")
        self.assertEqual(len(extra["icons"]), 13)
        self.assertEqual(len({row["url"] for row in extra["icons"]}), 13)
        for row in extra["icons"]:
            self.assertEqual(row["license"], "cc-0")
            self.assertRegex(row["url"], r"^https://images\.phylopic\.org/images/[a-f0-9-]{36}/vector\.svg$")
            self.assertTrue(row["author"] and row["name"] and row["keywords"])
        p = Page()
        p.feed(self.page)
        hosts = p.meta["Content-Security-Policy"].split("connect-src ")[1].split(";")[0].split()
        self.assertEqual(set(hosts), {"'self'", "https://images.phylopic.org",
                                      "https://cdn.jsdelivr.net", "https://raw.githubusercontent.com"})

    def test_brush_contract_and_roundtrip_controls(self):
        brushes = (DOCS / "brushes.js").read_text()
        app = (DOCS / "app.js").read_text()
        canvas = (DOCS / "canvas.js").read_text()
        self.assertEqual(set(re.findall(r"^ (\w+_brush):", brushes, re.M)),
                         {"dna_brush", "bilayer_brush", "rna_brush", "vessel_brush"})
        for prop in ("thickness", "period", "bend"):
            self.assertIn(prop, brushes)
            self.assertIn(prop, app)
            self.assertIn(prop, canvas)
        self.assertIn("brushArt(n)", canvas)
        self.assertIn("...Object.keys(brushes)", app)

    def test_group_and_recolor_project_contract(self):
        app, canvas, export = [(DOCS / (module + ".js")).read_text()
                               for module in ("app", "canvas", "export")]
        for name in ("Original", "Teal", "Cobalt", "Coral", "Violet", "Amber", "Slate"):
            self.assertIn(name, app)
        for command in ("group", "ungroup", "distributeX", "distributeY"):
            self.assertIn("'" + command + "'", canvas)
            self.assertIn("'" + command + "'", app)
        self.assertIn("ids.has(n.id)", app)
        self.assertIn("leaves(n.children)", export)
        self.assertIn("recolor(n.svg,n.tint)", export)
        self.assertIn("stop-color", export)

    def test_canvas_catalogs_match_wheel_data(self):
        from fig_audit.biofig_bridge import data
        for name in ("bioicons-index", "phylopic-index", "templates"):
            self.assertEqual(data()[name], json.loads((DOCS / (name+".json")).read_bytes()),
                             "Refresh Python wheel metadata with scripts/pack_canvas.py")

    def test_native_template_contract(self):
        layouts = json.loads((DOCS / "templates.json").read_bytes())
        self.assertEqual(set(layouts), {"adaptive_immune", "membrane_signaling", "viral_entry",
                                        "in_vivo_study", "tumor_immunity"})
        ids = {row["id"] for row in self.catalog["icons"]}
        for name, layout in layouts.items():
            with self.subTest(name=name):
                kinds = {i["type"] for i in layout["items"]}
                self.assertTrue({"asset", "text", "arrow"} <= kinds)
                self.assertTrue(kinds <= {"asset", "text", "arrow", "bilayer_brush", "rna_brush"})
                for row in layout["items"]:
                    if row["type"] == "asset":
                        self.assertIn(row["icon_id"], ids)
                        self.assertFalse({"url", "svg", "path"} & row.keys())
                if name in ("membrane_signaling", "viral_entry"):
                    self.assertIn("bilayer_brush", kinds)
                if name == "tumor_immunity":
                    self.assertIn("tbar", [i.get("head") for i in layout["items"]])

    def test_draft_controls_and_template_module(self):
        page = Page()
        page.feed(self.page)
        self.assertTrue({"restore", "blank", "mobileFit", "saveState", "templates"} <= page.ids)
        script = (DOCS / "app.js").read_text()
        for s in ("localStorage.setItem", "localStorage.getItem", "pagehide", "visibilitychange",
                  "saveDraft", "resolveIcon", "loadTemplates", "instantiate"):
            self.assertIn(s, script)
        self.assertTrue((DOCS / "templates.js").is_file())
