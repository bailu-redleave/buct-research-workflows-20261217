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
    from pptx import Presentation
    from pptx.util import Inches
    from PIL import Image,ImageDraw
except ImportError as exc:
    raise RuntimeError("install python-pptx and Pillow to verify the slide authoring path") from exc

class ReadingDeck(Case):
    def plan(self):
        p=Presentation()
        p.slide_layouts[1].name="Seminar content"
        s=p.slides.add_slide(p.slide_layouts[0]);s.shapes.title.text="Example to remove"
        p.save(self.root/"design.pptx")
        self.save("paper.md","# Transfer check\n\nThe stations used the same range.\nTable 1 reports the observed voltage.\nThe study is descriptive.\n")
        self.save("readings.csv","ID,voltage (mV),units\n007,1.30,4\n009,0.00,2\n011,1.25,3\n")
        img=Image.new("RGB",(1032,616),"#e9f4f2")
        painter=ImageDraw.Draw(img);painter.line((40,480,250,250,400,390,970,120),fill="#13384a",width=10)
        img.save(self.root/"series.png")
        return {"audience":"Seminar","paper":"paper.md","template":"design.pptx","render":False,"expected_pages":2,"budget_seconds":95,
                "layout":"Seminar content","pages":[
                 {"title":"A shared voltage range","points":["All stations used one range."],"seconds":30,
                  "sources":[{"locator":"Methods, paragraph 1","quote":"The stations used the same range."}],
                  "notes":"Introduce the calibration procedure.","uncertainty":"Conditions may differ outside the recorded range."},
                 {"title":"Readings vary by station","points":["Read values at the reported precision."],"seconds":55,
                  "sources":[{"locator":"Results, Table 1","quote":"Table 1 reports the observed voltage."}],
                  "table":{"source":"readings.csv","rows":[3,1,2],"columns":["ID","voltage (mV)"],"caption":"Table 1. Selected readings","locator":"Table 1"},
                  "notes":"Compare the first row with the second. Keep the zero in view.","uncertainty":"Only three records."}]}
    def test_a_native_table_notes_and_evidence(self):
        c=self.plan();d=self.build(c);self.assertEqual(d["duration_seconds"],85)
        deck=Presentation(self.out/"briefing.pptx")
        self.assertEqual(len(deck.slides),2)
        self.assertEqual(d["example_pages_removed"],1)
        self.assertEqual(deck.slides[0].shapes.title.text,c["pages"][0]["title"])
        s=deck.slides[1];t=next(x.table for x in s.shapes if x.has_table)
        self.assertEqual([[a.text for a in r.cells] for r in t.rows],[["ID","voltage (mV)"],["011","1.25"],["007","1.30"],["009","0.00"]])
        self.assertEqual(s.notes_slide.notes_text_frame.text,c["pages"][1]["notes"])
        self.assertEqual(s.slide_layout.name,"Seminar content")
        self.assertEqual(read_csv(self.out/"rundown.csv")[1]["start"],"30")
        self.assertEqual(read_json(self.out/"page_sources.json")[1]["sources"][0]["matches"],1)
    def test_b_source_figure_digest(self):
        c=self.plan();p=c["pages"][1];del p["table"]
        p["figure"]={"file":"series.png","caption":"Figure 1. Signal","locator":"Figure 1"}
        self.build(c);d=Presentation(self.out/"briefing.pptx")
        stored=next(s.image.blob for s in d.slides[1].shapes if s.shape_type==13)
        self.assertEqual(stored,(self.root/"series.png").read_bytes())
    def test_c_refuse_false_evidence(self):
        c=self.plan();c["pages"][0]["sources"][0]["quote"]="Impossible: a decimal place was changed."
        with self.assertRaisesRegex(ValueError,"quote not found"):self.build(c)
        self.assertFalse((self.out/"briefing.pptx").exists())
    def test_two_visuals(self):
        c=self.plan();p=c["pages"][1];p["points"]=[]
        p["visuals"]=[dict(p.pop("table"),kind="table"),{"kind":"figure","file":"series.png","caption":"Figure 1","locator":"Appendix"}]
        self.build(c);self.assertEqual(len(read_json(self.out/"page_sources.json")[1]["visuals"]),2)
    def test_rundown_or_count_exceeded(self):
        c=self.plan();c["budget_seconds"]=60
        with self.assertRaisesRegex(ValueError,"time"):self.build(c)
        c["expected_pages"]=3
        with self.assertRaisesRegex(ValueError,"page-count"):self.build(c,"count")
    def test_invalid_row_filter(self):
        c=self.plan();c["pages"][1]["table"]["rows"]=[2,0,1]
        with self.assertRaisesRegex(ValueError,"1-based"):self.build(c)
    def test_source_inventory(self):
        c=self.plan();c["inventory_only"]=True
        a=self.build(c)
        self.assertEqual(a["status"],"partial")
        self.assertTrue(read_json(self.out/"paper_index.json"))
        self.assertFalse((self.out/"briefing.pptx").exists())
    def test_lecture_check(self):
        c=self.plan();c["pages"][0]["notes"]=""
        with self.assertRaises(ValueError):self.build(c)

if __name__ == "__main__":
    unittest.main()
