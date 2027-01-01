import copy,tempfile,unittest,wave
from pathlib import Path
from unittest.mock import patch
import finish_adaptive as a
import finish_editorial as e
import finish_video as f
import finish_motion as m
from test_finish_motion import CAPTIONS,SAMPLES,OFFSETS,SIZES

class AdaptiveTests(unittest.TestCase):
    def test_localized_signal(self):
        frame=bytearray(a.W*a.H)
        self.assertEqual(a.caption_signal(frame),0)
        for y in range(80,96):
            for x in range(48,96):
                frame[y*a.W+x]=255*(x%2)
        self.assertGreater(a.caption_signal(frame),.10)

    def test_actual_cache_only_montage(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);assets=root/'assets';assets.mkdir(mode=0o700)
            src=assets/'fixture.mp4'; still=assets/'fixture.png'
            f.ff(['-f','lavfi','-i','testsrc2=size=120x200:rate=24:duration=38.25','-an','-c:v','libx264','-threads','2',str(src)])
            f.ff(['-i',str(src),'-frames:v','1','-threads','1',str(still)])
            plan=f.make_plan({'title':'Demo lotion','cta':'Shop at Demo TikTok Shop','scenes':[
                {'caption':caption,'source':src.name,'start_ms':offset} for caption,offset in zip(CAPTIONS,OFFSETS)]},assets,{})
            ps=e.digest(plan);runtime='a'*64;takes=[]
            for i,n in enumerate(SAMPLES):
                take=root/f'take{i}';take.mkdir();p=take/'mastered.wav'
                with wave.open(str(p),'wb') as wav:
                    wav.setparams((1,2,48000,0,'NONE','not compressed'));wav.writeframes(bytes([i+1,0])*n)
                (take/'raw.wav').write_bytes(p.read_bytes())
                takes.append({'directory':str(take),'assets':{'mastered.wav':f.file_hash(p,16*1024**2)['sha256']},'key':str(i)*64,'cache_hit':True})
            old=root/'old';old.mkdir()
            rows,frames,_=f.assemble(plan,takes,old,assets)
            (old/'captions.srt').write_text(''.join(f"{i+1}\n{f.srt_time(s['start_ms'])} --> {f.srt_time(s['end_ms'])}\n{s['caption']}\n\n" for i,s in enumerate(rows)))
            base={'schema':'pcie.finish.timeline.v1','plan_sha256':ps,'runtime_sha256':runtime,'profile':f.PROFILE,
                  'fps':24,'cfm_timesteps':6,'approval':'HOLD','publication_enabled':False,'timeline':rows,'duration_seconds':16,
                  'narration_sha256':f.file_hash(old/'narration.wav',16*1024**2)['sha256'],'srt_sha256':f.file_hash(old/'captions.srt',1024**2)['sha256']}
            report=a.analyze(plan,ps,assets);rs=e.digest(report)
            def w(source,start,end,role,product,label):
                return dict(source=source,start_ms=start,end_ms=end,roles=[role],product=product,label=label,embedded_caption='clear',reviewed=True)
            tags={'schema':'pcie.adaptive.tags.v1','analysis_sha256':rs,
                  'stills':[dict(source=still.name,sha256=f.source_hash(assets,still.name),rights_reviewed=True,provenance='synthetic fixture')],
                  'windows':[w(src.name,0,2500,'hook',0,0),w(still.name,0,5000,'hook',3,3),
                             w(src.name,6000,8000,'product',2,2),w(still.name,0,5000,'product',3,3),
                             w(src.name,11000,15000,'texture',0,0),w(still.name,0,5000,'label',3,3),
                             w(src.name,35000,38000,'cta',3,2),w(still.name,0,5000,'cta',3,3)]}
            args=(plan,ps,base,e.digest(base),runtime,report,rs,tags,e.digest(tags),assets)
            proposal=a.propose(*args);ph=e.digest(proposal)
            shots=a.verify(proposal,ph,*args)
            self.assertEqual(tuple(sum(q['frames'] for q in s) for s in shots),a.SLOTS)
            self.assertEqual(shots[0][0]['product_human'],3)
            self.assertTrue(all(q['product_human']==0 for q in shots[2]))
            self.assertEqual(shots[-1][-1]['kind'],'still')
            self.assertGreater(sum(map(len,shots)),5)
            bad=copy.deepcopy(proposal);bad['shots'][0][0]['frames']+=1
            with self.assertRaisesRegex(ValueError,'differs'):a.verify(bad,e.digest(bad),*args)
            badtags=copy.deepcopy(tags);badtags['stills'][0]['rights_reviewed']=False
            with self.assertRaisesRegex(ValueError,'rights review'):a.propose(*args[:7],badtags,e.digest(badtags),assets)
            out=root/'new'
            with patch.object(f.voice,'run',side_effect=takes) as run,patch.dict(f.FORMATS,SIZES):
                result=f.execute(plan,ps,assets,root/'build',root/'model',root/'cache',runtime,out,
                    cache_only=True,template=m.EDITORIAL,expected_baseline=base,adaptive_shots=shots)
            self.assertEqual(run.call_count,5);self.assertTrue(all(c.kwargs['cache_only'] for c in run.call_args_list))
            self.assertEqual(result['narration_sha256'],base['narration_sha256'])
            self.assertEqual(result['srt_sha256'],base['srt_sha256'])
            self.assertEqual(result['duration_seconds'],16)
            self.assertEqual(result['approval'],'HOLD');self.assertFalse(result['publication_enabled'])
            for fmt in result['formats'].values():
                self.assertEqual(len(fmt['protected_region_checks']),5)
                self.assertEqual(sum(len(x['visual_shots']) for x in fmt['protected_region_checks']),sum(map(len,shots)))
            still.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'digest mismatch'):a.verify(proposal,ph,*args)

if __name__=='__main__':unittest.main()
