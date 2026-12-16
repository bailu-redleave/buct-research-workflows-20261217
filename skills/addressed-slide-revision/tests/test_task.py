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
    def deck(self):
        try:
            from pptx import Presentation
            from pptx.util import Inches
            from PIL import Image
        except ImportError as exc:raise AssertionError("integration tests need python-pptx and Pillow") from exc
        d=Presentation(); self.ids=[]
        for k,col in [("one","navy"),("two","teal")]:Image.new("RGB",(180,100),col).save(self.root/(k+".png"))
        for i in range(2):
            p=d.slides.add_slide(d.slide_layouts[6])
            shape=p.shapes.add_table(2,2,Inches(1),Inches(1),Inches(6),Inches(2))
            for r in range(2):
                for c in range(2): shape.table.cell(r,c).text="U & V"
            text=p.shapes.add_textbox(Inches(1),Inches(4),Inches(5),Inches(1))
            par=text.text_frame.paragraphs[0]
            for s,b in [("Rate",True),(" 7.0 mV",False)]:
                a=par.add_run();a.text=s;a.font.bold=b
            pic=p.shapes.add_picture(str(self.root/"one.png"),Inches(7),Inches(4),width=Inches(2))
            p.notes_slide.notes_text_frame.text="Retain this note"
            self.ids.append((shape.shape_id,text.shape_id,pic.shape_id))
        d.save(self.root/"deck.pptx")
    def edit(self,op):
        cfg={"source":"deck.pptx","render":False,"edits":[dict(slide=1,reason="test sheet, row 2",**op)]}
        return self.build(cfg)
    def test_a_cell_and_protected_parts(self):
        self.deck()
        original=engine.read_package(self.root/"deck.pptx")
        d=self.edit(dict(shape_id=self.ids[0][0],cell=[2,1],old="U & V",new="R < H & X"))
        after=engine.read_package(self.out/"revised.pptx")
        self.assertEqual(d["changed_slides"],[1])
        self.assertEqual([k for k,v in original.items() if v!=after[k]],["ppt/slides/slide1.xml"])
        a=after["ppt/slides/slide1.xml"]
        self.assertEqual(a.count(b"U &amp; V"),3);self.assertEqual(a.count(b"R &lt; H &amp; X"),1)
    def test_b_styled_text(self):
        self.deck()
        self.edit(dict(shape_id=self.ids[0][1],old="Rate 7.0",new="Peak 8.5",parts=["Peak"," 8.5"]))
        try:from pptx import Presentation
        except ImportError as exc:raise AssertionError("install python-pptx") from exc
        d=Presentation(self.out/"revised.pptx")
        rr=d.slides[0].shapes[1].text_frame.paragraphs[0].runs
        self.assertEqual([(x.text,x.font.bold) for x in rr],[("Peak",True),(" 8.5 mV",False)])
        self.assertEqual(d.slides[1].shapes[1].text,"Rate 7.0 mV")
        self.assertEqual(d.slides[0].notes_slide.notes_text_frame.text,"Retain this note")
    def test_c_cross_slide_shared_image(self):
        self.deck()
        self.edit(dict(shape_id=self.ids[0][2],image="two.png",expected_image_sha256=sha(self.root/"one.png")))
        data=engine.read_package(self.out/"revised.pptx")
        for i,part in enumerate(engine.slide_sequence(data)):
            by=engine.picture_map(data,part)
            self.assertEqual(by[str(self.ids[i][2])]["sha256"],sha(self.root/("one.png" if i else "two.png")))
    def test_stale_fails(self):
        self.deck()
        with self.assertRaisesRegex(ValueError,"old text"):
            self.edit(dict(shape_id=self.ids[0][0],cell=[1,1],old="Q",new="R"))
        self.assertFalse((self.out/"revised.pptx").exists())
    def test_bad_coordinate(self):
        self.deck()
        with self.assertRaisesRegex(ValueError,"outside"):self.edit(dict(shape_id=self.ids[0][0],cell=[3,1],old="U",new="Z"))
    def test_inventory_only(self):
        self.deck()
        report=self.build({"source":"deck.pptx","edits":[]})
        self.assertEqual(report["status"],"partial")
        self.assertEqual(len(read_json(self.out/"inventory.json")),2)
        self.assertFalse((self.out/"revised.pptx").exists())
    def test_never_flatten_styles(self):
        self.deck()
        with self.assertRaisesRegex(ValueError,"fragment"):
            self.edit(dict(shape_id=self.ids[0][1],old="Rate 7",new="Peak 8"))
    def test_two_changes_cannot_overlap(self):
        self.deck()
        op=dict(slide=1,shape_id=self.ids[0][1],reason="same range")
        with self.assertRaisesRegex(ValueError,"overlap"):
            self.build({"source":"deck.pptx","edits":[dict(op,old="Rat",new="Cat"),dict(op,old="ate",new="any")]})
    def test_fields_not_searchable(self):
        self.deck()
        deck=engine.read_package(self.root/"deck.pptx")
        src=deck["ppt/slides/slide1.xml"]
        raw=src.replace(b"</a:r><a:r>",b'</a:r><a:fld id="{008}"><a:t>4</a:t></a:fld><a:r>')
        self.assertNotEqual(raw,src)
        change={"shape_id":self.ids[0][1],"old":"Rate 7","new":"Peak 8","parts":["Peak"," 8"]}
        with self.assertRaisesRegex(ValueError,"old text"):engine.change(raw,[change])

if __name__ == "__main__":
    unittest.main()
