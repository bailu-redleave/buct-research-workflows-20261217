#!/usr/bin/env python3
"""Comprehensive v4.1.0 tests for figure-text-bilingual-fixer:
0-1000 grid overlay, deterministic prompt (--mode edit / --mode repair / --subset / >8 multi-pass),
inspect (diff_heatmap.png, diff_metrics.json, 3x audit_sheet.png, crops/<id>_compare.png),
composite via bbox_1000 (outside_changed_pixels == 0), spotless /app/output hygiene,
observations merge into label_verification.json/.md, Track B median-tone sampling, and stdout <= 40L."""
from __future__ import annotations

import sys
sys.dont_write_bytecode = True

import contextlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

SKILL_DIR = Path(__file__).resolve().parent.parent
ENGINE = SKILL_DIR / "scripts" / "label_fix_guard.py"
sys.path.insert(0, str(SKILL_DIR / "scripts"))
import typeset as ts


def _make_figure(path: Path, size: tuple[int, int] = (640, 260)):
    try:
        with contextlib.redirect_stdout(sys.stderr):
            from PIL import Image, ImageDraw
    except ImportError as exc:
        raise RuntimeError(f"Missing rendering dependency: {exc.name}") from exc
    im = Image.new("RGB", size, (244, 246, 248))
    d = ImageDraw.Draw(im)
    # Central protected curve & arrow
    d.line((260, 130, 380, 130), fill=(25, 100, 150), width=5)
    d.polygon([(374, 120), (394, 130), (374, 140)], fill=(25, 100, 150))
    d.rectangle([24, 56, 240, 196], outline=(80, 95, 110), width=2)
    d.text((48, 110), "Catalyst (10 um)", fill=(20, 25, 35))
    d.rectangle([410, 56, 616, 196], outline=(80, 95, 110), width=2)
    d.text((430, 110), "Guage 25 oC", fill=(20, 25, 35))
    im.save(path, dpi=(150, 150))


def _make_drifted_rev(src: Path, dst: Path):
    try:
        with contextlib.redirect_stdout(sys.stderr):
            from PIL import Image, ImageDraw
    except ImportError as exc:
        raise RuntimeError(f"Missing rendering dependency: {exc.name}") from exc
    with Image.open(src) as raw:
        im = raw.convert("RGB")
    # Global VAE color shift across entire canvas
    im = im.point(lambda v: max(0, min(255, v - 8 if v > 15 else v + 8)))
    d = ImageDraw.Draw(im)
    d.rectangle([32, 68, 230, 184], fill=(236, 238, 240))
    d.text((44, 110), "Catalyst (10 um)", fill=(15, 20, 30))
    d.rectangle([418, 68, 608, 184], fill=(236, 238, 240))
    d.text((428, 110), "Gauge 25 C", fill=(15, 20, 30))
    im.save(dst)


class TestBilingualFixerV41(unittest.TestCase):
    def test_current_observations_override_outdated_verification(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp, work, out = (root / path for path in ("in", "work", "out"))
            for path in (inp, work, out):
                path.mkdir()
            _make_figure(inp / "original.png")
            _make_drifted_rev(inp / "original.png", out / "figure.png")
            (inp / "case.json").write_text('{"case_id":"review"}', encoding="utf-8")
            spec = {"case_id": "review", "requested_language_mode": "en", "font_rules_followed": True,
                    "non_target_graphics_preserved": True, "labels": [
                        {"label_id": "L1", "original_text": "10 um", "expected_text": "10 μm",
                         "observed_text": "10 μm", "verified_in_figure": True, "box": [32, 68, 230, 184]},
                        {"label_id": "L2", "original_text": "Guage", "expected_text": "Gauge",
                         "verified_in_figure": True, "box": [418, 68, 608, 184]}]}
            obs = {"labels": [{"label_id": "L1", "observed_text": "10 mm", "symbol_unit_ok": False},
                              {"label_id": "L2", "observed_text": "Gauge", "exact_match": True}]}
            for name, data in (("spec.json", spec), ("obs.json", obs)):
                (work / name).write_text(json.dumps(data), encoding="utf-8")
            result = subprocess.run([sys.executable, "-B", str(ENGINE), "build", "--strict", "--spec", work / "spec.json",
                                     "--observations", work / "obs.json", "--case", inp / "case.json",
                                     "--input", inp, "--work", work, "--output", out], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            audit = json.loads((out / "labels_check.json").read_text(encoding="utf-8"))
            self.assertEqual(audit["labels_verified_count"], 1)
            self.assertEqual(audit["labels"][0]["observed_text"], "10 mm")
            self.assertEqual([row["status"] for row in audit["labels"]], ["pending", "verified"])

    def test_prompt_edit_repair_subset_and_multipass_flag(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp, work, out = root / "in", root / "work", root / "out"
            inp.mkdir(); work.mkdir(); out.mkdir()
            _make_figure(inp / "original.png")

            # Spec with 9 labels -> triggers multi_pass_recommended=True!
            labels = [
                {
                    "label_id": "L01",
                    "region_hint": "Left panel callout",
                    "original_text": "Catalyst (10 um)",
                    "expected_text": "Catalyst (10 μm, 1.20×10⁻³ mW)",
                    "bbox_1000": [40, 230, 370, 740],
                    "safe_expansion_direction": "up",
                    "verified_in_figure": False,
                },
                {
                    "label_id": "L02",
                    "region_hint": "Right panel instrument label",
                    "original_text": "Guage 25 oC",
                    "expected_text": "Gauge (25 °C, p < 0.001, 95% CI)",
                    "bbox_1000": [645, 230, 960, 740],
                    "safe_expansion_direction": "right",
                    "verified_in_figure": False,
                },
            ] + [
                {
                    "label_id": f"L{i:02d}",
                    "original_text": f"Old{i}",
                    "expected_text": f"New{i}",
                    "bbox_1000": [100, 100, 200, 150],
                    "verified_in_figure": False,
                }
                for i in range(3, 10)
            ]
            spec = {
                "case_id": "G04_PROMPT_V41",
                "requested_language_mode": "en",
                "labels": labels,
            }
            sp = work / "labels-spec.json"
            sp.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")

            # 1) Full edit prompt -> multi_pass_recommended=True + English lock + atomic unit lock + symbol spotlight
            p1 = work / "edit_prompt_r1.txt"
            r1 = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "prompt", "--spec", str(sp), "--mode", "edit", "--source", str(inp / "original.png"), "--out", str(p1)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
            self.assertLessEqual(len(r1.stdout.splitlines()), 40)
            txt1 = p1.read_text(encoding="utf-8")
            self.assertIn("ENGLISH-ONLY HARD LOCK", txt1)
            self.assertIn("NEVER the 0-1000 coordinate grid", txt1)
            self.assertIn("bbox_1000=[40, 230, 370, 740]", txt1)
            self.assertIn("safe_expansion=up", txt1)
            self.assertIn("1.20×10⁻³ mW", txt1)
            self.assertIn("p < 0.001", txt1)
            self.assertIn("95% CI", txt1)
            meta1 = json.loads(p1.with_suffix(".meta.json").read_text(encoding="utf-8"))
            self.assertTrue(meta1["multi_pass_recommended"])
            self.assertEqual(len(meta1["selected_ids"]), 9)

            # 2) Subset pass: --subset L01,L02 locks L03..L09!
            p_sub = work / "edit_prompt_sub.txt"
            r_sub = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "prompt", "--spec", str(sp), "--mode", "edit", "--subset", "L01,L02", "--out", str(p_sub)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r_sub.returncode, 0, r_sub.stdout + r_sub.stderr)
            meta_sub = json.loads(p_sub.with_suffix(".meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta_sub["selected_ids"], ["L01", "L02"])
            self.assertEqual(len(meta_sub["locked_ids"]), 7)
            self.assertIn("LOCKED [L03]", p_sub.read_text(encoding="utf-8"))

            # 3) Surgical repair pass: L02 verified -> locked; L01 failed ('10 um' flaw) -> targeted ONLY!
            obs_p = work / "observations.json"
            obs_p.write_text(
                json.dumps({
                    "labels": [
                        {
                            "label_id": "L01",
                            "observed_text": "Catalyst (10 um, 1.20x10-3 mW)",
                            "symbol_unit_ok": False,
                            "language_ok": True,
                            "layout_readability_ok": True,
                            "verified_in_figure": False,
                            "notes": "Rendered 'um' instead of Greek 'μm' and dropped superscript minus.",
                        },
                        {
                            "label_id": "L02",
                            "observed_text": "Gauge (25 °C, p < 0.001, 95% CI)",
                            "symbol_unit_ok": True,
                            "language_ok": True,
                            "layout_readability_ok": True,
                            "verified_in_figure": True,
                        },
                    ] + [
                        {"label_id": f"L{i:02d}", "observed_text": f"New{i}", "verified_in_figure": True}
                        for i in range(3, 10)
                    ]
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            p2 = work / "edit_prompt_r2.txt"
            r2 = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "prompt", "--spec", str(sp), "--mode", "repair", "--observations", str(obs_p), "--out", str(p2)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
            txt2 = p2.read_text(encoding="utf-8")
            self.assertIn("SURGICAL REPAIR PASS", txt2)
            self.assertIn("LOCKED [L02]", txt2)
            self.assertIn("Rendered 'um' instead of Greek 'μm'", txt2)
            meta2 = json.loads(p2.with_suffix(".meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta2["selected_ids"], ["L01"])
            self.assertIn("L02", meta2["locked_ids"])

    def test_full_track_a_loop_grid_inspect_composite_bbox1000_and_output_hygiene(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp, work, out = root / "in", root / "work", root / "out"
            inp.mkdir(); work.mkdir(); out.mkdir()
            _make_figure(inp / "original.png")
            rev1 = work / "rev1"
            rev1.mkdir()
            _make_drifted_rev(inp / "original.png", rev1 / "corrected_figure.png")

            case_obj = {
                "case_id": "G04_TRACK_A_V41",
                "output_contract": {
                    "required_fields": ["case_id", "status", "output_image", "label_verification", "non_target_fidelity"],
                    "required_files": ["corrected_figure.png", "label_verification.json", "label_verification.md", "result.json"],
                },
            }
            (inp / "case.json").write_text(json.dumps(case_obj), encoding="utf-8")
            (inp / "task.md").write_text("请修正图中英文标签拼写与符号，保持英文版本输出。", encoding="utf-8")
            (inp / "terms.json").write_text(
                json.dumps({"terms": [
                    {"source": "Catalyst (10 um)", "target": "Catalyst (10 μm)"},
                    {"source": "Guage 25 oC", "target": "Gauge 25 °C"},
                ]}),
                encoding="utf-8",
            )

            # Stage 0: init -> 0-1000 grid_overlay.png
            r_init = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "init", "--case", str(inp / "case.json"), "--input", str(inp), "--work", str(work), "--output", str(out)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r_init.returncode, 0, r_init.stdout + r_init.stderr)
            self.assertLessEqual(len(r_init.stdout.splitlines()), 40)
            self.assertTrue((work / "grid_overlay.png").is_file())
            idx = json.loads((work / "material-index.json").read_text(encoding="utf-8"))
            self.assertEqual(idx["source_image"]["grid_norm_step"], 100)
            self.assertEqual(idx["output_image_name"], "corrected_figure.png")

            # Stage 1: spec using bbox_1000 (NO manual pixel box!)
            spec = {
                "case_id": "G04_TRACK_A_V41",
                "output_image": "corrected_figure.png",
                "edit_mode": "model_composite",
                "composite_report": "composite_report.json",
                "requested_language_mode": "en",
                "font_rules_followed": True,
                "non_target_graphics_preserved": True,
                "protected_boxes": [[255, 115, 398, 145]],
                "labels": [
                    {
                        "label_id": "L01",
                        "original_text": "Catalyst (10 um)",
                        "expected_text": "Catalyst (10 μm)",
                        "bbox_1000": [45, 250, 365, 720],
                        "safe_expansion_direction": "up",
                        "verified_in_figure": True,
                    },
                    {
                        "label_id": "L02",
                        "original_text": "Guage 25 oC",
                        "expected_text": "Gauge 25 °C",
                        "bbox_1000": [650, 250, 955, 720],
                        "safe_expansion_direction": "right",
                        "verified_in_figure": True,
                    },
                ],
            }
            sp = work / "labels-spec.json"
            sp.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")

            # Stage 3a: inspect raw drifted rev1 -> diff_heatmap, diff_metrics, 3x audit_sheet + crops/<id>_compare.png
            r_ins = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "inspect", "--source", str(inp / "original.png"), "--edited", str(rev1 / "corrected_figure.png"), "--spec", str(sp), "--work", str(rev1)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r_ins.returncode, 0, r_ins.stdout + r_ins.stderr)
            self.assertLessEqual(len(r_ins.stdout.splitlines()), 40)
            self.assertTrue((rev1 / "diff_heatmap.png").is_file())
            self.assertTrue((rev1 / "diff_metrics.json").is_file())
            self.assertTrue((rev1 / "audit_sheet.png").is_file())
            self.assertTrue((rev1 / "crops" / "L01_compare.png").is_file())
            self.assertTrue((rev1 / "crops" / "L02_compare.png").is_file())
            self.assertTrue((rev1 / "observations.template.json").is_file())
            dm_raw = json.loads((rev1 / "diff_metrics.json").read_text(encoding="utf-8"))
            self.assertTrue(dm_raw["non_target_drift_high"])
            self.assertGreater(dm_raw["outside_changed_pixels"], 50000)

            # Stage 3b: composite restores zero outside drift!
            r_comp = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "composite", "--source", str(inp / "original.png"), "--edited", str(rev1 / "corrected_figure.png"), "--spec", str(sp), "--output", str(out / "corrected_figure.png"), "--work", str(work), "--feather", "3", "--tone-match"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r_comp.returncode, 0, r_comp.stdout + r_comp.stderr)
            self.assertLessEqual(len(r_comp.stdout.splitlines()), 40)
            dm_after = json.loads((work / "diff_metrics.json").read_text(encoding="utf-8"))
            self.assertEqual(dm_after["outside_changed_pixels"], 0)
            self.assertEqual(dm_after["outside_changed_pct"], 0.0)
            self.assertEqual(dm_after["outside_luma_corr"], 1.0)
            self.assertEqual(dm_after["outside_ssim"], 1.0)

            # Plant stray draft & wrong-language copy in /app/output to verify hygiene cleanup!
            (out / "model_edited.png").write_bytes((out / "corrected_figure.png").read_bytes())
            (out / "figure_zh.png").write_bytes((out / "corrected_figure.png").read_bytes())

            obs_p = rev1 / "observations.json"
            obs_p.write_text(
                json.dumps({"labels": [
                    {"label_id": "L01", "observed_text": "Catalyst (10 μm)", "verified_in_figure": True},
                    {"label_id": "L02", "observed_text": "Gauge 25 °C", "verified_in_figure": True},
                ]}, ensure_ascii=False),
                encoding="utf-8",
            )

            # Stage 4: build + verify
            r_bld = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "build", "--spec", str(sp), "--case", str(inp / "case.json"), "--input", str(inp), "--work", str(work), "--output", str(out), "--observations", str(obs_p), "--strict"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r_bld.returncode, 0, r_bld.stdout + r_bld.stderr)
            self.assertLessEqual(len(r_bld.stdout.splitlines()), 40)

            # Stray draft & wrong-language copy cleaned! Only corrected_figure.png remains!
            self.assertFalse((out / "model_edited.png").exists())
            self.assertFalse((out / "figure_zh.png").exists())
            self.assertTrue((out / "corrected_figure.png").is_file())
            self.assertTrue((out / "label_verification.json").is_file())
            self.assertTrue((out / "label_verification.md").is_file())
            self.assertTrue((out / "labels_check.json").is_file())
            md_txt = (out / "label_verification.md").read_text(encoding="utf-8")
            self.assertIn("Catalyst (10 μm)", md_txt)
            self.assertIn("Gauge 25 °C", md_txt)

            res = json.loads((out / "result.json").read_text(encoding="utf-8"))
            self.assertEqual(res["status"], "completed")
            self.assertEqual(res["output_image"], "corrected_figure.png")
            self.assertEqual(res["non_target_fidelity"]["outside_changed_pixels"], 0)

            rv = subprocess.run([sys.executable, "-B", str(out / "verify_labels_fix.py"), str(out)], capture_output=True, text=True)
            self.assertEqual(rv.returncode, 0, rv.stdout + rv.stderr)

    def test_track_b_auto_median_background_sampling(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            src = p / "orig.png"
            _make_figure(src)
            spec = {
                "font_file": "AUTO_LATIN",
                "requested_language_mode": "en",
                "protected_boxes": [[255, 115, 398, 145]],
                "labels": [
                    {
                        "label_id": "L01",
                        "original_text": "Catalyst (10 um)",
                        "expected_text": "Rate 1.20×10⁻³ mW (p < 0.001)",
                        "box": [32, 68, 232, 184],
                        "background": "auto",
                    }
                ],
            }
            rep = ts.compose(src, spec, p / "out.png")
            self.assertEqual(rep["regions"][0]["label_id"], "L01")
            self.assertIn("1.20×10⁻³ mW", rep["regions"][0]["text"])
            self.assertIn("p < 0.001", rep["regions"][0]["text"])

    def test_normalized_boxes_stay_inside_last_grid_cell(self):
        for w, h in [(4096, 3072), (6000, 4000), (8000, 8000)]:
            box = ts.px_to_bbox_1000([w-1, h-1, w, h], w, h)
            self.assertEqual(box, [999, 999, 1000, 1000])
            left, top, right, bottom = ts.bbox_1000_to_px(box, w, h)
            self.assertEqual((right, bottom), (w, h))
            self.assertTrue(left < right and top < bottom)
        self.assertEqual(ts.px_to_bbox_1000([0, 0, 40, 30], 80, 60), [0, 0, 500, 500])


if __name__ == "__main__":
    unittest.main()
