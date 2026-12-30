"""PCIE synthetic timeline editor: plan -> exact review acknowledgement -> retained-source previews."""
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from creative_engine import metrics, review_state
from motion_engine import FORMATS, render as render_motion, selection
from server import FONT, JOBS
from verify_preview import bounded_file, unique_object
from hashlib import sha256

SOURCE_MS = 12000
MAX_MEDIA = 16 * 1024 * 1024
FPS = 24
INTRO_MS = 2000
TAKES = (("take-1", 750, "Check the label."), ("take-2", 4750, "Check the label."),
         ("take-3", 8750, "Tingnan ang demo."))
SOURCE_FILES = {"source.mp4", "fixture.json", "plan.json", "review.txt"}
OUTPUT_FILES = {"manifest.json", "subtitles.srt", *(r.replace(":", "x")+".mp4" for r in FORMATS)}
WATERMARK = "INTERNAL ONLY | HOLD - NOT FOR PUBLICATION"


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def file_digest(path: Path) -> str:
    return digest(bounded_file(path, MAX_MEDIA))


def json_bytes(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def read_json(path: Path) -> tuple[dict, bytes]:
    raw = bounded_file(path, 64 * 1024)
    value = json.loads(raw, object_pairs_hook=unique_object)
    if type(value) is not dict or raw != json_bytes(value):
        raise ValueError("Expected canonical JSON")
    return value, raw


def require(condition, message):
    if not condition:
        raise ValueError(message)


def ms_arg(ms):
    return f"{ms/1000:.3f}"


def ffmpeg(args, *, cwd=None, timeout=75, loglevel="error"):
    # All paths and filter structure are trusted internal values; no shell/network inputs.
    return subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", loglevel, *args],
                          cwd=cwd, check=True, timeout=timeout, capture_output=True)


def ffprobe(path):
    raw = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries",
        "stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels:format=duration",
        "-of", "json", str(path.resolve())
    ], timeout=15, stderr=subprocess.DEVNULL)
    return json.loads(raw)


def duration(path):
    actual = float(ffprobe(path)["format"]["duration"])
    require(math.isfinite(actual) and actual > 0, "Invalid duration")
    return actual


def probe_av(path, size, expected_ms):
    data = ffprobe(path)
    streams = data["streams"]
    expect_video = {"codec_type":"video","codec_name":"h264","width":size[0],
                    "height":size[1],"r_frame_rate":"24/1"}
    expect_audio = {"codec_type":"audio","codec_name":"aac","sample_rate":"48000",
                    "channels":1,"r_frame_rate":"0/0"}
    require(len(streams) == 2 and expect_video in streams and expect_audio in streams,
            "Unexpected output streams")
    actual = float(data["format"]["duration"])
    require(math.isfinite(actual) and abs(actual - expected_ms/1000) <= .15,
            "Unexpected media duration")


def detect_silence(path):
    """Measured evidence, not a claim of speech recognition. Rounded to ms."""
    command = ["-protocol_whitelist", "file,pipe", "-i", str(path.resolve()),
               "-vn", "-af", "silencedetect=noise=-40dB:d=0.6", "-f", "null", "-"]
    log = ffmpeg(command, timeout=30, loglevel="info").stderr.decode(errors="replace")
    pending = None
    spans = []
    for event, value in re.findall(r"silence_(start|end):\s*(-?[0-9]+(?:\.[0-9]+)?)", log):
        ms = min(SOURCE_MS, max(0, round(float(value)*1000)))
        if event == "start":
            require(pending is None, "Unmatched silence event")
            pending = ms
        else:
            require(pending is not None and ms > pending, "Malformed silence event")
            spans.append({"start_ms":pending,"end_ms":ms})
            pending = None
    if pending is not None and pending < SOURCE_MS:
        spans.append({"start_ms":pending,"end_ms":SOURCE_MS})
    require(2 <= len(spans) <= 12, "Expected measured gaps in synthetic fixture")
    return spans


def make_source(target):
    """Generate internal footage with three synthesized spoken takes, no source upload."""
    with tempfile.TemporaryDirectory(prefix="pcie-takes-") as temp:
        work = Path(temp)
        transcript = []
        for i,(tid,start,text) in enumerate(TAKES):
            name = f"take{i}.wav"
            (work/f"take{i}.txt").write_text(text, encoding="utf8")
            ffmpeg(["-n","-f","lavfi","-i",f"flite=textfile=take{i}.txt:voice=slt",
                    "-ac","1","-ar","48000",name],cwd=work,timeout=20)
            length = round(duration(work/name)*1000)
            require(200 <= length <= 2500, "Synthetic speech length outside bounds")
            transcript.append({"id":tid,"start_ms":start,"end_ms":start+length,"text":text})
        # Visible synthetic source, clearly labeled different takes.
        (work/"notice.txt").write_text("PHOENIX | SYNTHETIC RAW FIXTURE",encoding="utf8")
        (work/"sample.txt").write_text("GENERIC DEMO PROP",encoding="utf8")
        graph = ["drawbox=x=0:y=0:w=iw:h=ih:color=0x25364A:t=fill",
                 "drawbox=x=28:y=30:w=7:h=300:color=0xe9b86a:t=fill",
                 "drawbox=x=245:y=95:w=150:h=176:color=0x99b5c6:t=4",
                 "drawbox=x=275:y=82:w=90:h=13:color=0x99b5c6:t=fill",
                 "drawbox=x=260:y=157:w=120:h=38:color=0xe9b86a:t=fill",
                 f"drawtext=fontfile={FONT}:textfile=notice.txt:expansion=none:fontsize=20:fontcolor=white:x=(w-text_w)/2:y=33",
                 f"drawtext=fontfile={FONT}:textfile=sample.txt:expansion=none:fontsize=18:fontcolor=white:x=(w-text_w)/2:y=290"]
        for i in range(3):
            (work/f"label{i}.txt").write_text(f"TAKE {i+1} / TEST ONLY",encoding="utf8")
            graph.append(f"drawtext=fontfile={FONT}:textfile=label{i}.txt:expansion=none:"
                         f"fontsize=16:fontcolor=white:x=48:y=71:enable='between(t,{4*i},{4*i+3.999})'")
        filters = ["[0:v]"+",".join(graph)+",format=yuv420p[v]"]
        for i,row in enumerate(transcript):
            filters.append(f"[{i+1}:a]adelay={row['start_ms']}:all=1[a{i}]")
        filters.append("[a0][a1][a2]amix=inputs=3:normalize=0,apad,atrim=duration=12[a]")
        args=["-n","-f","lavfi","-i","color=c=black:s=640x360:r=24:d=12"]
        for i in range(3):
            args += ["-i",f"take{i}.wav"]
        args += ["-filter_complex_threads","1","-filter_complex",";".join(filters),
                 "-map","[v]","-map","[a]","-t","12","-r","24","-c:v","libx264",
                 "-pix_fmt","yuv420p","-preset","ultrafast","-crf","25","-threads","2",
                 "-c:a","aac","-ar","48000","-ac","1","-movflags","+faststart",str(target.resolve())]
        ffmpeg(args,cwd=work)
    probe_av(target,(640,360),SOURCE_MS)
    return transcript


def validate_fixture(fixture, source):
    require(set(fixture)=={"schema","mode","source_sha256","source_duration_ms",
                          "transcript_origin","transcript"}, "Invalid fixture schema")
    require(fixture["schema"]=="pcie.synthetic_raw.v1" and fixture["mode"]=="LOCAL_SYNTHETIC_DEV"
            and fixture["source_duration_ms"]==SOURCE_MS and type(fixture["source_duration_ms"]) is int
            and fixture["transcript_origin"]=="KNOWN_SYNTHETIC_SCRIPT_NOT_ASR",
            "Outside synthetic-only contract")
    require(fixture["source_sha256"]==file_digest(source),"Source bytes changed")
    rows=fixture["transcript"]
    require(type(rows) is list and len(rows)==len(TAKES),"Invalid fixture transcript")
    for row,(tid,start,text) in zip(rows,TAKES):
        require(type(row) is dict and set(row)=={"id","start_ms","end_ms","text"}
                and row["id"]==tid and type(row["start_ms"]) is int and row["start_ms"]==start
                and row["text"]==text and type(row["end_ms"]) is int
                and start+200<=row["end_ms"]<=start+2500,"Invalid annotated take")


def propose(fixture, spans):
    """Advisory deterministic cut list. Keep last *exact* duplicate only.
    Never infer content safety, intent, permission, or semantic equivalence.
    """
    rows = fixture["transcript"]
    latest = {r["text"].strip().casefold():r["id"] for r in rows}
    retained, dropped, subtitles = [], [], []
    cursor = INTRO_MS
    # 125ms increments are exactly three frames at 24fps.
    for row in rows:
        if latest[row["text"].strip().casefold()] != row["id"]:
            dropped.append({"id":row["id"],"reason":"EXACT_DUPLICATE_KEEP_LAST"})
            continue
        start = max(0, (row["start_ms"]-250)//125*125)
        end = min(SOURCE_MS, ((row["end_ms"]+250+124)//125)*125)
        require(0<=start<row["start_ms"]<row["end_ms"]<end<=SOURCE_MS,"Invalid cut range")
        require(not retained or start>=retained[-1]["source_end_ms"],"Overlapping cuts")
        require(all(any(span["start_ms"]<=boundary<=span["end_ms"] for span in spans)
                    for boundary in (start,end)), "Cut boundaries not in measured silence")
        retained.append({"id":row["id"],"source_start_ms":start,"source_end_ms":end,
                         "output_start_ms":cursor,"output_end_ms":cursor+end-start})
        subtitles.append({"id":row["id"],"start_ms":cursor+row["start_ms"]-start,
                          "end_ms":cursor+row["end_ms"]-start,"text":row["text"]})
        cursor += end-start
    omitted=[]
    end=0
    for kept in retained:
        if kept["source_start_ms"]>end:
            omitted.append({"start_ms":end,"end_ms":kept["source_start_ms"]})
        end=kept["source_end_ms"]
    if end<SOURCE_MS:
        omitted.append({"start_ms":end,"end_ms":SOURCE_MS})
    _,_,catalog_sha=selection("hook-question","midnight","sans",2)
    return {"schema":"pcie.timeline_plan.v1","mode":"LOCAL_SYNTHETIC_DEV",
            "source_sha256":fixture["source_sha256"],"source_duration_ms":SOURCE_MS,
            "transcript_origin":fixture["transcript_origin"],"detected_silence":spans,
            "removed_duplicate_takes":dropped,"omitted_source_ranges":omitted,"cuts":retained,
            "subtitles":subtitles,"intro":{"template_id":"hook-question","palette":"midnight",
            "font":"sans","duration_ms":INTRO_MS,"catalog_sha256":catalog_sha},
            "duration_ms":cursor,"plan_status":"REVIEW_REQUIRED","publication_enabled":False,
            "provider_cost_cents":0,"audio_filter":"highpass_80hz_loudnorm_target_-16_LUFS"}


def srt_time(ms):
    sec, ms=divmod(ms,1000)
    minute, sec=divmod(sec,60)
    hour, minute=divmod(minute,60)
    return f"{hour:02d}:{minute:02d}:{sec:02d},{ms:03d}"


def srt(plan):
    return "".join(f"{i}\n{srt_time(row['start_ms'])} --> {srt_time(row['end_ms'])}\n{row['text']}\n\n"
                   for i,row in enumerate(plan["subtitles"],1)).encode()


def review_text(plan, plan_sha):
    rows=["PHOENIX | SYNTHETIC CUT PLAN — REVIEW REQUIRED",
          "Source speech is generated from a known script, not recognized by ASR.",
          "Review the source, silence evidence, retained takes and subtitle timings.",
          f"Plan SHA-256: {plan_sha}",
          f"Source {plan['source_duration_ms']/1000:.3f}s; preview {plan['duration_ms']/1000:.3f}s including 2s motion intro.",
          "Retained source time -> output time:"]
    for c in plan["cuts"]:
        rows.append(f"  {c['id']}: {ms_arg(c['source_start_ms'])}–{ms_arg(c['source_end_ms'])}s -> "
                    f"{ms_arg(c['output_start_ms'])}–{ms_arg(c['output_end_ms'])}s")
    rows.extend(["Removed (proposal): "+", ".join(x["id"] for x in plan["removed_duplicate_takes"]),
                 "Omitted source ranges (seconds): "+", ".join(
                     f"{ms_arg(x['start_ms'])}–{ms_arg(x['end_ms'])}" for x in plan["omitted_source_ranges"]),
                 "Measured silent ranges (seconds): "+", ".join(
                     f"{ms_arg(x['start_ms'])}–{ms_arg(x['end_ms'])}" for x in plan["detected_silence"]),
                 "Subtitle timing follows the retained takes; no claims clearance or publication.",
                 "Only acknowledge the exact plan digest after reviewing it. HOLD remains mandatory."])
    return ("\n".join(rows)+"\n").encode()


def prepare(directory: Path):
    directory.mkdir(mode=0o700,parents=False,exist_ok=False)
    try:
        source=directory/"source.mp4"
        rows=make_source(source)
        fixture={"schema":"pcie.synthetic_raw.v1","mode":"LOCAL_SYNTHETIC_DEV",
                 "source_sha256":file_digest(source),"source_duration_ms":SOURCE_MS,
                 "transcript_origin":"KNOWN_SYNTHETIC_SCRIPT_NOT_ASR","transcript":rows}
        validate_fixture(fixture,source)
        plan=propose(fixture,detect_silence(source))
        raw=json_bytes(plan)
        (directory/"fixture.json").write_bytes(json_bytes(fixture))
        (directory/"plan.json").write_bytes(raw)
        (directory/"review.txt").write_bytes(review_text(plan,digest(raw)))
        return {"plan_sha256":digest(raw),"source_sha256":fixture["source_sha256"],
                "source_duration_ms":SOURCE_MS,"preview_duration_ms":plan["duration_ms"],
                "plan_status":"REVIEW_REQUIRED","publication_enabled":False}
    except BaseException:
        shutil.rmtree(directory)
        raise


def load_review(directory):
    require(directory.is_dir() and not directory.is_symlink(),"Expected private fixture directory")
    require({p.name for p in directory.iterdir()}==SOURCE_FILES,"Unexpected fixture files")
    source=directory/"source.mp4"
    fixture,_=read_json(directory/"fixture.json")
    validate_fixture(fixture,source)
    probe_av(source,(640,360),SOURCE_MS)
    plan,raw=read_json(directory/"plan.json")
    expected=propose(fixture,detect_silence(source))
    require(raw==json_bytes(expected),"Plan no longer matches source or catalog")
    require(bounded_file(directory/"review.txt",16*1024)==review_text(plan,digest(raw)),
            "Review evidence changed")
    return source,plan,digest(raw)


def render_variant(source,plan,ratio,target):
    width,height=FORMATS[ratio]
    scaled_height=int(min((width-80)/640,(height-200)/360)*360)//2*2
    caption_y=min(height-95,(height+scaled_height)//2+32)
    intro=plan["intro"]
    row,palette,_=selection(intro["template_id"],intro["palette"],intro["font"],2)
    with tempfile.TemporaryDirectory(prefix="pcie-timeline-") as temp:
        work=Path(temp)
        render_motion(row,palette,intro["font"],ratio,2,work/"intro.mp4")
        (work/"hold.txt").write_text(WATERMARK,encoding="utf8")
        filters=["[0:v]setpts=PTS-STARTPTS,setsar=1,format=yuv420p[v0]",
                 "anullsrc=r=48000:cl=mono,atrim=duration=2,asetpts=PTS-STARTPTS[a0]"]
        pairs=["[v0][a0]"]
        for i,(cut,cue) in enumerate(zip(plan["cuts"],plan["subtitles"]),1):
            start,end=(ms_arg(cut[k]) for k in ("source_start_ms","source_end_ms"))
            local_start=ms_arg(cue["start_ms"]-cut["output_start_ms"])
            local_end=ms_arg(cue["end_ms"]-cut["output_start_ms"])
            (work/f"subtitle{i}.txt").write_text(cue["text"],encoding="utf8")
            filters.append(
                f"[1:v]trim=start={start}:end={end},setpts=PTS-STARTPTS,"
                f"scale={width-80}:{height-200}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=0x101d2a,setsar=1,"
                f"drawtext=fontfile={FONT}:textfile=subtitle{i}.txt:expansion=none:"
                f"fontsize={32 if width==720 else 38}:fontcolor=white:x=(w-text_w)/2:y={caption_y}:"
                f"enable='between(t,{local_start},{local_end})',"
                f"drawtext=fontfile={FONT}:textfile=hold.txt:expansion=none:"
                "fontsize=15:fontcolor=0xf5c778:x=(w-text_w)/2:y=h-37,format=yuv420p"
                f"[v{i}]")
            filters.append(f"[1:a]atrim=start={start}:end={end},asetpts=PTS-STARTPTS,"
                           f"aresample=48000,aformat=channel_layouts=mono[a{i}]")
            pairs.append(f"[v{i}][a{i}]")
        filters.append("".join(pairs)+f"concat=n={len(pairs)}:v=1:a=1[v][rawaudio]")
        filters.append("[rawaudio]highpass=f=80,loudnorm=I=-16:TP=-1.5:LRA=11,"
                       "aresample=48000,aformat=channel_layouts=mono[a]")
        ffmpeg(["-n","-protocol_whitelist","file,pipe","-i","intro.mp4",
                "-protocol_whitelist","file,pipe","-i",str(source.resolve()),
                "-filter_complex_threads","1","-filter_complex",";".join(filters),
                "-map","[v]","-map","[a]","-t",ms_arg(plan["duration_ms"]),
                "-c:v","libx264","-preset","ultrafast","-crf","23","-r","24","-pix_fmt","yuv420p",
                "-threads","2","-c:a","aac","-ar","48000","-ac","1","-movflags","+faststart",
                str(target.resolve())],cwd=work)
    probe_av(target,(width,height),plan["duration_ms"])


def render_reviewed(directory, destination, reviewed_sha):
    source,plan,plan_sha=load_review(directory)
    require(type(reviewed_sha) is str and reviewed_sha==plan_sha,
            "Exact reviewed plan SHA required to render")
    require(not destination.resolve().is_relative_to(directory.resolve())
            and not directory.resolve().is_relative_to(destination.resolve()),"Use separate directories")
    destination.mkdir(mode=0o700,parents=False,exist_ok=False)
    try:
        subtitles=srt(plan)
        (destination/"subtitles.srt").write_bytes(subtitles)
        manifest={"schema":"pcie.timeline_preview.v1","mode":"LOCAL_SYNTHETIC_DEV",
                  "source_sha256":plan["source_sha256"],"plan_sha256":plan_sha,
                  "review_acknowledgement":"EXACT_DIGEST_LOCAL_OPERATOR_NOT_AUTHENTICATED",
                  "transcript_origin":plan["transcript_origin"],"duration_ms":plan["duration_ms"],
                  "subtitle_sha256":digest(subtitles),"provider":"local_ffmpeg","provider_cost_cents":0,
                  "publication_enabled":False,"variants":[]}
        for ratio,size in FORMATS.items():
            filename=ratio.replace(":","x")+".mp4"
            target=destination/filename
            render_variant(source,plan,ratio,target)
            media_sha=file_digest(target)
            manifest["variants"].append({"file":filename,"aspect_ratio":ratio,"width":size[0],
                  "height":size[1],"sha256":media_sha,"technical_probe":"PASS",
                  "production_status":"TEST_PREVIEW","approval":review_state(media_sha,{},[]),
                  "analytics":metrics(None)})
        require(file_digest(source)==plan["source_sha256"],"Source changed during render")
        (destination/"manifest.json").write_bytes(json_bytes(manifest))
        return manifest
    except BaseException:
        shutil.rmtree(destination)
        raise


def verify(directory,destination):
    source,plan,plan_sha=load_review(directory)
    require(destination.is_dir() and not destination.is_symlink(),"Expected completed bundle")
    require({p.name for p in destination.iterdir()}==OUTPUT_FILES,"Unexpected bundle files")
    manifest,_=read_json(destination/"manifest.json")
    require(set(manifest)=={"schema","mode","source_sha256","plan_sha256","review_acknowledgement",
                           "transcript_origin","duration_ms","subtitle_sha256","provider",
                           "provider_cost_cents","publication_enabled","variants"},"Manifest schema mismatch")
    require(manifest["schema"]=="pcie.timeline_preview.v1" and manifest["mode"]=="LOCAL_SYNTHETIC_DEV"
            and manifest["source_sha256"]==file_digest(source)==plan["source_sha256"]
            and manifest["plan_sha256"]==plan_sha and manifest["duration_ms"]==plan["duration_ms"]
            and manifest["transcript_origin"]==plan["transcript_origin"]
            and manifest["review_acknowledgement"]=="EXACT_DIGEST_LOCAL_OPERATOR_NOT_AUTHENTICATED"
            and manifest["provider"]=="local_ffmpeg" and type(manifest["provider_cost_cents"]) is int
            and manifest["provider_cost_cents"]==0 and manifest["publication_enabled"] is False,
            "Unsafe manifest values")
    subtitle_bytes=bounded_file(destination/"subtitles.srt",16*1024)
    require(subtitle_bytes==srt(plan) and manifest["subtitle_sha256"]==digest(subtitle_bytes),
            "Subtitle mismatch")
    variants=manifest["variants"]
    require(type(variants) is list and len(variants)==3,"Variant count mismatch")
    seen=set()
    for row in variants:
        require(type(row) is dict and set(row)=={"file","aspect_ratio","width","height","sha256",
            "technical_probe","production_status","approval","analytics"},"Invalid variant")
        ratio=row["aspect_ratio"]
        require(type(ratio) is str and ratio in FORMATS and ratio not in seen,"Duplicate/unknown aspect")
        seen.add(ratio)
        filename=ratio.replace(":","x")+".mp4"
        require(row["file"]==filename and (row["width"],row["height"])==FORMATS[ratio]
                and row["technical_probe"]=="PASS" and row["production_status"]=="TEST_PREVIEW"
                and row["approval"]=="HOLD" and row["analytics"]==metrics(None),"Unsafe variant")
        target=destination/filename
        require(row["sha256"]==file_digest(target),"Media digest mismatch")
        probe_av(target,FORMATS[ratio],plan["duration_ms"])
    return {"status":"PASS","variants_verified":len(seen),"original_unchanged":True,
            "source_duration_ms":SOURCE_MS,"preview_duration_ms":plan["duration_ms"],
            "subtitles_verified":True,"approval":"HOLD","publication_enabled":False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    action=parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--prepare",action="store_true")
    action.add_argument("--render",action="store_true")
    action.add_argument("--verify",action="store_true")
    parser.add_argument("--fixture",required=True,type=Path)
    parser.add_argument("--output",type=Path)
    parser.add_argument("--reviewed-plan-sha256")
    args=parser.parse_args()
    try:
        if args.prepare:
            result=prepare(args.fixture)
        else:
            if not args.output:
                parser.error("--output required")
            if args.render:
                result=render_reviewed(args.fixture,args.output,args.reviewed_plan_sha256)
            else:
                result=verify(args.fixture,args.output)
        print(json.dumps(result,indent=2))
    finally:
        JOBS.close()


if __name__=="__main__":
    main()
