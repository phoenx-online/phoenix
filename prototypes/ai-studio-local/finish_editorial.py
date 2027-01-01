"""V0.11 offline editorial suggestions; human-tagged semantics, never automatic approval."""
from __future__ import annotations
import argparse, copy, json, math, os, stat, sys
from pathlib import Path
import finish_video as f
import finish_motion as motion

STEP=500
W,H=96,160
ROLES=('hook','product','texture','label','cta')
need=f.need

def digest(obj): return f.sha(f.canonical(obj))
def read(path): return f.voice.read_json(path)
def checked(obj,sha):
    need(f.strict_hex(sha) and digest(obj)==sha,'Exact reviewed JSON digest required')
def private(root):
    need(root.is_dir() and root.stat().st_uid==os.getuid() and stat.S_IMODE(root.stat().st_mode)==0o700,'Private owner-only assets directory required')

def metrics(frame,prev=None):
    # Screen-space signals, not OCR, object detection, or an aesthetic model.
    mean=sum(frame)/len(frame)
    edges=sum(abs(frame[i]-frame[i-1]) for i in range(len(frame)) if i%W)/(H*(W-1))
    delta=0 if prev is None else sum(abs(a-b) for a,b in zip(frame,prev))/len(frame)
    # A caption-like band has clustered high-contrast horizontal transitions.
    # False positives from labels, hair, scenery and graphics are expected.
    bands=[]
    for y in range(0,H-8,8):
        hits=sum(abs(frame[i]-frame[i-1])>=55 for i in range(y*W,(y+8)*W) if i%W)
        bands.append(hits/(8*(W-1)))
    return {'mean_luma':round(mean,2),'edge_energy':round(edges,2),
            'frame_delta':round(delta,2),'cut_candidate':delta>=32,
            'text_like_band':max(bands)>=.16}

def analyze_source(root,source,source_sha):
    private(root)
    need(f.source_hash(root,source)==source_sha,'Source changed')
    path=f.local_source(root,source).resolve()
    need(path.suffix.lower() in ('.mov','.mp4','.mkv','.webm'),'Editorial analysis needs video')
    frames=f.available_source_frames(root,{'source':source,'source_sha256':source_sha,'source_start_ms':0})
    need(0<frames<=f.FPS*120,'Editorial analysis supports source clips up to 120 seconds')
    raw=f.ff(['-protocol_whitelist','file,pipe','-f',f.input_format(path),'-i',str(path),
              '-map','0:v:0','-an','-sn','-dn','-vf',f'fps=2,scale={W}:{H},format=gray',
              '-frames:v','240','-f','rawvideo','-'])
    n=W*H
    need(raw and len(raw)%n==0,'Invalid sampled frames')
    samples=[];prev=None
    for i in range(len(raw)//n):
        frame=raw[i*n:(i+1)*n]
        samples.append({'start_ms':i*STEP,**metrics(frame,prev)})
        prev=frame
    need(f.source_hash(root,source)==source_sha,'Source changed during analysis')
    return {'source':source,'source_sha256':source_sha,'available_frames':frames,'samples':samples,
            'sample_interval_ms':STEP,'semantics':'REQUIRES_HUMAN_TAGS'}

def analyze(plan,plan_sha,root):
    f.verify_plan(plan,plan_sha,root)
    sources={s['source']:s['source_sha256'] for s in plan['scenes']}
    return {'schema':'pcie.editorial.analysis.v1','plan_sha256':plan_sha,'approval':'HOLD',
            'sources':[analyze_source(root,k,v) for k,v in sorted(sources.items())]}

def baseline_check(base,base_sha,plan,runtime):
    checked(base,base_sha)
    need(base['schema']=='pcie.finish.timeline.v1' and base['plan_sha256']==digest(plan)
         and base['runtime_sha256']==runtime and base['profile']==f.PROFILE and base['fps']==f.FPS
         and base['cfm_timesteps']==6 and base['approval']=='HOLD' and base['publication_enabled'] is False,
         'Baseline policy/identity mismatch')
    rows=base['timeline']
    need(len(rows)==len(plan['scenes'])==5,'This editorial pilot requires five takes')
    cursor=0
    for s,t in zip(plan['scenes'],rows):
        need(t['caption']==s['voice']['caption'] and t['source']==s['source'] and
             t['source_sha256']==s['source_sha256'] and t['source_start_ms']==s['start_ms']
             and type(t['frames']) is int and t['frames']>0 and t['start_frame']==cursor
             and f.strict_hex(t['take_key']) and f.strict_hex(t['mastered_sha256']),'Baseline scene mismatch')
        cursor+=t['frames']
    need(f.MIN_FRAMES<=cursor<=f.MAX_FRAMES and base['duration_seconds']==cursor/f.FPS
         and f.strict_hex(base['narration_sha256']) and f.strict_hex(base['srt_sha256']),'Baseline duration/assets mismatch')

def propose(plan,plan_sha,base,base_sha,runtime,report,report_sha,tags,tags_sha,root):
    f.verify_plan(plan,plan_sha,root);baseline_check(base,base_sha,plan,runtime)
    checked(report,report_sha);checked(tags,tags_sha)
    need(report['schema']=='pcie.editorial.analysis.v1' and report['plan_sha256']==plan_sha,'Analysis identity mismatch')
    need(tags['schema']=='pcie.editorial.tags.v1' and tags['analysis_sha256']==report_sha,'Tags must bind analysis')
    sources={x['source']:x for x in report['sources']}
    allowed={s['source']:s['source_sha256'] for s in plan['scenes']}
    need(set(sources)==set(allowed) and all(x['source_sha256']==allowed[k] for k,x in sources.items()),'Unapproved source')
    windows=tags['windows']
    need(type(windows) is list and 0<len(windows)<=100,'Review 1–100 source windows')
    for t in windows:
        need(set(t)=={'source','start_ms','end_ms','roles','product','label','embedded_caption','reviewed'} and t['source'] in sources
             and t['reviewed'] is True and type(t['start_ms']) is int and type(t['end_ms']) is int
             and 0<=t['start_ms']<t['end_ms'] and t['end_ms']*f.FPS<=sources[t['source']]['available_frames']*1000
             and type(t['roles']) is list and t['roles'] and all(r in ROLES for r in t['roles'])
             and type(t['product']) is int and 0<=t['product']<=3 and type(t['label']) is int and 0<=t['label']<=3
             and t['embedded_caption'] in ('clear','present-reviewed'),'Invalid or unreviewed window')
    selected=[];new=copy.deepcopy(plan)
    for i,(role,row) in enumerate(zip(ROLES,base['timeline'])):
        duration=math.ceil(row['frames']*1000/f.FPS)
        candidates=[]
        for t in windows:
            if role not in t['roles'] or t['product']<1 or (role=='hook' and t['product']<2) or (role=='label' and t['label']<2): continue
            source=sources[t['source']]
            for start in range(t['start_ms'],t['end_ms']-duration+1,STEP):
                if any(x['source']==t['source'] and start<x['end_ms'] and x['start_ms']<start+duration for x in selected): continue
                samples=[s for s in source['samples'] if start<=s['start_ms']<start+duration]
                if not samples: continue
                cuts=sum(s['cut_candidate'] for s in samples if s['start_ms']>start)
                risk=sum(s['text_like_band'] for s in samples)/len(samples)
                clarity=sum(s['edge_energy'] for s in samples)/len(samples)
                score=20*t['product']+ (15 if role=='label' else 4)*t['label'] + 18*(t['embedded_caption']=='clear') - 8*cuts - 4*risk + min(clarity,30)/10
                candidates.append((score,t['source'],start,t,cuts,risk))
        need(candidates,f'No reviewed non-overlapping {role} window covers {duration} ms; review more footage or retain prior edit')
        score,name,start,t,cuts,risk=max(candidates,key=lambda c:(c[0],-c[2],c[1]))
        new['scenes'][i].update(source=name,source_sha256=allowed[name],start_ms=start)
        selected.append({'role':role,'source':name,'start_ms':start,'end_ms':start+duration,
                         'score':round(score,3),'product_human':t['product'],'label_human':t['label'],
                         'embedded_caption_human':t['embedded_caption'],'cut_candidates':cuts,'text_band_fraction':round(risk,3)})
    return {'schema':'pcie.editorial.proposal.v1','approval':'HOLD','publication_enabled':False,
            'base_plan_sha256':plan_sha,'baseline_sha256':base_sha,'runtime_sha256':runtime,
            'analysis_sha256':report_sha,'tags_sha256':tags_sha,'plan_sha256':digest(new),'plan':new,
            'selection':selected,'template':motion.EDITORIAL}

def verify_proposal(proposal,proposal_sha,plan,plan_sha,base,base_sha,runtime,root):
    checked(proposal,proposal_sha);f.verify_plan(plan,plan_sha,root);baseline_check(base,base_sha,plan,runtime)
    need(proposal['schema']=='pcie.editorial.proposal.v1' and proposal['approval']=='HOLD'
         and proposal['publication_enabled'] is False and proposal['template']==motion.EDITORIAL
         and proposal['base_plan_sha256']==plan_sha and proposal['baseline_sha256']==base_sha
         and proposal['runtime_sha256']==runtime,'Proposal identity mismatch')
    new=proposal['plan'];f.verify_plan(new,proposal['plan_sha256'],root)
    restored=copy.deepcopy(new)
    allowed={(s['source'],s['source_sha256']) for s in plan['scenes']}
    need(len(new['scenes'])==len(plan['scenes']),'Sentence count changed')
    for a,b in zip(restored['scenes'],plan['scenes']):
        need((a['source'],a['source_sha256']) in allowed and type(a['start_ms']) is int and a['start_ms']>=0,'Unapproved editorial source')
        for k in ('source','source_sha256','start_ms'): a[k]=b[k]
    need(restored==plan,'Editorial changes may only modify approved source offsets')
    return new

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='action',required=True)
    for action in ('analyze','propose','run'):
        a=sub.add_parser(action)
        for k in ('assets','plan'): a.add_argument('--'+k,type=Path,required=True)
        a.add_argument('--reviewed-plan-sha256',required=True)
        if action!='analyze':
            a.add_argument('--baseline',type=Path,required=True)
            a.add_argument('--reviewed-baseline-sha256',required=True)
            a.add_argument('--reviewed-runtime-sha256',required=True)
        if action=='propose':
            for k in ('analysis','tags'): 
                a.add_argument('--'+k,type=Path,required=True)
                a.add_argument('--reviewed-'+k+'-sha256',required=True)
        if action=='run':
            for k in ('proposal','build','model','cache','out'): a.add_argument('--'+k,type=Path,required=True)
            a.add_argument('--reviewed-proposal-sha256',required=True)
            a.add_argument('--approval',choices=['APPROVE_DEVELOPMENT_ONLY'],required=True)
            a.add_argument('--formats',nargs='+',choices=f.FORMATS,default=list(f.FORMATS))
    x=p.parse_args();root=x.assets.resolve();private(root);plan=read(x.plan);ps=x.reviewed_plan_sha256
    need(os.uname().nodename.split('.')[0]=='craniumtek-lab-01','Server 2 development host only')
    if x.action=='analyze': result=analyze(plan,ps,root)
    else:
        base=read(x.baseline);bs=x.reviewed_baseline_sha256;r=x.reviewed_runtime_sha256
        if x.action=='propose':
            result=propose(plan,ps,base,bs,r,read(x.analysis),x.reviewed_analysis_sha256,read(x.tags),x.reviewed_tags_sha256,root)
        else:
            proposal=read(x.proposal)
            new=verify_proposal(proposal,x.reviewed_proposal_sha256,plan,ps,base,bs,r,root)
            result=f.execute(new,proposal['plan_sha256'],root,x.build.resolve(),x.model.resolve(),x.cache.resolve(),r,x.out.resolve(),x.formats,
                             cache_only=True,template=motion.EDITORIAL,expected_baseline=base)
            (x.out/'editorial-proposal.json').write_bytes(f.canonical(proposal))
    print(f.canonical(result).decode(),end='')

if __name__=='__main__':
    from timeline_engine import JOBS
    try: main()
    finally: JOBS.close()
