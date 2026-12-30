import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import voiceover_engine as v

class VoiceoverTests(unittest.TestCase):
    def test_grok_recipe_offline_taglish(self):
        r=v.grok_request('taglish'); self.assertEqual(r['request_status'],'NOT_SENT'); self.assertEqual(r['filipino_support'],'EXPERIMENTAL_UNVERIFIED')
        self.assertEqual(len(r['requests']),2); self.assertTrue(all(x['language']=='auto' for x in r['requests']))
        self.assertIsNone(r['actual_provider_spend_usd']); self.assertTrue(r['requires_separate_provider_access_and_spend_authorization'])
    def test_grok_english_and_unknown(self):
        self.assertEqual(v.grok_request('english')['requests'][0]['language'],'en')
        for p,voice in [('junk','ara'),('taglish','bad')]:
            with self.assertRaises(ValueError): v.grok_request(p,voice)
    def test_non_audio_is_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'bad.wav'; p.write_bytes(b'not a wave')
            with self.assertRaises(ValueError): v.checked_audio(p)
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required')
    def test_local_audio_duration(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'audio.wav'; v.ffmpeg(['-f','lavfi','-i','sine=frequency=450:duration=1.25','-ar','48000','-ac','1',str(p)])
            result=v.checked_audio(p); self.assertEqual(result['duration_ms'],1250); self.assertEqual(len(result['sha256']),64)
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required')
    def test_silence_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'silent.wav'; v.ffmpeg(['-f','lavfi','-i','anullsrc=r=48000:cl=mono','-t','1',str(p)])
            with self.assertRaises(ValueError): v.checked_audio(p)
    def test_plan_retains_source_and_retimes(self):
        source={'source_sha256':'a'*64,'intro':{},'cuts':[{'id':'take-2','source_start_ms':4500,'source_end_ms':6500},{'id':'take-3','source_start_ms':8500,'source_end_ms':10500}]}
        with patch.object(v,'load_review',return_value=(Path('source.mp4'),source,'b'*64)),patch.object(v,'checked_audio',side_effect=[{'sha256':'c'*64,'duration_ms':4200},{'sha256':'d'*64,'duration_ms':5100}]):
            p=v.plan(Path('fixture'),'taglish','grok',[Path('one.wav'),Path('two.wav')]); self.assertEqual(p['duration_ms'],2000+4750+5625)
            self.assertEqual(p['scenes'][0]['source_start_ms'],4500); self.assertEqual(p['subtitles'][0]['start_ms'],2250)
            self.assertEqual(p['subtitles'][0]['end_ms'],6450); self.assertEqual(p['approval'],'HOLD'); self.assertFalse(p['publication_enabled'])
            self.assertEqual(p['original_audio'],'MUTED'); self.assertEqual(p['external_spend_by_this_engine_usd'],0)
    def test_provider_must_be_known(self):
        with self.assertRaises(ValueError): v.plan(Path('fixture'),'taglish','unknown',[Path('x'),Path('y')])
    def test_invalid_review_prevents_output(self):
        with tempfile.TemporaryDirectory() as t,patch.object(v,'load',return_value=({},'a'*64,[])):
            target=Path(t)/'out'
            with self.assertRaises(ValueError): v.render(Path('f'),Path('w'),target,'bad')
            self.assertFalse(target.exists())
    def test_subtitle_variations(self):
        self.assertNotEqual(v.SCRIPTS['taglish'],v.SCRIPTS['tagalog']); self.assertNotEqual(v.SCRIPTS['taglish'],v.SCRIPTS['ugc'])

if __name__=='__main__': unittest.main()
