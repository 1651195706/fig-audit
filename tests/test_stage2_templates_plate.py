"""Self-contained Stage 2 checks. No catalog, chart or network dependencies."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from fig_audit import cc0_catalog as cc, cli, demo
from fig_audit.components import REGISTRY
from fig_audit.composer import compose_scene, render_scene_svg
from fig_audit.diff import preflight
from fig_audit.plate import compose_plate, grid, write_plate
from fig_audit.templates import TEMPLATES, build_template
from fig_audit.themes import THEMES

PLOT = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 90">
<defs><linearGradient id="wash"><stop offset="0" stop-color="#126785"/></linearGradient>
<clipPath id="limit"><rect width="160" height="84"/></clipPath>
<marker id="arrow" markerWidth="5" markerHeight="5" refX="5" refY="2" orient="auto">
<path d="M0 0L5 2L0 4Z"/></marker></defs>
<g id="data" clip-path="url(#limit)"><path d="M1 1L80 30L110 15" stroke="url(#wash)"
 marker-end="url(#arrow)" fill="none"/></g></svg>"""
META = """<metadata xmlns:cc="http://creativecommons.org/ns#"
 xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
 <dc:title>Local chart</dc:title><dc:creator>Example Lab</dc:creator>
 <dc:source>https://example.invalid/chart</dc:source>
 <cc:license rdf:resource="https://creativecommons.org/licenses/by/3.0/"/></metadata>"""
ATTRIBUTED = PLOT.replace("<defs>",META+"<defs>")


class Scratch(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.patch = patch.dict(cc.ACTIVE,{},clear=True)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.original=Path.cwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir,self.original)

    def call(self,*args):
        with patch("sys.stdout",io.StringIO()) as buf:
            self.assertEqual(cli.main(list(args)),0)
            return json.loads(buf.getvalue())


class CatalogTests(Scratch):
    def setUp(self):
        super().setUp()
        self.folder = self.root/"icons"/"cc-0"/"Animals"/"ewaoz"
        self.folder.mkdir(parents=True)
        (self.folder/"worm..svg").write_text(PLOT)
        self.good=dict(name="worm",author="EwaOz",license="cc-0",path="cc-0/Animals/EwaOz/worm.svg")

    def load(self,rows):
        Path("index.json").write_text(json.dumps(rows))
        return cc.import_bioicons_cc0_index("index.json","icons","lab")

    def test_strict_filter_and_case_and_dot_resolution(self):
        for name in ("cell","axon"):
            (self.folder/(name+".svg")).write_text(PLOT)
        rejects=["cc-by-3.0","cc-by-4.0","cc-by-sa-3.0","cc-by-sa-4.0","cc-by-nc-4.0",
                 "MIT","BSD","Unknown","Commercial","CC0 with restrictions",None,""]
        rows=[self.good,dict(name="cell",license="Public Domain"),dict(name="axon",license="CC0-1.0")]
        out=self.load(rows+[dict(name="x",license=s) for s in rejects])
        self.assertEqual(out["accepted"],3)
        self.assertEqual(out["rejected"],len(rejects))
        self.assertEqual(out["reasons"],{"license_not_allowed":len(rejects)})
        lock=json.loads(Path(out["lockfile"]).read_text())
        self.assertEqual(lock["assets"][0]["source_file"],"cc-0/Animals/ewaoz/worm..svg")
        self.assertEqual({r["license"] for r in lock["assets"]},{"CC0-1.0","Public Domain"})
        for asset in lock["assets"]:
            raw=(Path("lab")/asset["file_path"]).read_bytes()
            ET.fromstring(raw)
            self.assertEqual(asset["sha256"],hashlib.sha256(raw).hexdigest())

    def test_reject_xxe_active_content_and_conflicting_terms(self):
        payloads=['<!DOCTYPE svg [<!ENTITY e SYSTEM "file:///never">]><svg>&e;</svg>',
                  '<svg><script>alert(1)</script></svg>','<svg onload="bad()"/>',
                  '<svg><image href="https://example.invalid/x"/></svg>',ATTRIBUTED,
                  ATTRIBUTED.replace("by/3.0","by-nc/4.0")]
        rows=[]
        for i,data in enumerate(payloads):
            key=f"bad{i}"
            (self.folder/(key+".svg")).write_text(data)
            rows.append(dict(name=key,license="cc-0"))
        rows.append(dict(self.good,path="../unsafe.svg"))
        result=self.load(rows)
        self.assertEqual(result["accepted"],0)
        self.assertEqual(result["rejected"],7)
        self.assertEqual(result["reasons"]["conflicting_metadata"],2)
        self.assertFalse(list(Path("lab").glob("*.svg")))

    def test_cli_import_persistent_catalog_and_scene(self):
        Path("index.json").write_text(json.dumps({"icons":[self.good]}))
        self.call("assets","import-bioicons-cc0","--index","index.json","--icons-root","icons","--out","lab")
        cc.ACTIVE.clear()
        self.assertEqual(self.call("assets","list")["count"],37)
        self.assertEqual(self.call("assets","search","EwaOz")["count"],1)
        self.call("assets","register-cc0","--pack","lab/cc0_pack.json")
        svg,ledger=compose_scene(dict(cc0_only=True,nodes=[dict(id="test",component="cc0:lab/worm")]))
        self.assertTrue(ET.fromstring(svg).findall(".//{*}clipPath"))
        self.assertEqual(ledger["assets"][0]["license"],"CC0-1.0")
        self.assertFalse(ledger["assets"][0]["original"])

    def test_tamper_and_relicense_block(self):
        out=self.load([self.good])
        path=Path("lab")/out["assets"][0]["file_path"]
        path.write_text(PLOT+" ")
        with self.assertRaisesRegex(ValueError,"checksum_mismatch"):
            render_scene_svg(dict(nodes=[dict(id="n",component="cc0:lab/worm")]))
        lock=Path(out["lockfile"])
        obj=json.loads(lock.read_text())
        obj["assets"][0]["license"]="MIT"
        lock.write_text(json.dumps(obj))
        with self.assertRaisesRegex(ValueError,"license_not_allowed"):
            cc.register_cc0(lock)

    def test_declared_cc0_cannot_override_nc_in_svg(self):
        Path("nc.svg").write_text(ATTRIBUTED.replace("by/3.0","by-nc/3.0"))
        with self.assertRaisesRegex(ValueError,"conflicting_metadata"):
            compose_plate(dict(cc0_only=True,panels=[dict(source_type="svg",path="nc.svg",
                                   provenance={"license":"CC0-1.0"})]))

    def test_restricted_scene_and_plate(self):
        Path("chart.svg").write_text(ATTRIBUTED)
        with self.assertRaisesRegex(ValueError,"license_not_allowed"):
            render_scene_svg(dict(cc0_only=True,nodes=[
                dict(id="n",component="external_svg",file_path="chart.svg",provenance={"license":"CC0-1.0"})]))
        with self.assertRaisesRegex(ValueError,"license_not_allowed"):
            compose_plate(dict(cc0_only=True,panels=[dict(source_type="svg",path="chart.svg")]))


class TemplateTests(Scratch):
    def test_36_original_components(self):
        self.assertEqual(len(REGISTRY),36)
        for kind in REGISTRY:
            art,meta=compose_scene(dict(cc0_only=True,nodes=[dict(id="unit",component=kind)]))
            self.assertEqual(meta["assets"][0]["license"],"CC0-1.0")
            self.assertTrue(meta["assets"][0]["original"])
            group=ET.fromstring(art).find(".//{*}g[@id='unit']")
            self.assertTrue(group.findall(".//{*}path")+group.findall(".//{*}ellipse")+group.findall(".//{*}rect"))
            if kind=="adc_conjugate":
                for part in ("payload","linker"):
                    self.assertEqual(len(group.findall(".//*[@data-part='"+part+"']")),4)

    def test_all_themes_defaults_and_custom_no_clipping(self):
        self.assertEqual(len(TEMPLATES),5)
        for name in TEMPLATES:
            for theme in THEMES:
                for options in ({},{"title":"Signal transport|跨膜转运","drug_name":"Long test drug name",
                        "target_name":{"en":"Receptor variant 12","zh":"受体亚型"},"bilingual":True},
                        {"steps":["First","Second","第三步"],"language":"zh","receptor":"rtk"}):
                    with self.subTest(name=name,theme=theme,options=options):
                        s=build_template(name,options,theme)
                        svg,meta=compose_scene(s)
                        self.assertEqual(meta["theme"],theme)
                        self.assertEqual(render_scene_svg(s),svg)
                        ET.fromstring(svg)
                        for group in meta["boxes"].values():
                            for b in group.values():
                                for axis,extent in (("x","width"),("y","height")):
                                    self.assertGreaterEqual(b[axis],0)
                                    self.assertLessEqual(b[axis]+b[extent],getattr(s,extent))
                        for n in s.nodes:
                            if n.is_label and n.label:
                                label=meta["boxes"]["labels"][n.id]
                                self.assertLessEqual(label["width"],n.width)
                                self.assertLessEqual(label["height"],n.height)

    def test_compact_timeline_and_long_bilingual_steps(self):
        for theme in THEMES:
            s=build_template("animal_dosing_timeline",{"compact":True,"bilingual":True,
                "steps":[{"en":"Acclimation and observation","zh":"适应与观察"}]},theme)
            boxes=s.bounding_boxes()
            for key,b in boxes["labels"].items():
                self.assertGreaterEqual(b["y"],0)
                self.assertLessEqual(b["y"]+b["height"],s.height)
                self.assertLessEqual(b["width"],boxes["nodes"][key]["width"])

    def test_cli_render_and_preflight(self):
        self.assertEqual(len(self.call("template","list")["templates"]),5)
        self.call("template","render","drug_mechanism_pathway","--params",
                  '{"title":"Test","inhibitor":true,"receptor":"RTK"}',"--theme","nature_crisp",
                  "--out","test.svg","--manifest","test.json")
        svg=Path("test.svg").read_text()
        self.assertIn('data-component="rtk_dimer"',svg)
        self.assertIn('data-style="inhibition"',svg)
        self.assertEqual(preflight("test.json")["summary"]["no_flags"],1)


class PlateTests(Scratch):
    def setUp(self):
        super().setUp()
        Path("chart.svg").write_text(ATTRIBUTED)
        Path("image.png").write_bytes(demo.png())
        self.chart=dict(source_type="svg",file_path="chart.svg")
        self.scene=dict(source_type="scene",scene=dict(nodes=[dict(id="main",component="golgi",label="Golgi")]))
        self.template=dict(source_type="template",template="adc_mechanism")
        self.photo=dict(source_type="png",file_path="image.png",provenance=dict(name="Image",source="Lab",license="Original"))

    def test_all_presets(self):
        for name,mm in (("nature_single",89),("nature_double",183),("cell_single",85),
                        ("cell_double",174),("science_double",184),("slide_16_9",None)):
            svg,_=compose_plate(dict(preset=name,rows=1,cols=1,panels=[self.scene]))
            root=ET.fromstring(svg)
            if mm:
                self.assertEqual(root.get("width"),str(mm)+"mm")
                self.assertAlmostEqual(float(root.get("viewBox").split()[2]),mm*96/25.4,places=5)
            else:
                self.assertEqual(root.get("viewBox"),"0 0 1280 720")

    def test_prefixing_and_local_references(self):
        svg,_=compose_plate(dict(panels=[self.chart,self.chart,self.template,self.template]))
        root=ET.fromstring(svg)
        ids=[e.get("id") for e in root.iter() if e.get("id")]
        self.assertEqual(len(set(ids)),len(ids))
        self.assertTrue(set(re.findall(r"url\(#([^)]+)\)",svg))<=set(ids))
        for i in (0,1):
            for name in ("wash","limit","arrow"):
                self.assertIn("url(#p%d-fa-ext-4-plot-%s)"%(i,name),svg)
        self.assertIn("url(#p2-fa-activation)",svg)
        self.assertIn("url(#p3-fa-activation)",svg)

    def test_gradient_inheritance_with_local_ids_only(self):
        plot=PLOT.replace("</defs>",'<linearGradient id="derived" href="#wash"/></defs>')
        Path("chart.svg").write_text(plot)
        svg,_=compose_plate(dict(panels=[self.chart,self.chart]))
        for i in (0,1):
            self.assertIn(f'href="#p{i}-fa-ext-4-plot-wash"',svg)
        Path("chart.svg").write_text(plot.replace('href="#wash"','href="file:///never"'))
        with self.assertRaisesRegex(ValueError,"Unsafe gradient"):
            compose_plate(dict(panels=[self.chart]))

    def test_self_contained_clean_plate(self):
        spec=dict(cc0_only=True,panels=[dict(source_type="template",template=k)
                                       for k in list(TEMPLATES)[:4]])
        Path("clean.json").write_text(json.dumps(spec))
        write_plate("clean.json","fig.svg")
        self.assertEqual(preflight("manifest.json")["summary"]["no_flags"],4)

    def test_spans_and_invalid_layout(self):
        spec=dict(rows=2,cols=3,panels=[dict(self.chart,row=0,col=0,row_span=2),
                                        dict(self.scene,row=0,col=1,col_span=2)])
        _,_,_,rects=grid(spec)
        self.assertGreater(rects[0][3],2*rects[1][3])
        self.assertGreater(rects[1][2],2*rects[0][2])
        spec["panels"].append(dict(self.scene,row=1,col=0))
        with self.assertRaisesRegex(ValueError,"Overlapping"):
            grid(spec)
        spec["panels"][-1]["col"]=3
        with self.assertRaisesRegex(ValueError,"outside"):
            grid(spec)

    def test_png_embedding_scale_and_dpi(self):
        svg,obj=compose_plate(dict(rows=1,cols=1,panels=[dict(self.photo,scale_bar={"length_px":50,"label":"20 μm"})]))
        image=ET.fromstring(svg).find(".//{*}image")
        self.assertEqual(base64.b64decode(image.get("href").split(",")[1]),demo.png())
        self.assertIn("20 μm",svg)
        info=obj["panels"][0]["plate"]
        self.assertEqual((info["width"],info["height"]),(320,180))
        self.assertEqual(info["dpi"],[299.9994]*2)
        self.assertAlmostEqual(info["effective_dpi"],320*96/info["content"]["width"])
        self.assertEqual(obj["warnings"][0]["reason"],"low_effective_dpi")

    def test_cli_plate_and_mixed_preflight(self):
        Path("spec.json").write_text(json.dumps(dict(panels=[
            self.template,self.scene,self.chart,self.photo])))
        self.call("plate","--spec","spec.json","--out","plots/all.svg",
                  "--manifest","meta/manifest.json","--html","preview.html")
        report=preflight("meta/manifest.json")
        self.assertEqual(report["summary"]["inspection_error"],0)
        self.assertEqual(len(report["panels"]),4)
        self.assertEqual(report["panels"][0]["statuses"],["no_flags"])
        chart=report["panels"][2]["panel"]["assets"][0]
        self.assertEqual(chart["license"],"CC BY 3.0")
        self.assertEqual(chart["author"],"Example Lab")
        self.assertEqual(report["panels"][0]["panel"]["assets"][0]["license"],"CC0-1.0")
        self.assertEqual(len(preflight("plots")["panels"]),4)
        md=Path("meta/attribution_draft.md").read_text()
        self.assertIn("CC BY 3.0",md)
        self.assertNotIn("CC BY 4.0",md)
        self.assertIn("图注",md)
        self.assertIn(Path("plots/all.svg").read_text(),Path("preview.html").read_text())

    def test_publication_records_rebased_and_merged(self):
        Path("shared.pdf").write_bytes(b"%PDF-1.4\n% placeholder\n%%EOF")
        record=dict(record_id="test",file_path="shared.pdf",issued_date="2026-12-01",
                    license_type="BioRender",source_url="https://example.invalid/license")
        panel=dict(self.photo,source_tool="BioRender",plan_tier="Academic",license_records=[record])
        Path("spec.json").write_text(json.dumps(dict(panels=[panel,panel])))
        write_plate("spec.json","out/plate.svg")
        report=preflight("out/manifest.json")
        self.assertEqual(report["license_records"][0]["covers_panels"],["A","B"])
        self.assertTrue(report["license_records"][0]["actual_sha256"])
        self.assertEqual(report["summary"]["license_review_required"],0)

    def test_version_4_and_version_3_remain_distinct(self):
        Path("other.svg").write_text(ATTRIBUTED.replace("by/3.0","by/4.0"))
        _,obj=compose_plate(dict(panels=[self.chart,dict(self.chart,file_path="other.svg")]))
        self.assertEqual([p["assets"][0]["license"] for p in obj["panels"]],["CC BY 3.0","CC BY 4.0"])
