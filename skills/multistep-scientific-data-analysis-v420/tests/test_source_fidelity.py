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

    def test_snapshot_and_stage_alias(self):
        import json
        import sqlite3
        import subprocess
        from contextlib import closing
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inp, out = root / "input", root / "out"
            inp.mkdir()
            (inp / "x.csv").write_text("id,val\nA,10\nB,20\nC,30\n", encoding="utf-8")
            with closing(sqlite3.connect(inp / "x.db")) as db:
                db.execute("CREATE TABLE x(id TEXT, val INTEGER)")
                db.executemany("INSERT INTO x VALUES (?, ?)", [("B",10), ("A",20), ("C",30)])
                db.commit()
            case = {"case_id":"S", "output_contract":{"required_files":["stage_checkpoints.json"],
                    "required_fields":["status","metrics_reconciled"]}}
            spec = {"case_id":"S", "primary_source":{"type":"file","file":"x.csv"},
                    "analyses":[{"id":"D","type":"describe","columns":["val"]}]}
            (inp / "case.json").write_text(json.dumps(case), encoding="utf-8")
            (root / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
            engine = Path(__file__).resolve().parents[1] / "scripts" / "pipeline_engine.py"
            result = subprocess.run([sys.executable, "-B", engine, "run", "--case", inp / "case.json",
                                     "--input", inp, "--output", out, "--work", root / "w",
                                     "--spec", root / "spec.json"], capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((out / "stage_checkpoints.json").read_bytes(), (out / "stage-checkpoints.json").read_bytes())
            self.assertFalse(json.loads((out / "result.json").read_text(encoding="utf-8"))["metrics_reconciled"])
