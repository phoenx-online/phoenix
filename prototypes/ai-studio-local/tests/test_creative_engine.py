import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from creative_engine import RECIPES, REQUIRED, ROLES, digest, metrics, review_state, run_demo
from server import FONT


class CreativeEngineTests(unittest.TestCase):
    def test_review_defaults_hold_and_binds_exact_digest(self):
        sha = "a" * 64
        evidence = {k: {"status": "VERIFIED", "ref": "fixture", "sha256": sha} for k in REQUIRED}
        approvals = [{"role": role, "actor": role, "decision": "APPROVE", "sha256": sha} for role in ROLES]
        self.assertEqual(review_state(sha, {}, []), "HOLD")
        self.assertEqual(review_state(sha, evidence, approvals), "SIMULATED_REVIEW_COMPLETE")
        self.assertEqual(review_state("b" * 64, evidence, approvals), "HOLD")
        self.assertEqual(review_state(sha, evidence, approvals[:-1]), "HOLD")
        approvals[1]["actor"] = approvals[0]["actor"]
        self.assertEqual(review_state(sha, evidence, approvals), "HOLD")
        evidence["sku_claims"]["status"] = "PENDING"
        self.assertEqual(review_state(sha, evidence, approvals), "HOLD")

    def test_analytics_missing_zero_and_invalid(self):
        self.assertIsNone(metrics(None)["net_sales_minor"])
        s = {"content_id": "DEMO", "source_status": "VERIFIED", "source_ref": "fixture",
             "window": "24h", "currency": "PHP", "views": 100, "clicks": 10,
             "fulfilled_orders": 2, "net_sales_minor": 10000, "ad_spend_minor": 2000}
        self.assertEqual(metrics(s)["roas"], 5)
        self.assertEqual(metrics(s)["ctr"], .1)
        self.assertIsNone(metrics(dict(s, ad_spend_minor=0))["roas"])
        self.assertEqual(metrics(dict(s, clicks=101))["status"], "NOT_VERIFIED")
        self.assertEqual(metrics(dict(s, net_sales_minor=True))["status"], "NOT_VERIFIED")

    def test_failure_cleanup_and_no_clobber(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "batch"
            with patch("creative_engine.subprocess.run", side_effect=RuntimeError("fixture failure")):
                with self.assertRaises(RuntimeError):
                    run_demo(dest)
            self.assertFalse(dest.exists())
            dest.mkdir()
            marker = dest / "keep"
            marker.write_text("keep")
            with self.assertRaises(FileExistsError):
                run_demo(dest)
            self.assertEqual(marker.read_text(), "keep")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe") and FONT.is_file(),
                         "FFmpeg, FFprobe and DejaVuSans required")
    def test_actual_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "batch"
            result = run_demo(output)
            self.assertEqual(json.loads((output / "manifest.json").read_text()), result)
            self.assertFalse(result["publication_enabled"])
            self.assertEqual(len(result["variants"]), len(RECIPES))
            for row in result["variants"]:
                self.assertEqual(row["sha256"], digest((output / row["file"]).read_bytes()))
                self.assertEqual(row["approval"], "HOLD")
                self.assertEqual(row["technical_probe"], "PASS")
                self.assertEqual(row["actual_provider_cost_cents"], 0)
                self.assertEqual(row["analytics"]["status"], "NOT_VERIFIED")
