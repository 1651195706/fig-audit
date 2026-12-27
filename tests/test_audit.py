"""All inputs are built inside fresh project-local test directories."""
import json
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET
import zipfile

from fig_audit import cli, demo, inspectors, manifest, mcp_server, policy
from fig_audit.citation import draft
from fig_audit.diff import audit
from fig_audit.render import render


class Scratch(unittest.TestCase):
    def setUp(self):
        self.folder = Path(".test-fig-audit-" + str(id(self))).resolve()
        self.folder.mkdir()
        self.addCleanup(self.cleanup)

    def cleanup(self):
        for path in sorted(self.folder.rglob("*"), reverse=True):
            if path.is_dir():
                path.rmdir()
            else:
                path.unlink()
        self.folder.rmdir()

    def pair(self, name="cells.png"):
        self.a, self.b = self.folder / "R0", self.folder / "R1"
        for root in (self.a, self.b):
            root.mkdir()
            (root / name).write_bytes(demo.png())
        self.data = manifest.scan(self.a)
        panel = self.data["panels"][0]
        panel.update(source_tool="Inkscape", assets=[demo.asset("Cell", "Bioicons", "CC BY 3.0")])
        self.panel = panel
        self.save(self.a)

    def save(self, folder):
        (folder / "manifest.json").write_text(manifest.dump(self.data), encoding="utf-8")

    def result(self):
        self.save(self.b)
        return audit(self.a, self.b)["panels"][0]


class InspectorTests(Scratch):
    def test_png_dimensions_dpi_and_crc(self):
        path = self.folder / "x.png"
        path.write_bytes(demo.png())
        info = inspectors.inspect_png(path)
        self.assertEqual((info["width"], info["height"]), (320, 180))
        self.assertEqual(info["dpi"], [299.9994, 299.9994])
        self.assertEqual(info["sha256"], inspectors.file_hash(path))
        path.write_bytes(demo.png(dpi=False))
        self.assertIsNone(inspectors.inspect_png(path)["dpi"])
        path.write_bytes(demo.png()[:-1])
        with self.assertRaises(ValueError):
            inspectors.inspect_png(path)

    def test_svg_normalized_group_and_links(self):
        path = self.folder / "x.svg"
        path.write_text(demo.svg(), encoding="utf-8")
        before = inspectors.inspect_svg(path)
        path.write_text(demo.svg().replace('id="A" inkscape:label="Baseline"',
                                           'inkscape:label="Baseline" id="A"').replace("><", ">\n<"), encoding="utf-8")
        after = inspectors.inspect_svg(path)
        self.assertNotEqual(before["sha256"], after["sha256"])
        self.assertEqual(before["groups"], after["groups"])
        self.assertEqual(after["viewBox"], "0 0 500 200")
        self.assertEqual(after["text_count"], 2)
        self.assertEqual(after["path_count"], 1)
        self.assertIn("external", after["warnings"][0])
        path.write_text(demo.svg().replace("reference.png", "data:image/png;base64,AA=="), encoding="utf-8")
        self.assertEqual(inspectors.inspect_svg(path)["images"], ["embedded"])

    def test_reject_xxe_and_alternate_encoding(self):
        evil = '<!DOCTYPE svg [<!ENTITY x SYSTEM "file:///never">]><svg>&x;</svg>'
        path = self.folder / "x.svg"
        for encoding in ("utf-8", "utf-16", "utf-32"):
            path.write_bytes(evil.encode(encoding))
            with self.assertRaises(ValueError):
                inspectors.inspect_svg(path)
        path = self.folder / "x.pptx"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("ppt/slides/slide1.xml", evil)
        with self.assertRaisesRegex(ValueError, "DTD"):
            inspectors.inspect_pptx(path)

    def test_zip_traversal_and_ratio_guards(self):
        path = self.folder / "x.pptx"
        for name in ("../x", "/tmp/x", "ppt/media/../../bad", "C:\\bad"):
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr(name, "x")
            with self.assertRaisesRegex(ValueError, "ZIP path"):
                inspectors.inspect_pptx(path)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("ppt/media/big", b"x" * 1100000)
        with self.assertRaisesRegex(ValueError, "ZIP size"):
            inspectors.inspect_pptx(path)

    def test_missing_input_is_not_unchanged(self):
        self.pair()
        (self.b / "cells.png").unlink()
        p = self.result()
        self.assertEqual(p["change"], "unmatched_needs_human")
        self.assertIn("error", p["evidence"]["v2"])

    def test_png_metadata_and_media(self):
        self.pair()
        (self.b / "cells.png").write_bytes(demo.png(dpi=False))
        self.assertEqual(self.result()["change"], "metadata_only")
        (self.b / "cells.png").write_bytes(demo.png(True))
        self.assertEqual(self.result()["change"], "media_replaced")


class RevisionTests(Scratch):
    @classmethod
    def setUpClass(cls):
        folder = Path(".test-fig-pair-" + str(id(cls))).resolve()
        folder.mkdir()
        scratch = Scratch()
        scratch.folder = folder
        cls.addClassCleanup(scratch.cleanup)
        a, b = demo.fixtures(folder)
        cls.report = audit(a / "manifest.json", b)
        cls.rows = {p["panel_id"]: p for p in cls.report["panels"]}

    def check_ppt(self, pid, change, same_media, same_geometry, same_core=True):
        p = self.rows[pid]
        self.assertEqual(p["change"], change)
        a, b = p["evidence"].values()
        self.assertNotEqual(a["sha256"], b["sha256"])
        self.assertEqual(a["core_sha256"] == b["core_sha256"], same_core)
        pa, pb = a["pictures"][0], b["pictures"][0]
        self.assertIsNotNone(pa["media_sha256"])
        self.assertEqual(pa["media_sha256"] == pb["media_sha256"], same_media)
        self.assertEqual(pa["geometry"] == pb["geometry"], same_geometry)
        return pb["geometry"]

    def test_move(self):
        geo = self.check_ppt("2A", "layout_or_crop_changed", True, False)
        self.assertEqual(geo["off"]["x"], "1440000")
        self.assertEqual(geo["ext"]["cx"], "5760000")

    def test_crop(self):
        geo = self.check_ppt("2B", "layout_or_crop_changed", True, False)
        self.assertEqual(geo["srcRect"]["l"], "12000")

    def test_replace(self):
        self.check_ppt("2C", "media_replaced", False, True)
        self.assertTrue(any("stale" in f["reason"] for f in self.rows["2C"]["findings"]))

    def test_title(self):
        self.check_ppt("2D", "metadata_only", True, True, False)
        self.assertFalse(any("stale" in f["reason"] for f in self.rows["2D"]["findings"]))

    def test_svg_local_change_and_link_scope(self):
        self.assertEqual(self.rows["1B"]["change"], "unchanged")
        self.assertFalse(self.rows["1B"]["warnings"])
        self.assertEqual(self.rows["1C"]["change"], "media_replaced")
        self.assertIn("external", self.rows["1C"]["warnings"][0])

    def test_shared_coverage(self):
        self.assertEqual(len(self.report["license_records"]["v2"]), 1)
        for pid in ("1A", "2A", "2B", "2C", "2D"):
            self.assertEqual(self.rows[pid]["records"]["v2"], ["BR-example"])
            self.assertNotIn("source_missing", self.rows[pid]["flags"])

    def test_rename_and_dropped_source(self):
        self.assertEqual(self.rows["S1"]["change"], "unmatched_needs_human")
        self.assertIn("source_missing", self.rows["S2"]["flags"])

    def test_cc_versions_and_sharealike(self):
        text = draft(self.report)
        self.assertIn("CC BY 3.0 (https://creativecommons.org/licenses/by/3.0/", text)
        self.assertIn("CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/", text)
        self.assertIn("图注", text)
        self.assertIn("[TODO: verify", text)
        self.assertTrue(any("ShareAlike" in f["reason"] for f in self.rows["1C"]["findings"]))


class PolicyTests(Scratch):
    def setUp(self):
        super().setUp()
        self.pair()

    def platform(self):
        self.panel.update(source_tool="BioRender", plan_tier="Academic",
                          assets=[demo.asset("Cell", "BioRender", "BioRender publication")])
        for root in (self.a, self.b):
            (root / "proof.pdf").write_bytes(b"%PDF-1.4\n% PLACEHOLDER\n%%EOF\n")
        self.record = dict(record_id="shared", file_path="proof.pdf", covers_panels=["cells.png"],
                           sha256=inspectors.file_hash(self.a / "proof.pdf"), issued_date="2026-10-01",
                           license_type="BioRender", source_url="https://example.invalid/proof")
        self.data["license_records"] = [self.record]
        self.save(self.a)

    def test_stale_even_after_record_rename_and_date_change(self):
        self.platform()
        self.assertFalse(self.result()["flags"])
        (self.b / "cells.png").write_bytes(demo.png(True))
        self.record.update(record_id="new", issued_date="2026-11-01")
        self.assertIn("license_review_required", self.result()["flags"])
        (self.b / "proof.pdf").write_bytes(b"%PDF-1.4\n% SECOND PLACEHOLDER\n%%EOF\n")
        self.record["sha256"] = inspectors.file_hash(self.b / "proof.pdf")
        self.assertIn("link unchanged", str(self.result()["findings"]))
        self.record["source_url"] += "-new"
        self.assertFalse(self.result()["flags"])
        self.record["issued_date"] = "2026-10-01"
        self.assertIn("license_review_required", self.result()["flags"])

    def test_missing_and_mismatched_proof(self):
        self.platform()
        self.record["sha256"] = "0" * 64
        self.assertIn("mismatch", str(self.result()["findings"]))
        self.data["license_records"] = []
        self.assertIn("source_missing", self.result()["flags"])

    def test_undergrad_and_trial(self):
        self.platform()
        for tier in ("Undergraduate", "Free Trial", "undergrad", "trial"):
            self.panel["plan_tier"] = tier
            self.assertIn("license_review_required", self.result()["flags"])

    def test_journal_transfer_alone(self):
        self.data["manuscript"]["target_journal"] = "New Journal"
        result = self.result()
        self.assertEqual(result["change"], "unchanged")
        self.assertEqual(result["flags"], ["license_review_required"])

    def test_explicit_ai_declaration(self):
        self.panel["ai_generated"] = True
        self.assertIn("Elsevier", str(self.result()["findings"]))
        self.assertIn("verify AI disclosure", draft(audit(self.a, self.b)))
        self.panel["ai_generated"] = False
        self.assertFalse(self.result()["flags"])

    def test_unknown_source_and_mit_notice(self):
        self.panel["assets"][0].update(source="Unknown", license="CC0")
        self.assertIn("source_missing", self.result()["flags"])
        self.panel["assets"][0].update(source="Example Lab", license="MIT")
        self.assertIn("source_missing", self.result()["flags"])
        self.assertIn("verify full copyright", draft(audit(self.a, self.b)))
        self.panel["assets"][0]["notice"] = "Copyright Example. Full example terms."
        self.assertNotIn("source_missing", self.result()["flags"])
        self.assertIn("Full example terms.", draft(audit(self.a, self.b)))

    def test_cc0_and_nih_are_item_specific(self):
        self.panel["assets"][0].update(license="CC0")
        self.save(self.a)
        self.assertFalse(self.result()["flags"])
        self.panel["assets"][0].update(source="NIH BioArt", license="Public Domain")
        self.assertIn("NIH BioArt", str(self.result()["findings"]))

    def test_nonstandard_and_declared_ai(self):
        for source, license_name, reason in (("BioGDP", "BioGDP", "region"), ("Figdraw", "Figdraw", "extraction"),
                                             ("AI-generated", "Original", "Elsevier"), ("Other", "Unknown", "terms"),
                                             ("Lab", "BSD-2-Clause", "copyright"), ("Lab", "MIT", "copyright")):
            self.panel["assets"] = [demo.asset("Cell", source, license_name)]
            result = self.result()
            self.assertIn("license_review_required", result["flags"])
            self.assertIn(reason, str(result["findings"]))

    def test_no_credit_invention_or_automatic_upgrade(self):
        self.panel["assets"][0].update(author="", url="", modified=None)
        self.assertIn("source_missing", self.result()["flags"])
        text = draft(audit(self.a, self.b))
        self.assertIn("[TODO: verify author]", text)
        self.assertIn("CC BY 3.0", text)
        self.assertNotIn("CC BY 4.0", text)
        self.assertEqual(policy.license_key("cc-by-3.0"), "CC BY 3.0")

    def test_escape_report(self):
        self.panel["source_tool"] = "</textarea><script>alert(1)</script>"
        self.save(self.b)
        report = audit(self.a, self.b)
        output = render(report, draft(report))
        self.assertNotIn("<script>", output)
        self.assertIn("&lt;script&gt;", output)
        self.assertIn("2026-12-27", output)
        self.assertIn("viewport", output)

    def test_duplicate_id_rejected(self):
        self.data["panels"].append(self.panel)
        with self.assertRaisesRegex(ValueError, "Duplicate panel"):
            self.result()


class InterfaceTests(Scratch):
    def invoke(self, *args):
        original = sys.stdout
        try:
            with (self.folder / "stdout").open("w", encoding="utf-8") as stream:
                sys.stdout = stream
                self.assertEqual(cli.main([str(a) for a in args]), 0)
        finally:
            sys.stdout = original
        return json.loads((self.folder / "stdout").read_text(encoding="utf-8"))

    def outputs(self, folder):
        result = json.loads((folder / "audit.json").read_text(encoding="utf-8"))
        self.assertTrue(result["panels"])
        self.assertIn("</html>", (folder / "report.html").read_text(encoding="utf-8"))
        self.assertIn("Acknowledgements", (folder / "attribution_draft.md").read_text(encoding="utf-8"))
        return result

    def test_cli_init_and_audit(self):
        source = self.folder / "figures"
        source.mkdir()
        (source / "a.PNG").write_bytes(demo.png())
        out = self.folder / "manifests" / "one.json"
        self.assertEqual(self.invoke("init", "--dir", source, "--out", out)["panels"], 1)
        data, root = manifest.load(out)
        self.assertEqual(data["panels"][0]["assets"], [])
        self.assertFalse(data["license_records"])
        self.assertTrue((root / data["panels"][0]["file_path"]).is_file())
        with self.assertRaises(FileExistsError):
            manifest.init_manifest(source, out)
        self.invoke("audit", "--v1", out, "--v2", out, "--out-dir", self.folder)
        self.assertEqual(self.outputs(self.folder)["summary"]["source_missing"], 1)

    def test_unpaired_directory_scan(self):
        self.pair()
        for root in (self.a, self.b):
            path = root / "manifest.json"
            if path.exists():
                path.unlink()
        (self.b / "cells.png").rename(self.b / "cells2.png")
        result = audit(self.a, self.b)
        self.assertEqual(result["summary"]["unmatched_needs_human"], 2)

    def test_cli_demo(self):
        self.invoke("demo", "--out-dir", self.folder)
        result = self.outputs(self.folder)
        self.assertTrue(result["journal_changed"])
        self.assertTrue(all(result["summary"].values()))

    def test_offline_html_integrity(self):
        self.invoke("demo", "--out-dir", self.folder)
        html = (self.folder / "report.html").read_text(encoding="utf-8")
        md = (self.folder / "attribution_draft.md").read_text(encoding="utf-8")
        # Normalize HTML void elements and the boolean attribute for a
        # structural cross-check using the standard-library XML parser.
        markup = html.split("\n", 1)[1].replace(" readonly ", ' readonly="readonly" ')
        markup = markup.replace("<br>", "<br/>")
        for tag in html.split("<meta ")[1:]:
            spec = tag.split(">", 1)[0]
            markup = markup.replace("<meta " + spec + ">", "<meta " + spec + "/>")
        root = ET.fromstring(markup)
        self.assertEqual(root.find(".//textarea").text, md)
        self.assertEqual(len(root.findall(".//tbody/tr")), 9)
        self.assertFalse(root.findall(".//*[@src]"))
        self.assertFalse(root.findall(".//script"))
        self.assertIn("Synthetic example", html)
        for rule in policy.RULES.values():
            self.assertEqual(rule["as_of"], "2026-12-27")
            for url in rule["urls"]:
                self.assertIn(url, html)

    def test_mcp_stdio(self):
        self.pair()
        out = str(self.b / "manifest.json")
        requests = [("initialize", {"protocolVersion": "2025-06-18"}), ("tools/list", {}),
                    ("tools/call", {"name": "init_manifest", "arguments": {"dir": str(self.b), "out": out}}),
                    ("tools/call", {"name": "audit_revision", "arguments": {
                        "v1": str(self.a), "v2": out, "out_dir": str(self.folder)}}), ("unknown", {})]
        lines = [json.dumps(dict(jsonrpc="2.0", method=method, id=i, params=params)) + "\n"
                 for i, (method, params) in enumerate(requests)]
        lines.insert(1, '{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
        lines.append("not json\n")
        transcript = self.folder / "transcript"
        with transcript.open("w", encoding="utf-8") as sink:
            mcp_server.serve(lines, sink)
        replies = [json.loads(s) for s in transcript.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([r["id"] for r in replies], [0, 1, 2, 3, 4, None])
        self.assertEqual(replies[0]["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual([t["name"] for t in replies[1]["result"]["tools"][:3]], ["init_manifest", "audit_revision", "preflight_submission"])
        for reply in replies[2:4]:
            self.assertFalse(reply["result"]["isError"])
        self.assertEqual(replies[4]["error"]["code"], -32601)
        self.assertEqual(replies[5]["error"]["code"], -32700)
        self.outputs(self.folder)
