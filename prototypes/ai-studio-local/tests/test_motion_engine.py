"""Synthetic only. Existing suite remains unchanged."""
import copy
from concurrent.futures import ThreadPoolExecutor
import json
import shutil
import sys
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import motion_engine as motion


class CatalogTests(unittest.TestCase):
    def test_inventory_and_all_layout_configs(self):
        catalog,palettes,_=motion.load_catalog()
        self.assertEqual(len(catalog),30)
        for category in motion.CATEGORIES:
            self.assertEqual(sum(row["category"]==category for row in catalog.values()),5)
        with tempfile.TemporaryDirectory() as tmp:
            for row in catalog.values():
                for palette in palettes.values():
                    for font in motion.FONTS:
                        for width,height in motion.FORMATS.values():
                            graph=motion.filter_graph(row,palette,font,width,height,Path(tmp))
                            self.assertIn("expansion=none",graph)
                            self.assertNotIn(row["headline"],graph)
                            self.assertIn("format=yuv420p",graph)

    def test_invalid_selection(self):
        for selection in (("../escape","midnight","sans",2),("hook-question","http://remote","sans",2),
                          ("hook-question","midnight","/tmp/font",2),("hook-question","midnight","sans",5),
                          ("hook-question","midnight","sans",True),([],"midnight","sans",2)):
            with self.subTest(selection=selection),self.assertRaises(ValueError):
                motion.selection(*selection)

    def test_catalog_rejects_duplicates_and_filter_injection(self):
        original=json.loads(motion.CATALOG.read_text())
        for change in ("duplicate","color","unknown"):
            data=copy.deepcopy(original)
            if change=="duplicate":
                data["templates"][1]=data["templates"][0]
            elif change=="color":
                data["palettes"]["midnight"]["bg"]="red,drawtext"
            else:
                data["templates"][0]["layout"]="exec"
            with tempfile.TemporaryDirectory() as tmp:
                p=Path(tmp)/"catalog.json";p.write_text(json.dumps(data))
                with patch.object(motion,"CATALOG",p),self.assertRaises(ValueError):
                    motion.load_catalog()


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe") and motion.FONT.is_file(),
                     "FFmpeg/FFprobe and fonts required")
class BatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dest=Path(self.tmp.name)/"bundle"

    def fake_render(self,*args):
        args[-1].write_bytes(b"synthetic test fixture")

    def test_manifest_remains_hold_and_no_overwrite(self):
        with patch.object(motion,"render",side_effect=self.fake_render):
            manifest=motion.run_demo(self.dest,"hook-question")
            self.assertFalse(manifest["publication_enabled"])
            self.assertEqual(manifest["provider_cost_cents"],0)
            self.assertEqual(len(manifest["variants"]),3)
            self.assertEqual({v["approval"] for v in manifest["variants"]},{"HOLD"})
            before=(self.dest/"manifest.json").read_bytes()
            with self.assertRaises(FileExistsError):
                motion.run_demo(self.dest,"hook-opening")
            self.assertEqual((self.dest/"manifest.json").read_bytes(),before)
        with patch.object(motion,"probe"):
            self.assertEqual(motion.verify_motion_bundle(self.dest)["status"],"PASS")

    def test_concurrent_same_destination(self):
        def attempt():
            try:
                motion.run_demo(self.dest,"hook-question")
                return "completed"
            except FileExistsError:
                return "refused"
        with patch.object(motion,"render",side_effect=self.fake_render):
            with ThreadPoolExecutor(max_workers=2) as pool:
                statuses=list(pool.map(lambda _:attempt(),range(2)))
        self.assertEqual(sorted(statuses),["completed","refused"])
        self.assertTrue((self.dest/"manifest.json").is_file())

    def test_failure_rolls_back(self):
        def broken(*args):
            self.fake_render(*args)
            raise RuntimeError("test failure")
        with patch.object(motion,"render",side_effect=broken),self.assertRaises(RuntimeError):
            motion.run_demo(self.dest,"hook-question")
        self.assertFalse(self.dest.exists())

    def test_invalid_template_no_output(self):
        with self.assertRaises(ValueError):
            motion.run_demo(self.dest,"../unsafe")
        self.assertFalse(self.dest.exists())

    def test_deny_changed_manifest_status_and_digest(self):
        with patch.object(motion,"render",side_effect=self.fake_render):
            manifest=motion.run_demo(self.dest,"hook-question")
        with patch.object(motion,"probe"):
            for changes in ("publish","cost","approval","analytics","path","duplicate","hash","catalog"):
                updated=copy.deepcopy(manifest)
                row=updated["variants"][0]
                if changes=="publish":
                    updated["publication_enabled"]=True
                elif changes=="cost":
                    updated["provider_cost_cents"]=1
                elif changes=="approval":
                    row["approval"]="APPROVED"
                elif changes=="analytics":
                    row["analytics"]={"status":"VERIFIED"}
                elif changes=="path":
                    row["file"]="../outside.mp4"
                elif changes=="duplicate":
                    updated["variants"][1]=row
                elif changes=="hash":
                    row["sha256"]="0"*64
                else:
                    updated["catalog_sha256"]="0"*64
                (self.dest/"manifest.json").write_text(json.dumps(updated))
                with self.subTest(changes=changes),self.assertRaises(ValueError):
                    motion.verify_motion_bundle(self.dest)
            (self.dest/"manifest.json").write_text(json.dumps(manifest))
            (self.dest/"9x16.mp4").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                motion.verify_motion_bundle(self.dest)

    def test_actual_motion_bundle(self):
        manifest=motion.run_demo(self.dest,"demo-texture",palette="botanical",font="serif")
        self.assertEqual(motion.verify_motion_bundle(self.dest)["variants_verified"],3)
        self.assertEqual({v["aspect_ratio"] for v in manifest["variants"]},set(motion.FORMATS))
        # Actual rendered frames must change during the entrance motion.
        frames=[subprocess.check_output(["ffmpeg","-hide_banner","-loglevel","error",
                    "-ss",t,"-i",str(self.dest/"9x16.mp4"),"-frames:v","1","-f","framemd5","-"],
                    timeout=15) for t in ("0.0","1.0")]
        self.assertNotEqual(frames[0].splitlines()[-1].split(b",")[-1],
                            frames[1].splitlines()[-1].split(b",")[-1])


if __name__=="__main__":
    unittest.main()
