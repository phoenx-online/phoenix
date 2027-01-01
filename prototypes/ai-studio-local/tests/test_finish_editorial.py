import copy,tempfile,unittest,wave
from pathlib import Path
from unittest.mock import patch
import finish_editorial as e
import finish_video as f
import finish_motion as m
from test_finish_motion import CAPTIONS, SAMPLES, OFFSETS, SIZES

class EditorialTests(unittest.TestCase):
    def test_signals(self):
        a=bytes(e.W*e.H); b=bytes([200])*len(a)
        self.assertTrue(e.metrics(b,a)['cut_candidate'])
        self.assertFalse(e.metrics(b,b)['cut_candidate'])
        striped=bytes([0,255])* (len(a)//2)
        self.assertTrue(e.metrics(striped)['text_like_band'])
        self.assertFalse(e.metrics(b)['text_like_band'])

    def test_editorial_direct_run_blocked(self):
        with self.assertRaisesRegex(ValueError,'reviewed baseline'):
            f.execute({},'x',Path('/assets'),Path('/build'),Path('/model'),Path('/cache'),'x',Path('/out'),
                      cache_only=True,template=m.EDITORIAL)

    def test_reviewed_proposal_and_render(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);assets=root/'assets';assets.mkdir(mode=0o700)
            src=assets/'fixture.mp4'
            f.ff(['-f','lavfi','-i','testsrc2=size=120x200:rate=24:duration=38.25','-an','-c:v','libx264','-threads','2',str(src)])
            plan=f.make_plan({'title':'Demo lotion','cta':'Shop at Demo TikTok Shop','scenes':[
                {'caption':caption,'source':src.name,'start_ms':offset} for caption,offset in zip(CAPTIONS,OFFSETS)]},assets,{})
            ps=e.digest(plan); runtime='a'*64; takes=[]
            for i,n in enumerate(SAMPLES):
                take=root/f'take{i}';take.mkdir();p=take/'mastered.wav'
                with wave.open(str(p),'wb') as wav:
                    wav.setparams((1,2,48000,0,'NONE','not compressed'));wav.writeframes(bytes([i+1,0])*n)
                (take/'raw.wav').write_bytes(p.read_bytes())
                takes.append({'directory':str(take),'assets':{'mastered.wav':f.file_hash(p,16*1024**2)['sha256']},'key':str(i)*64,'cache_hit':True})
            old=root/'old';old.mkdir()
            rows,frames,adjust=f.assemble(plan,takes,old,assets)
            (old/'captions.srt').write_text(''.join(f"{i+1}\n{f.srt_time(s['start_ms'])} --> {f.srt_time(s['end_ms'])}\n{s['caption']}\n\n" for i,s in enumerate(rows)))
            base={'schema':'pcie.finish.timeline.v1','plan_sha256':ps,'runtime_sha256':runtime,'profile':f.PROFILE,
                  'fps':24,'cfm_timesteps':6,'approval':'HOLD','publication_enabled':False,'timeline':rows,'duration_seconds':16,
                  'narration_sha256':f.file_hash(old/'narration.wav',16*1024**2)['sha256'],'srt_sha256':f.file_hash(old/'captions.srt',1024**2)['sha256']}
            bs=e.digest(base); report=e.analyze(plan,ps,assets);rs=e.digest(report)
            self.assertGreater(len(report['sources'][0]['samples']),60)
            tags={'schema':'pcie.editorial.tags.v1','analysis_sha256':rs,'windows':[
                {'source':src.name,'start_ms':i*6000,'end_ms':i*6000+5000,'roles':[role],
                 'product':3,'label':3,'embedded_caption':'clear','reviewed':True} for i,role in enumerate(e.ROLES)]}
            ts=e.digest(tags)
            proposal=e.propose(plan,ps,base,bs,runtime,report,rs,tags,ts,assets)
            self.assertNotEqual(proposal['plan_sha256'],ps)
            self.assertEqual([s['voice'] for s in plan['scenes']],[s['voice'] for s in proposal['plan']['scenes']])
            self.assertEqual(proposal['selection'][0]['role'],'hook')
            with self.assertRaisesRegex(ValueError,'digest'):
                e.verify_proposal(proposal,'0'*64,plan,ps,base,bs,runtime,assets)
            bad=copy.deepcopy(proposal);bad['plan']['scenes'][0]['voice']['caption']='Changed';bad['plan_sha256']=e.digest(bad['plan'])
            with self.assertRaisesRegex(ValueError,'only modify'):
                e.verify_proposal(bad,e.digest(bad),plan,ps,base,bs,runtime,assets)
            no_hook=copy.deepcopy(tags);no_hook['windows'][0]['product']=0
            with self.assertRaisesRegex(ValueError,'hook window'):
                e.propose(plan,ps,base,bs,runtime,report,rs,no_hook,e.digest(no_hook),assets)
            new=e.verify_proposal(proposal,e.digest(proposal),plan,ps,base,bs,runtime,assets)
            out=root/'new'
            with patch.object(f.voice,'run',side_effect=takes) as run,patch.dict(f.FORMATS,SIZES):
                result=f.execute(new,proposal['plan_sha256'],assets,root/'build',root/'model',root/'cache',runtime,out,
                                 cache_only=True,template=m.EDITORIAL,expected_baseline=base)
            self.assertEqual(run.call_count,5)
            self.assertTrue(all(c.kwargs['cache_only'] for c in run.call_args_list))
            self.assertEqual(result['narration_sha256'],base['narration_sha256'])
            self.assertEqual(result['srt_sha256'],base['srt_sha256'])
            self.assertEqual(result['duration_seconds'],16)
            self.assertEqual(result['approval'],'HOLD')
            self.assertFalse(result['publication_enabled'])
            for fmt in result['formats'].values():
                self.assertEqual(len(fmt['protected_region_checks']),5)
                for ev,g in zip(fmt['protected_region_checks'],fmt['graphics']):
                    self.assertTrue(all(not m.intersects(r,ev['protected_rect']) for r in g['graphics_rectangles']))
            wrong=copy.deepcopy(base);wrong['narration_sha256']='0'*64
            with patch.object(f.voice,'run',side_effect=takes),patch.object(f,'render_format') as render:
                with self.assertRaisesRegex(ValueError,'narration.wav mismatch'):
                    f.execute(new,proposal['plan_sha256'],assets,root/'build',root/'model',root/'cache',runtime,root/'bad',
                              cache_only=True,template=m.EDITORIAL,expected_baseline=wrong)
                render.assert_not_called()

if __name__=='__main__':unittest.main()
