import hashlib
from http.client import HTTPConnection
import io
import json
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch
import zlib

from fig_audit import cli, demo, inspectors, manifest, mcp_server, ui
from fig_audit.diff import preflight

SVG = """<svg xmlns="http://www.w3.org/2000/svg"
 xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
 xmlns:dc="http://purl.org/dc/elements/1.1/"
 xmlns:cc="http://creativecommons.org/ns#"
 xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" viewBox="0 0 320 120">
 <metadata><rdf:RDF><cc:Work>
 <dc:creator><cc:Agent><dc:title>Example Lab</dc:title></cc:Agent></dc:creator>
 <dc:title>Heart</dc:title><dc:source>https://bioicons.example.invalid/Servier</dc:source>
 <dc:rights>Servier</dc:rights>
 <cc:license rdf:resource="https://creativecommons.org/licenses/by/3.0/"/>
 </cc:Work></rdf:RDF></metadata>
 <g id="A" inkscape:label="Heart"><path d="M0 0"/></g>
 <g id="B"><image href="missing.png"/></g></svg>"""

TEXT = (b"BT (License ID: BR-123) Tj (Figure Title: Response chart) Tj "
        b"[(Issued ) 20 (Date: December 15, 2026)] TJ (BioRender.com/abc-123) Tj ET")


def pdf(data=TEXT, compression=b""):
    if compression == b"FlateDecode":
        data = zlib.compress(data)
    header = b" /Filter /" + compression if compression else b""
    return (b"%PDF-1.4\n1 0 obj\n<< /Length " + str(len(data)).encode() + header +
            b" >>\nstream\n" + data + b"\nendstream\nendobj\n%%EOF\n")


class Local(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / "fig"
        self.root.mkdir()
        self.proofs = self.base / "licenses"
        self.proofs.mkdir()
        self.svg = self.root / "plate.svg"
        self.svg.write_text(SVG, encoding="utf-8")
        self.pdf = self.proofs / "shared.PDF"
        self.pdf.write_bytes(pdf(compression=b"FlateDecode"))


class MetadataTests(Local):
    def test_svg_exact_versions_and_creator(self):
        for uri, name in (("licenses/by/3.0", "CC BY 3.0"), ("licenses/by/4.0", "CC BY 4.0"),
                          ("licenses/by-sa/3.0", "CC BY-SA 3.0"), ("licenses/by-sa/4.0", "CC BY-SA 4.0"),
                          ("publicdomain/zero/1.0", "CC0"), ("licenses/by-nc/4.0", "")):
            self.svg.write_text(SVG.replace("licenses/by/3.0", uri), encoding="utf-8")
            info = inspectors.inspect_svg(self.svg)
            a = info["metadata"]["assets"][0]
            self.assertEqual(a["license"], name)
            self.assertEqual(a["author"], "Example Lab")
            self.assertEqual(a["name"], "Heart")
            self.assertEqual(a["source"], "Bioicons / Servier")
            self.assertTrue(a["needs_human_confirmation"])
            self.assertEqual(a["provenance"], "extracted_from_svg_metadata")
            self.assertEqual(info["source_tool"], "Inkscape")

    def test_group_metadata_and_ambiguous_license(self):
        local = '<metadata><dc:title>Neuron</dc:title><dc:source>NIH BioArt</dc:source></metadata>'
        svg = SVG.replace('<g id="B">', '<g id="B">' + local).replace(
            "Servier</dc:rights>", "https://creativecommons.org/licenses/by/4.0/</dc:rights>")
        self.svg.write_text(svg)
        a, b = manifest.scan(self.root)["panels"]
        self.assertEqual(a["assets"][0]["license"], "")
        self.assertEqual(b["assets"][0]["source"], "NIH BioArt")
        self.assertEqual(b["assets"][0]["name"], "Neuron")

    def test_init_and_shared_assignment(self):
        out = self.root / "manifest.json"
        with patch("sys.stdout", io.StringIO()):
            self.assertEqual(cli.main(["init", "--dir", str(self.root), "--licenses", str(self.proofs),
                                       "--out", str(out)]), 0)
        obj, base = manifest.load(out)
        self.assertEqual([p["svg_group"] for p in obj["panels"]], ["A", "B"])
        r = obj["license_records"][0]
        self.assertEqual(r["covers_panels"], [])
        self.assertEqual(r["license_id"], "BR-123")
        self.assertEqual(r["issued_date"], "2026-12-15")
        self.assertEqual((base / r["file_path"]).resolve(), self.pdf)
        self.assertEqual(preflight(out)["unassigned_records"], ["shared.PDF"])
        r["covers_panels"] = [p["panel_id"] for p in obj["panels"]]
        self.assertTrue(all(p["records"] == ["shared.PDF"] for p in preflight((obj, base))["panels"]))

    def test_pdf_plain_and_flate(self):
        for comp in (b"", b"FlateDecode"):
            data = pdf(compression=comp)
            self.pdf.write_bytes(data)
            r = inspectors.inspect_license_pdf(self.pdf)
            self.assertEqual(r["extraction_status"], "extracted")
            self.assertEqual(r["figure_title"], "Response chart")
            self.assertEqual(r["source_url"], "BioRender.com/abc-123")
            self.assertEqual(r["sha256"], hashlib.sha256(data).hexdigest())
            self.assertTrue(r["needs_human_confirmation"])

    def test_pdf_unsupported_image_and_ratio(self):
        for data, issue in ((pdf(compression=b"LZWDecode"), "unsupported_filter"),
                            (pdf(b"image bytes"), "no_readable_text"),
                            (pdf(b" " * 500000 + TEXT, b"FlateDecode"), "stream_limit"),
                            (pdf().replace(b"/Length", b"/Subtype /Image /Length"), "no_readable_text")):
            self.pdf.write_bytes(data)
            record = inspectors.inspect_license_pdf(self.pdf)
            self.assertIn(issue, record["extraction_issues"])
            self.assertEqual(record["extraction_status"], "unreadable")
            self.assertFalse(record["license_id"])
            self.assertIn("[TODO: verify issued_date]", record["todos"])

    def test_pdf_blank_fields_cannot_consume_next_label(self):
        self.pdf.write_bytes(pdf(b"BT (License ID:) Tj (Figure Title: Response) Tj (Issued:) Tj ET"))
        r = inspectors.inspect_license_pdf(self.pdf)
        self.assertEqual(r["license_id"], "")
        self.assertEqual(r["figure_title"], "Response")
        self.assertEqual(r["issued_date"], "")

    def test_pdf_creation_is_not_issue_date(self):
        self.pdf.write_bytes(pdf(b"BT (Agreement ID: A-123) Tj ET").replace(
            b"/Length", b"/CreationDate (D:20261022120000) /Length"))
        record = inspectors.inspect_license_pdf(self.pdf)
        self.assertEqual(record["creation_date"], "2026-10-22")
        self.assertEqual(record["issued_date"], "")
        self.assertEqual(record["extraction_status"], "partial")

    def test_preflight_technical_and_citation(self):
        (self.root / "cell.png").write_bytes(demo.png(dpi=False))
        demo.pptx(self.root / "a.pptx", "crop")
        data = preflight(self.root)
        self.assertNotIn("journal_changed", data)
        rows = {p["panel_id"]: p for p in data["panels"]}
        self.assertIn("DPI", str(rows["cell.png"]["findings"]))
        self.assertIn("broken", str(rows["plate.svg#B"]["findings"]))
        self.assertNotIn("broken", str(rows["plate.svg#A"]["findings"]))
        self.assertEqual(rows["a.pptx"]["evidence"]["pictures"][0]["geometry"]["srcRect"]["l"], "12000")
        (self.root / "missing.png").write_bytes(demo.png())
        self.assertNotIn("broken", str(preflight(self.root)["panels"]))
        files = cli.artifacts(data)
        self.assertIn("CC BY 3.0", files["attribution_draft.md"])
        self.assertIn("verify extracted", files["attribution_draft.md"])
        self.assertIn("投稿预检", files["report.html"])
        self.assertNotIn("Revision diff", files["report.html"])

    def test_shared_broken_link_and_per_group_text(self):
        self.svg.write_text(SVG.replace('<g id="A"', '<image href="shared.png"/><g id="A"')
                            .replace('<g id="B">', '<g id="B"><text>Cell</text>'))
        first, second = preflight(self.root)["panels"]
        self.assertIn("broken external", str(first["findings"]))
        self.assertEqual(first["evidence"]["text_count"], 0)
        self.assertEqual(second["evidence"]["text_count"], 1)

    def test_mit_author_alone_is_incomplete(self):
        data = manifest.scan(self.root)
        a = data["panels"][0]["assets"][0]
        a.update(license="MIT", notice=a["author"])
        result = preflight((data, self.root))
        self.assertIn("Full notice missing", str(result["panels"][0]["findings"]))
        self.assertIn("verify full copyright", cli.artifacts(result)["attribution_draft.md"])

    def test_preflight_policy_checks(self):
        data = manifest.scan(self.root)
        p = data["panels"][0]
        p.update(source_tool="BioRender", plan_tier="Undergraduate", ai_generated=True)
        p["assets"].extend([demo.asset("Drug", "SciDraw", "CC BY-SA 3.0"),
                            demo.asset("Cell", "Lab", "MIT"), demo.asset("T", "BioGDP", "BioGDP"),
                            demo.asset("Test", "Figdraw", "Figdraw")])
        row = preflight((data, self.root))["panels"][0]
        reasons = str(row["findings"])
        for text in ("Elsevier", "ShareAlike", "Full notice", "export tier", "No publication record",
                     "region", "extraction"):
            self.assertIn(text, reasons)

    def test_preflight_cli_and_mcp(self):
        with patch("sys.stdout", io.StringIO()):
            self.assertEqual(cli.main(["preflight", "--input", str(self.root), "--out-dir", str(self.base)]), 0)
        self.assertEqual(json.loads((self.base / "preflight.json").read_text())["mode"], "preflight")
        params = {"name": "preflight_submission", "arguments": {"input": str(self.root), "out_dir": str(self.base)}}
        sink = io.StringIO()
        mcp_server.serve([json.dumps(dict(jsonrpc="2.0", method="tools/call", params=params, id=1))], sink)
        self.assertFalse(json.loads(sink.getvalue())["result"]["isError"])


class HTTPTests(Local):
    def setUp(self):
        super().setUp()
        self.server = ui.create_server(0)
        self.address = self.server.server_address
        self.assertEqual(self.address[0], "127.0.0.1")
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.02,))
        self.thread.start()
        self.addCleanup(self.stop)

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(3)
        self.assertFalse(self.thread.is_alive())
        with socket.socket() as probe:
            probe.settimeout(1)
            self.assertNotEqual(probe.connect_ex(self.address), 0)

    def request(self, path, data=None, code=200, **headers):
        conn = HTTPConnection(*self.address, timeout=8)
        try:
            body = None if data is None else json.dumps(data)
            conn.request("POST" if body else "GET", path, body, {"Content-Type": "application/json", **headers})
            reply = conn.getresponse()
            content = reply.read().decode()
            self.assertEqual(reply.status, code, content[:200])
            return content if reply.getheader("Content-Type").startswith("text/html") else json.loads(content)
        finally:
            conn.close()

    def test_page_and_security(self):
        html = self.request("/")
        for token in ("Preflight", "Run diff", "manifest.json", "Copy draft", "Human confirmed"):
            self.assertIn(token, html)
        self.assertNotIn("https://", html)
        self.request("/", code=403, Host="attack.invalid")
        self.request("/api/demo", {}, code=403, Origin="https://attack.invalid")
        self.request("/api/demo", {}, code=403, Origin="null")
        self.request("/api/init", {}, code=400)
        self.request("/api/preflight", {"input": 0}, code=400)
        self.request("/api/audit", {}, code=400)
        self.request("/not-found", {}, code=404)
        self.request("/api/demo", {}, code=415, **{"Content-Type": "text/plain"})

    def test_init_edit_preflight_roundtrip(self):
        entry = self.request("/api/init", {"dir": str(self.root), "licenses": str(self.proofs)})
        m = entry["manifest"]
        m["manuscript"]["target_journal"] = "Local Journal"
        m["license_records"][0]["covers_panels"] = [p["panel_id"] for p in m["panels"]]
        m["panels"][0]["assets"][0]["author"] = "Researcher"
        out = self.request("/api/preflight", {"input": entry}, Origin="http://127.0.0.1:%s" % self.address[1])
        files = out["files"]
        self.assertIn("Researcher", files["attribution_draft.md"])
        self.assertIn("Local Journal", files["report.html"])
        self.assertFalse(json.loads(files["preflight.json"])["unassigned_records"])
        self.assertFalse((self.root / "report.html").exists())

    def test_demo_revision_and_single(self):
        both = self.request("/api/demo", {})
        m = both["v1"]["manifest"]
        self.assertEqual(m["license_records"][0]["extraction_status"], "extracted")
        self.assertTrue(m["panels"][2]["assets"][0]["needs_human_confirmation"])
        report = self.request("/api/audit", both)
        self.assertEqual(report["summary"]["layout_or_crop_changed"], 2)
        self.assertIn("stale", report["files"]["report.html"])
        self.assertIn("srcRect", report["files"]["audit.json"])
        self.assertIn("preflight.json", self.request("/api/preflight", {"input": both["v1"]})["files"])

    def test_no_default_auto_open(self):
        with patch("fig_audit.ui.run") as start:
            cli.main(["ui"])
            start.assert_called_once_with(8766, False)
        with patch("fig_audit.ui.run") as start:
            cli.main(["ui", "--port", "0"])
            start.assert_called_once_with(0, False)
