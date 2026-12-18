import sys, unittest, tempfile, sqlite3, math
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import ppt_engine as e

class Integrity(unittest.TestCase):
    def test_chart_separators_are_column_consistent(self):
        import evidence as ev
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            cfg = dict(source_rel="v.tsv", category="group", series=["v","w"])
            f = p / "v.tsv"
            f.write_text("group\tv\tw\nA\t1,25\t1,234.56\nB\t0,75\t2,000\n", encoding="utf-8")
            self.assertEqual(ev.chart_rows(p,cfg)["values"], {"v":[1.25,.75],"w":[1234.56,2000]})
            f.write_text("group\tv\tw\nA\t1,234\t1,234\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"ambiguous"):
                ev.chart_rows(p,cfg)
            cfg["decimal_separator"] = {"v":",","w":"."}
            self.assertEqual(ev.chart_rows(p,cfg)["values"], {"v":[1.234],"w":[1234]})

    def test_power_prefix(self):
        import evidence as ev
        self.assertEqual(ev.quantities("5 mW and 5 MW"),[("5","mW"),("5","MW")])
        anchor=dict(source_rel="a",locator="L1",quote="Power 5 mW")
        with self.assertRaises(ValueError):ev.check_slide(dict(title="Power 5 MW",source_anchors=[anchor]),{"a":"Power 5 mW"},Path("."))

    def test_inequalities(self):
        import evidence as ev
        anchor=dict(source_rel="a",locator="L1",quote="p < 0.05")
        for line in ["p > 0.05","p ≤ 0.05"]:
            with self.assertRaises(ValueError):ev.check_slide(dict(title=line,source_anchors=[anchor]),{"a":"p < 0.05"},Path("."))
        ev.check_slide(dict(title="p < 0.05",source_anchors=[anchor]),{"a":"p < 0.05"},Path("."))

    def test_no_chart_underflow(self):
        import evidence as ev
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/"v.csv").write_bytes(b"group,v\nA,1e-400\n")
            with self.assertRaises(ValueError):ev.chart_rows(p,dict(source_rel="v.csv",category="group",series=["v"]))
