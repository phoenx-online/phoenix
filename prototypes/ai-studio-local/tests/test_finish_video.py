import tempfile, unittest, wave
from pathlib import Path
from unittest.mock import patch
import finish_video as f

class FinishTests(unittest.TestCase):
    def test_local_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); assets=root/'assets';assets.mkdir(mode=0o700)
            source=assets/'fixture.mp4'
            f.ff(['-f','lavfi','-i','testsrc2=size=160x120:rate=24:duration=20',
                  '-an','-c:v','libx264','-threads','2',str(source)])
            spec={'title':'Product preview','cta':'View details','scenes':[
                {'caption':f'Sentence {i}.','source':source.name,'start_ms':i*4000} for i in range(4)]}
            plan=f.make_plan(spec,assets,{})
            digest=f.sha(f.canonical(plan))
            takes=[]
            for i,s in enumerate(plan['scenes']):
                take=root/f'take{i}';take.mkdir()
                p=take/'mastered.wav'
                with wave.open(str(p),'wb') as wav:
                    wav.setparams((1,2,48000,0,'NONE','not compressed'))
                    wav.writeframes(b'\x01\x00'*48000*4)
                (take/'raw.wav').write_bytes(p.read_bytes())
                takes.append({'directory':str(take),'assets':{'mastered.wav':f.file_hash(p,16*1024**2)['sha256']},
                              'key':str(i),'cache_hit':False})
            out=root/'output'
            with patch.object(f.voice,'run',side_effect=takes) as run, patch.dict(f.FORMATS,{'vertical':(360,480),'square':(360,360),'landscape':(480,360)}):
                report=f.execute(plan,digest,assets,root/'build',root/'model',root/'cache','a'*64,out)
            self.assertEqual(run.call_count,4)
            self.assertEqual(report['duration_seconds'],17)
            self.assertFalse(report['publication_enabled'])
            self.assertEqual(len(report['formats']),3)
            self.assertEqual(len(report['timeline']),4)
            self.assertTrue((out/'captions.srt').is_file())
            self.assertTrue((out/'timeline.json').is_file())
            for result in report['formats'].values():
                self.assertEqual(len(result['protected_region_checks']),4)
                self.assertTrue((out/result['preview']).is_file())
            self.assertRaises(ValueError,f.verify_plan,plan,'b'*64,assets)
            source.write_bytes(b'changed')
            self.assertRaises(ValueError,f.verify_plan,plan,digest,assets)

    def test_path_rejection(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                f.local_source(Path(d),'../x.mp4')

if __name__=='__main__': unittest.main()
