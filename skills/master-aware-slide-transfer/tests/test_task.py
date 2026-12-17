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
    from pptx.util import Inches,Pt
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE
    from PIL import Image
except ImportError as e:
    raise RuntimeError("install python-pptx and Pillow before running slide tests") from e
class Migration(Case):
    def deck(self,width=9):
        p=Presentation();p.slide_width=Inches(13.333);p.slide_height=Inches(7.5)
        s=p.slides.add_slide(p.slide_layouts[5]);s.shapes.title.text="Three regions"
        s.notes_slide.notes_text_frame.text="See table 2. Discuss the sampling limit."
        tab=s.shapes.add_table(3,2,Inches(.6),Inches(2.3),Inches(5.4),Inches(2.4)).table
        for i,r in enumerate([["Zone","mV"],["A","0.42"],["C","0.57"]]):
            for j,v in enumerate(r):
                c=tab.cell(i,j);c.text=v;c.text_frame.paragraphs[0].runs[0].font.size=Pt(19)
        a=Image.new("RGB",(540,290),"#32856e");a.save(self.root/"panel.png")
        q=s.shapes.add_picture(str(self.root/"panel.png"),Inches(7.5),Inches(2.1),width=Inches(5.1))
        q.crop_left=.08;q.crop_right=.07
        p.save(self.root/"old.pptx");tpl=Presentation()
        tpl.slide_width=Inches(width);tpl.slide_height=Inches(7)
        lay=tpl.slide_layouts[1];lay.name="Target seminar";lay.placeholders[0].width=Inches(width-1)
        lay.placeholders[1].width=Inches(width-1);lay.placeholders[1].height=Inches(4.5)
        tpl.slides.add_slide(lay).shapes.title.text="Template sample only"
        tpl.save(self.root/"new.pptx")
        return {"source":"old.pptx","template":"new.pptx","layout":"Target seminar","render":False,
                "reserve":[[0,6.55,width,.45]],"title_pt":25,"minimum_pt":11}
    def inspect_migration(self,width):
        cfg=self.deck(width);before=sha(self.root/"old.pptx");d=self.build(cfg)
        self.assertEqual(d["slides"],1)
        p=Presentation(self.out/"adapted.pptx")
        self.assertEqual(p.slide_width,Inches(width));s=p.slides[0]
        self.assertEqual(s.slide_layout.name,"Target seminar")
        self.assertEqual(s.shapes.title.text,"Three regions")
        self.assertEqual(s.shapes[1].table.cell(1,1).text,"0.42")
        self.assertEqual(s.shapes[2].image.blob,(self.root/"panel.png").read_bytes())
        self.assertAlmostEqual(s.shapes[2].crop_left,.08)
        self.assertEqual(s.notes_slide.notes_text_frame.text,"See table 2. Discuss the sampling limit.")
        self.assertEqual(before,sha(self.root/"old.pptx"))
        for s0 in s.shapes:
            self.assertLessEqual(s0.top+s0.height,Inches(6.55));self.assertLessEqual(s0.left+s0.width,p.slide_width+1)
        self.assertAlmostEqual(s.shapes[2].width/s.shapes[2].height,540/290,places=5)
    def test_a_nine_inches(self):self.inspect_migration(9)
    def test_b_ten_inches(self):self.inspect_migration(10)
    def test_c_twelve_inches(self):self.inspect_migration(12)
    def test_chart_keeps_source_data(self):
        cfg=self.deck();p=Presentation(self.root/"old.pptx")
        s=p.slides.add_slide(p.slide_layouts[5]);s.shapes.title.text="Measured voltage"
        c=CategoryChartData();c.categories=["A","B","C"];c.add_series("voltage",[1,2,7])
        s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED,Inches(.8),Inches(2),Inches(11.6),Inches(4.5),c)
        p.save(self.root/"old.pptx");r=self.build(cfg)
        d=Presentation(self.out/"adapted.pptx");self.assertEqual(len(d.slides),2)
        self.assertEqual(list(d.slides[1].shapes[1].chart.series[0].values),[1,2,7])
        self.assertEqual(len(read_json(self.out/"inheritance.json")),2)
    def test_reserved_title_conflict(self):
        cfg=self.deck();cfg.update(title_box=[0,6.5,7,.5])
        with self.assertRaises(ValueError):self.build(cfg)
    def test_inspection_mode(self):
        cfg=self.deck();cfg["inventory_only"]=True
        r=self.build(cfg);self.assertEqual(r["status"],"partial")
        self.assertTrue((self.out/"layouts.json").is_file());self.assertFalse((self.out/"adapted.pptx").exists())
    def test_unknown_layout(self):
        cfg=self.deck();cfg["layout"]="Nonexistent layout"
        with self.assertRaises(ValueError):self.build(cfg)
    def test_free_rectangle(self):
        from layout import free,intersect
        page=(0,0,1200,750);items=[(0,0,1200,85),(0,710,1200,40),(1000,0,200,750)]
        found=free(page,items)
        self.assertEqual(found,(0,85,1000,625))
        self.assertFalse(any(intersect(found,q) for q in items))

if __name__ == "__main__":
    unittest.main()
