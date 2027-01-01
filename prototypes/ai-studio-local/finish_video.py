"""Finish Mode: local, reviewed sentence narration and source-video compositing.
No publishing, music, source rewriting, third-party calls or automatic approvals.
"""
from __future__ import annotations
import argparse, json, math, os, re, stat, subprocess, sys, wave
from decimal import Decimal, InvalidOperation, ROUND_FLOOR
from pathlib import Path
import filipino_voice_v08 as voice
import finish_motion as motion
from filipino_voice import canonical, sha, file_hash, strict_hex, analyze

FPS=24
RATE=48000
SPF=RATE//FPS
MIN_FRAMES=15*FPS
MAX_FRAMES=30*FPS
SHORT_TARGET_FRAMES=16*FPS
TIMELINE_POLICY='adaptive-short-tail-v0.9.1'
FORMATS={'vertical':(720,1280),'square':(720,720),'landscape':(1280,720)}
LIMIT=2*1024**3
PROFILE='taglish-pro'
FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
need=voice.need

def local_source(root,name):
    need(type(name) is str and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_. -]{0,180}',name),'Use a simple local filename')
    p=root/name
    need(p.suffix.lower() in ('.mp4','.mov','.mkv','.webm','.png','.jpg','.jpeg'), 'Unsupported source type')
    need(p.parent.resolve()==root.resolve() and not p.is_symlink(),'Source escape')
    return p

def source_hash(root,name):
    return file_hash(local_source(root,name),LIMIT)['sha256']

def input_format(path):
    return {'.mp4':'mov','.mov':'mov','.mkv':'matroska','.webm':'matroska',
            '.png':'image2','.jpg':'image2','.jpeg':'image2'}[path.suffix.lower()]

def make_plan(spec,root,dictionary):
    need(type(spec) is dict and set(spec)=={'title','cta','scenes'},'Invalid input specification')
    need(4<=len(spec['scenes'])<=8,'Use 4–8 sentences')
    for k in ('title','cta'):
        analyze(spec[k]);need(len(spec[k])<=32,'Short title/CTA only')
    scenes=[]
    for s in spec['scenes']:
        need(type(s) is dict and set(s)=={'caption','source','start_ms'},'Invalid scene')
        need(type(s['start_ms']) is int and 0<=s['start_ms']<=600000,'Invalid source offset')
        need(len(s['caption'])<=90,'Short sentence only')
        scenes.append({'voice':voice.normalize(s['caption'],dictionary),'source':s['source'],
                       'source_sha256':source_hash(root,s['source']),'start_ms':s['start_ms']})
    return {'schema':'pcie.finish.plan.v1','title':spec['title'],'cta':spec['cta'],'scenes':scenes,
            'profile':PROFILE,'source_audio':'MUTED','approval':'HOLD','publication_enabled':False}

def verify_plan(plan,digest,root):
    need(strict_hex(digest) and sha(canonical(plan))==digest,'Reviewed exact plan digest required')
    need(plan['schema']=='pcie.finish.plan.v1' and plan['profile']==PROFILE and
         plan['approval']=='HOLD' and plan['publication_enabled'] is False and plan['source_audio']=='MUTED',
         'Invalid plan policy')
    for s in plan['scenes']:
        need(source_hash(root,s['source'])==s['source_sha256'],'Source changed')

def call(args,cwd=None,timeout=300):
    return subprocess.run(args,cwd=cwd,check=True,timeout=timeout,stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE).stdout

def ff(args,cwd=None):
    return call(['ffmpeg','-hide_banner','-v','error','-nostdin','-n','-threads','2',
                 '-filter_threads','2','-filter_complex_threads','2',*args],cwd)

def probe(path,fmt):
    return json.loads(call(['ffprobe','-v','error','-protocol_whitelist','file,pipe',
                            '-f',fmt,'-show_streams','-show_format','-of','json',str(path)],timeout=30))

def available_source_frames(root,scene):
    """Conservative metadata preflight; decoded frame count remains authoritative."""
    src=local_source(root,scene['source']).resolve()
    need(source_hash(root,scene['source'])==scene['source_sha256'],'Source changed before preflight')
    meta=probe(src,input_format(src))
    streams=[v for v in meta['streams'] if v['codec_type']=='video']
    need(len(streams)==1 and 0<int(streams[0]['width'])<=4096 and 0<int(streams[0]['height'])<=4096,
         'Unsupported video stream')
    if src.suffix.lower() in ('.png','.jpg','.jpeg'):
        need(scene['source_start_ms']==0,'Still offset must be zero')
        return MAX_FRAMES
    durations=[]
    for raw in (meta.get('format',{}).get('duration'),streams[0].get('duration')):
        if raw in (None,'N/A'): continue
        try: d=Decimal(str(raw))
        except InvalidOperation: raise ValueError('Invalid source duration metadata: '+src.name) from None
        need(d.is_finite() and d>0,'Invalid source duration metadata: '+src.name)
        durations.append(d)
    need(bool(durations),'Missing source duration metadata: '+src.name)
    remaining=min(durations)-Decimal(scene['source_start_ms'])/1000
    return max(0,int((remaining*FPS).to_integral_value(rounding=ROUND_FLOOR)))

def adapt_timeline(root,timeline):
    before=sum(s['frames'] for s in timeline)
    need(before<=MAX_FRAMES,
         f'Narration {before/FPS:.3f}s ({before} frames) exceeds 30s ({MAX_FRAMES} frames) by {before-MAX_FRAMES} frames; revise sentence plan, do not stretch')
    extra=SHORT_TARGET_FRAMES-before if before<MIN_FRAMES else 0
    for i,s in enumerate(timeline):
        required=s['frames']+(extra if i==len(timeline)-1 else 0)
        available=available_source_frames(root,s)
        need(required<=available,
             f'Scene {i+1}: narration {before/FPS:.3f}s ({before} frames); target {(before+extra)/FPS:.3f}s ({before+extra} frames); '
             f'source {s["source"]} at {s["source_start_ms"]}ms has {available} frames, needs {required} '
             f'({required-available} missing); review a longer source cut, do not loop or stretch')
    if extra: timeline[-1]['frames']+=extra
    return {'policy':TIMELINE_POLICY,'base_frames':before,'minimum_frames':MIN_FRAMES,
            'maximum_frames':MAX_FRAMES,'target_if_short_frames':SHORT_TARGET_FRAMES,
            'added_closing_frames':extra,'added_silence_samples':extra*SPF,
            'final_frames':before+extra}

def assemble(plan,takes,out,root):
    need(len(plan['scenes'])==len(takes) and bool(takes),'One take per sentence required')
    cursor=0; timeline=[]; chunks=[]
    for i,(s,t) in enumerate(zip(plan['scenes'],takes)):
        p=Path(t['directory'])/'mastered.wav'
        need(file_hash(p,16*1024**2)['sha256']==t['assets']['mastered.wav'],'Take digest mismatch')
        with wave.open(str(p),'rb') as f:
            need((f.getnchannels(),f.getsampwidth(),f.getframerate(),f.getcomptype())==(1,2,RATE,'NONE'),'Expected mastered PCM')
            n=f.getnframes();need(RATE//2<=n<=RATE*15,'Invalid sentence duration')
            data=f.readframes(n);need(len(data)==2*n and any(data),'Invalid sentence samples')
        duration=math.ceil((n+RATE//4)/SPF)*SPF
        chunks.append(data+b'\0'*(2*(duration-n)))
        timeline.append({'index':i,'caption':s['voice']['caption'],'source':s['source'],
                         'source_sha256':s['source_sha256'],'source_start_ms':s['start_ms'],
                         'start_frame':cursor//SPF,'frames':duration//SPF,
                         'start_ms':round(cursor*1000/RATE),'end_ms':round((cursor+n)*1000/RATE),
                         'take_key':t['key'],'mastered_sha256':t['assets']['mastered.wav'],
                         'cache_hit':t['cache_hit']})
        cursor+=duration
    adjustment=adapt_timeline(root,timeline)
    # All source lengths are checked before touching the output WAV. Speech samples,
    # cue end timestamps and original offsets remain unchanged.
    with wave.open(str(out/'narration.wav'),'wb') as w:
        w.setparams((1,2,RATE,0,'NONE','not compressed'))
        for chunk in chunks: w.writeframes(chunk)
        w.writeframes(b'\0'*(2*adjustment['added_silence_samples']))
    return timeline,adjustment['final_frames'],adjustment

def srt_time(ms):
    return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'

def hash_frames(path,filter_):
    return ff(['-protocol_whitelist','file,pipe','-i',str(path),'-map','0:v:0','-an',
               '-vf',filter_+',format=rgb24','-f','hash','-hash','sha256','-']).decode().strip()

def wrap_caption(text,chars):
    import textwrap
    lines=textwrap.wrap(text,width=chars,break_long_words=False,break_on_hyphens=False)
    need(len(lines)<=3 and all(len(x)<=chars for x in lines),'Caption too wide')
    return '\n'.join(lines)

def fitted_shot(root,s,ref,pw,ph,template):
    src=local_source(root,s['source']).resolve()
    need(source_hash(root,s['source'])==s['source_sha256'],'Source changed before rendering')
    meta=probe(src,input_format(src)); streams=[v for v in meta['streams'] if v['codec_type']=='video']
    need(len(streams)==1 and 0<int(streams[0]['width'])<=4096 and 0<int(streams[0]['height'])<=4096,'Unsupported video stream')
    still=src.suffix.lower() in ('.jpg','.jpeg','.png')
    n=s['frames']
    if still:
        need(s['source_start_ms']==0,'Still offset must be zero')
        inp=['-loop','1','-framerate',str(FPS)]
    else:
        need(available_source_frames(root,s)>=n,'Insufficient source footage; choose another cut')
        inp=['-ss',f"{s['source_start_ms']/1000:.6f}"]
    pad_color='black' if template=='legacy' else motion.TEMPLATES[template]['bg']
    fit=f'fps={FPS},scale={pw}:{ph}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={pw}:{ph}:(ow-iw)/2:(oh-ih)/2:{pad_color},setsar=1,format=bgr0'
    ff(['-protocol_whitelist','file,pipe',*inp,'-f',input_format(src),'-i',str(src),'-map','0:v:0','-an','-sn','-dn',
        '-map_metadata','-1','-vf',fit,'-frames:v',str(n),'-c:v','ffv1','-threads','2',str(ref)])
    count=call(['ffprobe','-v','error','-count_frames','-select_streams','v:0','-show_entries',
                'stream=nb_read_frames','-of','csv=p=0',str(ref)]).decode().strip()
    need(int(count)==n,'Short decoded shot')
    need(source_hash(root,s['source'])==s['source_sha256'],'Source changed during render')

def render_format(root,out,plan,timeline,frames,name,size,template='legacy'):
    w,h=size; pw,ph=w-80,h-224; x,y=40,80
    if template!='legacy': x,y,pw,ph=motion.layout(w,h,name,template)['source']
    work=out/name;work.mkdir(mode=0o700)
    (work/'title.txt').write_text(plan['title']);(work/'cta.txt').write_text(plan['cta'])
    evidence=[]; graphics=[]
    for i,s in enumerate(timeline):
        n=s['frames']; ref=work/f'ref-{i}.mkv'; scene=work/f'scene-{i}.mkv'
        shots=s.get('visual_shots'); shot_evidence=[]
        if shots:
            need(sum(q['frames'] for q in shots)==n,'Adaptive shot duration mismatch')
            parts=[]
            for j,q in enumerate(shots):
                part=work/f'part-{i}-{j}.mkv'
                fitted_shot(root,q,part,pw,ph,template)
                shot_evidence.append({**q,'decoded_reference_hash':hash_frames(part,'null')})
                parts.append(part)
            listing=work/f'parts-{i}.txt'
            listing.write_text(''.join(f"file {p.name}\n" for p in parts))
            ff(['-f','concat','-safe','1','-protocol_whitelist','file,pipe','-i',str(listing),'-map','0:v:0','-c:v','copy',str(ref)])
            for part in parts: part.unlink()
        else:
            fitted_shot(root,s,ref,pw,ph,template)
        (work/'caption.txt').write_text(wrap_caption(s['caption'],36 if w==720 else 60))
        # Entire source is contained in one rectangle. Graphics are confined to margins.
        color=('0x173350','0x233d57','0x1a3546','0x253a50')[i%4]
        filters=[f'pad={w}:{h}:{x}:{y}:{color}',f'drawbox=x=40:y=24:w=6:h=26:color=0xe7b953:t=fill',
                 f'drawtext=fontfile={FONT}:textfile=title.txt:expansion=none:fontsize=26:fontcolor=white:x=57:y=24',
                 f'drawtext=fontfile={FONT}:textfile=caption.txt:expansion=none:fontsize=22:fontcolor=white:x=40:y={h-133}:line_spacing=3',
                 f'drawtext=fontfile={FONT}:textfile=cta.txt:expansion=none:fontsize=23:fontcolor=0xe7b953:x=40:y={h-34}',
                 f'drawbox=x=40:y={h-45}:w={max(1,int((w-80)*(i+1)/len(timeline)))}:h=3:color=0xe7b953:t=fill',
                 'format=bgr0']
        if template!='legacy':
            filters,visual=motion.graph(template,name,w,h,plan,s,i,len(timeline),work)
            graphics.append(visual)
        ff(['-protocol_whitelist','file,pipe','-i',str(ref),'-an','-vf',','.join(filters),'-frames:v',str(n),
            '-c:v','ffv1','-threads','2',str(scene)],work)
        a=hash_frames(ref,'null');b=hash_frames(scene,f'crop={pw}:{ph}:{x}:{y}')
        need(a==b,'Protected source region mismatch')
        # Count frames explicitly: a short decoder result must not pass matching hashes.
        count=call(['ffprobe','-v','error','-count_frames','-select_streams','v:0','-show_entries',
                    'stream=nb_read_frames','-of','csv=p=0',str(scene)],timeout=300).decode().strip()
        need(int(count)==n,'Source decoded fewer frames than the narration requires')
        evidence.append({'scene':i,'frames':n,'protected_rect':[x,y,pw,ph],'decoded_region_hash':a,'visual_shots':shot_evidence})
        ref.unlink()
    (work/'concat.txt').write_text(''.join(f"file scene-{i}.mkv\n" for i in range(len(timeline))))
    master=work/'master.mkv'
    ff(['-f','concat','-safe','1','-protocol_whitelist','file,pipe','-i',str(work/'concat.txt'),
        '-protocol_whitelist','file,pipe','-i',str(out/'narration.wav'),'-map','0:v:0','-map','1:a:0',
        '-c:v','copy','-c:a','pcm_s16le','-map_metadata','-1',str(master)])
    # Lossy sharing copy is not the fidelity proof: preserve lossless master.
    mp4=out/f'{name}.mp4'
    ff(['-protocol_whitelist','file,pipe','-i',str(master),'-map','0:v:0','-map','0:a:0',
        '-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p','-threads','2',
        '-c:a','aac','-b:a','128k','-movflags','+faststart',str(mp4)])
    if template!='legacy':
        for path in (master,mp4):
            count=call(['ffprobe','-v','error','-count_frames','-select_streams','v:0','-show_entries',
                        'stream=nb_read_frames','-of','csv=p=0',str(path)],timeout=300).decode().strip()
            need(int(count)==frames,'Final export decoded frame count mismatch: '+path.name)
    for p in work.glob('scene-*.mkv'): p.unlink()
    return {'frames':frames,'size':[w,h],'lossless_master':str(master.relative_to(out)),
            'lossless_sha256':file_hash(master,LIMIT)['sha256'],'preview':mp4.name,
            'preview_sha256':file_hash(mp4,LIMIT)['sha256'],'protected_region_checks':evidence,
            'mp4_visual_review':'REQUIRED','graphics':graphics,'template':template}

def execute(plan,digest,root,build,model,cache,runtime,out,formats=('vertical','square','landscape'),cache_only=False,template='legacy',expected_baseline=None,adaptive_shots=None):
    need(template=='legacy' or template in motion.TEMPLATES,'Unknown render template')
    need(template=='legacy' or cache_only,'Motion templates require cache-only mode')
    need(template!=motion.EDITORIAL or expected_baseline is not None,'Editorial template requires reviewed baseline through finish_editorial.py')
    need(adaptive_shots is None or (cache_only and template==motion.EDITORIAL and expected_baseline is not None),'Adaptive render requires reviewed cache-only editorial baseline')
    verify_plan(plan,digest,root)
    need(root.is_dir() and root.stat().st_uid==os.getuid() and stat.S_IMODE(root.stat().st_mode)==0o700,
         'Private owner-only assets directory required')
    need(not any(out.is_relative_to(p) or p.is_relative_to(out) for p in (root,build,model,cache)),
         'Separate output directory required')
    need(len(formats)==len(set(formats)),'Duplicate formats')
    need(not out.exists(),'New output directory required')
    out.mkdir(mode=0o700)
    takes=[]
    for s in plan['scenes']:
        v=s['voice']; t=voice.run(build,model,cache,v,sha(canonical(v)),runtime,PROFILE,600,cache_only=cache_only)
        need(not cache_only or t['cache_hit'] is True,'Cache-only recovery requires an exact hit')
        print(f'Sentence {len(takes)+1}/{len(plan["scenes"])}: cache_hit={t["cache_hit"]}',file=sys.stderr,flush=True)
        for name in ('raw.wav','mastered.wav'):
            (Path(t['directory'])/name).chmod(0o600)
        takes.append(t)
    timeline,frames,adjustment=assemble(plan,takes,out,root)
    print(f'Timeline preflight: {adjustment["base_frames"]} -> {frames} frames; added {adjustment["added_closing_frames"]} closing frames',file=sys.stderr,flush=True)
    (out/'captions.srt').write_text(''.join(f"{i+1}\n{srt_time(s['start_ms'])} --> {srt_time(s['end_ms'])}\n{s['caption']}\n\n" for i,s in enumerate(timeline)))
    if expected_baseline is not None:
        # Bind the actual cached audio and timing before any expensive compositing.
        fields=('caption','take_key','mastered_sha256','frames','start_frame','start_ms','end_ms')
        need(len(timeline)==len(expected_baseline['timeline']) and all(
            all(a[k]==b[k] for k in fields) for a,b in zip(timeline,expected_baseline['timeline'])),
            'Editorial baseline take or timing mismatch')
        for filename,field,limit in (('narration.wav','narration_sha256',16*1024**2),('captions.srt','srt_sha256',1024**2)):
            need(file_hash(out/filename,limit)['sha256']==expected_baseline[field],
                 'Editorial baseline '+filename+' mismatch')
    if adaptive_shots is not None:
        need(frames==384 and len(adaptive_shots)==len(timeline)==5,'Adaptive pilot requires 384 frames and five sentences')
        for row,shots in zip(timeline,adaptive_shots):
            need(sum(q['frames'] for q in shots)==row['frames'],'Adaptive shot duration mismatch')
            row['visual_shots']=shots
    formats_out={name:render_format(root,out,plan,timeline,frames,name,FORMATS[name],template) for name in formats}
    verify_plan(plan,digest,root)
    if adaptive_shots is not None:
        for shots in adaptive_shots:
            for q in shots:
                need(source_hash(root,q['source'])==q['source_sha256'],'Adaptive source changed')
    record={'schema':'pcie.finish.timeline.v1' ,'approval':'HOLD','publication_enabled':False,
            'profile':PROFILE,'cfm_timesteps':6,'plan_sha256':digest,'runtime_sha256':runtime,
            'attribution':voice.ATTRIBUTION,'duration_seconds':frames/FPS,'fps':FPS,
            'timeline':timeline,'formats':formats_out,'source_audio':'MUTED',
            'duration_adjustment':adjustment,'cache_only':cache_only,'render_template':template,
            'graphics_version':motion.VERSION if template!='legacy' else None,
            'narration_sha256':file_hash(out/'narration.wav',16*1024**2)['sha256'],
            'srt_sha256':file_hash(out/'captions.srt',1024**2)['sha256']}
    (out/'timeline.json').write_bytes(canonical(record))
    return record

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='action',required=True)
    a=sub.add_parser('plan');a.add_argument('--spec',type=Path,required=True);a.add_argument('--dictionary',type=Path)
    a.add_argument('--assets',type=Path,required=True)
    a=sub.add_parser('run')
    for n in ('assets','build','model','cache','plan','out'): a.add_argument('--'+n,type=Path,required=True)
    a.add_argument('--reviewed-plan-sha256',required=True);a.add_argument('--reviewed-runtime-sha256',required=True)
    a.add_argument('--approval',choices=['APPROVE_DEVELOPMENT_ONLY'],required=True)
    a.add_argument('--formats',nargs='+',choices=FORMATS,default=list(FORMATS))
    a.add_argument('--cache-only',action='store_true',help='Fail on any absent or invalid take; never invoke inference')
    a.add_argument('--template',choices=['legacy',*motion.TEMPLATES],default='legacy',help='Built-in reviewed graphics style; motion requires --cache-only')
    x=p.parse_args()
    if x.action=='plan':
        result=make_plan(voice.read_json(x.spec),x.assets.resolve(),voice.read_json(x.dictionary) if x.dictionary else {})
    else:
        need(os.uname().nodename.split('.')[0]=='craniumtek-lab-01','Server 2 development host only')
        result=execute(voice.read_json(x.plan),x.reviewed_plan_sha256,x.assets.resolve(),x.build.resolve(),
                       x.model.resolve(),x.cache.resolve(),x.reviewed_runtime_sha256,x.out.resolve(),x.formats,cache_only=x.cache_only,template=x.template)
    print(canonical(result).decode(),end='')

if __name__=='__main__':
    from timeline_engine import JOBS
    try: main()
    finally: JOBS.close()
