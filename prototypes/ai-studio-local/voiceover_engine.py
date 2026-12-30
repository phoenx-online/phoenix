"""V0.5 synthetic DEV voiceover import: offline request, exact review, timed preview.
No HTTP client, API keys, real footage, implicit provider fallback or publication.
"""
from __future__ import annotations
import argparse
import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path
from timeline_engine import (FORMATS, FONT, JOBS, INTRO_MS, WATERMARK, ffmpeg, ffprobe,
    load_review, require, digest, json_bytes, read_json, file_digest, probe_av, srt)
from motion_engine import render as render_motion, selection, wrap
from verify_preview import bounded_file, unique_object

SCRIPTS = {
    'taglish': ('Guys, quick tip lang! Check muna natin ang label.',
                'Tapos, tingnan natin kung paano ito gamitin nang tama.'),
    'taglish-natural': ('Bago gamitin, check muna natin yung label, ha?',
                        'Tapos, ganito natin siya gamitin.'),
    'tagalog': ('Bago gamitin, basahin muna ang nakasulat sa etiketa.',
                'Tingnan natin kung paano ito gamitin nang tama.'),
    'ugc': ('Wait lang! Check muna natin ang label, ha?',
            'Ready? Tara, tingnan natin ang tamang paraan ng paggamit.'),
    'english': ('Quick tip! Check the product label first.',
                'Now, let’s see how to use it properly.'),
}
# The provider is operator-declared, never authenticated by a local import.
PROVIDERS = ('grok', 'elevenlabs', 'azure', 'sound', 'human', 'local_qa_tone', 'voxcpm2', 'qnvoice')
MAX_AUDIO = 8 * 1024 * 1024
MAX_SECONDS = 15


def grok_request(preset, voice='ara'):
    require(preset in SCRIPTS and voice in ('ara','sal','rex','eve'), 'Unknown preset or voice')
    # Request recipe only: no credentials, no egress. One request per scene, no auto retries.
    texts = SCRIPTS[preset]
    return {'schema':'pcie.voiceover_request.v1','endpoint':'https://api.grok.com/v1/tts',
            'request_status':'NOT_SENT','provider':'grok','preset':preset,
            'filipino_support':'EXPERIMENTAL_UNVERIFIED' if preset != 'english' else 'EN_DOCUMENTED',
            'requests':[{'text':t,'voice_id':voice,'language':'en' if preset=='english' else 'auto',
                         'output_format':{'codec':'mp3','sample_rate':44100,'bit_rate':192000}}
                        for t in texts],
            'input_characters':sum(map(len,texts)), 'actual_provider_spend_usd':None,
            'estimated_usd_at_15_per_million_chars':round(sum(map(len,texts))*15/1_000_000,6),
            'requires_separate_provider_access_and_spend_authorization':True}


def checked_audio(path):
    require(path.suffix.lower() in ('.mp3','.wav'),'Local WAV or MP3 only')
    data=bounded_file(path,MAX_AUDIO)
    is_wav=data[:4]==b'RIFF' and data[8:12]==b'WAVE'
    is_mp3=data[:3]==b'ID3' or (len(data)>=2 and data[0]==255 and data[1]&224==224)
    require((path.suffix.lower()=='.wav' and is_wav) or (path.suffix.lower()=='.mp3' and is_mp3),
            'Audio container mismatch')
    raw=subprocess.check_output(['ffprobe','-v','error','-protocol_whitelist','file,pipe','-show_entries',
        'stream=codec_type,codec_name,channels,sample_rate:format=duration','-of','json',str(path.resolve())],
        timeout=15,stderr=subprocess.DEVNULL)
    info=json.loads(raw); streams=info['streams']; require(len(streams)==1,'Audio-only single stream required')
    st=streams[0]
    require(st['codec_type']=='audio' and st['codec_name'] in ('mp3','pcm_s16le','pcm_s24le','pcm_s32le','pcm_f32le')
            and st['channels'] in (1,2) and 16000<=int(st['sample_rate'])<=48000,'Unsupported audio stream')
    length=float(info['format']['duration']); require(math.isfinite(length) and .5<=length<=MAX_SECONDS,'Voice clip duration outside bounds')
    # Detect empty/all-zero assets without asserting speech quality. No automatic speech recognition.
    pcm=ffmpeg(['-protocol_whitelist','file,pipe','-i',str(path.resolve()),'-vn','-ac','1','-ar','16000','-f','s16le','-'],timeout=20).stdout
    require(0<len(pcm)<=MAX_SECONDS*32000+32000 and any(pcm),'Silent/invalid audio')
    return {'sha256':digest(data),'duration_ms':round(length*1000)}


def plan(fixture,preset,provider,audio_paths):
    require(preset in SCRIPTS and provider in PROVIDERS and len(audio_paths)==2,'Unknown voiceover configuration')
    _,old,old_sha=load_review(fixture)
    require(len(old['cuts'])==2,'Expected two retained synthetic scenes')
    cursor=INTRO_MS; scenes=[]; cues=[]
    for i,(cut,text,path) in enumerate(zip(old['cuts'],SCRIPTS[preset],audio_paths),1):
        audio=checked_audio(path); # ceil to exact three-frame increments at 24fps
        scene_ms=max(cut['source_end_ms']-cut['source_start_ms'],math.ceil((audio['duration_ms']+500)/125)*125)
        scenes.append({'id':cut['id'],'source_start_ms':cut['source_start_ms'],'source_end_ms':cut['source_end_ms'],
                       'output_start_ms':cursor,'duration_ms':scene_ms,'audio':audio})
        cues.append({'id':cut['id'],'start_ms':cursor+250,'end_ms':cursor+250+audio['duration_ms'],
                     'text':text})
        cursor+=scene_ms
    return {'schema':'pcie.voiceover_plan.v1','mode':'SYNTHETIC_DEV','preset':preset,'declared_provider':provider,
            'source_sha256':old['source_sha256'],'v04_plan_sha256':old_sha,'intro':old['intro'],
            'scenes':scenes,'subtitles':cues,'duration_ms':cursor,'subtitle_alignment':'SCENE_LEVEL_MANUAL_REVIEW_REQUIRED',
            'narration_quality':'UNVERIFIED_OPERATOR_MUST_LISTEN','original_audio':'MUTED',
            'retime':'HOLD_LAST_SYNTHETIC_FRAME_NO_SPEECH_STRETCH','approval':'HOLD','publication_enabled':False,
            'external_spend_by_this_engine_usd':0,'imported_provider_spend_usd':None}


def prepare(fixture,preset,provider,inputs,work):
    # Do not modify old fixture or audio input. Snapshot validated bytes, then bind exact local digest.
    require(not work.resolve().is_relative_to(fixture.resolve()) and not fixture.resolve().is_relative_to(work.resolve()),'Use separate work directory')
    work.mkdir(mode=0o700,parents=False,exist_ok=False)
    try:
        paths=[]
        for i,src in enumerate(inputs,1):
            checked_audio(src)
            dest=work/f'line{i}{src.suffix.lower()}'; dest.write_bytes(bounded_file(src,MAX_AUDIO)); paths.append(dest)
        p=plan(fixture,preset,provider,paths); raw=json_bytes(p)
        (work/'plan.json').write_bytes(raw)
        (work/'review.txt').write_text(f'PHOENIX voiceover | HOLD\nProvider self-declared: {provider}\nPreset: {preset}\nListen to both clips; verify exact words, pronunciation, rights and timing.\nPlan SHA256: {digest(raw)}\nPreview duration {p["duration_ms"]/1000:.3f}s; no speech speedup.\nNo publishing or provider request.\n',encoding='utf8')
        return {'plan_sha256':digest(raw),'duration_ms':p['duration_ms'],'approval':'HOLD'}
    except BaseException:
        shutil.rmtree(work); raise


def load(fixture,work):
    require(work.is_dir() and not work.is_symlink(),'Expected trusted work dir')
    p,raw=read_json(work/'plan.json'); paths=[]
    for i in (1,2):
        candidates=[work/f'line{i}{ext}' for ext in ('.wav','.mp3') if (work/f'line{i}{ext}').exists()]
        require(len(candidates)==1,'Exactly one clip per line required'); paths+=candidates
    require({x.name for x in work.iterdir()}=={'plan.json','review.txt',*(p.name for p in paths)},'Unexpected work files')
    require(raw==json_bytes(plan(fixture,p['preset'],p['declared_provider'],paths)),'Voiceover plan/source/audio changed')
    return p,digest(raw),paths


def render_variant(fixture,p,paths,ratio,output):
    width,height=FORMATS[ratio]; source=fixture/'source.mp4'
    with tempfile.TemporaryDirectory(prefix='pcie-voice-') as td:
        w=Path(td); row,palette,_=selection(p['intro']['template_id'],p['intro']['palette'],p['intro']['font'],2)
        render_motion(row,palette,p['intro']['font'],ratio,2,w/'intro.mp4')
        notice=WATERMARK if p['declared_provider']!='local_qa_tone' else 'TECHNICAL QA TONES | NOT NARRATION'
        (w/'hold.txt').write_text(notice,encoding='utf8')
        f=['[0:v]setpts=PTS-STARTPTS,setsar=1,format=yuv420p[v0]',
           'anullsrc=r=48000:cl=mono,atrim=duration=2,asetpts=PTS-STARTPTS[a0]']; pairs=['[v0][a0]']
        for i,(scene,cue) in enumerate(zip(p['scenes'],p['subtitles']),1):
            sec=scene['duration_ms']/1000; a=scene['source_start_ms']/1000; b=scene['source_end_ms']/1000
            (w/f'sub{i}.txt').write_text('\n'.join(wrap(cue['text'],32 if width==720 else 46)),encoding='utf8')
            f.append(f'[1:v]trim=start={a}:end={b},setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration={sec},'
                     f'trim=duration={sec},scale={width-80}:{height-200}:force_original_aspect_ratio=decrease:force_divisible_by=2,'
                     f'pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=0x101d2a,setsar=1,'
                     f'drawtext=fontfile={FONT}:textfile=sub{i}.txt:expansion=none:fontsize={29 if width==720 else 34}:'
                     f'fontcolor=white:box=1:boxcolor=black@0.55:boxborderw=12:line_spacing=7:x=(w-text_w)/2:y=h-160:'
                     f"enable='between(t,0.25,{0.25+scene['audio']['duration_ms']/1000})',"
                     f'drawtext=fontfile={FONT}:textfile=hold.txt:expansion=none:fontsize=15:fontcolor=0xf5c778:x=(w-text_w)/2:y=h-37,format=yuv420p[v{i}]')
            f.append(f'[{i+1}:a]aresample=48000,aformat=channel_layouts=mono,asetpts=PTS-STARTPTS,adelay=250:all=1,apad,atrim=duration={sec}[a{i}]')
            pairs.append(f'[v{i}][a{i}]')
        f.append(''.join(pairs)+f'concat=n={len(pairs)}:v=1:a=1[v][raw]')
        f.append('[raw]highpass=f=80,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,aformat=channel_layouts=mono[a]')
        args=['-n','-protocol_whitelist','file,pipe','-i','intro.mp4','-protocol_whitelist','file,pipe','-i',str(source.resolve())]
        for path in paths: args+=['-protocol_whitelist','file,pipe','-i',str(path.resolve())]
        ffmpeg(args+['-filter_complex_threads','1','-filter_complex',';'.join(f),'-map','[v]','-map','[a]',
                    '-t',f"{p['duration_ms']/1000:.3f}",'-c:v','libx264','-preset','ultrafast','-crf','23','-r','24',
                    '-pix_fmt','yuv420p','-threads','2','-c:a','aac','-ar','48000','-ac','1','-movflags','+faststart',str(output.resolve())],cwd=w)
    probe_av(output,(width,height),p['duration_ms'])


def render(fixture,work,output,reviewed_sha):
    p,sha,paths=load(fixture,work); require(sha==reviewed_sha,'Exact reviewed plan SHA required')
    require(all(not output.resolve().is_relative_to(x.resolve()) and not x.resolve().is_relative_to(output.resolve()) for x in (work,fixture)),'Use separate output directory')
    output.mkdir(mode=0o700,parents=False,exist_ok=False)
    try:
        subs=srt(p); (output/'subtitles.srt').write_bytes(subs); variants=[]
        for ratio,size in FORMATS.items():
            filename=ratio.replace(':','x')+'.mp4'; target=output/filename
            render_variant(fixture,p,paths,ratio,target)
            variants.append({'file':filename,'aspect_ratio':ratio,'sha256':file_digest(target),'size':list(size),'approval':'HOLD'})
        require(load(fixture,work)[1]==sha,'Input changed during render')
        manifest={'schema':'pcie.voiceover_preview.v1','plan_sha256':sha,'source_sha256':p['source_sha256'],
            'duration_ms':p['duration_ms'],'declared_provider':p['declared_provider'],'preset':p['preset'],
            'subtitle_sha256':digest(subs),'variants':variants,'approval':'HOLD','publication_enabled':False,
            'provider_cost_by_engine_usd':0,'imported_provider_cost_usd':None,'voice_quality':'NOT_CERTIFIED'}
        (output/'manifest.json').write_bytes(json_bytes(manifest)); return manifest
    except BaseException:
        shutil.rmtree(output); raise


def verify(fixture,work,output):
    p,sha,_=load(fixture,work); m,_=read_json(output/'manifest.json')
    require(output.is_dir() and not output.is_symlink() and {x.name for x in output.iterdir()}=={'manifest.json','subtitles.srt',*(r.replace(':','x')+'.mp4' for r in FORMATS)},'Invalid bundle')
    subs=bounded_file(output/'subtitles.srt',16*1024); require(subs==srt(p),'Subtitle mismatch')
    expected=[]
    for ratio,size in FORMATS.items():
        name=ratio.replace(':','x')+'.mp4'; target=output/name; probe_av(target,size,p['duration_ms'])
        expected.append({'file':name,'aspect_ratio':ratio,'sha256':file_digest(target),'size':list(size),'approval':'HOLD'})
    require(m=={'schema':'pcie.voiceover_preview.v1','plan_sha256':sha,'source_sha256':p['source_sha256'],
      'duration_ms':p['duration_ms'],'declared_provider':p['declared_provider'],'preset':p['preset'],'subtitle_sha256':digest(subs),
      'variants':expected,'approval':'HOLD','publication_enabled':False,'provider_cost_by_engine_usd':0,
      'imported_provider_cost_usd':None,'voice_quality':'NOT_CERTIFIED'},'Manifest mismatch')
    return {'status':'PASS','variants_verified':len(expected),'duration_ms':p['duration_ms'],'source_unchanged':True,'approval':'HOLD'}


def main():
    parser=argparse.ArgumentParser(description=__doc__); sub=parser.add_subparsers(dest='action',required=True)
    req=sub.add_parser('grok-request'); req.add_argument('--preset',choices=SCRIPTS,required=True); req.add_argument('--voice',default='ara')
    for action in ('prepare','render','verify'):
        p=sub.add_parser(action); p.add_argument('--fixture',type=Path,required=True); p.add_argument('--work',type=Path,required=True)
        if action=='prepare':
            p.add_argument('--preset',choices=SCRIPTS,required=True); p.add_argument('--provider',choices=PROVIDERS,required=True)
            p.add_argument('--audio',type=Path,nargs=2,required=True)
        else: p.add_argument('--output',type=Path,required=True)
        if action=='render': p.add_argument('--reviewed-plan-sha256',required=True)
    a=parser.parse_args()
    try:
        if a.action=='grok-request': result=grok_request(a.preset,a.voice)
        elif a.action=='prepare': result=prepare(a.fixture,a.preset,a.provider,a.audio,a.work)
        elif a.action=='render': result=render(a.fixture,a.work,a.output,a.reviewed_plan_sha256)
        else: result=verify(a.fixture,a.work,a.output)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    finally: JOBS.close()

if __name__=='__main__': main()
