import sys
sys.dont_write_bytecode = True
import csv, json, shutil, os, sqlite3, tempfile, unittest, hashlib, math, contextlib, io, subprocess, random
from pathlib import Path
HOME=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HOME/"scripts"))
import run as engine
from caseio import read_json,write_csv,read_csv,write_text,execute,dump,verify_manifest,sha,table
from delivery import confirm,scan

class Case(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name)
        self.root=self.base/"input"
        self.root.mkdir()
        self.out=self.base/"work"
    def save(self,name,text):
        write_text(self.root/name,text)
    def build(self,cfg,tag="work"):
        rules=self.base/(tag+".json")
        write_text(rules,dump(cfg))
        self.out=self.base/tag
        a=execute(engine.run,self.root,rules,self.out)
        self.assertEqual(a,verify_manifest(self.out))
        self.assertTrue(a["files"])
        return a
    def test_contract_identity(self):
        self.save("case.json",dump({"case_id":"003","output_contract":{"type":"object","required":["case_id","value"],"properties":{"value":{"type":"integer"}}}}))
        self.save("valid.json",dump({"case_id":"003","value":0}))
        self.save("wrong.json",dump({"case_id":3,"value":0}))
        self.save("invalid.json",dump({"case_id":"003","value":False}))
        for name in ["wrong.json","invalid.json"]:
            with self.assertRaises(ValueError):
                confirm(self.root/"case.json",self.root/name,self.root,[])
        self.assertEqual(confirm(self.root/"case.json",self.root/"valid.json",self.root,["case.json"])["fields"],2)
        with contextlib.redirect_stdout(io.StringIO()):scan(self.root,self.base/"manifest.json")
        self.assertEqual(read_json(self.base/"manifest.json")["case_id"],"003")
    def test_reject_ambiguous_json(self):
        for j,s in enumerate(['{"a":2,"a":3}','{"field":1e999}','{"x":NaN}']):
            name=str(j)+".json";self.save(name,s)
            with self.assertRaises(ValueError):read_json(self.root/name)
    def test_no_overwrite(self):
        self.save("input.txt","preserved")
        self.save("rules.json","{}")
        with self.assertRaises(ValueError):execute(engine.run,self.root,self.root/"rules.json",self.root)
        self.assertEqual((self.root/"input.txt").read_text(encoding="utf-8"),"preserved")
    def test_report_integrity(self):
        self.out.mkdir();write_text(self.out/"audit.json",'{"files":[]}')
        verify_manifest(self.out)
        write_text(self.out/"late.txt","added")
        with self.assertRaises(ValueError):verify_manifest(self.out)
    def source_svg(self):
        self.save("before.svg",'<svg xmlns="http://www.w3.org/2000/svg" width="400" height="180" viewBox="0 0 400 180"><rect x="10" y="10" width="99" height="44" id="meter" style="fill:#333333;stroke:#000000"/><g transform="translate(5 6)"><text x="22" y="82" id="reading">0.85 ± 0.02 V</text></g><path id="link" d="M10 80 H210" stroke="black"/></svg>')
        return {"styles":{"object":{"fill":"#178077"},"text":{"font-size":"20","font-family":"Arial","fill":"#183942"}},
                "figures":[{"id":"tested","source":"before.svg","preserve_text":["0.85 ± 0.02 V"],"mapping":{"meter":"object","reading":"text"},"expected":{"text":1,"object":1}}],"preview":False}
    def test_a_inline_revision(self):
        cfg=self.source_svg();a=self.build(cfg)
        self.assertEqual(a["completed"],1,a)
        root=engine.E.parse(self.out/"tested.svg");nodes=engine.lookup(root.getroot())
        self.assertEqual(nodes["meter"].get("style"),"fill:#178077;stroke:#000000")
        self.assertEqual(nodes["link"].get("d"),"M10 80 H210")
        self.assertEqual(nodes["reading"].text,"0.85 ± 0.02 V")
        self.assertEqual(a["changed_objects"],2)
    def test_b_nested_icon_instances(self):
        self.save("icon.svg",'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><defs><linearGradient id="g"><stop offset="0" stop-color="#007766"/><stop offset="1" stop-color="#114466"/></linearGradient><path id="p" d="M5 5 H95 V95 H5Z" fill="url(#g)"/></defs><use href="#p"/></svg>')
        cfg={"assets":{"square":"icon.svg"},"styles":{"wire":{"stroke":"#004466","stroke-width":"3"},"end":{"fill":"#004466"}},
         "preview":False,"figures":[{"id":"pair","canvas":[420,160],"nodes":[{"id":"A","kind":"icon","box":[10,20,110,110],"basis":"source A","asset":"square"},{"id":"B","kind":"icon","box":[270,20,110,110],"basis":"source B","asset":"square"}],
         "edges":[{"id":"A-B","from":"A","to":"B","points":[[128,80],[258,80]],"role":"wire","arrow":"end"}]}]}
        r=self.build(cfg);self.assertEqual(r["asset_uses"],2,r)
        q=engine.E.parse(self.out/"pair.svg").getroot()
        self.assertEqual(len(q.findall(".//"+engine.tag("use"))),2)
        engine.check_links(q)
        self.assertEqual(len(engine.lookup(q)),8)
        links=read_csv(self.out/"asset_map.csv")
        self.assertEqual(links[0]["sha256"],links[1]["sha256"])
    def test_c_partial_and_locked_labels(self):
        cfg=self.source_svg();cfg["figures"].append(dict(cfg["figures"][0],id="hold",preserve_text=["0.95 ± 0.02 V"]))
        d=self.build(cfg)
        self.assertEqual((d["completed"],d["status"]),(1,"partial"))
        self.assertTrue((self.out/"tested.svg").is_file());self.assertFalse((self.out/"hold.svg").exists())
    def test_duplicate_ids(self):
        cfg=self.source_svg()
        self.save("bad.svg",'<svg xmlns="http://www.w3.org/2000/svg"><rect id="same"/><rect id="same"/></svg>')
        cfg["figures"][0]["source"]="bad.svg"
        self.assertEqual(self.build(cfg)["completed"],0)
    def test_unresolved_image(self):
        cfg=self.source_svg()
        self.save("outer.svg",'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><image id="old" href="images/old.png" width="50" height="50"/></svg>')
        cfg["figures"][0].update(source="outer.svg",mapping={},preserve_text=[],expected={})
        d=self.build(cfg);self.assertEqual(d["completed"],0);self.assertIn("explicit mapping",d["warnings"][0])
    def test_mismatched_counts(self):
        cfg=self.source_svg();cfg["figures"][0]["expected"]["object"]=2
        self.assertEqual(self.build(cfg)["completed"],0)
    def test_no_geometry_restyle(self):
        cfg=self.source_svg();cfg["styles"]["object"]["x"]="180"
        with self.assertRaises(ValueError):self.build(cfg)
    def test_raster_target_and_protection(self):
        try:from PIL import Image,ImageDraw
        except ImportError as e:raise RuntimeError("install Pillow before testing") from e
        im=Image.new("RGBA",(220,100),"white")
        dr=ImageDraw.Draw(im)
        for x in [10,130]:dr.rectangle((x,5,x+49,55),fill="#FF5500")
        im.save(self.root/"original.png")
        cfg={"styles":{"disk":{"fill":"#006699"}},"figures":[{"id":"update","source":"original.png","protected":[[120,0,220,100]],
             "patches":[{"id":"left","box":[0,0,110,100],"role":"disk","old":"#FF5500","basis":"left only","min_pixels":2550,"max_pixels":2550}]}]}
        d=self.build(cfg);self.assertEqual(d["completed"],1,d)
        with Image.open(self.out/"update.png") as revised:
            self.assertEqual(revised.getpixel((35,25)),(0,102,153,255))
            self.assertEqual(revised.crop((110,0,220,100)).tobytes(),im.crop((110,0,220,100)).tobytes())
        cfg["figures"][0]["patches"][0]["box"][2]=220
        self.assertEqual(self.build(cfg,"overlap")["completed"],0)
    def binding(self,source,refs):
        self.save("slot.svg",'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 160">'+source+'</svg>')
        self.save("symbol.svg",'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><defs><path id="leaf" d="M1 1H31V31H1Z" fill="#186860"/></defs><use href="#leaf"/></svg>')
        return {"styles":{},"preview":False,"assets":{"reader":"symbol.svg"},"figures":[{"id":"line","source":"slot.svg",
               "bindings":[dict(asset="reader",basis="source object key",**b) for b in refs],"expected_assets":{"reader":len(refs)}}]}
    def test_slots_keep_order_and_text(self):
        cfg=self.binding('<g transform="translate(5,3)"><rect id="x1" x="25" width="40" height="60" transform="rotate(4)"><title>probe</title></rect><text x="4" y="95">12.4 µA</text><circle id="x2" cx="105" cy="50" r="22"/></g>',[{"id":"x1"},{"id":"x2"}])
        d=self.build(cfg);self.assertEqual(d["asset_uses"],2,d)
        q=engine.E.parse(self.out/"line.svg").getroot();engine.check_links(q);m=engine.lookup(q)
        self.assertEqual([v.get("id") for v in q[0]],["x1",None,"x2"])
        self.assertEqual(m["x1"].get("transform"),"rotate(4)")
        self.assertEqual(m["x1"][0].text,"probe");self.assertEqual(q[0][1].text,"12.4 µA")
        self.assertEqual(m["x2"][-1].get("x"),"83.0")
        report=read_json(self.out/"series_review.json")[0]
        self.assertEqual(report["asset_counts"],{"reader":2})
        self.assertEqual(report["assets"][0]["context_sha256"],report["assets"][1]["context_sha256"])
    def test_image_placeholder_and_group(self):
        cfg=self.binding('<image id="img" href="retired.png" x="10" width="50" height="50"/><g id="sym" transform="translate(220 8)"><path d="M0 10L20 60"/></g>',
            [{"id":"img","kind":"image"},{"id":"sym","box":[0,0,63,63]}])
        d=self.build(cfg);self.assertEqual(d["changed_objects"],2,d)
        self.assertNotIn("retired.png",(self.out/"line.svg").read_text(encoding="utf8"))
        cfg["figures"][0]["bindings"][1].pop("box")
        self.assertEqual(self.build(cfg,"no-box")["completed"],0)
    def test_reject_slot_with_protected_descendants(self):
        cfg=self.binding('<g id="sym"><text>0.9 V</text></g>',[{"id":"sym","box":[0,0,50,40]}])
        self.assertEqual(self.build(cfg)["completed"],0)
    def test_reject_in_use_definition(self):
        cfg=self.binding('<g id="sym"><circle id="child" r="8"/></g><use href="#child" x="90"/>',[{"id":"sym","box":[0,0,60,40]}])
        self.assertIn("references",self.build(cfg)["warnings"][0])
    def test_binding_guards(self):
        cfg=self.binding('<ellipse id="e" rx="50" ry="40" cx="71" cy="73"/>',[{"id":"e"}]);job=cfg["figures"][0];b=job["bindings"][0]
        for j,(field,value) in enumerate([("basis",""),("box",[2,3,80,50]),("sha256","0"*64),("kind","rect")]):
            alt=dict(cfg,figures=[dict(job,bindings=[dict(b,**{field:value})])])
            self.assertEqual(self.build(alt,"refuse"+str(j))["completed"],0)
        job["expected_assets"]["reader"]=2
        self.assertIn("counts",self.build(cfg,"count")["warnings"][0])
    def test_nested_binding_rejected(self):
        cfg=self.binding('<g id="unit"><circle id="c" cx="12" cy="12" r="10"/></g>',[{"id":"unit","box":[0,0,24,24]},{"id":"c"}])
        self.assertIn("nested",self.build(cfg)["warnings"][0])
    def test_png_asset_in_slot(self):
        try:from PIL import Image
        except ImportError as e:raise RuntimeError("install Pillow") from e
        cfg=self.binding('<rect id="p" width="130" height="50"/>',[{"id":"p"}])
        Image.new("RGBA",(45,30),"#124950").save(self.root/"unit.png");cfg["assets"]["reader"]="unit.png"
        d=self.build(cfg);self.assertEqual(d["completed"],1,d)
        self.assertEqual(read_csv(self.out/"asset_map.csv")[0]["sha256"],sha(self.root/"unit.png"))
    def test_ancestor_visibility(self):
        cfg=self.binding('<g style="display:none"><rect id="p" width="130" height="50"/></g>',[{"id":"p"}])
        self.assertIn("hidden",self.build(cfg)["warnings"][0])
    def test_pixel_witness(self):
        self.save("render.svg",'<svg xmlns="http://www.w3.org/2000/svg" width="260" height="150" viewBox="0 0 260 150"><rect width="260" height="150" fill="white"/><rect id="well" x="10" y="10" width="80" height="90" fill="black"/><rect id="behind" x="150" y="10" width="80" height="90"/><rect x="150" y="5" width="80" height="98" fill="#345468"/></svg>')
        cfg={"styles":{"sample":{"fill":"#146358"}},"figures":[{"id":"rendered","source":"render.svg","mapping":{"well":"sample","behind":"sample"},
                "witnesses":[{"id":"well","within":[10,10,90,100],"color":"#146358","min_color_pixels":7200},"behind"]}]}
        a=self.build(cfg)
        self.assertEqual(a["status"],"needs_review",a)
        proof=read_json(self.out/"series_review.json")[0]["witnesses"]
        self.assertEqual(proof[0]["visible_pixels"],7200);self.assertTrue(proof[0]["passed"])
        self.assertFalse(proof[1]["passed"]);self.assertEqual(proof[1]["visible_pixels"],0)
        self.assertEqual(proof[0]["outside_pixels"],0)
    def test_wrong_color_or_extent(self):
        self.save("mark.svg",'<svg xmlns="http://www.w3.org/2000/svg" width="150" height="120"><rect id="unit" x="11" y="11" width="100" height="60"/></svg>')
        cfg={"styles":{"ink":{"fill":"#16695f"}},"figures":[{"id":"held","source":"mark.svg","mapping":{"unit":"ink"},
             "witnesses":[{"id":"unit","color":"#ff3366","within":[0,0,60,120]}]}]}
        a=self.build(cfg);self.assertEqual(a["status"],"needs_review")
        item=read_json(self.out/"series_review.json")[0]["witnesses"][0]
        self.assertEqual((item["color_pixels"],item["outside_pixels"],len(item["flags"])),(0,3060,2))
    def test_absent_preview_is_not_a_pass(self):
        cfg=self.source_svg();cfg["figures"][0]["witnesses"]=["meter"]
        a=self.build(cfg);self.assertEqual(a["status"],"needs_review")
        self.assertIn("pixel inspection incomplete",a["warnings"][0])
        self.assertTrue((self.out/"tested.svg").is_file())
    def test_underpaint_differs_from_bounding_box(self):
        self.save("hidden.svg",'<svg xmlns="http://www.w3.org/2000/svg" width="260" height="150"><rect id="bg" width="260" height="150" fill="#f7f7f7"/><circle id="disk" cx="30" cy="30" r="14"/></svg>')
        cfg={"styles":{"paint":{"fill":"#f7f7f7"}},"figures":[{"id":"inspect","source":"hidden.svg","mapping":{"disk":"paint"},"witnesses":["disk"]}]}
        a=self.build(cfg);self.assertEqual(a["status"],"needs_review")
        item=read_json(self.out/"series_review.json")[0]["witnesses"][0]
        self.assertEqual(item["visible_pixels"],0)

if __name__ == "__main__":
    unittest.main()
