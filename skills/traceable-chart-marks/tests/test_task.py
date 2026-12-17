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
    def chart(self,kind="line"):
        return {"source":"series.csv","x":"time","y":"signal","series":"arm","kind":kind,
                "title":"Probe <A> & reference","x_label":"Time (s)","y_label":"Reading (mV)","missing":["","ND"]}
    def test_a_unordered_gap_and_series(self):
        self.save("series.csv","time,signal,arm\n4,30,A\n3,10,A\n2,ND,A\n1,0,A\n3,5,B\n2,9,B\n1,4,B\n")
        d=self.build(self.chart())
        self.assertEqual((d["valid"],d["marks"]),(6,6))
        self.assertEqual(d["series_n"],{"A":3,"B":3})
        rows=read_csv(self.out/"marks.csv")
        self.assertEqual([r["decision"] for r in rows[:4]],["raw","gap","raw","raw"])
        self.assertEqual([r["source_rows"] for r in rows[:4]],["5","4","3","2"])
        self.assertIn("6 / 7",(self.out/"caption.md").read_text(encoding="utf8"))
        tree=engine.ET.parse(self.out/"figure.svg")
        conn=[q for q in tree.iter() if q.tag.endswith("}line") and q.get("stroke-width")=="2.4" and float(q.get("x1"))<900]
        self.assertEqual(len(conn),3)
    def test_b_constant_and_incomplete(self):
        self.save("series.csv","time,signal,arm\n4,-7,A\n4,9,A\n,9,B\n2,4,\n3,ND,B\n2,5.2,A\nq,1,C\n2,2.3,B\n")
        d=self.build(self.chart("scatter"))
        self.assertEqual(d["valid"],4)
        self.assertEqual(d["marks"],4);self.assertEqual(d["states"]["missing_series"],1)
        self.assertTrue(any("constant x" in a for a in d["warnings"]))
        self.assertEqual(d["status"],"needs_review")
    def test_c_bar_duplicates(self):
        self.save("series.csv","time,signal,arm\nsouth,7,A\nsouth,9,A\nnorth,-1,A\nnorth,0,B\n")
        cfg=self.chart("bar")
        with self.assertRaises(ValueError):self.build(cfg)
        cfg.update(duplicates="mean",order=["north","south"])
        r=self.build(cfg,"revised")
        marks=read_csv(self.out/"marks.csv");self.assertEqual(r["valid"],4)
        self.assertEqual(r["marks"],3);self.assertEqual(sum(int(q["n"]) for q in marks),4)
        self.assertEqual(next(q for q in marks if q["decision"]=="mean")["y"],"8.0")
        self.assertEqual(sum(q["decision"]=="gap" for q in marks),1)
        self.assertTrue(any(q["mark_id"] and float(q["y"])==0 for q in marks))
    def test_no_valid_points(self):
        self.save("series.csv","time,signal,arm\n0,ND,A\n1,,A\n")
        self.assertEqual(self.build(self.chart())["status"],"partial")
        self.assertFalse((self.out/"figure.svg").exists())
    def test_reproduction_xml_escaping(self):
        self.save("series.csv","time,signal,arm\n0,-2.1,X&Y\n1,4.5,X&Y\n")
        cfg=self.chart()
        first=self.build(cfg);a=sha(self.out/"figure.svg")
        self.build(cfg,"redo");self.assertEqual(sha(self.out/"figure.svg"),a)
        self.assertIn("X&amp;Y",(self.out/"figure.svg").read_text(encoding="utf8"))
        self.assertEqual(first["states"],{"valid":2})
    def test_missing_grid(self):
        self.save("series.csv","time,signal,arm\n0,3,A\n2,7,A\n1,1,B\n2,4,B\n")
        self.build(dict(self.chart(),common_grid=True));rows=read_csv(self.out/"marks.csv")
        self.assertEqual(len(rows),6);self.assertEqual(sum(q["decision"]=="gap" for q in rows),2)
    def test_extreme_domain(self):
        for x in ([0,0],[5.0],[1e-8,1.6e-7],[-3e11,3e11],[-60,-1],[-1e-90,4e-89]):
            lo,hi,ticks=engine.axes(x)
            self.assertLessEqual(lo,min(x));self.assertGreaterEqual(hi,max(x))
            self.assertGreater(hi,lo);self.assertEqual(ticks,sorted(set(ticks)))
    def test_sqlite_and_replicates(self):
        db=sqlite3.connect(self.root/"meter.sqlite")
        db.execute("CREATE TABLE readings(time REAL, signal REAL,arm TEXT)")
        db.executemany("INSERT INTO readings VALUES(?,?,?)",[(1,2,"arm"),(1,4,"arm"),(2,None,"arm")])
        db.commit();db.close()
        cfg=self.chart();cfg["source"]={"file":"meter.sqlite","table":"readings"}
        a=self.build(cfg);self.assertEqual(a["marks"],2)
        cfg["duplicates"]="error"
        with self.assertRaises(ValueError):self.build(cfg,"check")

if __name__ == "__main__":
    unittest.main()
