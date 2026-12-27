"""Geometry, metadata and safety checks. No network, GUI or image libraries."""
import io
import json
import math
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from fig_audit import cli
from fig_audit.components import PROVENANCE, REGISTRY, STANDARD
from fig_audit.composer import compose_file, compose_scene, render_scene_svg
from fig_audit.diff import preflight
from fig_audit.inspectors import inspect_svg
from fig_audit.scene import SceneSpec, NodeSpec, EdgeSpec, bounding_boxes, LAYERS
from fig_audit.themes import THEMES

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "showcase_pathway.json"
ART = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="-1 -1 32 24"
 xmlns:dc="http://purl.org/dc/elements/1.1/"
 xmlns:cc="http://creativecommons.org/ns#"
 xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
 <metadata><rdf:RDF><cc:Work>
 <dc:title>Sample</dc:title><dc:creator>Sample Author</dc:creator>
 <dc:source>https://example.invalid/art</dc:source>
 <cc:license rdf:resource="https://creativecommons.org/licenses/by/3.0/"/>
 </cc:Work></rdf:RDF></metadata>
 <defs><linearGradient id="wash"><stop offset="0" stop-color="#ffffff"/>
 <stop offset="1" stop-color="#777777"/></linearGradient></defs>
 <g id="molecules"><path style="fill:url(#wash);stroke:#222" d="M0 0L8 5L5 6Z"/></g>
 </svg>"""


def parse(svg):
    root = ET.fromstring(svg)
    for element in root.iter():
        element.tag = element.tag.split("}")[-1]
    return root


def one(name, **kw):
    return dict(nodes=[dict(id="sample", component=name, **kw)])


class GlyphTests(unittest.TestCase):
    def test_registry_geometry_and_ports(self):
        expected = """phospholipid_bilayer cell_membrane_arc nucleus mitochondrion vesicle endosome
        lnp blood_vessel gpcr rtk_dimer ion_channel antibody_igg small_molecule protein_blob enzyme
        dna_helix mrna_strand ribosome plasmid_ring syringe capsule_pill microplate_96 microtube
        petri_dish mouse_schematic timeline_milestone badge label_box""".split()
        self.assertTrue(set(expected) <= REGISTRY.keys())
        for name, entry in REGISTRY.items():
            with self.subTest(name=name):
                self.assertTrue(STANDARD.keys() < entry["ports"].keys())
                svg,ledger = compose_scene(one(name,label="P" if name=="badge" else "test"))
                root = parse(svg)
                group = root.find(".//g[@id='sample']")
                self.assertTrue(any(n.tag in ("path","ellipse","rect") for n in group.iter()))
                self.assertIsNone(root.find(".//image"))
                self.assertEqual(json.loads(root.find("metadata").text),ledger)
                for k,v in PROVENANCE.items():
                    self.assertEqual(ledger["assets"][0][k],v)
                for data in ("nodes","labels"):
                    b = ledger["boxes"][data]["sample"]
                    self.assertGreater(min(b["width"],b["height"]),0)
                    self.assertTrue(all(math.isfinite(n) for n in b.values()))
                self.assertNotRegex(svg, r'\b(?:NaN|Infinity)\b')

    def test_specific_components(self):
        for name, selector, count in (("gpcr","data-part='tm-helix'",7),
                                      ("microplate_96","data-well",96),("lnp","data-part='cargo'",1),
                                      ("mrna_strand","data-part='5-cap'",1),("mrna_strand","data-part='poly-A'",4)):
            root = parse(render_scene_svg(one(name)))
            self.assertEqual(len(root.findall(".//*[@"+selector+"]")),count)

    def test_membrane_repeat_curvature(self):
        def heads(w,b):
            root=parse(render_scene_svg(one("phospholipid_bilayer",width=w,height=70,
                                            style_overrides={"curvature":b})))
            return root.findall(".//ellipse[@data-part='lipid-head']")
        flat,curved = heads(500,0),heads(500,25)
        self.assertGreater(len(flat),len(heads(150,0)))
        self.assertEqual(len(flat)%2,0)
        self.assertEqual(len({n.get("cy") for n in flat}),2)
        self.assertGreater(len({n.get("cy") for n in curved}),4)

    def test_themes_and_override(self):
        self.assertEqual(set(THEMES),{"biopastel","nature_crisp","cell_contrast","print_gray"})
        for name,c in THEMES.items():
            svg = render_scene_svg(dict(one("vesicle",label="V"),theme=name))
            self.assertIn(c["secondary"],svg)
            self.assertIn(c["ink"],svg)
        for c in THEMES["print_gray"].values():
            self.assertEqual(c[1:3],c[3:5])
            self.assertEqual(c[3:5],c[5:])
        self.assertIn("#112233",render_scene_svg(one("gpcr",style_overrides={"violet":"#112233"})))

    def test_editable_multiline_and_auto_width(self):
        short=SceneSpec.from_dict(one("label_box",label="X"))
        long=SceneSpec.from_dict(one("label_box",label="Ca^{2+}\nH_{2}O & ATP",sublabel="Signal"))
        self.assertGreater(long.nodes[0].width,short.nodes[0].width)
        self.assertGreater(long.nodes[0].height,short.nodes[0].height)
        group=parse(render_scene_svg(long)).find(".//g[@id='sample']")
        self.assertEqual(len(group.findall("text")),3)
        self.assertEqual({n.get("baseline-shift") for n in group.findall(".//tspan")},{"sub","super",None})

    def test_catalog_cli(self):
        with patch("sys.stdout",io.StringIO()) as buf:
            self.assertEqual(cli.main(["components","--list"]),0)
            data=json.loads(buf.getvalue())
        self.assertEqual(set(data["components"]),set(REGISTRY))
        self.assertEqual(data["themes"],THEMES)
        self.assertIn("ligand",data["components"]["gpcr"]["ports"])


class GeometryTests(unittest.TestCase):
    def setUp(self):
        self.source=NodeSpec("a","vesicle",10,20,80,80)
        self.target=NodeSpec("b","nucleus",290,20,80,80)
        self.edge=EdgeSpec("a","b",id="link",label="signal")
        self.scene=SceneSpec(nodes=[self.source,self.target],edges=[self.edge])

    def test_recompute_endpoints_and_label(self):
        scene=self.scene
        before=render_scene_svg(scene)
        self.assertEqual(before,render_scene_svg(scene))
        self.assertEqual(scene.route(self.edge),dict(start=(90,60),end=(290,60),control=None,midpoint=(190,60)))
        self.target.x=390
        route=scene.route(self.edge)
        self.assertEqual(route["end"],(390,60))
        after=render_scene_svg(scene)
        self.assertNotEqual(before,after)
        self.assertIn('d="M90 60 L390 60"',after)
        box=scene.bounding_boxes()["edge_labels"]["link"]
        self.assertAlmostEqual(box["x"]+box["width"]/2,240)
        self.target.x,self.target.y=10,200
        self.assertEqual(scene.route(self.edge)["start"],(50,100))
        self.assertEqual(scene.route(self.edge)["end"],(50,200))

    def test_rotation_and_custom_port(self):
        n=NodeSpec("n","gpcr",20,50,100,60,rotation=90)
        b=bounding_boxes(SceneSpec(nodes=[n]))["nodes"]["n"]
        for k,v in dict(x=40,y=30,width=60,height=100).items():
            self.assertAlmostEqual(b[k],v)
        self.assertAlmostEqual(n.port("right")[1],130)
        self.assertAlmostEqual(n.port("ligand")[0],92.8)
        self.assertAlmostEqual(n.port("ligand")[1],76)

    def test_edge_symbols_and_curve(self):
        for style in ("activation","inhibition","binding","translocation","catalysis"):
            self.edge.style=style
            root=parse(render_scene_svg(self.scene))
            path=root.find(".//g[@id='link']/path")
            self.assertEqual(path.get("marker-end"),"url(#fa-"+style+")")
            self.assertEqual(" Q" in path.get("d"),style=="catalysis")
            self.assertEqual("stroke-dasharray" in path.attrib,style=="translocation")
            self.assertEqual("marker-start" in path.attrib,style=="binding")
            self.assertEqual(root.find(".//marker[@id='fa-inhibition']/path").get("d"),"M12 1V15")
            self.assertIn("Z",root.find(".//marker[@id='fa-activation']/path").get("d"))
        self.edge.curve=-40
        self.assertEqual(self.scene.route(self.edge)["midpoint"],(190,40))

    def test_invalid_inputs(self):
        for obj in [dict(nodes=[dict(id="x",component="absent")]),dict(theme="other"),
                    one("gpcr",height=-1),one("gpcr",x=float("nan")),
                    one("badge",style_overrides={"fill":"url(bad)"}),
                    dict(nodes=[self.source,self.source]),dict(nodes=[self.source],edges=[self.edge]),
                    dict(nodes=[self.source,self.target],edges=[dict(from_node="a:bad",to_node="b")])]:
            with self.assertRaises(ValueError):
                SceneSpec.from_dict(obj)

    def test_showcase_layout_no_clipped_frames(self):
        scene=SceneSpec.from_dict(json.loads(EXAMPLE.read_text()))
        svg=render_scene_svg(scene)
        root=parse(svg)
        self.assertEqual([g.get("id") for g in root.findall("g")],list(LAYERS))
        ids=[n.get("id") for n in root.iter() if n.get("id")]
        self.assertEqual(len(ids),len(set(ids)))
        for ref in re.findall(r"url\(#([^)]+)\)",svg):
            self.assertIn(ref,ids)
        boxes=scene.bounding_boxes()
        for table in boxes.values():
            for b in table.values():
                self.assertGreaterEqual(min(b["x"],b["y"]),0)
                self.assertLessEqual(b["x"]+b["width"],scene.width)
                self.assertLessEqual(b["y"]+b["height"],scene.height)
        for node in scene.nodes:
            if node.is_label and node.label:
                for key in ("width","height"):
                    self.assertLessEqual(boxes["labels"][node.id][key],boxes["nodes"][node.id][key])


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.file=self.folder/"art.svg"
        self.file.write_text(ART)
        self.external=one("external_svg",file_path="art.svg")

    def test_external_provenance_and_id_isolation(self):
        self.external["nodes"].append(dict(id="second",component="external_svg",file_path="art.svg",x=200))
        svg,ledger=compose_scene(self.external,self.folder)
        root=parse(svg)
        ids=[n.get("id") for n in root.iter() if n.get("id")]
        self.assertEqual(len(ids),len(set(ids)))
        self.assertNotIn("url(#wash)",svg)
        self.assertIn("url(#fa-ext-6-sample-wash)",svg)
        for a in ledger["assets"]:
            self.assertEqual(a["author"],"Sample Author")
            self.assertEqual(a["license"],"CC BY 3.0")
            self.assertFalse(a["original"])
            self.assertTrue(a["needs_human_confirmation"])
        self.assertNotIn("CC BY 4.0",svg)

    def test_external_other_licenses_and_missing(self):
        for uri,name in (("licenses/by/4.0","CC BY 4.0"),("publicdomain/zero/1.0","CC0")):
            self.file.write_text(ART.replace("licenses/by/3.0",uri))
            _,ledger=compose_scene(self.external,self.folder)
            self.assertEqual(ledger["assets"][0]["license"],name)
        self.file.write_text("<svg><rect width='5' height='9'/></svg>")
        self.assertEqual(compose_scene(self.external,self.folder)[1]["assets"][0]["license"],"")

    def test_external_rejects_active_or_unsafe_input(self):
        for payload in ('<!DOCTYPE x [<!ENTITY x SYSTEM "file:///never">]><svg>&x;</svg>',
                        '<svg><script>alert(1)</script></svg>', '<svg onload="bad()"/>',
                        '<svg><image href="https://example.invalid/test"/></svg>',
                        '<svg><rect style="fill:url(https://example.invalid/a)"/></svg>',
                        '<svg><use href="#loop"/></svg>', '<svg><foreignObject/></svg>'):
            self.file.write_text(payload)
            with self.assertRaises(ValueError):
                render_scene_svg(self.external,self.folder)

    def test_cli_and_preflight_both_ingest_paths(self):
        folder=self.folder/"out"
        output=folder/"diagram.svg"
        manifest=self.folder/"submission"/"manifest.json"
        with patch("sys.stdout",io.StringIO()):
            self.assertEqual(cli.main(["compose","--scene",str(EXAMPLE),"--out",str(output),
                                       "--manifest",str(manifest)]),0)
        self.assertEqual(output.read_text(),render_scene_svg(json.loads(EXAMPLE.read_text())))
        embedded=json.loads(parse(output.read_text()).find("metadata").text)
        self.assertEqual(embedded["assets"],json.loads(manifest.read_text())["panels"][0]["assets"])
        info=inspect_svg(output)
        self.assertEqual(info["source_tool"],"fig-audit")
        for source in (manifest,folder):
            report=preflight(source)
            self.assertEqual(len(report["panels"]),1)
            self.assertEqual(cli.draft(report).count("fig-audit procedural library"),2)
            self.assertEqual(report["panels"][0]["statuses"],["no_flags"])
            self.assertEqual(report["panels"][0]["panel"]["assets"],json.loads(manifest.read_text())["panels"][0]["assets"])

    def test_external_preflight_keeps_exact_credits(self):
        scene=self.folder/"scene.json"
        scene.write_text(json.dumps(self.external))
        out=self.folder/"output.svg"
        supplied=self.folder/"submission.json"
        compose_file(scene,out,supplied)
        result=preflight(supplied)
        self.assertIn("license_review_required",result["panels"][0]["flags"])
        self.assertIn("CC BY 3.0",cli.artifacts(result)["attribution_draft.md"])
        with self.assertRaises(ValueError):
            compose_file(scene,self.file)
