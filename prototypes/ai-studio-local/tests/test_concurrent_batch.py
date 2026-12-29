"""Separate-process collision acceptance for the synthetic-only CLI."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server import FONT
from verify_preview import verify_bundle


class ConcurrentBatchTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe") and FONT.is_file(),
                         "FFmpeg, FFprobe and DejaVuSans required")
    def test_same_destination_one_batch_only(self):
        script = Path(__file__).resolve().parents[1] / "creative_engine.py"
        with tempfile.TemporaryDirectory() as root:
            dest = Path(root) / "race"
            command = [sys.executable, str(script), "--synthetic-demo", "--output", str(dest)]
            jobs = []
            try:
                for _ in range(2):
                    jobs.append(subprocess.Popen(command, stdout=subprocess.DEVNULL,
                                                 stderr=subprocess.PIPE))
                for job in jobs:
                    job.communicate(timeout=90)
                self.assertEqual(sorted(job.returncode for job in jobs), [0, 1])
                self.assertEqual(verify_bundle(dest)["variants_verified"], 3)
            finally:
                for job in jobs:
                    if job.poll() is None:
                        job.kill()
                        job.communicate()
