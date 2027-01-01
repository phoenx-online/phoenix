import tempfile, unittest, wave, math
from pathlib import Path
from unittest.mock import patch
import finish_video as f

class FinishTests(unittest.TestCase):
    def test_local_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); assets=root/'assets';assets.mkdir(mode=0o700)
            source=assets/'fixture.mp4'
            f.ff(['-f','lavfi','-i','testsrc2=size=160x120:rate=24:duration=38.25',
                  '-an','-c:v','libx264','-threads','2',str(source)])
            spec={'title':'Product preview','cta':'View details','scenes':[
                {'caption':f'Sentence {i}.','source':source.name,'start_ms':[4000,8000,12000,20000,34000][i]} for i in range(5)]}
            plan=f.make_plan(spec,assets,{})
            digest=f.sha(f.canonical(plan))
            takes=[]
            for i,s in enumerate(plan['scenes']):
                take=root/f'take{i}';take.mkdir()
                p=take/'mastered.wav'
                with wave.open(str(p),'wb') as wav:
                    wav.setparams((1,2,48000,0,'NONE','not compressed'))
                    wav.writeframes(b'\x01\x00'*[161280,130560,107520,130560,122880][i])
                (take/'raw.wav').write_bytes(p.read_bytes())
                takes.append({'directory':str(take),'assets':{'mastered.wav':f.file_hash(p,16*1024**2)['sha256']},
                              'key':str(i),'cache_hit':True})
            out=root/'output'
            with patch.object(f.voice,'run',side_effect=takes) as run, patch.dict(f.FORMATS,{'vertical':(360,480),'square':(360,360),'landscape':(480,360)}):
                report=f.execute(plan,digest,assets,root/'build',root/'model',root/'cache','a'*64,out,cache_only=True)
            self.assertEqual(run.call_count,5)
            self.assertTrue(all(c.kwargs['cache_only'] for c in run.call_args_list))
            self.assertEqual(report['duration_seconds'],16)
            self.assertEqual(report['duration_adjustment']['base_frames'],359)
            self.assertEqual(report['duration_adjustment']['added_closing_frames'],25)
            self.assertEqual(report['duration_adjustment']['added_silence_samples'],50000)
            self.assertEqual([x['frames'] for x in report['timeline']],[87,72,60,72,93])
            self.assertEqual([x['source_start_ms'] for x in report['timeline']],[4000,8000,12000,20000,34000])
            self.assertEqual(report['timeline'][-1]['end_ms'],14685)
            self.assertTrue(report['cache_only'])
            with wave.open(str(out/'narration.wav'),'rb') as wav:
                actual=wav.readframes(wav.getnframes())
                self.assertEqual(wav.getnframes(),768000)
            expected=b''
            for i,n in enumerate([161280,130560,107520,130560,122880]):
                expected+=b'\x01\x00'*n+b'\0'*(2*(math.ceil((n+12000)/2000)*2000-n))
            self.assertEqual(actual,expected+b'\0'*100000)
            self.assertFalse(report['publication_enabled'])
            self.assertEqual(len(report['formats']),3)
            self.assertEqual(len(report['timeline']),5)
            self.assertTrue((out/'captions.srt').is_file())
            self.assertTrue((out/'timeline.json').is_file())
            for result in report['formats'].values():
                self.assertEqual(len(result['protected_region_checks']),5)
                self.assertTrue((out/result['preview']).is_file())
                for name in ('preview','lossless_master'):
                    count=f.call(['ffprobe','-v','error','-count_frames','-select_streams','v:0',
                                  '-show_entries','stream=nb_read_frames','-of','csv=p=0',str(out/result[name])])
                    self.assertEqual(int(count.strip()),384)
            self.assertRaises(ValueError,f.verify_plan,plan,'b'*64,assets)
            source.write_bytes(b'changed')
            self.assertRaises(ValueError,f.verify_plan,plan,digest,assets)


    def test_duration_boundaries(self):
        root=Path('/fixture')
        def timeline(n):
            return [{'frames':n,'source':'fixture.mp4','source_start_ms':0}]
        with patch.object(f,'available_source_frames',return_value=1000):
            for n in (360,384,408,720):
                t=timeline(n)
                self.assertEqual(f.adapt_timeline(root,t)['final_frames'],n)
                self.assertEqual(t[0]['frames'],n)
            with self.assertRaisesRegex(ValueError,'721 frames.*1 frames'):
                f.adapt_timeline(root,timeline(721))
        t=timeline(359)
        with patch.object(f,'available_source_frames',return_value=383):
            with self.assertRaisesRegex(ValueError,'359 frames.*384 frames.*1 missing'):
                f.adapt_timeline(root,t)
        self.assertEqual(t[0]['frames'],359)
        with patch.object(f,'available_source_frames',return_value=384):
            self.assertEqual(f.adapt_timeline(root,t)['final_frames'],384)

    def test_source_duration_uses_shorter_video_stream(self):
        root=Path('/fixture')
        scene={'source':'fixture.mov','source_sha256':'a'*64,'source_start_ms':34000}
        metadata={'format':{'duration':'38.266667'},'streams':[{'codec_type':'video',
                  'width':720,'height':1280,'duration':'37.800'}]}
        with patch.object(f,'source_hash',return_value='a'*64),patch.object(f,'probe',return_value=metadata):
            self.assertEqual(f.available_source_frames(root,scene),91)

    def test_cache_only_does_not_start_inference(self):
        v=f.voice
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); cache=root/'cache';cache.mkdir(mode=0o700)
            plan=v.normalize('Hi'); ps=v.sha(v.canonical(plan))
            manifest={'mock':True}; rs=v.sha(v.canonical(manifest))
            args=(root/'build',root/'model',cache,plan,ps,rs,'taglish-pro',600)
            with patch.object(v,'runtime_manifest',return_value=manifest),patch.object(Path,'is_file',return_value=True),patch.object(v.subprocess,'run') as inference:
                with self.assertRaisesRegex(ValueError,'Cache-only recovery: missing exact take'):
                    v.run(*args,cache_only=True)
                inference.assert_not_called()
                key=v.cache_key(rs,plan,'taglish-pro',600);(cache/key).mkdir()
                report={'plan_sha256':ps,'runtime_sha256':rs,'profile':'taglish-pro'}
                with patch.object(v,'verify_take',return_value=report):
                    self.assertTrue(v.run(*args,cache_only=True)['cache_hit'])
                    report['plan_sha256']='b'*64
                    with self.assertRaisesRegex(ValueError,'manifest plan/runtime/profile mismatch'):
                        v.run(*args,cache_only=True)
                inference.assert_not_called()

    def test_path_rejection(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                f.local_source(Path(d),'../x.mp4')

if __name__=='__main__': unittest.main()
