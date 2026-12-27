"""Studio regression tests. All files are temporary and HTTP stays on loopback."""
import hashlib
from http.client import HTTPConnection
import json
from pathlib import Path
import re
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from fig_audit import cc0_catalog, studio_session as studio, ui
from fig_audit.scene import SceneSpec
from fig_audit.plate import compose_plate
from fig_audit.templates import TEMPLATES, build_template
from fig_audit.visual_lint import lint_scene, auto_nudge

PAIR = [dict(id="a",component="nucleus",x=120,y=120),
        dict(id="b",component="t_cell",x=140,y=120)]
ADD = [dict(op="add_node",node=n) for n in PAIR]
LINK = dict(op="add_edge",edge=dict(id="signal",from_node="a:right",to_node="b:left"))
TOOLS = ["init_manifest","audit_revision","preflight_submission","studio_catalog",
         "studio_create_session","studio_edit_scene","studio_lint_scene","studio_history",
         "studio_export_bundle","canvas_search_icons","canvas_create_project","canvas_edit_project"]


class VisualTests(unittest.TestCase):
    def test_defaults_and_showcase(self):
        scene=json.loads(Path("examples/showcase_pathway.json").read_text())
        ledger=json.loads(ET.parse("examples/showcase_pathway.svg").getroot().find("{*}metadata").text)
        for group,frames in SceneSpec.from_dict(scene).bounding_boxes().items():
            self.assertEqual(set(frames),set(ledger["boxes"][group]))
            for key,box in frames.items():
                for axis,value in box.items():
                    self.assertAlmostEqual(value,ledger["boxes"][group][key][axis])
        self.assertEqual(lint_scene(scene)["issues"],[])
        for name in TEMPLATES:
            with self.subTest(name=name):
                self.assertEqual(lint_scene(build_template(name))["issues"],[])

    def test_attachments(self):
        for receptor in ("gpcr","rtk_dimer","ion_channel"):
            scene=dict(nodes=[dict(id="lipid",component="phospholipid_bilayer",x=50,y=100),
                              dict(id="r",component=receptor,x=90,y=75),
                              dict(id="p",component="badge",layer="molecules",x=100,y=100,label="P"),
                              dict(id="back",component="nucleus",layer="background",x=90,y=75)])
            self.assertEqual(lint_scene(scene)["issues"],[])
            self.assertEqual(auto_nudge(scene)["moves"],[])

    def test_overlap_and_bounded_nudge(self):
        scene=dict(nodes=PAIR)
        start=json.dumps(scene)
        run=auto_nudge(scene)
        self.assertEqual(start,json.dumps(scene))
        self.assertEqual(run,auto_nudge(scene))
        self.assertEqual(run["before"]["counts"],{"node_overlap":1})
        self.assertEqual(run["after_count"],0)
        self.assertEqual(len(run["moves"]),1)
        self.assertEqual(auto_nudge(run["scene"])["moves"],[])
        tiny=dict(width=130,height=130,nodes=[dict(n,x=10,y=10,width=105,height=105) for n in PAIR])
        self.assertEqual(auto_nudge(tiny)["after_count"],1)

    def test_node_edge_label_collision_and_clipping(self):
        scene=dict(width=400,height=200,nodes=[
            dict(n,x=x,y=55,width=60,height=60) for n,x in zip(PAIR,(10,330))],
            edges=[dict(LINK["edge"],label="bind")])
        scene["nodes"].append(dict(id="c",component="label_box",label="bind",x=170,y=65,width=60,height=40))
        self.assertIn("label_overlap",lint_scene(scene)["counts"])
        scene["nodes"][2].update(x=-5,label="Attached label extends off page")
        kinds={i["kind"] for i in lint_scene(scene)["issues"] if i["code"]=="canvas_clip"}
        self.assertEqual(kinds,{"nodes","labels"})

    def test_quadratic_extrema(self):
        scene=dict(width=400,height=200,nodes=[
            dict(n,x=x,y=55,width=60,height=60) for n,x in zip(PAIR,(10,330))],
            edges=[dict(LINK["edge"],curve=-120)])
        self.assertEqual(lint_scene(scene)["count"],0)  # control point alone lies outside
        scene["edges"][0]["curve"]=-300
        issue,=lint_scene(scene)["issues"]
        self.assertEqual((issue["kind"],issue["bounds"]["y"]),("arrow",-65))

    def test_print_and_provenance(self):
        scene=dict(width=1000,nodes=[dict(PAIR[0],label="X",style_overrides=dict(font_size=12))])
        self.assertEqual(lint_scene(scene)["count"],0)
        issue,=lint_scene(scene,"nature_single")["issues"]
        self.assertEqual(issue["code"],"small_print_font")
        self.assertAlmostEqual(issue["pt"],12*89*72/25400,places=4)
        self.assertEqual(lint_scene(scene,"nature_double")["count"],0)
        scene["nodes"][0].update(label="X_{2}",provenance=dict(license="",needs_human_confirmation=True))
        self.assertEqual(lint_scene(scene,print_width_mm=183)["counts"],
                         dict(small_print_font=1,missing_license=1,unconfirmed_provenance=1))


class Local(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.work=self.base/"work"

    def blank(self):
        return studio.create_session(self.work)["session_id"]


class SessionTests(Local):
    def test_atomic_rejection_and_generation(self):
        sid=self.blank()
        before=Path(sid).read_bytes()
        for bad in [ADD+[ADD[0]],ADD+[dict(op="remove_node",id="bad")],
                    ADD+[dict(op="move_node",id="a",x=float("inf"))],
                    [dict(op="add_edge",edge=LINK["edge"])]]:
            with self.assertRaises(ValueError):
                studio.apply_ops(sid,bad)
            self.assertEqual(before,Path(sid).read_bytes())
        studio.apply_ops(sid,ADD,0)
        with self.assertRaises(ValueError):
            studio.apply_ops(sid,ADD,0)
        with self.assertRaises(ValueError):
            studio.lint_session(sid,auto_nudge=True,apply=True,expected_generation=0)
        self.assertEqual(studio.get_session(sid)["generation"],1)

    def test_concurrent_writers(self):
        sid=self.blank()
        barrier=threading.Barrier(2)
        results=[]
        def edit(name):
            barrier.wait(timeout=5)
            try:
                state=studio.apply_ops(sid,[dict(op="set_title",title=name)],expected_generation=0)
                results.append(state["generation"])
            except ValueError as exc:
                results.append(str(exc))
        threads=[threading.Thread(target=edit,args=(name,)) for name in ("first","second")]
        for worker in threads:
            worker.start()
        for worker in threads:
            worker.join(5)
            self.assertFalse(worker.is_alive())
        self.assertCountEqual(results,[1,"Head changed. Reload before editing."])
        self.assertEqual(studio.get_session(sid)["generation"],1)

    def test_template_theme_preserves_manual_caption(self):
        sid=studio.create_session(self.work,"template","adc_mechanism")["session_id"]
        studio.apply_ops(sid,[dict(op="update_node",id="caption-1",changes=dict(label="Receptor X"))])
        studio.snapshot(sid,"original")
        state=studio.restyle(sid,dict(drug_name="Agent A"),"cell_contrast")
        captions={n["id"]:n["label"] for n in state["scene"]["nodes"]}
        self.assertEqual(captions["caption-0"],"Agent A")
        self.assertEqual(captions["caption-1"],"Receptor X")
        self.assertEqual(studio.rollback(sid,1)["params"],{})

    def test_diff_and_dirty_rollback(self):
        sid=self.blank()
        studio.apply_ops(sid,ADD+[dict(op="move_node",id="b",x=500),LINK,
                                  dict(op="set_theme",theme="print_gray")])
        original=studio.snapshot(sid,"R0")
        studio.apply_ops(sid,[dict(op="move_node",id="b",dx=45,dy=30),
                              dict(op="update_edge",id="signal",changes=dict(style="inhibition")),
                              dict(op="update_node",id="a",changes=dict(label="Nucleus")),
                              dict(op="add_node",id="c",component="lysosome")])
        studio.snapshot(sid,"R1")
        d=studio.diff_snapshots(sid,1,2)
        self.assertEqual(d["added_nodes"],["c"])
        self.assertEqual(d["moved_nodes"],[dict(id="b",dx=45,dy=30)])
        self.assertEqual(d["bbox_deltas"]["nodes"]["b"]["delta"]["y"],30)
        self.assertIn("signal",d["changed_edges"])
        self.assertIn("signal",d["rerouted_edges"])
        studio.apply_ops(sid,[dict(op="remove_edge",id="signal"),LINK,dict(op="remove_node",id="a")])
        self.assertFalse(studio.get_session(sid)["scene"]["edges"])
        restored=studio.rollback(sid,1)
        self.assertEqual(restored["revision"],4)
        self.assertEqual(restored["scene"],original["scene"])
        self.assertEqual(json.loads(Path(sid).read_text())["history"][0],original)
        self.assertEqual(studio.diff_snapshots(sid,2,3)["removed_edges"],["signal"])
        self.assertEqual(studio.diff_snapshots(sid,2,3)["removed_nodes"],["a"])
        self.assertEqual(studio.list_snapshots(sid)[-1]["restored_from"],1)

    def test_workspace_boundaries(self):
        sid=self.blank()
        (self.work/"jump").symlink_to(self.base,target_is_directory=True)
        for out in ["../leak",self.base/"leak","jump/leak"]:
            with self.assertRaises(ValueError):
                studio.export_bundle(sid,out)
        self.assertFalse((self.base/"leak").exists())
        (self.work/"figure.svg").symlink_to(self.base/"outside")
        with self.assertRaises(ValueError):
            studio.export_bundle(sid,".")
        self.assertFalse((self.base/"outside").exists())

    def test_external_asset_changed(self):
        sid=self.blank()
        path=self.work/"source.svg"
        path.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle r="2"/></svg>')
        studio.apply_ops(sid,[dict(op="add_node",id="source",component="external_svg",file_path=path.name)])
        self.assertEqual(studio.lint_session(sid)["counts"],dict(unconfirmed_provenance=1,missing_license=1))
        studio.snapshot(sid,"first")
        path.write_text(path.read_text().replace('r="2"','r="3"'))
        with self.assertRaises(ValueError):
            studio.rollback(sid,1)
        with self.assertRaises(ValueError):
            studio.export_bundle(sid)

    def test_export_scene_into_plate(self):
        sid=self.blank()
        (self.work/"plot.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle r="2"/></svg>')
        studio.apply_ops(sid,[dict(op="add_node",id="plot",component="external_svg",file_path="plot.svg")])
        result=studio.export_bundle(sid,"sub/figure")
        spec=dict(rows=1,cols=1,panels=[dict(source_type="scene",scene="sub/figure/scene.json")])
        svg,manifest=compose_plate(spec,self.work)
        ET.fromstring(svg)
        self.assertEqual(manifest["panels"][0]["plate"]["scene_sha256"],result["svg_sha256"])

    def test_registered_asset(self):
        sid=self.blank()
        index=self.base/"icons.json"
        index.write_text('[{"name":"unit","path":"unit.svg","license":"cc-0"}]')
        (self.work/"unit.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle r="2"/></svg>')
        with patch.dict(cc0_catalog.ACTIVE,{},clear=True):
            result=cc0_catalog.import_bioicons_cc0_index(index,self.work,self.base/"local")
            self.assertEqual(result["accepted"],1)
            catalog=studio.studio_catalog(self.work)
            self.assertIn("local",catalog["packs"])
            ref=catalog["pack_assets"][0]["component"]
            studio.apply_ops(sid,[dict(op="insert_cc0_asset",id="sample",asset=ref)])
            self.assertEqual(studio.get_session(sid)["scene"]["nodes"][0]["component"],ref)

    def test_cli_across_processes(self):
        def run(*args):
            return json.loads(subprocess.check_output([sys.executable,"-m","fig_audit","studio",*args]))
        sid=run("create","--workspace",str(self.work),"--template","adc_mechanism")["session_id"]
        def do(action,*args):
            return run(action,"--session",sid,*args)
        self.assertEqual(do("snapshot","--label","baseline")["revision"],1)
        do("edit","--ops",'[{"op":"set_title","title":"Revised"}]')
        self.assertEqual(do("lint","--auto-nudge")["after_count"],0)
        do("snapshot","--label","next")
        self.assertIn("title",do("diff","--rev-a","1","--rev-b","2")["canvas_changes"])
        do("rollback","--revision","1")
        self.assertEqual(do("list")["head"],3)
        self.assertTrue(Path(do("export")["files"]["preview.html"]).exists())



class MCPTests(Local):
    def test_stdio_loop(self):
        with subprocess.Popen([sys.executable,"-m","fig_audit.mcp_server"],text=True,
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            def request(method,**params):
                proc.stdin.write(json.dumps(dict(jsonrpc="2.0",id=1,method=method,params=params))+"\n")
                proc.stdin.flush()
                return json.loads(proc.stdout.readline())

            def call(tool,**args):
                reply=request("tools/call",name="studio_"+tool,arguments=args)
                self.assertIn("result",reply)
                self.assertFalse(reply["result"]["isError"],reply)
                return json.loads(reply["result"]["content"][0]["text"])

            self.assertIn("capabilities",request("initialize")["result"])
            self.assertEqual([t["name"] for t in request("tools/list")["result"]["tools"]],TOOLS)
            invalid=request("tools/call",name="studio_lint_scene",arguments=dict(session_id="s",apply="false"))
            self.assertEqual(invalid["error"]["code"],-32602)
            catalog=call("catalog")
            self.assertEqual([len(catalog[k]) for k in ("components","templates","themes","presets")],[36,5,4,6])
            sid=call("create_session",workspace_dir=str(self.work))["session_id"]
            def run(tool,**args):
                return call(tool,session_id=sid,**args)
            run("edit_scene",ops=ADD)
            first=run("history",action="snapshot",label="before")
            self.assertEqual(run("lint_scene")["counts"],dict(node_overlap=1))
            preview=run("lint_scene",auto_nudge=True)
            self.assertFalse(preview["applied"])
            self.assertEqual(run("history",action="list")["svg_sha256"],first["svg_sha256"])
            applied=run("lint_scene",auto_nudge=True,apply=True,expected_generation=preview["generation"])
            self.assertEqual(applied["moves"],preview["moves"])
            self.assertTrue(applied["applied"])
            self.assertEqual(run("lint_scene")["count"],0)
            second=run("history",action="snapshot",label="clean")
            self.assertNotEqual(second["svg_sha256"],first["svg_sha256"])
            self.assertTrue(run("history",action="diff",rev_a=1,rev_b=2)["moved_nodes"])
            run("edit_scene",ops=[dict(op="set_title",title="temporary")])
            restored=run("history",action="rollback",revision=2)
            self.assertEqual(restored["head"],4)
            result=run("export_bundle",out_dir="publication")
            files={k:Path(v) for k,v in result["files"].items()}
            ET.parse(files["figure.svg"])
            self.assertEqual(hashlib.sha256(files["figure.svg"].read_bytes()).hexdigest(),second["svg_sha256"])
            self.assertIn("<svg",files["preview.html"].read_text())
            self.assertEqual(json.loads(files["manifest.json"].read_text())["panels"][0]["file_path"],"figure.svg")
            self.assertTrue(files["attribution_draft.md"].stat().st_size)
            self.assertEqual(json.loads(files["scene.json"].read_text()),second["scene"])
            self.assertEqual(json.loads(files["preflight.json"].read_text())["summary"],result["summary"])
            self.assertEqual(result["summary"]["inspection_error"],0)
            self.assertEqual(result["summary"]["license_review_required"],0)
            check=request("tools/call",name="preflight_submission",
                          arguments=dict(input=str(files["manifest.json"]),out_dir=str(self.work/"review")))
            self.assertFalse(check["result"]["isError"])
            proc.stdin.close()
            self.assertEqual(proc.wait(timeout=5),0)


class WebTests(Local):
    def setUp(self):
        super().setUp()
        self.server=ui.create_server(0,self.work)
        self.address=self.server.server_address
        self.thread=threading.Thread(target=self.server.serve_forever,args=(.02,))
        self.thread.start()
        self.addCleanup(self.stop)

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(3)
        self.assertFalse(self.thread.is_alive())
        with socket.socket() as probe:
            probe.settimeout(1)
            self.assertNotEqual(probe.connect_ex(self.address),0)

    def request(self,action="",code=200,origin=None,**params):
        conn=HTTPConnection(*self.address,timeout=8)
        try:
            headers={"Content-Type":"application/json"}
            if origin:
                headers["Origin"]=origin
            if action:
                conn.request("POST","/api/studio/"+action,json.dumps(params),headers)
            else:
                conn.request("GET","/")
            res=conn.getresponse()
            value=res.read().decode()
            self.assertEqual(res.status,code,value[:200])
            if not action:
                self.assertIn("img-src blob:",res.getheader("Content-Security-Policy"))
                return value
            return json.loads(value)
        finally:
            conn.close()

    def test_tabs_and_boundaries(self):
        page=self.request()
        ids=re.findall(r' id="([^"]+)"',page)
        self.assertEqual(len(ids),len(set(ids)))
        for key in ("studioTab","single","pair","liveArt","applyNudge","rollback","bundle"):
            self.assertIn(key,ids)
        self.assertEqual(self.address[0],"127.0.0.1")
        self.request("create",403,origin="https://invalid.example")
        self.request("open",400,session_id=str(self.base/"file"))
        cat=self.request("catalog")
        self.assertEqual(len(cat["components"]),36)
        self.assertEqual(len(cat["templates"]),5)
        self.assertEqual(len(cat["themes"]),4)
        self.assertFalse(self.work.exists())

    def test_template_edit_and_reload(self):
        result=self.request("create",mode="template",template_name="drug_mechanism_pathway")
        sid=result["session_id"]
        self.assertIn(sid,self.request("catalog")["sessions"])
        self.request("edit",session_id=sid,ops=[dict(op="move_node",id="step-1",x=100)])
        updated=self.request("restyle",session_id=sid,theme="nature_crisp",
                             params=dict(title="Title|标题",bilingual=True,drug_name="Agent X",target_name="RTK"))
        nodes={n["id"]:n for n in updated["scene"]["nodes"]}
        self.assertIn("标题",updated["svg"])
        self.assertEqual(nodes["step-1"]["x"],100)
        self.assertEqual(nodes["caption-0"]["label"],"Agent X")
        self.assertEqual(nodes["step-2"]["component"],"rtk_dimer")
        self.assertEqual(self.request("open",session_id=sid)["scene"],updated["scene"])

    def test_http_loop(self):
        sid=self.request("create",workspace_dir=str(self.base))["session_id"]
        self.assertEqual(Path(sid).parent,self.work)
        def run(action,**kwargs):
            return self.request(action,session_id=sid,**kwargs)
        result=run("edit",ops=ADD)
        ET.fromstring(result["svg"])
        self.assertEqual(result["lint"]["counts"],dict(node_overlap=1))
        run("snapshot",label="R0")
        self.assertEqual(run("lint",auto_nudge=True)["lint"]["count"],0)
        self.assertEqual(run("lint")["lint"]["count"],1)
        self.assertTrue(run("lint",auto_nudge=True,apply=True)["nudge"]["applied"])
        run("snapshot",label="R1")
        self.assertTrue(run("diff",rev_a=1,rev_b=2)["moved_nodes"])
        self.assertEqual(run("rollback",revision=1)["svg_sha256"],result["svg_sha256"])
        self.assertEqual(len(run("list")["snapshots"]),3)
        files=run("export")["files"]
        ET.fromstring(files["figure.svg"])
        self.assertIn("<svg",files["preview.html"])
        self.assertIn("panels",json.loads(files["manifest.json"]))
        self.assertTrue(files["attribution_draft.md"])
        self.assertEqual(json.loads(files["preflight.json"])["summary"]["inspection_error"],0)


class CanvasBridgeTests(Local):
    def setUp(self):
        super().setUp()
        from fig_audit import biofig_bridge
        self.bridge = biofig_bridge
        self.path = self.work / "panel.biofig.json"

    def edit(self, *ops):
        return self.bridge.canvas_edit_project(self.path, list(ops))

    def test_search_both_sources_and_version_filters(self):
        search = self.bridge.canvas_search_icons
        self.assertEqual(search()["total"], 2817)
        self.assertEqual(search(license="CC0")["total"], 478)
        self.assertEqual(search(license="CC BY 3.0")["total"], 1375)
        self.assertEqual(search(license="cc-by-4.0")["total"], 883)
        self.assertEqual(search(license="CC BY")["total"], 2258)
        # The Chinese alias also matches "immunoglobulin" and "antibodies".
        self.assertEqual(search("抗体")["total"], 32)
        hits = lambda term: {i["id"] for i in search(term, limit=100)["icons"]}
        self.assertTrue(hits("antibody") < hits("抗体"))
        self.assertIn(607, hits("抗体"))
        self.assertGreater(search("小鼠", category="Model organisms")["total"], 0)
        self.assertEqual(search(offset=2804)["icons"][0]["source"], "PhyloPic")
        self.assertEqual(search(offset=2816)["icons"][0]["id"], 2817)

    def test_all_layouts_generate_resolvable_documents(self):
        for name, layout in self.bridge.data()["templates"].items():
            p = self.work / (name+".biofig.json")
            result = self.bridge.canvas_create_project(p, name)
            doc = json.loads(p.read_bytes())
            self.assertEqual(result["count"], len(layout["items"]))
            self.assertEqual(doc["schema"], "biofig/1")
            self.assertEqual(doc["title"], layout["title"])
            for n in doc["items"]:
                if n["type"] == "asset":
                    self.assertEqual(n["asset"]["path"], self.bridge.catalog()[n["icon_id"]]["path"])
                    self.assertNotIn("svg", n)
            self.assertTrue(result["attribution"])

    def test_mixed_groups_move_and_recolor(self):
        self.bridge.canvas_create_project(self.path)
        result = self.edit(dict(op="add_icon", icon_id=607, x=50, y=60),
                           dict(op="add_icon", icon_id=2805, x=200, y=80),
                           dict(op="add_arrow", x1=70, y1=80, x2=155, y2=80, head="tbar"),
                           dict(op="add_text", text="免疫", x=100, y=130),
                           *(dict(op="add_brush", brush=k, x1=25, x2=255, y1=300, y2=300, bend=9)
                             for k in self.bridge.BRUSHES))
        ids = [r["id"] for r in result["items"]]
        group = self.edit(dict(op="group", ids=ids))["items"][0]["id"]
        moved = self.edit(dict(op="move", id=group, dx=11, dy=-7),
                          dict(op="recolor", id=group, color="#225577"))
        self.assertEqual([a["license"] for a in moved["attribution"]], ["CC BY 3.0", "CC0"])
        self.assertTrue(all(a["modified"] for a in moved["attribution"]))
        restored = self.edit(dict(op="ungroup", id=group), dict(op="remove", id=ids[1]),
                             dict(op="recolor", id=ids[0], color="original"),
                             dict(op="set_text", id=ids[3], text="IgG"))
        self.assertFalse(restored["attribution"][0]["modified"])
        self.assertEqual(restored["items"][0]["x"], 61)
        self.assertEqual(restored["items"][1]["y1"], 73)
        self.assertEqual(restored["items"][2]["text"], "IgG")
        self.assertEqual(restored["items"][-1]["stroke"], "#225577")

    def test_atomic_failure_and_no_clobber(self):
        result = self.bridge.canvas_create_project(self.path, "adaptive_immune")
        original = self.path.read_bytes()
        with self.assertRaises(FileExistsError):
            self.bridge.canvas_create_project(self.path)
        for bad in (dict(op="add_icon", icon_id=2818, x=0, y=0),
                    dict(op="add_brush", brush="invalid"), dict(op="remove", id="missing"),
                    dict(op="move", id=result["items"][0]["id"], dx=float("inf")),
                    dict(op="recolor", id=result["items"][1]["id"], color="url(bad)")):
            with self.assertRaises(ValueError):
                self.edit(dict(op="set_title", text="partial"), bad)
            self.assertEqual(self.path.read_bytes(), original)
        with self.assertRaises(ValueError):
            self.bridge.canvas_create_project(self.work / "bad.json")

    def test_preserve_embedded_browser_artwork_and_read_only_inspect(self):
        self.bridge.canvas_create_project(self.path, "membrane_signaling")
        doc = json.loads(self.path.read_bytes())
        asset = next(n for n in doc["items"] if n["type"] == "asset")
        del asset["icon_id"]
        asset["svg"] = '<svg viewBox="0 0 1 1"><rect width="1" height="1"/></svg>'
        raw = json.dumps(doc, indent=2)
        self.path.write_text(raw)
        self.assertNotIn("svg", str(self.edit()["items"]))
        self.assertEqual(raw, self.path.read_text())
        self.edit(dict(op="move", id=asset["id"], dx=25))
        new = json.loads(self.path.read_bytes())
        self.assertIn(asset["svg"], [i.get("svg") for i in new["items"]])

    def test_canvas_stdio_single_page(self):
        path = str(self.path)
        calls = [("canvas_search_icons", dict(query="抗体", limit=3)),
                 ("canvas_create_project", dict(path=path, template="tumor_immunity")),
                 ("canvas_edit_project", dict(path=path, ops=[dict(op="add_text", x=40, y=50, text="R1")])),
                 ("canvas_edit_project", dict(path=path))]
        reqs = [dict(method="tools/list", params={})] + [
            dict(method="tools/call", params=dict(name=n, arguments=a)) for n, a in calls]
        payload = "".join(json.dumps(dict(r, jsonrpc="2.0", id=i))+"\n" for i, r in enumerate(reqs))
        proc = subprocess.run([sys.executable, "-m", "fig_audit.mcp_server"],
                              text=True, input=payload, capture_output=True, check=True)
        page, *out = [json.loads(line)["result"] for line in proc.stdout.splitlines()]
        self.assertEqual([t["name"] for t in page["tools"]], TOOLS)
        self.assertEqual(len(page["tools"]), 12)
        self.assertNotIn("nextCursor", page)
        self.assertTrue(all(not r["isError"] for r in out))
        found, created, edited, inspected = [json.loads(r["content"][0]["text"]) for r in out]
        self.assertEqual(len(found["icons"]), 3)
        self.assertEqual(created["count"]+1, edited["count"])
        self.assertEqual(inspected, edited)
