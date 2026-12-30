"""Local synthetic timeline acceptance. No external media or provider."""
import copy
import json
import re
import shutil
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import timeline_engine as tl


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.rows=[{"id":tid,"start_ms":start,"end_ms":start+1250,"text":text}
                   for tid,start,text in tl.TAKES]
        self.fixture={"source_sha256":"a"*64,"transcript_origin":"KNOWN_SYNTHETIC_SCRIPT_NOT_ASR",
                      "transcript":self.rows}
        self.spans=[{"start_ms":0,"end_ms":900},{"start_ms":2000,"end_ms":4900},
                    {"start_ms":6000,"end_ms":8900},{"start_ms":10000,"end_ms":12000}]

    def test_duplicate_keeps_last_and_remaps(self):
        plan=tl.propose(self.fixture,self.spans)
        self.assertEqual([r["id"] for r in plan["cuts"]],["take-2","take-3"])
        self.assertEqual([r["id"] for r in plan["removed_duplicate_takes"]],["take-1"])
        self.assertEqual(plan["cuts"][0]["output_start_ms"],2000)
        self.assertEqual(plan["subtitles"][0]["start_ms"],2250)
        self.assertEqual(plan["subtitles"][1]["text"],"Tingnan ang demo.")
        self.assertTrue(all(x["start_ms"]<x["end_ms"]<=plan["duration_ms"] for x in plan["subtitles"]))
        self.assertFalse(plan["publication_enabled"])
        self.assertEqual(plan["plan_status"],"REVIEW_REQUIRED")
        self.assertIn(b"00:00:02,250 -->",tl.srt(plan))

    def test_silence_evidence_is_required_for_cut_boundaries(self):
        with self.assertRaises(ValueError):
            tl.propose(self.fixture,[{"start_ms":0,"end_ms":900}])

    def test_no_semantic_dedup(self):
        # Different wording is retained; never inferred to be the same claim.
        updated=copy.deepcopy(self.fixture)
        updated["transcript"][0]["text"]="Read the label."
        plan=tl.propose(updated,self.spans)
        self.assertEqual(len(plan["cuts"]),3)
        self.assertEqual(plan["removed_duplicate_takes"],[])


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe") and tl.FONT.is_file(),
                     "FFmpeg and fonts required")
class BundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.root.cleanup)
        cls.reference=Path(cls.root.name)/"fixture"
        cls.prepared=tl.prepare(cls.reference)
        cls.rendered=Path(cls.root.name)/"rendered"
        tl.render_reviewed(cls.reference,cls.rendered,cls.prepared["plan_sha256"])

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fixture=Path(self.tmp.name)/"raw"
        shutil.copytree(self.reference,self.fixture)
        self.out=Path(self.tmp.name)/"output"
        self.plan_sha=self.prepared["plan_sha256"]

    def fake_render(self,*args):
        args[-1].write_bytes(b"test fixture media")

    def test_actual_three_formats_original_and_subtitles(self):
        result=tl.verify(self.reference,self.rendered)
        self.assertTrue(result["original_unchanged"])
        self.assertEqual(result["variants_verified"],3)
        self.assertTrue(result["subtitles_verified"])
        self.assertEqual(result["approval"],"HOLD")
        self.assertLess(result["preview_duration_ms"],result["source_duration_ms"])
        self.assertEqual(tl.file_digest(self.reference/"source.mp4"),self.prepared["source_sha256"])
        # Actual AAC audio contains a signal, not just an empty audio stream.
        for ratio in tl.FORMATS:
            target=self.rendered/(ratio.replace(":","x")+".mp4")
            log=tl.ffmpeg(["-i",str(target),"-vn","-af","volumedetect","-f","null","-"],
                          loglevel="info",timeout=15).stderr.decode()
            peak=float(re.search(r"max_volume: (-?[0-9.]+) dB",log).group(1))
            self.assertGreater(peak,-40)
            self.assertLessEqual(peak,0)

    def test_rejects_missing_or_wrong_acknowledgement(self):
        with patch.object(tl,"render_variant") as render:
            for ack in (None,"0"*64):
                with self.assertRaises(ValueError):
                    tl.render_reviewed(self.fixture,self.out,ack)
            render.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_rejects_changed_plan_even_with_new_digest(self):
        plan=json.loads((self.fixture/"plan.json").read_bytes())
        plan["publication_enabled"]=True
        modified=tl.json_bytes(plan)
        (self.fixture/"plan.json").write_bytes(modified)
        with self.assertRaises(ValueError):
            tl.render_reviewed(self.fixture,self.out,tl.digest(modified))
        self.assertFalse(self.out.exists())

    def test_rejects_source_change(self):
        with (self.fixture/"source.mp4").open("ab") as f:
            f.write(b"tampered")
        with self.assertRaises(ValueError):
            tl.render_reviewed(self.fixture,self.out,self.plan_sha)
        self.assertFalse(self.out.exists())

    def test_rejects_unexpected_fixture_file_or_symlink(self):
        extra=self.fixture/"external.mp4"
        extra.write_bytes(b"foreign")
        with self.assertRaises(ValueError):
            tl.render_reviewed(self.fixture,self.out,self.plan_sha)
        extra.unlink()
        source=self.fixture/"source.mp4"
        source.unlink()
        source.symlink_to(self.reference/"source.mp4")
        with self.assertRaises(ValueError):
            tl.render_reviewed(self.fixture,self.out,self.plan_sha)
        self.assertFalse(self.out.exists())

    def test_output_cannot_be_nested_in_fixture(self):
        target=self.fixture/"new"
        with self.assertRaises(ValueError):
            tl.render_reviewed(self.fixture,target,self.plan_sha)
        self.assertFalse(target.exists())

    def test_render_failure_cleanup(self):
        def fail(*args):
            self.fake_render(*args)
            raise RuntimeError("injected failure")
        with patch.object(tl,"render_variant",side_effect=fail):
            with self.assertRaises(RuntimeError):
                tl.render_reviewed(self.fixture,self.out,self.plan_sha)
        self.assertFalse(self.out.exists())
        self.assertEqual(tl.file_digest(self.fixture/"source.mp4"),self.prepared["source_sha256"])

    def test_concurrent_output_refused_and_no_overwrite(self):
        def attempt():
            try:
                tl.render_reviewed(self.fixture,self.out,self.plan_sha)
                return "completed"
            except FileExistsError:
                return "refused"
        with patch.object(tl,"render_variant",side_effect=self.fake_render):
            with ThreadPoolExecutor(max_workers=2) as pool:
                statuses=list(pool.map(lambda _:attempt(),range(2)))
            self.assertEqual(sorted(statuses),["completed","refused"])
            before=(self.out/"manifest.json").read_bytes()
            with self.assertRaises(FileExistsError):
                tl.render_reviewed(self.fixture,self.out,self.plan_sha)
            self.assertEqual(before,(self.out/"manifest.json").read_bytes())

    def test_manifest_tampering_and_subtitles_fail_closed(self):
        shutil.copytree(self.rendered,self.out)
        path=self.out/"manifest.json"
        original=json.loads(path.read_bytes())
        for case in ("publish","cost","approval","analytics","path","duplicate","digest","plan"):
            data=copy.deepcopy(original)
            row=data["variants"][0]
            if case=="publish":
                data["publication_enabled"]=True
            elif case=="cost":
                data["provider_cost_cents"]=1
            elif case=="approval":
                row["approval"]="APPROVED"
            elif case=="analytics":
                row["analytics"]={"status":"VERIFIED"}
            elif case=="path":
                row["file"]="../external.mp4"
            elif case=="duplicate":
                data["variants"][1]=row
            elif case=="digest":
                row["sha256"]="0"*64
            else:
                data["plan_sha256"]="0"*64
            path.write_bytes(tl.json_bytes(data))
            with self.subTest(case=case),self.assertRaises(ValueError):
                tl.verify(self.fixture,self.out)
        path.write_bytes(tl.json_bytes(original))
        (self.out/"subtitles.srt").write_bytes(b"altered")
        with self.assertRaises(ValueError):
            tl.verify(self.fixture,self.out)
        (self.out/"subtitles.srt").write_bytes((self.rendered/"subtitles.srt").read_bytes())
        with (self.out/"9x16.mp4").open("ab") as f:
            f.write(b"changed")
        with self.assertRaises(ValueError):
            tl.verify(self.fixture,self.out)


if __name__=="__main__":
    unittest.main()
