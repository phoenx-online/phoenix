"""V0.11.1: reviewed multi-shot visual composition, never new narration."""
import argparse, math, os
from pathlib import Path
import finish_editorial as e
import finish_video as f
import finish_motion as motion

need=e.need
W,H=288,512
ROLES=e.ROLES
STILL=('.png','.jpg','.jpeg')
SLOTS=(87,72,60,72,93)

def caption_signal(frame):
    """Localized contrast density at higher resolution; flag, never clear.
    A small text line can be diluted by full-width averaging in V0.11.
    """
    need(len(frame)==W*H,'Invalid caption sample')
    best=0.
    for y in range(0,H-16,8):
        for x in range(0,W-48,24):
            hits=sum(abs(frame[j]-frame[j-1])>=35
                     for row in range(y,y+16) for j in range(row*W+x+1,row*W+x+48))
            best=max(best,hits/(16*47))
    return round(best,4)

def analyze(plan,ps,root):
    report=e.analyze(plan,ps,root)
    report['schema']='pcie.adaptive.analysis.v1'
    for src in report['sources']:
        p=f.local_source(root,src['source'])
        raw=f.ff(['-protocol_whitelist','file,pipe','-f',f.input_format(p),'-i',str(p),
                  '-map','0:v:0','-an','-sn','-dn','-vf',f'fps=2,scale={W}:{H},format=gray',
                  '-frames:v','240','-f','rawvideo','-'])
        n=W*H
        need(len(raw)%n==0 and len(raw)//n==len(src['samples']),'Caption sample mismatch')
        for i,s in enumerate(src['samples']):
            risk=caption_signal(raw[i*n:(i+1)*n])
            s['localized_text_score']=risk
            s['caption_review_flag']=risk>=.10 or s['text_like_band']
        need(f.source_hash(root,src['source'])==src['source_sha256'],'Source changed')
    report['caption_policy']='HEURISTIC_ONLY_MANUAL_REVIEW_REQUIRED'
    return report

def propose(plan,ps,base,bs,runtime,report,rs,tags,ts,root):
    e.private(root); f.verify_plan(plan,ps,root); e.baseline_check(base,bs,plan,runtime)
    need(tuple(r['frames'] for r in base['timeline'])==SLOTS,'Expected five exact 384-frame pilot slots')
    e.checked(report,rs);e.checked(tags,ts)
    need(report['schema']=='pcie.adaptive.analysis.v1' and report['plan_sha256']==ps
         and report['approval']=='HOLD','Analysis identity mismatch')
    need(tags['schema']=='pcie.adaptive.tags.v1' and tags['analysis_sha256']==rs,'Tags identity mismatch')
    allowed={s['source']:s['source_sha256'] for s in plan['scenes']}
    samples={s['source']:s for s in report['sources']}
    need(set(samples)==set(allowed) and all(s['source_sha256']==allowed[k] for k,s in samples.items()),'Analysis source mismatch')
    stills=tags['stills']
    need(type(stills) is list and len(stills)<=10,'Too many stills')
    for a in stills:
        need(set(a)=={'source','sha256','rights_reviewed','provenance'} and a['rights_reviewed'] is True
             and f.strict_hex(a['sha256']) and type(a['provenance']) is str and 0<len(a['provenance'])<=300
             and a['source'] not in allowed and Path(a['source']).suffix.lower() in STILL,'Still requires separate explicit rights review')
        need(f.source_hash(root,a['source'])==a['sha256'],'Reviewed still digest mismatch')
        allowed[a['source']]=a['sha256']
    windows=tags['windows'];need(type(windows) is list and 0<len(windows)<=100,'Review 1–100 windows')
    for w in windows:
        need(set(w)=={'source','start_ms','end_ms','roles','product','label','embedded_caption','reviewed'}
             and w['source'] in allowed and w['reviewed'] is True
             and type(w['start_ms']) is int and type(w['end_ms']) is int
             and 0<=w['start_ms']<w['end_ms']<=120000
             and type(w['roles']) is list and w['roles'] and all(r in ROLES for r in w['roles'])
             and type(w['product']) is int and 0<=w['product']<=3
             and type(w['label']) is int and 0<=w['label']<=3
             and w['embedded_caption'] in ('clear','present-reviewed'),'Invalid/unreviewed window')
        if w['source'] in samples:
            need(w['end_ms']*f.FPS<=samples[w['source']]['available_frames']*1000,'Window exceeds source')
        else:
            need(w['start_ms']==0 and w['end_ms']<=15000,'Still must start at zero')
    used=[];slots=[]
    def choose(role,n,phase,prior):
        candidates=[]
        duration=math.ceil(n*1000/f.FPS)
        for w in windows:
            src=w['source'];still=src not in samples
            if role not in w['roles']:continue
            # The first hook shot must show the product; texture can show genuine
            # application without a bottle. Label is readable throughout.
            if role=='hook' and phase==0 and w['product']<2:continue
            if role in ('product','cta') and w['product']<1:continue
            if role=='label' and (w['product']<1 or w['label']<2):continue
            if role=='cta' and phase==1 and not still:continue
            if still and role=='texture':continue
            for start in ([0] if still else range(w['start_ms'],w['end_ms']-duration+1,250)):
                end=start+duration
                if end>w['end_ms']:continue
                if not still and any(src==x[0] and start<x[2] and x[1]<end for x in used):continue
                seg=[] if still else [s for s in samples[src]['samples'] if start<=s['start_ms']<end]
                cuts=sum(s['cut_candidate'] for s in seg if s['start_ms']>start)
                risk=sum(s['caption_review_flag'] for s in seg)/max(1,len(seg))
                score=20*w['product']+(15 if role=='label' else 4)*w['label']+18*(w['embedded_caption']=='clear')-8*cuts-8*risk
                if prior and prior['source']==src and still:score-=100
                if role=='hook' and phase==1 and not still:score+=12
                if role=='cta' and phase==0 and not still:score+=15
                candidates.append((score,src,start,w,still,end))
        if not candidates:return None
        score,src,start,w,still,end=max(candidates,key=lambda c:(c[0],-c[2],c[1]))
        return {'source':src,'source_sha256':allowed[src],'source_start_ms':start,'frames':n,'kind':'still' if still else 'video',
                'role':role,'product_human':w['product'],'label_human':w['label'],'embedded_caption_human':w['embedded_caption'],
                'transition':'hard-cut','selection_score':round(score,3)}
    for role,n in zip(ROLES,SLOTS):
        slot=[];before=len(used)
        first=min(36,n-24)
        for phase,length in enumerate((first,n-first)):
            q=choose(role,length,phase,slot[-1] if slot else None)
            if q is None:break
            slot.append(q)
            if q['kind']=='video':used.append((q['source'],q['source_start_ms'],q['source_start_ms']+math.ceil(length*1000/f.FPS)))
        if len(slot)!=2:
            del used[before:]
            # Single-shot fallback only with the same role/visibility gates.
            q=choose(role,n,1 if role=='cta' else 0,None)
            need(q is not None,'No eligible reviewed '+role+' coverage; add valid windows')
            slot=[q]
            if q['kind']=='video':used.append((q['source'],q['source_start_ms'],q['source_start_ms']+math.ceil(n*1000/f.FPS)))
        if len(slot)==2 and all(q['kind']=='still' for q in slot) and slot[0]['source']==slot[1]['source']:
            # Both shots independently reviewed; require one window covers the combined hold.
            q=choose(role,n,1 if role=='cta' else 0,None)
            if q and q['kind']=='still' and q['source']==slot[0]['source']:slot=[q]
        slots.append(slot)
    return {'schema':'pcie.adaptive.proposal.v1','approval':'HOLD','publication_enabled':False,
            'base_plan_sha256':ps,'baseline_sha256':bs,'runtime_sha256':runtime,'analysis_sha256':rs,'tags_sha256':ts,
            'template':motion.EDITORIAL,'frames':384,'shots':slots,'still_inventory':stills}

def verify(proposal,ph,*args):
    e.checked(proposal,ph)
    need(proposal==propose(*args),'Adaptive proposal differs from deterministic reviewed inputs')
    return proposal['shots']

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='action',required=True)
    for action in ('analyze','propose','run'):
        a=sub.add_parser(action)
        for k in ('assets','plan'):a.add_argument('--'+k,type=Path,required=True)
        a.add_argument('--reviewed-plan-sha256',required=True)
        if action!='analyze':
            for k in ('baseline','analysis','tags'):a.add_argument('--'+k,type=Path,required=True)
            for k in ('baseline','runtime','analysis','tags'):a.add_argument('--reviewed-'+k+'-sha256',required=True)
        if action=='run':
            for k in ('proposal','build','model','cache','out'):a.add_argument('--'+k,type=Path,required=True)
            a.add_argument('--reviewed-proposal-sha256',required=True)
            a.add_argument('--approval',choices=['APPROVE_DEVELOPMENT_ONLY'],required=True)
            a.add_argument('--formats',nargs='+',choices=f.FORMATS,default=list(f.FORMATS))
    x=p.parse_args();need(os.uname().nodename.split('.')[0]=='craniumtek-lab-01','Server 2 development host only')
    root=x.assets.resolve();e.private(root);plan=e.read(x.plan);ps=x.reviewed_plan_sha256
    if x.action=='analyze': result=analyze(plan,ps,root)
    else:
        base=e.read(x.baseline);r=x.reviewed_runtime_sha256
        args=(plan,ps,base,x.reviewed_baseline_sha256,r,e.read(x.analysis),x.reviewed_analysis_sha256,e.read(x.tags),x.reviewed_tags_sha256,root)
        if x.action=='propose':result=propose(*args)
        else:
            proposal=e.read(x.proposal);shots=verify(proposal,x.reviewed_proposal_sha256,*args)
            result=f.execute(plan,ps,root,x.build.resolve(),x.model.resolve(),x.cache.resolve(),r,x.out.resolve(),x.formats,
                             cache_only=True,template=motion.EDITORIAL,expected_baseline=base,adaptive_shots=shots)
            (x.out/'adaptive-proposal.json').write_bytes(f.canonical(proposal))
    print(f.canonical(result).decode(),end='')

if __name__=='__main__':
    from timeline_engine import JOBS
    try:main()
    finally:JOBS.close()
