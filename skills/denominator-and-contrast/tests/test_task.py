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
    def study(self,method="welch"):
        return {"source":"study.csv","id":"id","group":"g","levels":["B","A"],"missing":["","NA"],
                "comparisons":[{"name":"effect","value":"x","unit":"mV","test":method}]}
    def test_a_independent_order_and_missing(self):
        self.save("study.csv","id,g,x\n01,A,2\n02,B,7\n03,B,6\n04,A,1\n05,B,NA\n06,A,3\n07,B,8\n08,C,17\n")
        cfg=self.study();self.build(cfg)
        r=read_json(self.out/"estimates.json")[0]
        self.assertAlmostEqual(r["effect"],5)
        self.assertAlmostEqual(r["df"],4)
        self.assertEqual(r["rows_by_reason"],{"included":6,"missing_outcome":1,"other_level":1})
        cfg["levels"].reverse();self.build(cfg,"reverse")
        q=read_json(self.out/"estimates.json")[0]
        self.assertAlmostEqual(q["effect"],-5);self.assertAlmostEqual(r["p"],q["p"])
        self.assertAlmostEqual(r["ci"][0],-q["ci"][1])
    def test_b_pair_complete(self):
        self.save("study.csv","id,g,x\n01,A,3\n02,B,4\n01,B,7\n04,A,0\n02,A,2\n03,B,0\n04,B,1\n")
        self.build(self.study("paired_t"))
        r=read_json(self.out/"estimates.json")[0]
        self.assertEqual(r["level1"]["n"],3);self.assertEqual(r["rows_by_reason"]["unpaired"],1)
        self.assertAlmostEqual(r["effect"],7/3)
        r=self.build(self.study(),"misclassified")
        self.assertEqual(r["tested"],0)
    def test_c_multigroup(self):
        self.save("study.csv","g,x\n1,2\n2,7\n3,5\n1,5\n2,6\n3,2\n1,4\n2,9\n3,0\n")
        cfg={"source":"study.csv","group":"g","mode":"omnibus","rows_are_independent":True,"outcomes":["x"],"pairwise":True}
        d=self.build(cfg);self.assertEqual(d["contrasts"],3)
        r=read_json(self.out/"estimates.json")[0]
        self.assertEqual(r["n"],9);self.assertEqual(r["df1"],2)
        contrasts=read_json(self.out/"contrasts.json")
        self.assertTrue(all(0<=a["p"]<=a["p_adjusted"]<=1 for a in contrasts))
    def test_integer_and_binary(self):
        r=engine.infer([1]+[0]*9,[1]*11+[0]*3,"fisher",.95)
        self.assertAlmostEqual(r["p"],.0027594561852200836,places=11)
        self.assertAlmostEqual(engine.infer([1,2],[3,4],"permutation",.95)["p"],1/3)
        r=engine.infer([2,4,9,0],[1,4,4,0],"sign",.95)
        self.assertEqual((r["ties"],r["positive"],r["p"]),(2,2,.5))
    def test_holm_bh(self):
        d=[dict(p=x,family="a") for x in [.04,.01,.02]]+[dict(p=.02,family="b")]
        engine.adjust(d,"holm");self.assertEqual([v["p_adjusted"] for v in d],[.04,.03,.04,.02])
        engine.adjust(d,"bh");self.assertEqual([v["p_adjusted"] for v in d],[.04,.03,.03,.02])
    def test_zero_and_unknown_variance(self):
        for m,x,y in [("welch",[1,1],[3,3]),("paired_t",[1,2],[3,4]),("sign",[1],[1]),("fisher",[0,1],[2])]:
            with self.assertRaises(ValueError):engine.infer(x,y,m,.95)
        self.assertAlmostEqual(engine.probability(1,1),.5)
        self.assertAlmostEqual(engine.critical(.95,10),2.228138852,places=7)
    def test_duplicate_and_precision(self):
        for i,x in enumerate(["1,A,2","5,B,12.000000000000000000000001"]):
            self.save(f"{i}.csv","id,g,x\n1,A,7\n2,B,12\n3,B,11\n4,A,9\n"+x+"\n")
            cfg=self.study();cfg["source"]=f"{i}.csv"
            r=self.build(cfg,"different"+str(i))
            self.assertEqual(r["tested"],0)
            self.assertIn("withheld",read_json(self.out/"estimates.json")[0])
    def test_db_identity(self):
        self.save("study.csv","id,g,x\n1,A,0\n2,B,1\n3,B,3\n4,A,4\n")
        db=sqlite3.connect(self.root/"study.db")
        db.execute("CREATE TABLE obs (id TEXT,g TEXT,x REAL)")
        db.executemany("INSERT INTO obs VALUES(?,?,?)",[("3","B",1),("2","B",3),("4","A",4),("1","A",0)])
        db.commit();db.close()
        cfg=self.study();cfg["reference"]={"file":"study.db","table":"obs"}
        self.assertEqual(self.build(cfg)["status"],"needs_review")
        self.assertEqual(len(read_json(self.out/"discrepancies.json")["source_only"]),2)
        self.assertFalse((self.out/"estimates.json").exists())
    def test_profile_and_linear(self):
        self.save("s.csv","a,b\n1,4\n2,6\n3,7\n4,10\n5,11\n6,135\n")
        cfg={"mode":"profile","source":"s.csv","outcomes":["b"]}
        self.build(cfg);self.assertEqual(read_json(self.out/"estimates.json")[0]["groups"]["all"]["outside_fences"],1)
        cfg.update(mode="linear",x="a",rows_are_independent=True)
        self.build(cfg,"fit");r=read_json(self.out/"estimates.json")[0]
        self.assertEqual(r["n"],6);self.assertTrue(r["ci"][0]<r["slope"]<r["ci"][1])

if __name__ == "__main__":
    unittest.main()
