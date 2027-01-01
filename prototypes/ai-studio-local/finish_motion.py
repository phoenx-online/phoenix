"""V0.10 built-in local graphics. No filters or overlays inside the source rectangle."""
from __future__ import annotations
import math
import textwrap
from pathlib import Path

VERSION='0.11.0'
EDITORIAL='kayamo-editorial-commercial'
TEMPLATES={
    EDITORIAL: {'bg':'0xF4EFE6','panel':'0xFFFCF6','ink':'0x173350','muted':'0x53676D','accent':'0xAE8038','button':'0x173350','button_text':'0xFFFFFF'},
    'kayamo-premium-skincare': {'bg':'0xF4EFE6','panel':'0xFFFCF6','ink':'0x173350','muted':'0x53676D','accent':'0xAE8038','button':'0x173350','button_text':'0xFFFFFF'},
    'kayamo-clean-hygiene': {'bg':'0xEAF3F5','panel':'0xFFFFFF','ink':'0x123747','muted':'0x496670','accent':'0x13768A','button':'0x123747','button_text':'0xFFFFFF'},
}
FONT=Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')
BOLD=FONT.with_name('DejaVuSans-Bold.ttf')

def require(ok,msg):
    if not ok: raise ValueError(msg)

def intersects(a,b):
    x,y,w,h=a; X,Y,W,H=b
    return x<X+W and X<x+w and y<Y+H and Y<y+h

def layout(w,h,name,template=None):
    require(name in ('vertical','square','landscape') and w>=320 and h>=320 and w%2==0 and h%2==0,'Unsupported template canvas')
    m=max(10,round(min(w,h)*.035)); g=max(8,round(min(w,h)*.025))
    even=lambda n: int(n)//2*2
    m=even(m);g=even(g)
    if name=='vertical' and template==EDITORIAL:
        # Product-first: maximize intact portrait footage; keep new copy in a
        # conservative inset, away from the right/bottom controls. No overlay.
        sh=even(h*.745); left=even(w*.055); right=even(w*.14)
        src=(0,0,w,sh)
        head=(left,sh+g,w-left-right,even(h*.035))
        panel=(left,head[1]+head[3]+g,w-left-right,even(h*.89)-head[1]-head[3]-g)
    elif name=='vertical':
        top=max(even(h*.082),m+g+even(max(40,min(w,h)*.086)));bottom=even(h*.183)
        src=(m,top,w-2*m,even(h-top-bottom))
        head=(m,m,w-2*m,top-m-g)
        panel=(m,top+src[3]+g,w-2*m,h-(top+src[3]+g)-m)
    else:
        pw=even(min(w*(.49 if name=='square' else .43),(h-2*m)*.60))
        src=(m,m,pw,even(h-2*m))
        right=m+pw+g; rw=w-right-m
        hh=even(h*.22)
        head=(right,m,rw,hh)
        panel=(right,m+hh+g,rw,h-(m+hh+g)-m)
    for a in (src,head,panel):
        x,y,aw,ah=a
        require(min(x,y)>=0 and aw>0 and ah>0 and x+aw<=w and y+ah<=h,'Invalid layout bounds')
    require(not any(intersects(a,b) for a,b in ((src,head),(src,panel),(head,panel))),'Layout overlaps protected region')
    return {'source':src,'header':head,'panel':panel}

def fit_lines(value,w,h,preferred,max_lines=8):
    # Conservative width bound for approved Latin text; no arbitrary fonts or markup.
    require(type(value) is str and value.strip() and len(value)<=90 and not any(ord(c)<32 for c in value),'Invalid graphics text')
    for size in range(preferred,9,-1):
        cols=max(1,int(w/(size*1.10)))
        lines=textwrap.wrap(value,width=cols,break_long_words=False,break_on_hyphens=False)
        step=math.ceil(size*1.35)
        if lines and len(lines)<=max_lines and all(len(x)<=cols for x in lines) and len(lines)*step<=h:
            return lines,size,step
    raise ValueError('Graphics copy too long for reviewed layout')

def graph(template,name,w,h,plan,scene,index,total,work):
    require(template in TEMPLATES,'Unknown built-in motion template')
    p=TEMPLATES[template]; geo=layout(w,h,name,template)
    protected=geo['source']; x,y,pw,ph=protected
    require(FONT.is_file() and BOLD.is_file(),'Required local DejaVu fonts unavailable')
    filters=[f'pad={w}:{h}:{x}:{y}:{p["bg"]}']
    areas=[]; text_id=0
    def safe(rect):
        X,Y,W,H=rect
        require(X>=0 and Y>=0 and W>0 and H>0 and X+W<=w and Y+H<=h and not intersects(rect,protected),'Graphics would overlap protected footage')
        areas.append(list(rect))
    def box(rect,color,enable=None):
        safe(rect); X,Y,W,H=rect
        filters.append(f'drawbox=x={X}:y={Y}:w={W}:h={H}:color={color}:t=fill'+(f":enable='{enable}'" if enable else ''))
    def text(value,rect,preferred,color,bold=False,cue=None,max_lines=8,middle=False,center=False):
        nonlocal text_id
        safe(rect); X,Y,W,H=rect
        lines,size,step=fit_lines(value,W,H,preferred,max_lines)
        if middle: Y+=(H-len(lines)*step)//2
        xpos=f'{X}+({W}-text_w)/2' if center else str(X)
        for i,line in enumerate(lines):
            fp=f'graphics-{index:02}-{text_id:02}.txt';text_id+=1
            (work/fp).write_text(line,encoding='utf-8')
            a=(":alpha='0.75+0.25*min(t/0.16,1)':enable='lt(t,"+f'{cue:.6f}'+")'") if cue is not None else ''
            filters.append(f'drawtext=fontfile={BOLD if bold else FONT}:textfile={fp}:expansion=none:fontsize={size}:fontcolor={color}:x={xpos}:y={Y+i*step}'+a)
    hx,hy,hw,hh=geo['header']; px,py,cw,ch=geo['panel']
    scale=min(w,h)/720
    inset=max(6,round(14*scale)); accent=max(2,round(4*scale))
    def shot_accents():
        if not scene.get('visual_shots'): return
        cursor=0
        for shot in scene['visual_shots'][:-1]:
            cursor+=shot['frames']
            # Frame-exact hard cut, 3-frame accent in approved graphic area only.
            box((px,py,cw,accent),p['accent'],f'between(n,{cursor},{cursor+2})')
    if template==EDITORIAL and name=='vertical':
        # The product name is already in the approved caption and source.
        # No redundant title banner over the footage.
        text('KAYAMO',(hx,hy,hw,hh),max(11,round(19*scale)),p['accent'],True,max_lines=1)
        cue=(scene['end_ms']-scene['start_ms'])/1000
        require(0<cue<=scene['frames']/24+.001,'Invalid caption cue')
        final=index==total-1
        footer=max(18,round(ch*.40)) if final else 0
        text(scene['caption'],(px,py,cw,ch-footer),max(12,round(26*scale)),p['ink'],True,cue,max_lines=4,middle=True)
        if final:
            button=(px,py+ch-footer,cw,footer)
            box(button,p['button'])
            text(plan['cta'],button,max(11,round(22*scale)),p['button_text'],True,max_lines=2,middle=True,center=True)
        shot_accents()
        filters.append('format=bgr0')
        return filters, {'template':template,'template_version':VERSION,'protected_rect':list(protected),
            'graphics_rectangles':areas,'caption_cue_ms':[scene['start_ms'],scene['end_ms']],
            'caption_animation':'sentence-fade-in-160ms','transition':'hard-cut-margin-accent-3frames' if scene.get('visual_shots') else 'hard-cut',
            'cta_visible':final,'product_highlight':'uncropped source priority',
            'platform_safe_policy':'conservative graphics inset; actual player review required'}
    # Editorial brand + approved product title. The accent is outside the source,
    # so the product is never recolored, dimmed or covered.
    box((hx,hy,hw,hh),p['panel'])
    box((hx,hy,accent,hh),p['accent'])
    brand_h=max(18,round(hh*.28))
    text('KAYAMO',(hx+inset,hy+2,hw-2*inset,brand_h-2),max(11,round(20*scale)),p['accent'],True,max_lines=1)
    text(plan['title'],(hx+inset,hy+brand_h,hw-2*inset,hh-brand_h),max(13,round(32*scale)),p['ink'],True,max_lines=3)
    box((px,py,cw,ch),p['panel'])
    # Synchronized sentence caption, not word-level alignment. Fade-in only
    # during the sentence, then hide at the actual cue end (CTA remains).
    cue=(scene['end_ms']-scene['start_ms'])/1000
    require(0<cue<=scene['frames']/24+.001,'Invalid caption cue')
    footer=max(28,round(ch*.23 if name=='vertical' else ch*.22),round(50*scale)) if index==total-1 else max(12,round(ch*.10))
    caption_h=ch-footer-2*inset
    text(scene['caption'],(px+inset,py+inset,cw-2*inset,caption_h),max(13,round(30*scale)),p['ink'],True,cue,max_lines=(7 if min(w,h)<480 else 5) if name=='square' else 4,middle=True)
    if index==total-1:
        button=(px+inset,py+ch-footer,cw-2*inset,footer-inset)
        box(button,p['button'])
        bx,by,bw,bh=button
        pad=max(3,inset//2)
        text(plan['cta'],(bx+pad,by+pad,bw-2*pad,bh-2*pad),max(11,round(23*scale)),p['button_text'],True,max_lines=3 if name=='square' else 2,middle=True,center=True)
    else:
        # Discrete scene progress and a brief edge accent transition, all
        # outside footage. Hard cuts and source frame/timing remain unchanged.
        gap=3; barw=(cw-2*inset-(total-1)*gap)//total
        require(barw>0,'Progress bars too narrow')
        for j in range(total):
            box((px+inset+j*(barw+gap),py+ch-footer,barw,accent),p['accent'] if j<=index else p['bg'])
    box((px,py,cw,accent),p['accent'],"lt(t,0.18)")
    box((x-accent,y,accent,ph),p['accent'])
    shot_accents()
    filters.append('format=bgr0')
    return filters, {'template':template,'template_version':VERSION,'protected_rect':list(protected),
       'graphics_rectangles':areas,'caption_cue_ms':[scene['start_ms'],scene['end_ms']],
       'caption_animation':'sentence-fade-in-160ms','transition':'hard-cut-margin-accent-180ms',
       'cta_visible':index==total-1,'product_highlight':'approved title and accent framing outside protected footage'}
