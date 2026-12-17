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
    def plan(self):
        return {"facts":"a.csv","row_key":["sample"],"group_by":["loc.zone"],
                "lookups":[{"name":"loc","source":"b.csv","left":["meter"],"right":["key"],"fields":["zone"]}],
                "missing":["","NA"],"metrics":[{"name":"mean_x","field":"x","op":"mean","unit":"mV"}],
                "plot":{"metric":"mean_x","title":"Voltage"}}
    def test_a_ambiguous_or_missing(self):
        self.save("a.csv","sample,meter,x\n01,A,2\n02,A,6\n03,C,3\n04,B,9\n05,D,11\n")
        self.save("b.csv","key,zone\nA,west\nC,south\nD,north\nD,north\nE,east\n")
        r=self.build(self.plan());self.assertEqual(r["eligible"],3)
        a=read_csv(self.out/"records.csv");self.assertEqual(len(a),5)
        self.assertEqual(a[3]["_status"],"loc.unmatched|unknown_group");self.assertEqual(a[4]["_status"],"loc.ambiguous_lookup|unknown_group")
        m=read_csv(self.out/"metrics.csv")
        self.assertEqual(sorted((q["n"],q["value"]) for q in m),[("1","3"),("2","4")])
        self.assertTrue(any(r["decision"]=="unused_lookup" for r in read_csv(self.out/"joins.csv")))
        self.assertEqual(r["chart"]["groups_rendered"],2)
    def test_b_missing_columns_keep_other_metrics(self):
        self.save("a.csv","sample,meter,x\n01,A,10\n02,A,NA\n03,B,3\n")
        self.save("b.csv","key,zone\nA,w\nB,e\n")
        plan=self.plan();plan["metrics"].append({"name":"total","field":"y","op":"sum"})
        r=self.build(plan);self.assertEqual(r["status"],"partial")
        m=read_csv(self.out/"metrics.csv")
        self.assertEqual(len(m),2)
        self.assertEqual(sum(int(r["missing"]) for r in m),1)
        self.assertEqual(sorted(r["records"] for r in m),["2","4"])
    def test_c_duplicate_left(self):
        self.save("a.csv","sample,meter,x\n01,A,10\n02,A,20\n02,A,30\n03,B,40\n04,,99\n")
        self.save("b.csv","key,zone\nA,N\nB,S\n,No\n")
        r=self.build(self.plan());self.assertEqual(r["eligible"],2)
        self.assertEqual([v["sample"] for v in read_csv(self.out/"eligible.csv")],["01","03"])
        cfg=self.plan();cfg["lookups"][0]["cardinality"]="one_to_one"
        self.assertEqual(self.build(cfg,"strict")["eligible"],1)
    def test_reference_identity_not_total(self):
        self.save("a.csv","sample,x\n001,7\n002,8\n003,9\n")
        self.save("b.csv","sample,x\n003,9.000\n002,7\n001,8\n")
        cfg=self.plan();cfg.update(lookups=[],group_by=[],reference={"source":"b.csv","fields":{"x":"number"}})
        r=self.build(cfg)
        self.assertEqual(r["comparisons_failed"],2);self.assertEqual(r["eligible"],1)
        self.assertEqual(read_csv(self.out/"metrics.csv")[0]["value"],"9")
    def test_named_fields_and_real_zero(self):
        self.save("a.csv","sample,x,q\n1,0,yes\n2,-2,yes\n3,2,yes\n4,11,no\n")
        self.save("report.md","Peak {{peak}}. Mean {{average}}. Pending {{lost}}.")
        cfg={"facts":"a.csv","row_key":["sample"],"template":"report.md","filter":[{"column":"q","allowed":["yes"]}],
             "metrics":[{"name":"average","op":"mean","field":"x"},{"name":"peak","op":"max","field":"x"}]}
        d=self.build(cfg)
        self.assertIn("Peak 2. Mean 0. Pending {{lost}}.",(self.out/"report.md").read_text(encoding="utf8"))
        self.assertEqual(d["status"],"needs_review")
    def test_gaps_across_measures(self):
        self.save("a.csv","sample,x,z\nA,1,0\nB,?,3\nC,,-5\n")
        cfg={"facts":"a.csv","row_key":["sample"],"metrics":[{"name":k,"op":"median","field":k} for k in ("x","z")]}
        self.build(cfg)
        a,b=read_csv(self.out/"metrics.csv")
        self.assertEqual((a["value"],a["invalid"],a["missing"],a["n"]),("1","1","1","1"))
        self.assertEqual((b["value"],b["n"]),("0","3"))
    def test_repeated_outputs(self):
        self.save("a.csv","sample,meter,x\n01,A,0\n02,A,8\n03,C,2\n")
        self.save("b.csv","key,zone\nA,core\nC,periphery\n")
        a=self.build(self.plan());b=self.build(self.plan(),"recheck")
        self.assertEqual(a["files"],b["files"])
    def test_no_cartesian_product(self):
        cfg=self.plan();cfg["lookups"][0]["cardinality"]="many_to_many"
        self.save("a.csv","sample,meter,x\n01,A,3\n")
        with self.assertRaises(ValueError):self.build(cfg)

if __name__ == "__main__":
    unittest.main()
