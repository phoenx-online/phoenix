import tempfile, unittest, wave
from pathlib import Path
from unittest.mock import patch
import finish_video as f
import finish_motion as m

SIZES={'vertical':(360,640),'square':(360,360),'landscape':(640,360)}
CAPTIONS=['Looking for something new para sa daily skincare routine mo?',
          'Meet DemoSén Hydrating Lotion.','Here is a closer look sa texture nito.',
          'Always check the product label before using it.',
          'Discover more at the Demo Shop.']
SAMPLES=[161280,130560,107520,130560,122880]
OFFSETS=[4000,8000,12000,20000,34000]

class MotionTests(unittest.TestCase):
    def test_layout_and_graph_both_templates(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for template in m.TEMPLATES:
                for name,size in {**f.FORMATS}.items():
                    w,h=size
                    for i,caption in enumerate(CAPTIONS):
                        scene={'caption':caption,'start_ms':0,'end_ms':2000,'frames':72}
                        filters,info=m.graph(template,name,w,h,{'title':'DemoSén Hydrating Lotion','cta':'Shop at Demo TikTok Shop'},scene,i,5,root)
                        self.assertTrue(all(not m.intersects(r,info['protected_rect']) for r in info['graphics_rectangles']))
                        self.assertEqual(info['cta_visible'],i==4)
                        self.assertIn("enable='lt(t,2.000000)'",','.join(filters))
                        self.assertIn('expansion=none',','.join(filters))
                        self.assertIn("alpha='0.75+0.25*min(t/0.16,1)'",','.join(filters))
    def test_caption_fades_and_disappears_at_cue(self):
        with tempfile.TemporaryDirectory() as d:
            work=Path(d);w,h=SIZES['vertical'];geo=m.layout(w,h,'vertical')
            _,_,pw,ph=geo['source']
            scene={'caption':'Sample caption.','start_ms':0,'end_ms':500,'frames':24}
            filters,info=m.graph('kayamo-premium-skincare','vertical',w,h,
                                 {'title':'Demo lotion','cta':'View details'},scene,0,5,work)
            px,py,cw,ch=geo['panel']
            # Exclude the brief transition accent strip; inspect just the upper
            # caption portion of the panel across actual rendered frames.
            hashes=f.ff(['-f','lavfi','-i',f'color=c=blue:size={pw}x{ph}:rate=24:duration=1',
                         '-vf',','.join(['format=bgr0',*filters,f'crop={cw}:{ch//2}:{px}:{py+8}']),
                         '-f','framemd5','-'],work).decode().splitlines()
            values=[line.rsplit(',',1)[1].strip() for line in hashes if line and not line.startswith('#')]
            self.assertEqual(len(values),24)
            self.assertNotEqual(values[0],values[2])
            self.assertEqual(values[6],values[8])
            self.assertNotEqual(values[8],values[12])
            self.assertEqual(values[12],values[23])
    def test_new_template_requires_cache_only(self):
        with patch.object(f.voice,'run') as voice:
            with self.assertRaisesRegex(ValueError,'require cache-only'):
                f.execute({},'x',Path('/assets'),Path('/build'),Path('/model'),Path('/cache'),'x',Path('/out'),template='kayamo-premium-skincare')
            voice.assert_not_called()
    def test_unknown_template_rejected(self):
        with self.assertRaisesRegex(ValueError,'Unknown render template'):
            f.execute({},'x',Path('/assets'),Path('/build'),Path('/model'),Path('/cache'),'x',Path('/out'),cache_only=True,template='random')
    def test_cached_motion_pipeline(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);assets=root/'assets';assets.mkdir(mode=0o700)
            source=assets/'fixture.mp4'
            f.ff(['-f','lavfi','-i','testsrc2=size=120x200:rate=24:duration=38.25','-an','-c:v','libx264','-threads','2',str(source)])
            plan=f.make_plan({'title':'DemoSén Hydrating Lotion','cta':'Shop at Demo TikTok Shop','scenes':[
                {'caption':caption,'source':source.name,'start_ms':offset} for caption,offset in zip(CAPTIONS,OFFSETS)]},assets,{})
            digest=f.sha(f.canonical(plan));takes=[]
            for i,n in enumerate(SAMPLES):
                take=root/f'take{i}';take.mkdir()
                p=take/'mastered.wav'
                with wave.open(str(p),'wb') as wav:
                    wav.setparams((1,2,48000,0,'NONE','not compressed'))
                    wav.writeframes(bytes([i+1,0])*n)
                (take/'raw.wav').write_bytes(p.read_bytes())
                takes.append({'directory':str(take),'assets':{'mastered.wav':f.file_hash(p,16*1024**2)['sha256']},'key':str(i),'cache_hit':True})
            out=root/'output'
            with patch.object(f.voice,'run',side_effect=takes) as run,patch.dict(f.FORMATS,SIZES):
                result=f.execute(plan,digest,assets,root/'build',root/'model',root/'cache','a'*64,out,cache_only=True,template='kayamo-premium-skincare')
            self.assertEqual(run.call_count,5)
            self.assertTrue(all(c.kwargs['cache_only'] for c in run.call_args_list))
            self.assertEqual(result['duration_seconds'],16)
            self.assertEqual(result['approval'],'HOLD')
            self.assertFalse(result['publication_enabled'])
            self.assertEqual(result['render_template'],'kayamo-premium-skincare')
            self.assertEqual([x['source_start_ms'] for x in result['timeline']],OFFSETS)
            self.assertEqual([x['frames'] for x in result['timeline']],[87,72,60,72,93])
            self.assertEqual([x['caption'] for x in result['timeline']],CAPTIONS)
            expected=b''
            for i,n in enumerate(SAMPLES):
                duration=((n+12000+1999)//2000)*2000
                expected+=bytes([i+1,0])*n+b'\0'*(2*(duration-n))
            with wave.open(str(out/'narration.wav'),'rb') as wav:
                self.assertEqual(wav.readframes(wav.getnframes()),expected+b'\0'*100000)
            for name,fmt in result['formats'].items():
                self.assertEqual(len(fmt['protected_region_checks']),5)
                self.assertEqual(len(fmt['graphics']),5)
                for ev,g in zip(fmt['protected_region_checks'],fmt['graphics']):
                    self.assertEqual(ev['protected_rect'],g['protected_rect'])
                    self.assertTrue(all(not m.intersects(r,g['protected_rect']) for r in g['graphics_rectangles']))
                self.assertTrue((out/fmt['preview']).is_file())
                self.assertTrue((out/fmt['lossless_master']).is_file())
            self.assertEqual(f.sha(f.canonical(plan)),digest)
            self.assertEqual(f.source_hash(assets,source.name),plan['scenes'][0]['source_sha256'])

if __name__=='__main__': unittest.main()
