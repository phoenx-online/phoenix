import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

import product_lock as lock


class FidelityTests(unittest.TestCase):
    def test_exact_frames(self):
        raw=bytes([90])*(lock.SIZE[0]*lock.SIZE[1]*3)
        self.assertTrue(lock.fidelity(raw,raw*lock.FRAMES,exact=True)["exact_rgb"])
        tampered=bytearray(raw*lock.FRAMES)
        tampered[-1]=91
        with self.assertRaises(ValueError):
            lock.fidelity(raw,bytes(tampered),exact=True)

    def test_lossy_localized_change(self):
        raw=bytes([100])*(lock.SIZE[0]*lock.SIZE[1]*3)
        corrupted=bytearray(raw*lock.FRAMES)
        # Last-frame label patch, too localized to fail a global average alone.
        for y in range(lock.TILE):
            a=len(raw)*(lock.FRAMES-1)+y*lock.SIZE[0]*3
            corrupted[a:a+lock.TILE*3]=bytes([200])*(lock.TILE*3)
        with self.assertRaises(ValueError):
            lock.fidelity(raw,bytes(corrupted),exact=False)

    def test_incomplete_frames_fail(self):
        raw=bytes(lock.SIZE[0]*lock.SIZE[1]*3)
        with self.assertRaises(ValueError):
            lock.fidelity(raw,raw*(lock.FRAMES-1),exact=True)

    def test_failure_cleanup_and_existing_directory(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"run"
            with patch.object(lock,"fixture",side_effect=RuntimeError("injected")):
                with self.assertRaises(RuntimeError):
                    lock.render(p)
            self.assertFalse(p.exists())
            p.mkdir(); (p/"keep").write_text("untouched")
            with self.assertRaises(FileExistsError):
                lock.render(p)
            self.assertEqual((p/"keep").read_text(),"untouched")

    def test_concurrent_same_path(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"run"
            # Test exclusive reservation without invoking costly media operations.
            import threading
            entered=threading.Event()
            release=threading.Event()
            def stop(_):
                entered.set()
                if not release.wait(timeout=5):
                    raise TimeoutError("no release")
                raise RuntimeError("injected")
            with patch.object(lock,"fixture",side_effect=stop), ThreadPoolExecutor(1) as ex:
                task=ex.submit(lock.render,p)
                try:
                    self.assertTrue(entered.wait(timeout=5))
                    with self.assertRaises(FileExistsError):
                        lock.render(p)
                finally:
                    release.set()
                with self.assertRaises(RuntimeError):
                    task.result(timeout=5)
            self.assertFalse(p.exists())

    def test_fake_source_is_rejected_even_with_fresh_hash(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)
            (p/"source.png").write_bytes(b"not-original")
            for ratio in lock.FORMATS:
                for name in lock.names(ratio):
                    (p/name).write_bytes(b"fake")
            (p/"manifest.json").write_text(json.dumps({"source":{"sha256":lock.sha(b"not-original")}}))
            with self.assertRaisesRegex(ValueError,"original synthetic fixture"):
                lock.verify(p)

    def test_review_simulation_exact_digest_and_roles(self):
        packet={"previews":[{"ratio":"9:16","sha256":"a"*64}]}
        record={"packet_sha256":lock.sha(lock.json_bytes(packet)),"variants":[{
            "ratio":"9:16","sha256":"a"*64,
            "evidence":{k:{"status":"VERIFIED","sha256":"a"*64,"ref":"synthetic"}
                        for k in ("source_rights","sku_claims","channel_authorization","technical_qa")},
            "decisions":[{"role":k,"actor":str(i),"decision":"APPROVE","sha256":"a"*64}
                         for i,k in enumerate(("creative_owner","brand_regulatory","merchant"))],
            "visual_checks":{k:True for k in ("visual_label_identity_all_frames","packaging_variant","background_claims")}
        }]}
        result=lock.evaluate_review(packet,record)
        self.assertEqual(result["variants"][0]["simulated_review"],"SIMULATED_REVIEW_COMPLETE")
        self.assertEqual(result["approval"],"HOLD")
        self.assertFalse(result["publication_enabled"])
        record["variants"][0]["decisions"][1]["actor"]="0"
        self.assertEqual(lock.evaluate_review(packet,record)["variants"][0]["simulated_review"],"HOLD")
        record["variants"][0]["sha256"]="b"*64
        with self.assertRaises(ValueError):
            lock.evaluate_review(packet,record)

    def test_review_packet_hold_and_digest_binding(self):
        manifest={"source":{"sha256":"a"*64},"variants":[
            {"ratio":r,"preview":{"sha256":str(i)*64}} for i,r in enumerate(lock.FORMATS)]}
        with patch.object(lock,"verify",return_value=manifest):
            result=lock.review_packet(Path("unused"))
        self.assertEqual(result["status"],"HOLD")
        self.assertFalse(result["publication_enabled"])
        self.assertEqual(result["source_sha256"],"a"*64)
        self.assertEqual(len(result["required_roles"]),3)
        self.assertEqual(result["previews"][1]["sha256"],"1"*64)


if __name__=="__main__":
    unittest.main()
