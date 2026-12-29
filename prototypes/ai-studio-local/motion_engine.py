"""PCIE motion templates: trusted built-in synthetic copy, local FFmpeg, always HOLD."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from creative_engine import metrics, review_state
from server import FONT, JOBS
from verify_preview import bounded_file, unique_object

ROOT = Path(__file__).resolve().parent
CATALOG = ROOT / "motion_catalog.json"
FORMATS = {"9:16": (720, 1280), "1:1": (720, 720), "16:9": (1280, 720)}
FONTS = {"sans": FONT, "serif": FONT.with_name("DejaVuSerif.ttf")}
FPS = 24
MAX_BYTES = 10 * 1024 * 1024
LAYOUTS = {"focus", "panel", "reverse", "editorial", "accent"}
CATEGORIES = {"hook", "demo", "offer", "edu", "ugc", "cta"}
DURATIONS = (2, 3, 4)
NOTICE = "INTERNAL ONLY | HOLD - NOT FOR PUBLICATION"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load_catalog():
    raw = bounded_file(CATALOG, 96 * 1024)
    data = json.loads(raw, object_pairs_hook=unique_object)
    if not isinstance(data, dict) or set(data) != {"templates", "palettes"}:
        raise ValueError("Invalid catalog")
    rows, palettes = data["templates"], data["palettes"]
    if type(rows) is not list or len(rows) != 30 or type(palettes) is not dict or len(palettes) != 3:
        raise ValueError("Expected 30 templates and three palettes")
    ids = set()
    combos = set()
    template_keys = {"id","category","label","layout","headline","sub","symbol","artLabel"}
    for row in rows:
        if type(row) is not dict or set(row) != template_keys:
            raise ValueError("Invalid template shape")
        if any(type(row[k]) is not str or len(row[k]) > 96 or any(ord(c)<32 for c in row[k]) for k in template_keys):
            raise ValueError("Invalid template text")
        if (not re.fullmatch(r"[a-z]+-[a-z]+",row["id"]) or row["id"] in ids
            or row["category"] not in CATEGORIES or not row["id"].startswith(row["category"]+"-")
            or row["layout"] not in LAYOUTS or (row["category"],row["layout"]) in combos
            or not all(row[k] for k in ("label","headline","sub","artLabel"))):
            raise ValueError("Invalid or duplicate template identity")
        ids.add(row["id"])
        combos.add((row["category"],row["layout"]))
    if combos != {(c,l) for c in CATEGORIES for l in LAYOUTS}:
        raise ValueError("Incomplete category/layout coverage")
    for key, palette in palettes.items():
        if (not re.fullmatch(r"[a-z]+",key) or type(palette) is not dict
            or set(palette) != {"label","bg","panel","fg","soft","accent","muted"}
            or type(palette["label"]) is not str or not 0<len(palette["label"])<=60
            or any(type(v) is not str or not re.fullmatch(r"#[0-9a-fA-F]{6}",v)
                   for k,v in palette.items() if k!="label")):
            raise ValueError("Invalid palette")
    return {row["id"]:row for row in rows}, palettes, sha(raw)


def selection(template_id, palette, font, seconds):
    catalog, palettes, catalog_digest = load_catalog()
    if (any(type(v) is not str for v in (template_id,palette,font)) or template_id not in catalog or palette not in palettes or font not in FONTS
        or type(seconds) is not int or seconds not in DURATIONS):
        raise ValueError("Unknown template or style setting")
    return catalog[template_id], palettes[palette], catalog_digest


def wrap(text, max_chars):
    """Conservative line lengths: rendered with DejaVu (no arbitrary font paths)."""
    lines, words = [], text.split()
    line = ""
    for word in words:
        if len(word) > max_chars:
            raise ValueError("Unsupported long word in built-in copy")
        if len(line) + len(word) + bool(line) > max_chars:
            lines.append(line)
            line = word
        else:
            line = (line+" "+word).strip()
    if line:
        lines.append(line)
    return lines


def filter_graph(row, palette, font, width, height, work):
    """Build a fixed local graph. Copy is read as literal text, never parsed as filters."""
    p = {k:"0x"+v[1:] for k,v in palette.items() if k!="label"}
    margin = 48
    f = []
    n = 0

    def box(x,y,w,h,color,thick="fill"):
        if min(x,y,w,h)<0 or x+w>width or y+h>height:
            raise ValueError("Box outside frame")
        f.append(f"drawbox=x={x}:y={y}:w={w}:h={h}:color={color}:t={thick}")

    def text(value, x, y, size, color, w, *, centered=False, animate=False):
        nonlocal n
        # Bound individual lines conservatively to at most one em per character.
        lines=wrap(value, max(1,w//size))
        if not lines:
            return 0
        for i,line in enumerate(lines):
            if y+i*(size+10)+size > height-10:
                raise ValueError("Text outside frame")
            name=f"copy{n:02}.txt"; n+=1
            (work/name).write_text(line,encoding="utf-8")
            xpos=f"{x}+({w}-text_w)/2" if centered else str(x)
            ypos=str(y+i*(size+10))
            if animate:
                ypos+="+18*(1-min(t/0.45\\,1))"
            alpha=":alpha='0.35+0.65*min(t/0.45\\,1)'" if animate else ""
            f.append(f"drawtext=fontfile={FONTS[font] if size<35 else FONTS[font].with_name(FONTS[font].stem+'-Bold.ttf')}:textfile={name}:expansion=none:"
                     f"fontsize={size}:fontcolor={color}:x='{xpos}':y='{ypos}'{alpha}")
        return len(lines)*(size+10)

    box(0,0,width,height,p["bg"])
    box(margin,43,18,18,p["accent"])
    text("PHOENIX",margin+30,40,22,p["fg"],width-2*margin-30)
    box(margin,84,width-2*margin,2,p["muted"])
    box(margin,height-68,width-2*margin,2,p["muted"])
    text(NOTICE,margin,height-52,15,p["accent"],width-2*margin,centered=True)
    landscape=width>height
    square=width==height
    if landscape:
        cw=width//2-75; aw=width-2*margin-cw-38
        copy_x=margin; art_x=margin+cw+38
        if row["layout"]=="reverse":
            art_x=margin; copy_x=margin+aw+38
        copy_y=160; art_y=150; art_h=360
        title_size=46; sub_size=23
    else:
        cw=aw=width-2*margin; copy_x=art_x=margin
        copy_y=130 if square else 225
        art_y=402 if square else 645
        art_h=225 if square else 410
        title_size=39 if square else 52
        sub_size=20 if square else 24
        if row["layout"]=="reverse":
            art_y=108 if square else 180
            art_h=200 if square else 350
            copy_y=342 if square else 605
    # Distinct layout variants; category art independently encodes usage.
    layout=row["layout"]
    if layout=="panel":
        panel_h=245 if square else (360 if landscape else 400)
        box(copy_x,copy_y-18,cw,panel_h,p["panel"])
        box(copy_x,copy_y-18,5,panel_h,p["accent"])
        copy_x+=18; cw-=36
    centered=layout=="focus"
    y=copy_y
    y+=text(row["label"].upper(),copy_x,y,17,p["accent"],cw,centered=centered)+12
    title_color=p["accent"] if layout=="accent" else p["fg"]
    y+=text(row["headline"],copy_x,y,title_size,title_color,cw,centered=centered,animate=True)+6
    y+=text(row["sub"],copy_x,y,sub_size,p["soft"],cw,centered=centered,animate=True)
    if (not landscape and layout!="reverse" and y+22>art_y) or y>height-83:
        raise ValueError("Copy overflows template region")
    ax,ay,aw,ah=art_x,art_y,aw,art_h
    box(ax,ay,aw,ah,p["panel"] if layout!="editorial" else p["bg"])
    box(ax,ay,aw,ah,p["accent"] if layout=="editorial" else p["muted"],2)
    box(ax+14,ay+14,aw-28,ah-28,p["muted"],1)
    if layout=="accent":
        box(ax+15,ay+15,aw-30,5,p["accent"])
    cx=ax+aw//2; cy=ay+ah//2-15
    cat=row["category"]
    if cat=="hook":
        box(cx-55,cy-55,110,110,p["accent"],6)
        text(row["symbol"],cx-50,cy-27,48,p["accent"],100,centered=True,animate=True)
    elif cat=="demo":
        box(cx-41,cy-52,82,104,p["accent"],4)
        box(cx-19,cy-63,38,11,p["accent"])
        box(cx-30,cy-12,60,15,p["accent"])
    elif cat=="offer":
        text(row["symbol"],ax+32,cy-34,45,p["accent"],aw-64,centered=True,animate=True)
        box(ax+aw//4,cy+24,aw//2,3,p["accent"])
    elif cat=="edu":
        for i in range(3):
            box(ax+aw//5,cy-35+i*26,aw*3//5-i*aw//8,10,p["accent"])
    elif cat=="ugc":
        text("QUOTE",ax+24,cy-27,38,p["accent"],aw-48,centered=True,animate=True)
    else:
        text("NEXT",ax+24,cy-27,38,p["accent"],aw-48,centered=True,animate=True)
    text(row["artLabel"],ax+30,ay+ah-47,18,p["fg"],aw-60,centered=True)
    return ",".join(f)+",format=yuv420p"


def probe(path, size, seconds):
    data=json.loads(subprocess.check_output(
        ["ffprobe","-v","error","-show_entries","stream=codec_name,codec_type,width,height,r_frame_rate:format=duration",
         "-of","json",str(path.resolve())],stderr=subprocess.DEVNULL,timeout=15))
    expected={"codec_name":"h264","codec_type":"video","width":size[0],"height":size[1],"r_frame_rate":"24/1"}
    actual=float(data["format"]["duration"])
    if data["streams"] != [expected] or not math.isfinite(actual) or abs(actual-seconds)>.15:
        raise ValueError("Motion preview media verification failed")


def render(row,palette,font,ratio,seconds,target):
    width,height=FORMATS[ratio]
    with tempfile.TemporaryDirectory(prefix="pcie-motion-") as temp:
        work=Path(temp)
        graph=filter_graph(row,palette,font,width,height,work)
        command=["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-n","-f","lavfi",
                 "-i",f"color=c=black:s={width}x{height}:r={FPS}:d={seconds}",
                 "-vf",graph,"-filter_threads","1","-t",str(seconds),"-an","-c:v","libx264",
                 "-preset","ultrafast","-crf","25","-pix_fmt","yuv420p","-threads","2",
                 "-movflags","+faststart",str(target.resolve())]
        subprocess.run(command,cwd=work,check=True,timeout=60,capture_output=True)
    probe(target,(width,height),seconds)


def run_demo(destination, template_id, palette="midnight", font="sans", seconds=2):
    row, colors, catalog_digest=selection(template_id,palette,font,seconds)
    if not FONTS[font].is_file() or not FONTS[font].with_name(FONTS[font].stem+"-Bold.ttf").is_file() or not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise RuntimeError("Install approved FFmpeg, FFprobe and DejaVu fonts on DEV")
    destination.mkdir(mode=0o700,parents=False,exist_ok=False)
    try:
        out={"schema":"pcie.motion.v1","environment":"LOCAL_SYNTHETIC_DEV",
             "template_id":template_id,"catalog_sha256":catalog_digest,"palette":palette,
             "font":font,"duration_seconds":seconds,"provider":"local_ffmpeg",
             "publication_enabled":False,"provider_cost_cents":0,"variants":[]}
        for ratio,size in FORMATS.items():
            name=ratio.replace(":","x")+".mp4"
            path=destination/name
            render(row,colors,font,ratio,seconds,path)
            digest=sha(bounded_file(path,MAX_BYTES))
            out["variants"].append({"file":name,"aspect_ratio":ratio,"width":size[0],"height":size[1],
                "sha256":digest,"technical_probe":"PASS","production_status":"TEST_PREVIEW",
                "approval":review_state(digest,{},[]),"analytics":metrics(None)})
        (destination/"manifest.json").write_text(json.dumps(out,indent=2)+"\n")
        return out
    except BaseException:
        shutil.rmtree(destination)
        raise


def verify_motion_bundle(destination):
    if not destination.is_dir() or destination.is_symlink():
        raise ValueError("Expected private completed directory")
    names={"manifest.json",*(r.replace(":","x")+".mp4" for r in FORMATS)}
    if {p.name for p in destination.iterdir()}!=names:
        raise ValueError("Unexpected output files")
    manifest=json.loads(bounded_file(destination/"manifest.json",64*1024),object_pairs_hook=unique_object)
    expected={"schema","environment","template_id","catalog_sha256","palette","font","duration_seconds",
              "provider","publication_enabled","provider_cost_cents","variants"}
    if (type(manifest) is not dict or set(manifest)!=expected or manifest["schema"]!="pcie.motion.v1"
        or manifest["environment"]!="LOCAL_SYNTHETIC_DEV" or manifest["provider"]!="local_ffmpeg"
        or manifest["publication_enabled"] is not False or type(manifest["provider_cost_cents"]) is not int
        or manifest["provider_cost_cents"]!=0):
        raise ValueError("Unsafe manifest")
    _,_,catalog_digest=selection(manifest["template_id"],manifest["palette"],manifest["font"],manifest["duration_seconds"])
    if manifest["catalog_sha256"]!=catalog_digest or type(manifest["variants"]) is not list or len(manifest["variants"])!=3:
        raise ValueError("Catalog or variant mismatch")
    seen=set()
    for entry in manifest["variants"]:
        if type(entry) is not dict or set(entry)!={"file","aspect_ratio","width","height","sha256","technical_probe","production_status","approval","analytics"}:
            raise ValueError("Invalid variant")
        ratio=entry["aspect_ratio"]
        if type(ratio) is not str or ratio not in FORMATS or ratio in seen:
            raise ValueError("Invalid or repeated ratio")
        seen.add(ratio)
        size=FORMATS[ratio]; name=ratio.replace(":","x")+".mp4"
        if (entry["file"]!=name or (entry["width"],entry["height"])!=size
            or entry["production_status"]!="TEST_PREVIEW" or entry["technical_probe"]!="PASS"
            or entry["approval"]!="HOLD" or entry["analytics"]!=metrics(None)):
            raise ValueError("Unsafe variant")
        path=destination/name
        if entry["sha256"]!=sha(bounded_file(path,MAX_BYTES)):
            raise ValueError("Digest mismatch")
        probe(path,size,manifest["duration_seconds"])
    return {"status":"PASS","variants_verified":len(seen),"approval":"HOLD","publication_enabled":False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    action=parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--list",action="store_true")
    action.add_argument("--synthetic-demo",action="store_true")
    action.add_argument("--verify",type=Path)
    parser.add_argument("--template",default="hook-question")
    parser.add_argument("--palette",default="midnight")
    parser.add_argument("--font",choices=sorted(FONTS),default="sans")
    parser.add_argument("--seconds",type=int,choices=DURATIONS,default=2)
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    try:
        if args.list:
            catalog,palettes,_=load_catalog()
            result={"templates":list(catalog.values()),"palettes":list(palettes),"fonts":list(FONTS),"ratios":list(FORMATS),"durations":list(DURATIONS)}
        elif args.verify:
            result=verify_motion_bundle(args.verify)
        else:
            if not args.output:
                parser.error("--synthetic-demo requires a new --output directory")
            result=run_demo(args.output,args.template,args.palette,args.font,args.seconds)
        print(json.dumps(result,indent=2))
    finally:
        JOBS.close()

if __name__=="__main__":
    main()
