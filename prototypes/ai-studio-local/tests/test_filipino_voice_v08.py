import unittest, tempfile, wave, struct, math
from pathlib import Path
from unittest.mock import patch
import filipino_voice_v08 as v

class Voice08Tests(unittest.TestCase):
    def test_plan_nonmutating(self):
        r=v.normalize('Kamusta? Check DemoQuest+ at dyan.',{'DemoQuest+':'Demo Quest Plus'})
        self.assertEqual(r['caption'],'Kamusta? Check DemoQuest+ at dyan.')
        self.assertEqual(r['speech_text'],'Kumusta? Check Demo Quest Plus at diyan.')
        self.assertFalse(r['publication_enabled'])
    def test_boundaries_and_overlap(self):
        self.assertEqual(v.normalize('DemoQuest+Extra XDemoQuest+',{'DemoQuest+':'Other'})['edits'],[])
        r=v.normalize('Demo Quest +',{'Demo':'A','Demo Quest +':'B'})
        self.assertEqual(r['speech_text'],'B')
    def test_reject_bad_rules(self):
        for d in ({'':'abc'},{'good':'bad\0'},{'good':42}):
            with self.assertRaises(ValueError):v.normalize('Hello',d)
    def test_cache_binding(self):
        plan=v.normalize('Hi')
        key=v.cache_key('a'*64,plan,'taglish-pro',300)
        for alt in (v.cache_key('b'*64,plan,'taglish-pro',300),v.cache_key('a'*64,plan,'fast-experiment',300),v.cache_key('a'*64,v.normalize('Bye'),'taglish-pro',300),v.cache_key('a'*64,plan,'taglish-pro',600)):
            self.assertNotEqual(key,alt)
    def test_sandbox_command(self):
        c=v.command(Path('/bin'),Path('/model'),Path('/output'),'Hello','taglish-pro',300)
        for a in ('--unshare-all','MemoryMax=6G','MemorySwapMax=0','CPUQuota=200%','--cpu','--clearenv','2,3','RuntimeMaxSec=300'):
            self.assertIn(a,c)
        self.assertNotIn('sudo',c)
    def test_reviewed_plan_gate(self):
        with patch.object(v,'runtime_manifest') as m:
            with self.assertRaises(ValueError):v.run(Path('/build'),Path('/model'),Path('/cache'),v.normalize('Hi'),'a'*64,'b'*64,'taglish-pro',300)
            m.assert_not_called()
    def test_runtime_gate(self):
        plan=v.normalize('Hi')
        with patch.object(v,'runtime_manifest',return_value={'mock':True}):
            with self.assertRaisesRegex(ValueError,'manifest changed'):
                v.run(Path('/build'),Path('/model'),Path('/cache'),plan,v.sha(v.canonical(plan)),'b'*64,'taglish-pro',300)
    def test_mastering_and_raw_integrity(self):
        with tempfile.TemporaryDirectory() as td:
            raw=Path(td)/'raw.wav';out=Path(td)/'mastered.wav'
            with wave.open(str(raw),'wb') as w:
                w.setparams((1,2,48000,0,'NONE','not compressed'))
                w.writeframes(b''.join(struct.pack('<h',int(1000*math.sin(i*.1))) for i in range(48000)))
            before=raw.read_bytes();r=v.master(raw,out)
            self.assertEqual(before,raw.read_bytes())
            self.assertEqual(r['gain_db'],18)
            self.assertEqual(r['audio']['duration_ms'],1000)
    def test_review_not_publish(self):
        with patch.object(v,'verify_take',return_value={'assets':{'mastered.wav':'a'*64},'key':'b'*64}):
            r=v.review(Path('/cache/take'),'a'*64,[5]*6,'operator')
            self.assertEqual(r['score'],100)
            self.assertEqual(r['approval'],'HOLD')
            self.assertFalse(r['publication_enabled'])
            with self.assertRaises(ValueError):v.review(Path('/cache/take'),'c'*64,[5]*6,'operator')
if __name__=='__main__':unittest.main()
