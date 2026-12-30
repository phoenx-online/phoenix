"""Mock-only ASR model boundary tests; no real package, model or network."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import timeline_asr as asr


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"model"
        self.path.mkdir()
        for filename in asr.REQUIRED_FILES|{"vocabulary.json"}:
            (self.path/filename).write_text("mock model file")
        self.sha=asr.pinned_model(self.path)["model_manifest_sha256"]
        self.fixture=Path(self.tmp.name)/"fixture"
        self.src=Path(self.tmp.name)/"source.mp4"
        self.src.write_bytes(b"mock synthetic fixture")
        self.plan={"source_sha256":asr.file_digest(self.src)}

    def test_model_pin_refuses_missing_tokenizer_extra_and_symlink(self):
        tokenizer=self.path/"tokenizer.json"
        tokenizer.unlink()
        with self.assertRaises(ValueError):
            asr.pinned_model(self.path)
        tokenizer.write_text("mock model file")
        extra=self.path/"remote_pointer"
        extra.write_text("invalid")
        with self.assertRaises(ValueError):
            asr.pinned_model(self.path)
        extra.unlink()
        tokenizer.unlink()
        tokenizer.symlink_to(self.src)
        with self.assertRaises(ValueError):
            asr.pinned_model(self.path)

    def test_rejects_bad_egress_and_digest_before_loading(self):
        with patch.object(asr,"load_review") as load:
            for sha,egress in ((self.sha,False),("0"*64,True)):
                with self.assertRaises(ValueError):
                    asr.transcribe_fixture(self.fixture,self.path,sha,"0.0.0",egress)
            load.assert_not_called()

    def test_normalization_rejects_invalid_or_overlapping_segments(self):
        seg=lambda a,b,t:SimpleNamespace(start=a,end=b,text=t)
        for items in ([],[seg(0,13,"too long")],[seg(1,2,"a"),seg(1.5,2.5,"b")],
                      [seg(float("nan"),2,"abc")],[seg(1,2,"a\nb")],[seg(1,2,"x"*161)]):
            with self.assertRaises(ValueError):
                asr.normalize_segments(items)

    def test_mock_backend_contract_and_unverified_status(self):
        result=SimpleNamespace(start=.5,end=1.3,text="Tingnan ang label.")
        backend=Mock()
        def transcribe(*args,**kwargs):
            self.assertEqual(os.environ.get("HF_HUB_OFFLINE"),"1")
            self.assertEqual(os.environ.get("TRANSFORMERS_OFFLINE"),"1")
            return iter([result]),SimpleNamespace(language="tl")
        backend.transcribe.side_effect=transcribe
        factory=Mock(return_value=backend)
        fake=SimpleNamespace(WhisperModel=factory)
        before={key:os.environ.get(key) for key in ("HF_HUB_OFFLINE","TRANSFORMERS_OFFLINE")}
        with patch.object(asr,"load_review",return_value=(self.src,self.plan,"unused")),\
             patch("importlib.metadata.version",return_value="0.0.0"),\
             patch.dict(sys.modules,{"faster_whisper":fake}):
            report=asr.transcribe_fixture(self.fixture,self.path,self.sha,"0.0.0",True)
        factory.assert_called_once_with(str(self.path),device="cpu",compute_type="int8",
                                        cpu_threads=2,num_workers=1,local_files_only=True)
        backend.transcribe.assert_called_once_with(str(self.src),task="transcribe",
                                                    language=None,beam_size=1,vad_filter=True)
        self.assertEqual(report["segments"],[{"start_ms":500,"end_ms":1300,"text":"Tingnan ang label."}])
        self.assertEqual(report["transcript_status"],"UNVERIFIED_HUMAN_REVIEW_REQUIRED")
        self.assertFalse(report["plan_modified"])
        self.assertFalse(report["publication_enabled"])
        self.assertEqual(before,{key:os.environ.get(key) for key in before})

    def test_package_version_mismatch_refuses_inference(self):
        with patch.object(asr,"load_review",return_value=(self.src,self.plan,"unused")),\
             patch("importlib.metadata.version",return_value="1.2.3"):
            with self.assertRaises(ValueError):
                asr.transcribe_fixture(self.fixture,self.path,self.sha,"0.0.0",True)


if __name__=="__main__":
    unittest.main()
