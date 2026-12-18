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

    def test_sql_duplicate_alias(self):
        import sqlite3
        from contextlib import closing
        from stats_engine import _run_analysis
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with closing(sqlite3.connect(root / "a.db")) as db:
                db.execute("CREATE TABLE t(id INTEGER, val INTEGER)")
                db.execute("INSERT INTO t VALUES (1, 7)")
                db.commit()
            job = dict(analysis_id="Q", analysis_type="sql_query", source_rel="a.db")
            r, errors, _ = _run_analysis(dict(job, sql="SELECT id AS x, val AS X FROM t"), root)
            self.assertEqual(r["status"], "failed")
            self.assertIn("Duplicate", str(errors))
            r, errors, _ = _run_analysis(dict(job, sql="SELECT id, val FROM t"), root)
            self.assertEqual(r["sample_rows"], [{"id": 1, "val": 7}])
