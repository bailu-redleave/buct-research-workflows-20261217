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

    def test_baseline_and_numeric_visits(self):
        from importlib.util import find_spec
        if not find_spec("matplotlib"):
            self.skipTest("Line charts require matplotlib")
        from viz_engine import _render_chart
        with tempfile.TemporaryDirectory() as tmp:
            points = [{"x": x, "y": y} for x,y in [("baseline", 5), ("1", 8), ("2", 7)]]
            cfg = dict(chart_type="line", x_col="x", y_col="y")
            result = _render_chart(cfg, points, Path(tmp))
            self.assertEqual([p["x"] for p in result["plot_data"]], ["baseline", "1", "2"])
            result = _render_chart(dict(cfg, x_axis_type="numeric"), points, Path(tmp))
            self.assertFalse(result["exported"])
