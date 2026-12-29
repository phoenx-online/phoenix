import copy
import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from creative_engine import RECIPES, metrics, run_demo
from editing_plan import PLAN_VERSION
from server import FONT
from verify_preview import VerificationError, verify_bundle


class BundleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.manifest = {"schema": "pcie.preview.v1", "environment": "LOCAL_SYNTHETIC_DEV",
                         "source_sha256": "b" * 64, "provider": "local_ffmpeg",
                         "max_cost_cents": 0, "publication_enabled": False, "variants": []}
        for name, recipe in RECIPES.items():
            raw = name.encode()
            (self.path / (name + ".mp4")).write_bytes(raw)
            self.manifest["variants"].append({
                "content_id": "DEMO-" + name, "format": name, "file": name + ".mp4",
                "sha256": hashlib.sha256(raw).hexdigest(),
                "duration_seconds": sum(s[1] for s in recipe),
                "plan": {"schema_version": PLAN_VERSION, "scenes": [
                    {"style": style, "seconds": seconds, "caption": caption}
                    for style, seconds, caption in recipe]},
                "renderer_job_id": "12345678-1234-1234-1234-123456789abc",
                "production_status": "TEST_PREVIEW", "technical_probe": "PASS",
                "approval": "HOLD", "actual_provider_cost_cents": 0, "analytics": metrics(None)})
        self.write(self.manifest)

    def write(self, data):
        (self.path / "manifest.json").write_text(json.dumps(data))

    def verify(self):
        with patch("verify_preview.probe_video") as mocked:
            result = verify_bundle(self.path)
            self.assertEqual(mocked.call_count, 3)
            return result

    def test_valid_fixture_remains_hold(self):
        result = self.verify()
        self.assertEqual(result["variants_verified"], 3)
        self.assertFalse(result["publication_enabled"])
        self.assertEqual(result["approval"], "HOLD")

    def test_rejects_altered_bytes(self):
        (self.path / "product_intro.mp4").write_bytes(b"altered")
        with self.assertRaises(VerificationError):
            self.verify()

    def test_rejects_path_traversal_and_duplicate_variant(self):
        for field, value in (("file", "../outside.mp4"), ("format", "educational_faq")):
            data = copy.deepcopy(self.manifest)
            data["variants"][0][field] = value
            self.write(data)
            with self.assertRaises(VerificationError):
                self.verify()

    def test_rejects_changed_approval_cost_and_claimed_analytics(self):
        for field, value in (("approval", "APPROVED"), ("actual_provider_cost_cents", 1),
                             ("analytics", {"status": "VERIFIED"})):
            data = copy.deepcopy(self.manifest)
            data["variants"][0][field] = value
            self.write(data)
            with self.assertRaises(VerificationError):
                self.verify()

    def test_rejects_publish_enabled_and_duplicate_json_keys(self):
        data = dict(self.manifest, publication_enabled=True)
        self.write(data)
        with self.assertRaises(VerificationError):
            self.verify()
        data = json.dumps(self.manifest).replace('"publication_enabled": false',
                                                  '"publication_enabled": true, "publication_enabled": false')
        (self.path / "manifest.json").write_text(data)
        with self.assertRaises(VerificationError):
            self.verify()

    def test_rejects_missing_extra_and_symlink(self):
        extra = self.path / "extra.txt"
        extra.write_text("unexpected")
        with self.assertRaises(VerificationError):
            self.verify()
        extra.unlink()
        target = self.path / "product_intro.mp4"
        target.unlink()
        with self.assertRaises(VerificationError):
            self.verify()
        target.symlink_to(self.path / "educational_faq.mp4")
        with self.assertRaises(VerificationError):
            self.verify()

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe") and FONT.is_file(),
                         "FFmpeg, FFprobe and DejaVuSans required")
    def test_actual_media_reprobe(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "new"
            run_demo(dest)
            self.assertEqual(verify_bundle(dest)["status"], "PASS")
