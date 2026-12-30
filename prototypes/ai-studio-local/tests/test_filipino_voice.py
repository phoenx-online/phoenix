import json, shutil, tempfile, unittest
from pathlib import Path
from unittest.mock import patch, Mock
import filipino_voice as v
import product_lock_voice as bridge
import voiceover_engine as editor

class FilipinoVoiceTests(unittest.TestCase):
    def test_corpus(self):
        r=v.benchmark();self.assertEqual(len(r['cases']),30);self.assertEqual(len(set(x['id'] for x in r['cases'])),30)
        self.assertFalse(r['publication_enabled']);self.assertEqual(r['actual_inference'],'NOT_RUN')
    def test_suggest_do_not_mutate(self):
        text='Kamusta? Andyan si DemoQuest+ 60 mL. Yung label.'
        r=v.analyze(text);self.assertEqual(r['caption'],text);self.assertEqual(r['speech_text'],text)
        self.assertEqual([i['suggested'] for i in r['normalization_suggestions']],['Kumusta','Andiyan'])
        self.assertFalse(r['normalization_applied']);self.assertEqual(r['approval'],'HOLD')
    def test_boundary(self):
        self.assertEqual(v.analyze('dyanextra')['normalization_suggestions'],[])
        for s in ('','a\x00b','a'*301):
            with self.assertRaises(ValueError):v.analyze(s)
    def test_taglid_missing_fails(self):
        with patch('importlib.metadata.version',side_effect=v.importlib.metadata.PackageNotFoundError('taglid')):
            with self.assertRaisesRegex(ValueError,'missing'):v.taglid_analysis('Hello','1.0')
    def test_taglid_wrong_version(self):
        with patch('importlib.metadata.version',return_value='0.1'):
            with self.assertRaisesRegex(ValueError,'version mismatch'):v.taglid_analysis('Hello','1.0')
    def test_taglid_adapter_mock(self):
        mock=Mock();mock.lang_identify.return_value=[{'Word':'check','eng':1.0,'tgl':0.0},{'Word':'muna','eng':0.0,'tgl':1.0}]
        with patch('importlib.metadata.version',return_value='1.0'),patch('importlib.import_module',return_value=mock):
            r=v.taglid_analysis('check muna','1.0');self.assertEqual([x['advisory_tag'] for x in r['tokens']],['eng','tgl']);self.assertEqual(r['speech_text'],'check muna')
        mock.lang_identify.return_value=[{'Word':'bad','eng':float('nan'),'tgl':0.0}]
        with patch('importlib.metadata.version',return_value='1.0'),patch('importlib.import_module',return_value=mock):
            with self.assertRaises(ValueError):v.taglid_analysis('check muna','1.0')
    def test_command_is_local_and_exact(self):
        p=Path('/approved/profile');out=Path('/private/sample.wav')
        c=v.build_command(p,'qnvoice','taglish-01',out);self.assertEqual(c[0],str(p/'voxcpm2-cli'));self.assertIn('--reference',c);self.assertIn(v.CASES['taglish-01']['text'],c)
        self.assertNotIn('--reference',v.build_command(p,'voxcpm2','taglish-01',out))
        self.assertFalse(any(x.startswith('https:') for x in c))
        with self.assertRaises(ValueError):v.build_command(p,'grok','taglish-01',out)
    def test_profile_files_and_digest(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'voxcpm2-cli').write_bytes(b'mock only');(p/'voxcpm2-cli').chmod(0o700)
            for name in v.FILES[1:]:(p/name).write_bytes(b'GGUF mock')
            m=v.inspect_profile(p,'voxcpm2');self.assertEqual(set(m['files']),set(v.FILES))
            (p/'voice-acoustic.gguf').write_bytes(b'broken')
            with self.assertRaisesRegex(ValueError,'GGUF'):v.inspect_profile(p,'voxcpm2')
    def test_qnvoice_rejects_unapproved_reference_or_weights(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/"voxcpm2-cli").write_bytes(b"mock");(p/"voxcpm2-cli").chmod(0o700)
            for name in v.FILES[1:]:(p/name).write_bytes(b"GGUF mock")
            (p/"voice-reference.wav").write_bytes(b"unapproved")
            with self.assertRaisesRegex(ValueError,"publisher checksum"):v.inspect_profile(p,"qnvoice")
    def test_isolation_gating(self):
        with tempfile.TemporaryDirectory() as td:
            target=Path(td)/'out'
            with patch.object(v,'inspect_profile') as inspect:
                with self.assertRaisesRegex(ValueError,'isolated'):v.run(Path('/test'),'voxcpm2','taglish-01',target,'a'*64,False)
                inspect.assert_not_called();self.assertFalse(target.exists())
    def test_digest_mismatch_before_run(self):
        with tempfile.TemporaryDirectory() as td:
            target=Path(td)/'out'
            with patch.object(v,'inspect_profile',return_value={'mock':'profile'}),patch.object(v.subprocess,'Popen') as run:
                with self.assertRaisesRegex(ValueError,'digest mismatch'):v.run(Path('/test'),'voxcpm2','taglish-01',target,'a'*64,True)
                run.assert_not_called();self.assertFalse(target.exists())
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required')
    def test_actual_audio_measurement(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'tone.wav';v.ffmpeg(['-f','lavfi','-i','sine=frequency=480:duration=1.2','-ar','48000','-ac','1',str(p)])
            r=v.audio_metrics(p);self.assertEqual(r['duration_ms'],1200);self.assertEqual(r['human_voice_quality'],'NOT_REVIEWED');self.assertEqual(r['decoded_clip_samples'],0)
    def test_mock_run_binds_output_and_provider(self):
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)/'out';m={'mock':'profile'};h=v.sha(v.canonical(m));proc=Mock();proc.wait.return_value=0
            def fake_popen(*args,**kwargs):
                (out/'sample.wav').write_bytes(b'mock only');return proc
            with patch.object(v,'inspect_profile',return_value=m),patch.object(v.subprocess,'Popen',side_effect=fake_popen),patch.object(v,'audio_metrics',return_value={'duration_ms':1000,'sha256':'f'*64}):
                r=v.run(Path('/not-installed'),'voxcpm2','taglish-01',out,h,True)
                self.assertEqual(r['profile_sha256'],h);self.assertEqual(r['approval'],'HOLD');self.assertTrue((out/'manifest.json').exists());self.assertFalse(r['publication_enabled'])
    def test_editor_integration(self):
        self.assertIn('qnvoice',editor.PROVIDERS);self.assertIn('voxcpm2',editor.PROVIDERS)
        self.assertEqual(editor.SCRIPTS['taglish-natural'],(v.CASES['taglish-01']['text'],v.CASES['taglish-02']['text']))
    def test_long_product_voice_blocked(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);out=d/'out';b=d/'bundle';b.mkdir();
            with patch.object(bridge,'verify',return_value={'variants':[{'ratio':'9:16','preview':{'sha256':'a'*64}}]}),patch.object(bridge,'audio_metrics',return_value={'duration_ms':3000}):
                with self.assertRaisesRegex(ValueError,'longer than visual'):bridge.remux(b,d/'sample.wav',out,'9:16','a'*64,'qnvoice')
                self.assertFalse(out.exists())

if __name__=='__main__':unittest.main()
