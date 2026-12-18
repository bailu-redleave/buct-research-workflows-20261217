"""Regression checks for delivery status and source fidelity."""
import sys
sys.dont_write_bytecode = True
from pathlib import Path
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from core_guardrails import map_status_to_enum


class FidelityChecks(unittest.TestCase):
    def test_binary_contract_order(self):
        for order in (["completed", "failed"], ["failed", "completed"]):
            self.assertEqual(map_status_to_enum("partial", order), "failed")
            self.assertEqual(map_status_to_enum("answered", order), "completed")
        self.assertEqual(map_status_to_enum("partial", ["failed", "partial"]), "partial")

    def test_split_shared_units(self):
        import csv
        from clean_engine import _execute_table_cleaning
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "power.csv").write_text("id,p,r,unit\n001,10,50,mW\n", encoding="utf-8")
            rules = [{"column": c, "unit_column": "unit", "target_unit": u,
                      "unit_conversions": {"mW": k}} for c,u,k in [("p","W","0.001"),("r","mW","1")]]
            plan = {"table_rel": "power.csv", "column_rules": rules}
            _execute_table_cleaning(root, root, plan, [])
            with (root / "power_cleaned.csv").open(encoding="utf-8") as stream:
                row = next(csv.DictReader(stream))
            self.assertEqual((row["p"], row["p_unit"], row["r"], row["r_unit"]), ("0.01","W","50","mW"))
            self.assertEqual(row["unit"], "mW")
