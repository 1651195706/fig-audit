"""GitHub Pages regression checks, offline and without a DOM dependency."""
import base64
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

from fig_audit.templates import TEMPLATES
from fig_audit.themes import THEMES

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
                raise AssertionError("Non-embedded resource " + a[attr])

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

    def test_mobile_self_contained_html(self):
        self.assertTrue((DOCS / ".nojekyll").is_file())
        self.assertLess(len(self.page.encode()), 300000)
        page = Page()
        page.feed(self.page)
        page.close()
        self.assertEqual(page.doctype, "doctype html")
        self.assertEqual(page.stack, [])
        self.assertIn("width=device-width", page.meta["viewport"])
        self.assertIn("connect-src 'none'", page.meta["Content-Security-Policy"])
        self.assertEqual(page.tabs, ["studio", "gallery", "preflight"])
        self.assertTrue(set(page.tabs) <= page.ids)
        self.assertNotIn("../", self.page)
        self.assertNotRegex(self.page.lower(), r"unpkg|jsdelivr|cdnjs|fonts\.google|fonts\.gstatic|@import|fetch\(|xmlhttprequest")
        self.assertFalse(set(re.findall(r"\$\('([\w-]+)'\)", self.page)) - page.ids)

    def test_template_catalog_and_local_actions(self):
        catalog = re.search(r"const templates=(.*?),themes=(.*?),extras=(.*?);", self.page)
        templates, themes, extras = map(json.loads, catalog.groups())
        self.assertEqual(templates, json.loads(json.dumps(TEMPLATES)))
        self.assertEqual(themes, THEMES)
        self.assertEqual(len(set(extras)), 15)
        shapes = json.loads(re.search(r"const shapes=(.*);", self.page)[1])
        for key in extras + [icon for _, _, icons in templates.values() for icon in icons]:
            self.assertTrue(len(ET.fromstring("<g>" + shapes[key][2] + "</g>")))
        for token in ("FileReader", "crypto.subtle.digest", "SHA-256", "CC BY 3.0", "CC BY 4.0",
                      "CC BY-SA", "BioRender", "navigator.clipboard.writeText", "No AI detection",
                      "artwork(false)", "function lint()", "snapshots.push"):
            self.assertIn(token, self.page)

    def test_embedded_gallery_matches_python_files(self):
        for stem in ("publication_plate", "showcase_pathway"):
            with self.subTest(stem=stem):
                payload = re.search('const ' + stem + '="([^"]+)";', self.page)[1]
                svg = unpack(payload)
                self.assertEqual(svg, (ROOT / "examples" / (stem + ".svg")).read_bytes())
                root = ET.fromstring(svg)
                if stem == "publication_plate":
                    self.assertEqual(root.get("width"), "183mm")
                for element in root.iter():
                    for key, value in element.attrib.items():
                        if key.endswith("href"):
                            self.assertTrue(value.startswith(("#", "data:")))
