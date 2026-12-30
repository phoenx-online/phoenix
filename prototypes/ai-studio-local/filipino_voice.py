"""V0.7 synthetic DEV Filipino voice benchmark and offline provider adapter.
No model downloads, cloud clients, arbitrary text, real voices, or publication.
"""
from __future__ import annotations
import argparse, hashlib, importlib, importlib.metadata, importlib.util, json, math, os, platform, re, shutil, signal, stat, subprocess, time, unicodedata
from pathlib import Path
from verify_preview import bounded_file, unique_object, require
from voiceover_engine import checked_audio
from timeline_engine import JOBS, ffmpeg

# Original synthetic sentences, not pulled from private creator/customer content.
GROUPS={
 'taglish': ["Bago gamitin, check muna natin yung label, ha?", "Tapos, ganito natin siya gamitin.",
 "Quick check lang, ito ba yung size na gusto mo?", "Kung ready ka na, let's start with the demo.", "May question ka? Leave a comment para masagot natin."],
 'tagalog': ["Magandang araw! Salamat sa inyong pagbisita.", "Basahin muna ang nakasulat sa etiketa.", "Tingnan natin ang bawat bahagi ng lalagyan.", "Piliin ang sukat na kailangan mo.", "Kung may tanong ka, sabihin mo lang."],
 'english': ["Let us take a closer look at the product label.", "Check the selected option before placing an order.", "Here is a quick demonstration.", "Thank you for watching the video.", "Please review the instructions on the package."],
 'casual': ["Kamusta? Andyan ka na ba?", "Teka lang, check natin kung tama yung napili.", "Okay, dyan muna tayo sa unang option.", "Sandali, tingnan natin ulit yung detalye.", "Sige, nandito lang ako kung may tanong ka."],
 'numbers_units': ["Ito yung 20 g na variant.", "Check mo kung 60 mL ang nakalagay.", "Piliin ang 2 items bago mag-checkout.", "Ang sample price ay 100 pesos lang.", "May 7 sachets sa demo pack."],
 'pronunciation': ["Check muna ang DemoQuest+ Coffee bago pumili.", "Ito naman ang DemoQuest+ Capsules na nasa box.", "Basahin ang label ng DemoCare Cream.", "Huwag mapagpalit ang pouch at box.", "Tingnan ang SKU bago i-confirm ang order."]}
CASES={f'{group}-{i:02d}':{'id':f'{group}-{i:02d}','category':group,'text':s} for group,lines in GROUPS.items() for i,s in enumerate(lines,1)}
# Conservative suggestions only. Never rewrite the canonical caption/label, product or claim.
SPELLINGS={'kamusta':'kumusta','andyan':'andiyan','dyan':'diyan'}
TOKEN=re.compile(r"[^\W\d_]+(?:[-’'][^\W\d_]+)*\+?|\d+(?:[.,]\d+)*",re.UNICODE)
PROVIDERS={'voxcpm2':'https://huggingface.co/openbmb/VoxCPM2','qnvoice':'https://huggingface.co/CholoAsis/qnvoice-filipino-voxcpm2-gguf'}
FILES=('voxcpm2-cli','voice-language.gguf','voice-acoustic.gguf')
MAX_MODEL=12*1024**3
# Publisher's pinned SHA256SUMS; runtime still requires independent provenance review.
QN_REVISION='87f3d9dffcea97c195755a171da6802bc841ecfc'
QN_HASHES={
 'voice-language.gguf':'75806a47e11d48499a9ebcb9c0ca0750117975d08364043ecf7229625aaa160d',
 'voice-acoustic.gguf':'3c075e9b867fe0a43294c0d0880f72b2646b051faa01dca298f5e12c1826539b',
 'voice-reference.wav':'082bd750066073c76f248efa63548e1c8662c086360eccc15cdcf8ae27209d50',
}


def canonical(x):return (json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
def sha(data):return hashlib.sha256(data).hexdigest()
def strict_hex(x):return isinstance(x,str) and bool(re.fullmatch(r'[0-9a-f]{64}',x))

def analyze(text):
    require(isinstance(text,str) and 0<len(text)<=300 and not any(unicodedata.category(c) in ('Cc','Cf','Cs') for c in text),'Invalid script')
    suggestions=[]
    for match in TOKEN.finditer(text):
        token=match.group(); replacement=SPELLINGS.get(token.casefold())
        if replacement:
            if token[0].isupper(): replacement=replacement.capitalize()
            suggestions.append({'start':match.start(),'end':match.end(),'original':token,'suggested':replacement,'approval':'REVIEW_REQUIRED'})
    return {'original':text,'caption':text,'speech_text':text,'normalization_suggestions':suggestions,
            'normalization_applied':False,'language_id':'NOT_RUN','approval':'HOLD'}


def taglid_analysis(text,approved_version):
    base=analyze(text)
    require(bool(re.fullmatch(r'[0-9][A-Za-z0-9.+!-]{0,39}',approved_version or '')),'Exact approved package version required')
    try: actual=importlib.metadata.version('taglid')
    except importlib.metadata.PackageNotFoundError as exc: raise ValueError('BLOCKED: approved TagLID package missing') from exc
    require(actual==approved_version,'TagLID version mismatch')
    raw=importlib.import_module('taglid.lid').lang_identify(text)
    require(type(raw) is list and len(raw)<=300,'Unexpected TagLID result')
    rows=[]
    for row in raw:
        require(type(row) is dict and isinstance(row.get('Word'),str) and 0<len(row['Word'])<=300,'Invalid TagLID word')
        scores=[]
        for key in ('eng','tgl'):
            score=row.get(key)
            require(type(score) in (int,float) and math.isfinite(score) and 0<=score<=1,'Invalid TagLID score')
            scores.append(score)
        tag='mixed_or_uncertain' if scores[0]==scores[1] else ('eng' if scores[0]>scores[1] else 'tgl')
        rows.append({'word':row['Word'],'eng':scores[0],'tgl':scores[1],'advisory_tag':tag})
    return {**base,'language_id':'TAGLID_ADVISORY_UNVERIFIED','package_version':actual,'tokens':rows}


def benchmark():
    return {'schema':'pcie.filipino_benchmark.v1','mode':'SYNTHETIC_DEV','cases':[dict(row,analysis=analyze(row['text'])) for row in CASES.values()],
            'suggested_provider_order':['qnvoice','voxcpm2'],'comparison_dimensions':['naturalness','pronunciation','code_switching','pacing','tone'],
            'ratings_scale':'1-5, native Filipino human reviewer; no automated quality pass',
            'approval':'HOLD','publication_enabled':False,'provider_spend_usd':0,'actual_inference':'NOT_RUN'}


def environment():
    return {'mode':'LOCAL_WORKSPACE_NOT_SERVER2','python':platform.python_version(),'machine':platform.machine(),
            'executables':{x:bool(shutil.which(x)) for x in ('ffmpeg','ffprobe','voxcpm2-cli')},
            'packages':{x:bool(importlib.util.find_spec(x)) for x in ('taglid','voxcpm','torch','soundfile')},
            'server2_verified':False,'weights_provisioned':'NOT_CHECKED','network_isolation_verified':False,
            'actual_inference':'NOT_RUN'}


def file_hash(path,limit):
    require(path.is_file() and not path.is_symlink(),'Expected regular approved file')
    st=path.stat(); require(stat.S_ISREG(st.st_mode) and 0<st.st_size<=limit,'Invalid file size')
    h=hashlib.sha256(); n=0
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(2**20),b''):
            n+=len(chunk);require(n<=limit,'File too large');h.update(chunk)
    require(n==st.st_size,'File changed during hash')
    return {'sha256':h.hexdigest(),'bytes':n}


def profile_files(profile,provider):
    require(provider in PROVIDERS,'Unknown provider')
    require(profile.is_absolute() and profile.is_dir() and not profile.is_symlink(),'Approved absolute profile directory required')
    names=FILES+(('voice-reference.wav',) if provider=='qnvoice' else ())
    require({p.name for p in profile.iterdir()}==set(names),'Profile needs only the fixed runtime and model files; no download')
    result={}
    for name in names:
        p=profile/name; result[name]=file_hash(p,8*1024**2 if name.endswith('.wav') else MAX_MODEL)
        if name.endswith('.gguf'):
            with p.open('rb') as f: require(f.read(4)==b'GGUF','Not a GGUF file')
    require(os.access(profile/'voxcpm2-cli',os.X_OK),'Runtime not executable')
    if provider=='qnvoice':
        require(all(result[name]['sha256']==expected for name,expected in QN_HASHES.items()),'QnVoice pinned publisher checksum mismatch')
        checked_audio(profile/'voice-reference.wav')
    return result


def inspect_profile(profile,provider):
    # Not an approval or verification of provenance. Exact expected digest must be independently reviewed.
    return {'schema':'pcie.filipino_profile.v1','provider':provider,'source':PROVIDERS[provider],
            'files':profile_files(profile,provider),'publisher_revision':QN_REVISION if provider=='qnvoice' else 'REVIEW_OPERATOR_SELECTED_GGUF_REVISION','reference_usage':'BUNDLED_SYNTHETIC_ONLY' if provider=='qnvoice' else 'NONE',
            'license_and_revision_review':'REQUIRED_OUTSIDE_THIS_TOOL','approval':'HOLD'}


def build_command(profile,provider,case_id,output):
    require(provider in PROVIDERS and case_id in CASES,'Unknown case or provider')
    args=[str(profile/'voxcpm2-cli'),'--text',CASES[case_id]['text'],'--output',str(output),'--seed','98000']
    if provider=='qnvoice':args+=['--reference',str(profile/'voice-reference.wav'),'--stream','--steps','93','--timesteps','6']
    return args+[str(profile/'voice-language.gguf'),str(profile/'voice-acoustic.gguf')]


def audio_metrics(path):
    info=checked_audio(path)
    pcm=ffmpeg(['-protocol_whitelist','file,pipe','-i',str(path.resolve()),'-vn','-ac','1','-ar','16000','-f','s16le','-'],timeout=20).stdout
    import array,sys
    samples=array.array('h');samples.frombytes(pcm)
    if sys.byteorder!='little':samples.byteswap()
    require(len(samples)>0,'Missing decoded samples')
    peak=max(abs(x) for x in samples)/32768; rms=math.sqrt(sum(x*x for x in samples)/len(samples))/32768
    def db(v):return round(20*math.log10(v),2) if v else None
    longest=run=0
    for start in range(0,len(samples),320):
        window=samples[start:start+320]
        is_quiet=math.sqrt(sum(x*x for x in window)/len(window))/32768 < .01
        run=run+len(window) if is_quiet else 0;longest=max(longest,run)
    return {**info,'peak_dbfs':db(peak),'rms_dbfs':db(rms),'longest_quiet_ms':round(longest/16),
            'decoded_clip_samples':sum(abs(x)>=32767 for x in samples),'human_voice_quality':'NOT_REVIEWED'}


def run(profile,provider,case_id,destination,approved_profile_sha,confirm_isolated):
    require(confirm_isolated is True,'BLOCKED: independently confirm isolated, network-denied, resource-limited DEV worker')
    require(strict_hex(approved_profile_sha),'Exact independently reviewed profile digest required')
    require(case_id in CASES,'Unknown benchmark case')
    manifest=inspect_profile(profile,provider); actual=sha(canonical(manifest))
    require(actual==approved_profile_sha,'Approved profile digest mismatch')
    require(not destination.resolve().is_relative_to(profile.resolve()) and not profile.resolve().is_relative_to(destination.resolve()),'Use distinct output directory')
    destination.mkdir(mode=0o700,parents=False,exist_ok=False)
    try:
        output=destination.resolve()/'sample.wav'
        env={'PATH':'/usr/bin:/bin','HOME':str(destination.resolve()),'LANG':'C.UTF-8','OMP_NUM_THREADS':'2','HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1'}
        start=time.monotonic(); proc=subprocess.Popen(build_command(profile,provider,case_id,output),cwd=destination,env=env,
            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
        try: require(proc.wait(timeout=300)==0,'Local inference failed; no fallback or retry')
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid,signal.SIGKILL);proc.wait();raise ValueError('Local inference timed out; no automatic retry')
        elapsed=round(time.monotonic()-start,3)
        require({p.name for p in destination.iterdir()}=={'sample.wav'},'Unexpected provider outputs')
        metrics=audio_metrics(output)
        require(sha(canonical(inspect_profile(profile,provider)))==actual,'Approved provider files changed')
        report={'schema':'pcie.filipino_take.v1','case':CASES[case_id],'provider':provider,'profile_sha256':actual,
                'audio':metrics,'wall_seconds':elapsed,'real_time_factor':round(elapsed/(metrics['duration_ms']/1000),3),
                'provider_cost_by_engine_usd':0,'memory_peak':'NOT_MEASURED','approval':'HOLD','publication_enabled':False,
                'quality':'NATIVE_LISTENER_REVIEW_REQUIRED','network_boundary':'OPERATOR_ACK_NOT_VERIFIED'}
        (destination/'manifest.json').write_bytes(canonical(report));return report
    except BaseException:
        shutil.rmtree(destination);raise


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='action',required=True)
    sub.add_parser('benchmark');sub.add_parser('environment')
    a=sub.add_parser('analyze');a.add_argument('--case',choices=CASES,required=True);a.add_argument('--taglid-version')
    for action in ('inspect-profile','run'):
        a=sub.add_parser(action);a.add_argument('--profile',type=Path,required=True);a.add_argument('--provider',choices=PROVIDERS,required=True)
        if action=='run':
            a.add_argument('--case',choices=CASES,required=True);a.add_argument('--output',type=Path,required=True)
            a.add_argument('--reviewed-profile-sha256',required=True);a.add_argument('--confirm-network-denied-worker',action='store_true')
    x=p.parse_args()
    try:
        if x.action=='benchmark':r=benchmark()
        elif x.action=='environment':r=environment()
        elif x.action=='analyze':r=taglid_analysis(CASES[x.case]['text'],x.taglid_version) if x.taglid_version else analyze(CASES[x.case]['text'])
        elif x.action=='inspect-profile':
            obj=inspect_profile(x.profile,x.provider);r={'profile':obj,'profile_sha256':sha(canonical(obj))}
        else:r=run(x.profile,x.provider,x.case,x.output,x.reviewed_profile_sha256,x.confirm_network_denied_worker)
        print(canonical(r).decode(),end='')
    finally:JOBS.close()

if __name__=='__main__':main()
