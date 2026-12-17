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

try:
    from PIL import Image,ImageDraw,ImageChops
except ImportError as exc:
    raise RuntimeError("Install Pillow before testing the renderer") from exc
from xml.etree import ElementTree as ET

class LabelTests(Case):
    def fixture(self,mode="RGB",bg="#faf8f3"):
        img=Image.new(mode,(600,230),bg)
        canvas=ImageDraw.Draw(img)
        canvas.ellipse((465,20,553,108),fill="#229088")
        canvas.line((480,100,406,217),fill="#092e40",width=4)
        canvas.text((66,45),"old",fill="#325571")
        canvas.text((66,155),"old",fill="#325571")
        img.save(self.root/"draft.png")
        return img.convert("RGBA")
    def job(self):
        return {"source":"draft.png","language":"en","labels":[
          {"id":"top","box":[10,9,395,114],"en":"Phase offset < 2 ms","source":"author row 1"},
          {"id":"bottom","box":[10,120,395,222],"text":"R1 & R2","shared":True,"source":"author row 2"}],
          "protected":[[405,5,597,230]],"editable":True}
    def test_ink_vector_and_source(self):
        before=self.fixture();r=self.build(self.job())
        self.assertEqual(r["rendered"],2,r["warnings"])
        self.assertEqual(r["outside_changed_pixels"],0)
        with Image.open(self.out/"figure.png") as after:
            self.assertEqual(after.crop((395,0,600,230)).tobytes(),before.crop((395,0,600,230)).tobytes())
        root=ET.parse(self.out/"labels.svg").getroot()
        texts=[n.text for n in root if n.tag.endswith("}text")]
        self.assertEqual(texts,["Phase offset < 2 ms","R1 & R2"])
        self.assertGreater(r["changed_pixels"],80)
    def test_missing_one_language(self):
        before=self.fixture();j=self.job();j["language"]="both"
        r=self.build(j)
        self.assertEqual((r["status"],r["rendered"]),("partial",1))
        with Image.open(self.out/"figure.png") as after:
            self.assertEqual(after.crop((0,0,400,116)).tobytes(),before.crop((0,0,400,116)).tobytes())
    def test_protected_or_collision(self):
        self.fixture();j=self.job();j["protected"].append([1,1,16,30])
        self.assertEqual(self.build(j)["rendered"],1)
        j=self.job();j["labels"][0]["box"][3]=124
        r=self.build(j,"again")
        self.assertEqual(r["changed_pixels"],0)
    def test_small_box(self):
        self.fixture();j=self.job();j["labels"][0]["box"]=[15,15,19,20]
        r=self.build(j)
        self.assertEqual(r["rendered"],1,r)
        self.assertIn("insufficient room",r["warnings"][0])
    def test_transparency(self):
        a=self.fixture("RGBA",(233,239,249,0));j=self.job()
        r=self.build(j);self.assertEqual(r["rendered"],2,r)
        with Image.open(self.out/"figure.png") as im:
            self.assertEqual(im.convert("RGBA").getpixel((420,125)),a.getpixel((420,125)))
            self.assertEqual(im.getpixel((11,10))[3],0)
    def test_both_orders_and_shared(self):
        self.assertEqual(engine.select_text({"zh":"电压","en":"Voltage"},"en-zh")[0][0],"en")
        with self.assertRaises(ValueError):engine.select_text({"zh":"ABC","en":"ABC"},"both")
        for x in ("0.3 ± 0.1 mV","12.5 μm","p ≤ 0.05","(n = 25)","CO₂","-5.8e-4"):
            self.assertEqual(engine.atomic(x),[x])
    def test_background_and_contrast(self):
        self.fixture();j=self.job();j["color"]="#faf8f3"
        self.assertEqual(self.build(j)["rendered"],0)
        with Image.open(self.root/"draft.png") as im:a=im.copy()
        ImageDraw.Draw(a).rectangle((10,9,395,14),fill="purple")
        a.save(self.root/"draft.png")
        self.assertEqual(self.build(self.job(),"second")["rendered"],1)
    def test_lanes(self):
        self.fixture();j=self.job();j["labels"][0]["en"]="A B C D E F G H I J K L"
        j["max_px"]=30;j["labels"][0]["box"]=[10,9,221,114]
        r=self.build(j)
        self.assertEqual(r["rendered"],2,r)
        lanes=read_json(self.out/"labels_check.json")[0]["lines"]
        self.assertGreaterEqual(len(lanes),2)
        self.assertTrue(all(a["ink_box"][3]<b["ink_box"][1] for a,b in zip(lanes,lanes[1:])))

    def test_candidate_preserves_perimeter_and_inner(self):
        original=self.fixture();cfg=self.job()
        art=Image.new("RGBA",original.size,"#c1d8de")
        ImageDraw.Draw(art).text((28,38),"Phase offset < 2 ms",fill="#13364a")
        art.save(self.root/"proposal.png")
        cfg["labels"][0].update(candidate="proposal.png",alignment_checked=True,visually_checked=True,
                                 review_basis="sample letter and unit comparison",readback={"en":"Phase offset < 2 ms"},inset_px=8)
        cfg["inspection_sheet"]=True
        a=self.build(cfg)
        self.assertEqual(a["manually_reviewed_crops"],1)
        with Image.open(self.out/"figure.png") as z:
            self.assertEqual(z.crop((10,9,395,10)).tobytes(),original.crop((10,9,395,10)).tobytes())
            self.assertEqual(z.crop((20,20,380,94)).tobytes(),art.crop((20,20,380,94)).tobytes())
            self.assertEqual(z.crop((400,0,600,230)).tobytes(),original.crop((400,0,600,230)).tobytes())
        self.assertTrue((self.out/"inspect-001.png").exists())
    def test_bad_transcript_preserves_label(self):
        before=self.fixture();cfg=self.job()
        cfg["labels"][0].update(candidate="draft.png",visually_checked=True,alignment_checked=True,
                                 review_basis="deliberate mismatch",readback={"en":"Phase offset < 2 s"})
        a=self.build(cfg);self.assertEqual(a["rendered"],1)
        self.assertIn("transcription",a["warnings"][0])
        with Image.open(self.out/"figure.png") as z:
            self.assertEqual(z.crop((0,0,399,115)).tobytes(),before.crop((0,0,399,115)).tobytes())
    def test_clean_plate_edge(self):
        before=self.fixture()
        Image.new("RGBA",before.size,"#ddeef8").save(self.root/"paper.png")
        cfg=self.job();cfg.update(clean_plate="paper.png",inset_px=4)
        a=self.build(cfg);self.assertEqual(a["rendered"],2,a)
        with Image.open(self.out/"figure.png") as z:
            self.assertEqual(z.getpixel((10,52)),before.getpixel((10,52)))
            self.assertEqual(z.getpixel((19,19)),(221,238,248,255))
    def test_bad_aspect_or_uncertainty(self):
        before=self.fixture()
        Image.new("RGB",(600,300),"white").save(self.root/"wrong.png")
        j=self.job();j["labels"][0].update(candidate="wrong.png",readback={"en":"Phase offset < 2 ms"},
                visually_checked=True,alignment_checked=True,scale_confirmed=True,review_basis="aspect fixture")
        self.assertIn("aspect",self.build(j)["warnings"][0])
        j["labels"][0]["alignment_checked"]=False
        self.assertIn("align landmarks",self.build(j,"fail")["warnings"][0])

if __name__ == "__main__":
    unittest.main()
