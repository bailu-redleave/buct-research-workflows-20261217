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
    def test_a_power_encoding_and_identifier(self):
        src="ref;reading;u;remark\n0007;0;mW;真零\n0008;750;μW;清楚\n0009;7.5e-4 W;;估读\n0010;ND;mW;未检出\n0011;-999;mW;未存\n0012;<3;µW;限值\n0013;1.0 V;mW;冲突\n"
        p=self.root/"output.txt";p.write_bytes(src.encode("gb18030"));h=sha(p)
        d=self.build({"source":{"file":"output.txt","encoding":"gb18030","delimiter":";"},"key":["ref"],
          "fields":{"reading":{"unit":"mW","unit_column":"u","missing":["-999"],"nondetect":["ND"]}}})
        rows=read_csv(self.out/"clean.csv")
        self.assertEqual(sha(p),h);self.assertEqual(rows[0]["raw:ref"],"0007")
        self.assertEqual([r["reading:value"] for r in rows],["0","0.75","0.75","","","<0.003"])
        self.assertEqual([r["reading:state"] for r in rows[3:]],["nondetect","missing","censored"])
        self.assertEqual(d["kept"],6);self.assertEqual(d["fields"]["reading"]["missing_n"],1)
        self.assertEqual(d["decisions"]["review_value"],1)
    def test_b_duplicate_direction_and_dates(self):
        self.save("log.csv","id,date,n\nJ2,2026-01-14,20 mg\n j2 ,2026-01-14,0.02g\nX2,2026-01-14,5 g\nX2,2026-01-14,0.5g\nF,2026-02-30,3 g\nB,2026-02-02,1.5 g\n")
        cfg={"source":"log.csv","key":["id","date"],"fold_key":True,"date_formats":{"date":"%Y-%m-%d"},
             "fields":{"n":{"unit":"mg","max":100}}}
        d=self.build(cfg)
        self.assertEqual((d["duplicate_groups"],d["conflict_groups"],d["kept"]),(2,1,2))
        self.assertEqual(d["fields"]["n"]["flagged"],1)
        self.assertEqual([r["decision"] for r in read_csv(self.out/"row_ledger.csv")],
                         ["keep","duplicate_of_2","conflict","conflict","review_key","keep"])
        v=sha(self.out/"clean.csv")
        other=self.build(cfg,"second")
        self.assertEqual(sha(self.out/"clean.csv"),v)
        self.assertEqual(d["files"],other["files"])
    def test_c_per_metric(self):
        self.save("pub.csv","row,metric,val,unit\n001,v,2.54,V\n001,d,300,μm\n002,v,2e3 mV,\n002,d,20,mm\n003,q,0,Hz\n")
        cfg={"source":"pub.csv","key":["row","metric"],"metric_column":"metric","value_column":"val",
          "by_metric":{"v":{"unit":"mV","unit_column":"unit"},"d":{"unit":"mm","unit_column":"unit"}}}
        d=self.build(cfg);r=read_csv(self.out/"clean.csv")
        self.assertEqual((d["status"],d["unmapped"],d["kept"]),("partial",1,4))
        self.assertEqual([x["val:value"] for x in r],["2540","0.3","2000","20"])
        self.assertEqual([x["source_row"] for x in r],["2","3","4","5"])
        self.assertEqual(read_csv(self.out/"unmapped.csv")[0]["source_row"],"6")
    def test_d_numeric_equivalence(self):
        from decimal import Decimal
        for unit,target,scale in [("μg / mL","mg/L",0),("kW","mW",6),("mV","V",-3),("µm","m",-6),("mg/L","g/L",-3),("mm","cm",-1),("ug","mg",-3),("kPa","MPa",-3),("%","1",-2),("µL","L",-6),("mA","uA",3),("mg/mL","ug/L",6)]:
            for m in range(-40,41):
                for e in range(-5,6):
                    source=str(109*m)+"e"+str(e)
                    a=engine.parse(source,unit,{"unit":target})
                    b=engine.parse(source+" "+unit,"",{"unit":target})
                    self.assertEqual(a,b);self.assertEqual(a[0],"ok")
                    self.assertEqual(Decimal(a[1]),Decimal(m*109).scaleb(e+scale))
    def test_missing_precision(self):
        for v,s in [("0","ok"),("-0.00","ok"),("≤1.30","censored"),(" -9 ","missing"),("ND","nondetect"),("1,000","review"),("1e9999","review"),("1.2 V","review")]:
            self.assertEqual(engine.parse(v,"mg",dict(unit="mg",missing=["-9"],nondetect=["ND"]))[0],s)
    def test_missing_column(self):
        self.save("bad.csv","id,z\na,2\n")
        with self.assertRaises(ValueError): self.build({"source":"bad.csv","key":["id"],"fields":{"missing":{}}})
        self.assertTrue((self.out/"failure.json").is_file())
    def test_multiline(self):
        self.save("sheet.csv",'id,comment,z\nA,"more\ntext",0\nB,x,2\n')
        self.build({"source":"sheet.csv","key":["id"],"fields":{"z":{}}})
        self.assertEqual([r["source_row"] for r in read_csv(self.out/"clean.csv")],["2","4"])
    def test_zeros_need_evidence(self):
        self.save("zero.csv","id,n\nz,0\n")
        with self.assertRaises(ValueError):self.build({"source":"zero.csv","key":["id"],"fields":{"n":{"missing":["0e9"]}}})
    def test_valid_header_only(self):
        self.save("none.csv","id,n\n")
        d=self.build({"source":"none.csv","key":["id"],"fields":{"n":{}}})
        self.assertEqual(d["kept"],0);self.assertIsNone(d["fields"]["n"]["missing_rate"])

if __name__ == "__main__":
    unittest.main()
