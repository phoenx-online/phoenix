"""PCIE Product-Lock V0.6: synthetic-only, local deterministic compositing.

No client uploads, network calls, music, payments, or publication. Use only on
trusted, quiescent operator-owned directories. This is not a media sandbox.
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

from creative_engine import metrics, review_state
from motion_engine import FORMATS, FPS
from server import FONT, JOBS
from verify_preview import bounded_file, unique_object, require

import hashlib

SIZE = (240, 360)
SECONDS = 2
FRAMES = SECONDS * FPS
TILE = 24
# Provisional synthetic H.264 tolerances; not calibrated on client typography.
MAX_TILE_MAE = 5.0
MAX_FRAME_MAE = 2.5
MAX_MEDIA = 24 * 1024 * 1024
NOTICE = "SYNTHETIC PRODUCT LOCK | HOLD - NOT FOR PUBLICATION"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def json_bytes(obj):
    return (json.dumps(obj, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def ff(args, timeout=90):
    return subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
                           "-filter_threads", "1", "-filter_complex_threads", "1",
                           *map(str, args)], check=True, timeout=timeout,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


def local_input(path):
    return ["-protocol_whitelist", "file,pipe", "-i", str(path.resolve())]


def fixture(path):
    # A fake rectangular pack with a deliberately detailed label, not a client asset.
    graph = ("drawbox=x=0:y=0:w=240:h=360:color=0xfaf7f0:t=fill,"
             "drawbox=x=0:y=0:w=240:h=58:color=0x172e43:t=fill,"
             "drawbox=x=0:y=295:w=240:h=65:color=0x172e43:t=fill,"
             "drawbox=x=14:y=78:w=212:h=202:color=0xa6433d:t=2,"
             f"drawtext=fontfile={FONT}:text='DEMO PACK':fontcolor=white:fontsize=25:x=(w-tw)/2:y=15,"
             f"drawtext=fontfile={FONT}:text='SYNTHETIC':fontcolor=0x172e43:fontsize=24:x=(w-tw)/2:y=122,"
             f"drawtext=fontfile={FONT}:text='SKU DEMO-A':fontcolor=black:fontsize=20:x=(w-tw)/2:y=162,"
             f"drawtext=fontfile={FONT}:text='LABEL 0123456789':fontcolor=black:fontsize=15:x=(w-tw)/2:y=211,"
             f"drawtext=fontfile={FONT}:text='NOT A REAL PRODUCT':fontcolor=white:fontsize=15:x=(w-tw)/2:y=318,"
             "format=rgb24")
    ff(["-n", "-f", "lavfi", "-i", "color=c=white:s=240x360", "-vf", graph,
        "-frames:v", "1", "-threads", "1", path])


def position(size):
    w, h = size
    return ((w - SIZE[0]) // 2, (h - SIZE[1]) // 2)


def names(ratio):
    key = ratio.replace(":", "x")
    return (key + "-background.mkv", key + "-master.mkv", key + "-preview.mp4")


def background(path, size):
    w, h = size
    x, y = position(size)
    # Separate product-free procedural studio backdrop, animated lighting only.
    graph = (f"drawbox=x=0:y=0:w={w}:h={h}:color=0x172e43:t=fill,"
             f"drawbox=x=30:y=100:w={w-60}:h={h-200}:color=0x243f55:t=fill,"
             f"drawbox=x={x-46}:y={y+SIZE[1]}:w={SIZE[0]+92}:h=28:color=0xc5a783:t=fill,"
             f"drawbox=x=40:y=88:w={w-80}:h=3:color=0xc5a783:t=fill,"
             "fade=t=in:st=0:d=0.7,"
             f"drawtext=fontfile={FONT}:text='{NOTICE}'"
             ":fontcolor=white:fontsize=16:x=(w-tw)/2:y=h-42,format=bgr0")
    ff(["-n", "-f", "lavfi", "-i", f"color=c=0x172e43:s={w}x{h}:r={FPS}",
        "-vf", graph, "-frames:v", FRAMES, "-an", "-c:v", "ffv1",
        "-pix_fmt", "bgr0", "-threads", "2", path])


def composite(source, backdrop, master, preview, size):
    x, y = position(size)
    # RGB compositing with native-size source, no product rescale/rotation/effects.
    ff(["-n", *local_input(backdrop), *local_input(source), "-filter_complex",
        f"[0:v][1:v]overlay=x={x}:y={y}:format=rgb,format=bgr0[v]",
        "-map", "[v]", "-frames:v", FRAMES, "-an", "-c:v", "ffv1",
        "-pix_fmt", "bgr0", "-threads", "2", master])
    ff(["-n", *local_input(master), "-map", "0:v:0", "-an", "-c:v", "libx264",
        "-preset", "fast", "-crf", "12", "-pix_fmt", "yuv420p",
        "-threads", "2", "-movflags", "+faststart", preview])


def probe(path, size, codec):
    info = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe", "-count_frames",
        "-show_entries", "stream=codec_name,codec_type,width,height,r_frame_rate,nb_read_frames:format=duration",
        "-of", "json", str(path.resolve())], timeout=30))
    require(info["streams"] == [{"codec_name": codec, "codec_type": "video",
                                "width": size[0], "height": size[1],
                                "r_frame_rate": f"{FPS}/1", "nb_read_frames": str(FRAMES)}],
            "Unexpected media properties")
    duration = float(info["format"]["duration"])
    require(math.isfinite(duration) and abs(duration - SECONDS) < .05, "Unexpected duration")


def pixels(path, size=None, count=FRAMES):
    args = [*local_input(path)]
    if size:
        x, y = position(size)
        args += ["-vf", f"crop={SIZE[0]}:{SIZE[1]}:{x}:{y},format=rgb24"]
    else:
        args += ["-vf", "format=rgb24"]
    out = ff([*args, "-map", "0:v:0", "-frames:v", count+1, "-an",
              "-f", "rawvideo", "-pix_fmt", "rgb24", "-threads", "1", "-"])
    require(len(out) == SIZE[0]*SIZE[1]*3*count, "Unexpected decoded pixel count")
    return out


def fidelity(source_pixels, cropped, *, exact):
    """Every frame, entire pack rectangle. Local tiles detect localized changes."""
    stride = SIZE[0]*3
    frame_len = stride*SIZE[1]
    require(len(source_pixels) == frame_len and len(cropped) == FRAMES*frame_len,
            "Bad pixel buffer")
    if exact:
        require(cropped == source_pixels*FRAMES, "Lossless source pixel mismatch")
        return {"frames": FRAMES, "exact_rgb": True, "max_frame_mae": 0, "max_tile_mae": 0}
    # Absolute RGB difference, aggregated in 24x24 tiles over each frame.
    worst_frame = worst_tile = 0.0
    tile_pixels = TILE*TILE*3
    rows = [(x*3+y*stride, (x+TILE)*3+y*stride)
            for y in range(SIZE[1]) for x in range(0, SIZE[0], TILE)]
    nx = SIZE[0]//TILE
    for start in range(0,len(cropped),frame_len):
        frame = cropped[start:start+frame_len]
        totals = [0]*(nx*(SIZE[1]//TILE))
        for i,(a,b) in enumerate(rows):
            y, x = divmod(i,nx)
            totals[(y//TILE)*nx+x] += sum(abs(u-v) for u,v in zip(source_pixels[a:b],frame[a:b]))
        worst_frame = max(worst_frame, sum(totals)/frame_len)
        worst_tile = max(worst_tile, max(totals)/tile_pixels)
        require(worst_frame <= MAX_FRAME_MAE and worst_tile <= MAX_TILE_MAE,
                "Compressed preview fidelity outside provisional tolerance")
    return {"frames": FRAMES, "exact_rgb": False, "max_frame_mae": round(worst_frame, 6),
            "max_tile_mae": round(worst_tile, 6)}


def file_info(path):
    return {"file":path.name, "sha256":sha(bounded_file(path, MAX_MEDIA))}


def build_manifest(directory, source):
    original = source.read_bytes()
    ref = pixels(source, count=1)
    variants = []
    for ratio, size in FORMATS.items():
        bg, master, preview = (directory/name for name in names(ratio))
        bg_info, master_info, preview_info = map(file_info, (bg, master, preview))
        probe(bg,size,"ffv1")
        probe(master,size,"ffv1")
        probe(preview,size,"h264")
        master_qa = fidelity(ref,pixels(master,size),exact=True)
        preview_qa = fidelity(ref,pixels(preview,size),exact=False)
        variants.append({"ratio":ratio, "size":list(size), "product_xy":list(position(size)),
                         "background":bg_info,"master":master_info,"preview":preview_info,
                         "master_qa":master_qa,"preview_qa":preview_qa,
                         "approval":review_state(preview_info["sha256"],{},[]),
                         "analytics":metrics(None)})
    return {"schema":"pcie.product_lock.v1","environment":"LOCAL_SYNTHETIC_DEV",
            "source":{"file":"source.png","sha256":sha(original),"size":list(SIZE),
                      "type":"generated_synthetic_fixture"},
            "background_provider":"local_ffmpeg","provider_cost_cents":0,
            "publication_enabled":False,"approval":"HOLD","variants":variants}


def verify(directory):
    require(directory.is_dir() and not directory.is_symlink(), "Expected private bundle directory")
    expected = {"source.png","manifest.json",*(name for r in FORMATS for name in names(r))}
    require({p.name for p in directory.iterdir()} == expected, "Unexpected bundle files")
    source = directory/"source.png"
    raw = bounded_file(source, 1024*1024)
    # Rebuild trusted fixture independently: mutual rewriting of source and manifest is not enough.
    # This same-toolchain check is not a cryptographic signature or cross-host reproducibility proof.
    with tempfile.TemporaryDirectory(prefix="pcie-lock-fixture-") as td:
        expected_source = Path(td)/"source.png"
        fixture(expected_source)
        require(raw == expected_source.read_bytes(), "Source is not the original synthetic fixture")
    stored = json.loads(bounded_file(directory/"manifest.json", 128*1024),
                        object_pairs_hook=unique_object)
    computed = build_manifest(directory,source)
    require(json_bytes(stored) == json_bytes(computed), "Manifest or media mismatch")
    return computed


def render(directory):
    directory.mkdir(mode=0o700,parents=False,exist_ok=False)
    try:
        source = directory/"source.png"
        fixture(source)
        original = sha(source.read_bytes())
        for ratio,size in FORMATS.items():
            bg, master, preview = (directory/name for name in names(ratio))
            background(bg,size)
            composite(source,bg,master,preview,size)
        require(sha(source.read_bytes()) == original, "Original changed")
        manifest = build_manifest(directory,source)
        (directory/"manifest.json").write_bytes(json_bytes(manifest))
        return manifest
    except BaseException:
        shutil.rmtree(directory)
        raise


def review_packet(directory):
    # Human inspection request only, bound to exact artifact versions. No ACL or sign-off.
    result = verify(directory)
    return {"status":"HOLD","publication_enabled":False,
            "source_sha256":result["source"]["sha256"],
            "required_roles":["creative_owner","brand_regulatory","merchant"],
            "required_checks":["source_rights","sku_claims","channel_authorization","technical_qa",
                               "visual_label_identity_all_frames","packaging_variant","background_claims"],
            "previews":[{"ratio":r["ratio"],"sha256":r["preview"]["sha256"]} for r in result["variants"]],
            "note":"Review this exact version; authenticated decisions and release are not implemented."}



def evaluate_review(packet, record):
    """Exact-version review simulation only. Local records are NOT authenticated."""
    require(type(record) is dict and set(record)=={"packet_sha256","variants"},
            "Invalid local review record")
    require(record["packet_sha256"]==sha(json_bytes(packet)), "Stale review packet")
    rows=record["variants"]
    require(type(rows) is list and len(rows)==len(packet["previews"]), "Missing variant reviews")
    expected={r["ratio"]:r["sha256"] for r in packet["previews"]}
    seen=set()
    outcomes=[]
    for row in rows:
        require(type(row) is dict and set(row)=={"ratio","sha256","evidence","decisions","visual_checks"},
                "Invalid review row")
        ratio=row["ratio"]
        require(type(ratio) is str and ratio in expected and ratio not in seen and
                row["sha256"]==expected[ratio], "Stale or duplicate video review")
        seen.add(ratio)
        checks=row["visual_checks"]
        visual_ok=(type(checks) is dict and set(checks)=={
            "visual_label_identity_all_frames","packaging_variant","background_claims"} and
            all(v is True for v in checks.values()))
        outcome=review_state(row["sha256"],row["evidence"],row["decisions"]) if visual_ok else "HOLD"
        outcomes.append({"ratio":ratio,"sha256":row["sha256"],"simulated_review":outcome})
    return {"approval":"HOLD","publication_enabled":False,"authenticated":False,
            "review_packet_sha256":record["packet_sha256"],"variants":outcomes,
            "note":"Local simulation only; an authenticated reviewer must approve before release."}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    actions=parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--synthetic-demo",action="store_true")
    actions.add_argument("--verify",action="store_true")
    actions.add_argument("--review-packet",action="store_true")
    actions.add_argument("--evaluate-review",type=Path,help="Local synthetic review record only")
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    try:
        if args.evaluate_review:
            packet=review_packet(args.output)
            record=json.loads(bounded_file(args.evaluate_review,128*1024),object_pairs_hook=unique_object)
            value=evaluate_review(packet,record)
        else:
            value=render(args.output) if args.synthetic_demo else review_packet(args.output) if args.review_packet else verify(args.output)
        print(json_bytes(value).decode(),end="")
    finally:
        JOBS.close()


if __name__=="__main__":
    main()
