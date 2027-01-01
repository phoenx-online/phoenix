"""V0.8 local operator workflow. DEV only; no publishing or provider fallbacks."""
from __future__ import annotations
import argparse, fcntl, hashlib, json, math, os, re, shutil, stat, subprocess, tempfile, time
from pathlib import Path
from filipino_voice import analyze, canonical, sha, strict_hex, file_hash, QN_HASHES, QN_REVISION
from voiceover_engine import checked_audio

VERSION = '0.8.0'
RUNTIME_REV = 'e0eca9d8f57ac8f5a5ad6191a8007b93436c1e71'
CLI_SHA = 'f04c994d94a8b18a744a0e14db8fa13a4f3ef002b5fbca8b81d01bcb1cf307e3'
LICENSE_SHA = 'cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30'
PROFILES = {
    'filipina-baseline': {'steps':93,'timesteps':6,'seed':98000},
    'taglish-pro': {'steps':93,'timesteps':6,'seed':98000},
    'fast-experiment': {'steps':93,'timesteps':4,'seed':98000},
}
BASELINE = {'case':'PH-001','audio_seconds':1.44,'inference_seconds':84.402,
            'rtf':58.613,'peak_memory_gib_reported':2.7,'swap_bytes':0,
            'owner_score':80,'evidence':'operator log and one owner listening evaluation'}
CASES = {'PH-001':'Magandang hapon po.',
         'PH-003':'Bago gamitin, check muna natin yung label, ha?',
         'PH-009':'Add to cart na habang available pa ang ating special offer.'}
ATTRIBUTION = 'Asis, O. P. (2026). Offline Filipino Speech on iOS with Quantized VoxCPM2. https://doi.org/10.5281/zenodo.24022272'

def need(ok, msg):
    if not ok: raise ValueError(msg)

def read_json(path):
    need(path.is_file() and not path.is_symlink() and path.stat().st_size <= 128*1024, 'Invalid JSON file')
    def unique(pairs):
        out={}
        for k,v in pairs:
            need(k not in out,'Duplicate JSON key');out[k]=v
        return out
    return json.loads(path.read_text(),object_pairs_hook=unique)

def normalize(text, dictionary=None):
    base=analyze(text); rules=dictionary or {}
    need(type(rules) is dict and len(rules)<=100,'Invalid dictionary')
    suggestions=list(base['normalization_suggestions'])
    for term, spoken in rules.items():
        need(type(term) is str and type(spoken) is str and len(term)<=80 and len(spoken)<=100,'Invalid pronunciation rule')
        analyze(term);analyze(spoken)
        for m in re.finditer(r'(?<![\w+])'+re.escape(term)+r'(?![\w+])',text,re.IGNORECASE):
            suggestions.append({'start':m.start(),'end':m.end(),'original':m.group(),'suggested':spoken,'approval':'REVIEW_REQUIRED'})
    # Longer dictionary matches take precedence; no overlapping replacements.
    selected=[]
    for s in sorted(suggestions,key=lambda x:(x['start'],-(x['end']-x['start']))):
        if not selected or s['start']>=selected[-1]['end']: selected.append(s)
    proposed=text
    for s in reversed(selected): proposed=proposed[:s['start']]+s['suggested']+proposed[s['end']:]
    analyze(proposed)
    return {'schema':'pcie.voice08.plan','caption':text,'speech_text':proposed,'edits':selected,
            'dictionary_sha256':sha(canonical(rules)),'review':'REQUIRED','publication_enabled':False}

def runtime_manifest(build,model):
    need(build.is_absolute() and model.is_absolute() and build.is_dir() and model.is_dir(),'Absolute directories required')
    files={}
    # Bind the whole build/bin directory, so include every entry and reject outside symlinks.
    for p in sorted(build.iterdir()):
        if p.is_symlink():
            dest=p.resolve(strict=True)
            need(dest.parent==build.resolve() and dest.is_file(),'Runtime symlink escapes bin')
            files[p.name]={'symlink':os.readlink(p),'target':dest.name}
        else:
            files[p.name]=file_hash(p,512*1024**2)
    need(files.get('voxcpm2-cli',{}).get('sha256')==CLI_SHA,'Observed Server 2 CLI digest mismatch')
    need(os.access(build/'voxcpm2-cli',os.X_OK),'Missing executable permission')
    models={}
    for name,expected in {**QN_HASHES,'LICENSE':LICENSE_SHA}.items():
        models[name]=file_hash(model/name,12*1024**3)
        need(models[name]['sha256']==expected,'Publisher hash mismatch: '+name)
    need({p.name for p in model.iterdir()}==set(QN_HASHES)|{'LICENSE','NOTICE','README.md','MODEL_REVISION.txt','SHA256SUMS'},'Unexpected model directory contents')
    for name in ('NOTICE','README.md','MODEL_REVISION.txt','SHA256SUMS'):
        models[name]=file_hash(model/name,1024**2)
    need((model/'MODEL_REVISION.txt').read_text().strip()==QN_REVISION,'Model revision mismatch')
    return {'schema':'pcie.voice08.runtime','runtime_revision':RUNTIME_REV,'publisher_revision':QN_REVISION,
            'runtime_files':files,'model_files':models,'attribution':ATTRIBUTION,
            'system_libraries':'OPERATOR_REVIEW_REQUIRED','approval':'HOLD'}

def command(build,model,out,script,profile,timeout):
    need(profile in PROFILES and timeout in (300,600),'Unsupported profile or timeout')
    p=PROFILES[profile]
    return ['/usr/bin/systemd-run','--user','--wait','--pipe','--collect',
            '-p','MemoryMax=6G','-p','MemorySwapMax=0','-p','CPUQuota=200%',
            '-p',f'RuntimeMaxSec={timeout}','/usr/bin/bwrap','--unshare-all','--die-with-parent','--new-session',
            '--ro-bind','/usr','/usr','--symlink','usr/lib','/lib','--symlink','usr/lib64','/lib64',
            '--proc','/proc','--dev','/dev','--tmpfs','/tmp',
            '--ro-bind',str(build),'/runtime','--ro-bind',str(model),'/model',
            '--bind',str(out),'/output','--chdir','/output','--clearenv','--setenv','PATH','/usr/bin',
            '--setenv','HOME','/tmp','--setenv','OMP_NUM_THREADS','2','--setenv','LD_LIBRARY_PATH','/runtime',
            '/usr/bin/taskset','-c','2,3','/runtime/voxcpm2-cli','--cpu','--n-gpu-layers','0',
            '--text',script,'--reference','/model/voice-reference.wav','--output','/output/raw.wav',
            '--stream','--steps',str(p['steps']),'--timesteps',str(p['timesteps']),'--seed',str(p['seed']),
            '/model/voice-language.gguf','/model/voice-acoustic.gguf']

def master(raw,out):
    # Decode native 48k PCM to measure actual samples (no resampling-induced clipping).
    import array,sys
    checked_audio(raw)
    pcm=subprocess.check_output(['ffmpeg','-v','error','-protocol_whitelist','file,pipe','-i',str(raw),
                                 '-ac','1','-ar','48000','-f','s16le','-'],timeout=20)
    a=array.array('h');a.frombytes(pcm)
    if sys.byteorder!='little':a.byteswap()
    peak=max(abs(x) for x in a)/32768
    need(peak>0 and peak<32767/32768,'Silent/clipped input')
    gain=min(18,max(0,-3-20*math.log10(peak)))
    subprocess.run(['ffmpeg','-v','error','-nostdin','-n','-protocol_whitelist','file,pipe','-i',str(raw),
                    '-af',f'volume={gain:.4f}dB','-ac','1','-ar','48000','-c:a','pcm_s16le',str(out)],
                   check=True,timeout=30)
    return {'gain_db':round(gain,4),'raw_peak_dbfs':round(20*math.log10(peak),3),'audio':checked_audio(out)}

def cache_key(runtime_sha,plan,profile,timeout):
    return sha(canonical({'version':VERSION,'runtime_sha':runtime_sha,'plan':plan,'profile':profile,
                          'parameters':PROFILES[profile],'timeout':timeout,'mastering':'peak-minus3-cap18-v1'}))

def private_dir(path):
    path.mkdir(mode=0o700,parents=False,exist_ok=True)
    need(path.is_dir() and not path.is_symlink() and path.stat().st_uid==os.getuid()
         and stat.S_IMODE(path.stat().st_mode)==0o700,'Private owner-only cache directory required')

def verify_take(directory,key):
    report=read_json(directory/'manifest.json')
    need(report['key']==key and report['publication_enabled'] is False and report['approval']=='HOLD','Bad cache manifest')
    for name,expected in report['assets'].items():
        need(name in ('raw.wav','mastered.wav','inference.log'),'Unexpected cached asset')
        need(file_hash(directory/name,16*1024**2)['sha256']==expected,'Cache hash mismatch')
    need(set(report['assets'])=={'raw.wav','mastered.wav','inference.log'},'Missing cached assets')
    checked_audio(directory/'raw.wav');checked_audio(directory/'mastered.wav')
    return report

def run(build,model,cache,plan,plan_sha,reviewed_runtime,profile,timeout,*,cache_only=False):
    need(strict_hex(plan_sha) and sha(canonical(plan))==plan_sha,'Exact reviewed text plan digest required')
    need(plan.get('schema')=='pcie.voice08.plan' and plan.get('publication_enabled') is False,'Invalid plan')
    analyze(plan['speech_text']);analyze(plan['caption'])
    need(strict_hex(reviewed_runtime),'Exact independently reviewed runtime digest required')
    manifest=runtime_manifest(build,model)
    need(sha(canonical(manifest))==reviewed_runtime,'Runtime manifest changed')
    need(all(Path('/usr/bin/'+t).is_file() for t in ('systemd-run','bwrap','taskset')),'Resource tools unavailable')
    need(all(not cache.resolve().is_relative_to(p.resolve()) and not p.resolve().is_relative_to(cache.resolve()) for p in (build,model)),'Separate cache required')
    private_dir(cache)
    key=cache_key(reviewed_runtime,plan,profile,timeout)
    with (cache/'worker.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        target=cache/key
        if target.exists():
            need(target.is_dir() and not target.is_symlink(),'Invalid cache entry')
            report=verify_take(target,key)
            need(report.get('plan_sha256')==plan_sha and report.get('runtime_sha256')==reviewed_runtime
                 and report.get('profile')==profile,'Cache manifest plan/runtime/profile mismatch')
            return {**report,'cache_hit':True,'directory':str(target)}
        need(not cache_only,f'Cache-only recovery: missing exact take {key}; inference disabled')
        work=Path(tempfile.mkdtemp(prefix='.take-',dir=cache))
        try:
            start=time.monotonic()
            with (work/'inference.log').open('wb') as log:
                subprocess.run(command(build,model,work,plan['speech_text'],profile,timeout),stdout=log,stderr=subprocess.STDOUT,
                               stdin=subprocess.DEVNULL,check=True,timeout=timeout+60)
            wall=time.monotonic()-start
            need({p.name for p in work.iterdir()}=={'raw.wav','inference.log'},'Unexpected runtime outputs')
            raw=checked_audio(work/'raw.wav')
            result=master(work/'raw.wav',work/'mastered.wav')
            need(sha(canonical(runtime_manifest(build,model)))==reviewed_runtime,'Runtime/model changed during run')
            assets={n:file_hash(work/n,16*1024**2)['sha256'] for n in ('raw.wav','mastered.wav','inference.log')}
            report={'schema':'pcie.voice08.take','key':key,'profile':profile,'runtime_sha256':reviewed_runtime,
                    'plan_sha256':plan_sha,'assets':assets,'raw':raw,'mastering':result,'wall_seconds':round(wall,3),
                    'wall_rtf':round(wall/(raw['duration_ms']/1000),3),
                    'memory_and_swap':'see original systemd supervisor log; not parsed',
                    'approval':'HOLD','publication_enabled':False,'attribution':ATTRIBUTION}
            (work/'manifest.json').write_bytes(canonical(report))
            work.rename(target)
            return {**report,'cache_hit':False,'directory':str(target)}
        except BaseException:
            # Retain failure log for operator investigation; never treat as cache entry.
            raise

def review(directory,expected_audio,ratings,reviewer):
    m=verify_take(directory,directory.name)
    need(m['assets']['mastered.wav']==expected_audio,'Exact reviewed audio digest required')
    need(type(ratings) is list and len(ratings)==6 and all(type(x) is int and 1<=x<=5 for x in ratings),'Six ratings 1-5 required')
    analyze(reviewer)
    score=sum(ratings)/30*100
    return {'schema':'pcie.voice08.listening','audio_sha256':expected_audio,'take_key':m['key'],
            'ratings':ratings,'score':round(score,2),'reviewer_operator_declared':reviewer,
            'listening_result':'CANDIDATE' if score>=90 else 'REVISE','approval':'HOLD','publication_enabled':False}

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='action',required=True)
    sub.add_parser('benchmark')
    a=sub.add_parser('plan');g=a.add_mutually_exclusive_group(required=True);g.add_argument('--case',choices=CASES);g.add_argument('--text');a.add_argument('--dictionary',type=Path)
    for action in ('inspect','run'):
        a=sub.add_parser(action);a.add_argument('--build',type=Path,required=True);a.add_argument('--model',type=Path,required=True)
        if action=='run':
            a.add_argument('--cache',type=Path,required=True);a.add_argument('--plan',type=Path,required=True)
            a.add_argument('--reviewed-plan-sha256',required=True);a.add_argument('--reviewed-runtime-sha256',required=True)
            a.add_argument('--profile',choices=PROFILES,default='taglish-pro');a.add_argument('--timeout',type=int,choices=(300,600),default=300)
    a=sub.add_parser('review');a.add_argument('--take',type=Path,required=True);a.add_argument('--audio-sha256',required=True);a.add_argument('--ratings',type=int,nargs=6,required=True);a.add_argument('--reviewer',required=True)
    x=p.parse_args()
    if x.action=='benchmark': result={'baseline':BASELINE,'cases':CASES,'profiles':PROFILES,'new_inference':'NOT_RUN'}
    elif x.action=='plan': result=normalize(CASES[x.case] if x.case else x.text,read_json(x.dictionary) if x.dictionary else None)
    elif x.action=='inspect': result=runtime_manifest(x.build,x.model)
    elif x.action=='run': result=run(x.build,x.model,x.cache,read_json(x.plan),x.reviewed_plan_sha256,x.reviewed_runtime_sha256,x.profile,x.timeout)
    else: result=review(x.take,x.audio_sha256,x.ratings,x.reviewer)
    print(canonical(result).decode(),end='')

if __name__=='__main__':
    from timeline_engine import JOBS
    try: main()
    finally: JOBS.close()
