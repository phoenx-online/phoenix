"""Optional offline Faster-Whisper review adapter for the generated PCIE fixture only.

It never modifies the timeline plan or grants approval. Actual inference requires a
verified, network-denied DEV worker and a pre-provisioned, pinned model and package.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
from contextlib import contextmanager

from server import JOBS
from timeline_engine import SOURCE_MS, digest, json_bytes, load_review, require, file_digest

MAX_MODEL_BYTES = 2 * 1024 * 1024 * 1024
REQUIRED_FILES = {"config.json", "model.bin", "tokenizer.json", "preprocessor_config.json"}
ALLOWED_FILES = REQUIRED_FILES | {"vocabulary.json", "vocabulary.txt"}


def pinned_model(directory):
    """Flat trusted model snapshot, never a repo/model ID or network URL."""
    require(directory.is_absolute() and directory.is_dir() and not directory.is_symlink(),
            "Supply an absolute pre-provisioned model directory")
    entries = {p.name:p for p in directory.iterdir()}
    require(REQUIRED_FILES <= set(entries) <= ALLOWED_FILES
            and bool({"vocabulary.json","vocabulary.txt"} & set(entries)),
            "Expected flat complete local model snapshot including tokenizer")
    files={}
    total=0
    for name,path in sorted(entries.items()):
        require(path.is_file() and not path.is_symlink(),"Model snapshot contains unsafe file")
        size=path.stat().st_size
        total += size
        require(0<size and total<=MAX_MODEL_BYTES,"Model snapshot exceeds DEV bound")
        sha=hashlib.sha256()
        with path.open("rb") as handle:
            for block in iter(lambda:handle.read(1024*1024),b""):
                sha.update(block)
        files[name]={"bytes":size,"sha256":sha.hexdigest()}
    return {"files":files,"model_manifest_sha256":digest(json_bytes(files))}


def normalize_segments(segments):
    """Fail closed; candidate transcript only, no contact data or claims clearance."""
    rows=[]
    for segment in segments:
        require(len(rows)<30, "Too many candidate segments")
        require(type(segment.text) is str, "Missing ASR text")
        text=segment.text.strip()
        require(0<len(text)<=160 and not any(ord(c)<32 or ord(c)==127 for c in text),
                "Invalid candidate text")
        start,end=segment.start,segment.end
        require(type(start) in (int,float) and type(end) in (int,float)
                and math.isfinite(start) and math.isfinite(end),"Invalid ASR timestamp")
        start,end=round(start*1000),round(end*1000)
        require(0<=start<end<=SOURCE_MS and (not rows or start>=rows[-1]["end_ms"]),
                "Unordered or out-of-bounds ASR timestamps")
        rows.append({"start_ms":start,"end_ms":end,"text":text})
    require(bool(rows),"ASR returned no segments; manual review required")
    return rows


@contextmanager
def offline_flags():
    flags={"HF_HUB_OFFLINE":"1","TRANSFORMERS_OFFLINE":"1"}
    prior={key:os.environ.get(key) for key in flags}
    os.environ.update(flags)
    try:
        yield
    finally:
        for key,value in prior.items():
            if value is None:
                os.environ.pop(key,None)
            else:
                os.environ[key]=value


def transcribe_fixture(fixture,model_dir,model_sha,package_version,egress_confirmed):
    require(egress_confirmed is True, "Operator must confirm independently verified network-denied worker")
    snapshot=pinned_model(model_dir)
    require(type(model_sha) is str and model_sha==snapshot["model_manifest_sha256"],
            "Exact approved local model manifest digest required")
    source,plan,_=load_review(fixture)
    require(type(package_version) is str and package_version and
            importlib.metadata.version("faster-whisper")==package_version,
            "Approved installed package version required")
    # Offline flags are defense in depth, not network isolation. Worker-level egress denial
    # and an external execution deadline are required. A tokenizer file is mandatory to avoid
    # the backend's missing-tokenizer fallback. No auto-download, no cloud fallback.
    with offline_flags():
        from faster_whisper import WhisperModel
        model=WhisperModel(str(model_dir),device="cpu",compute_type="int8",
                           cpu_threads=2,num_workers=1,local_files_only=True)
        segments,info=model.transcribe(str(source.resolve()),task="transcribe",
                                       language=None,beam_size=1,vad_filter=True)
        rows=normalize_segments(segments)
    require(file_digest(source)==plan["source_sha256"],"Source changed during inference")
    require(pinned_model(model_dir)==snapshot,"Model snapshot changed during inference")
    language=getattr(info,"language",None)
    require(type(language) is str and 1<=len(language)<=8 and language.isalpha(),
            "Invalid detected language")
    return {"schema":"pcie.asr_candidate.v1","mode":"LOCAL_SYNTHETIC_DEV",
            "source_sha256":plan["source_sha256"],"model_manifest_sha256":model_sha,
            "package_version":package_version,"detected_language":language,"segments":rows,
            "transcript_status":"UNVERIFIED_HUMAN_REVIEW_REQUIRED",
            "plan_modified":False,"publication_enabled":False,"provider_cost_cents":0}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    action=p.add_mutually_exclusive_group(required=True)
    action.add_argument("--inspect-model",action="store_true")
    action.add_argument("--transcribe-fixture",action="store_true")
    p.add_argument("--model-dir",type=Path,required=True)
    p.add_argument("--model-sha256")
    p.add_argument("--package-version")
    p.add_argument("--fixture",type=Path)
    p.add_argument("--confirm-network-denied-worker",action="store_true")
    args=p.parse_args()
    try:
        if args.inspect_model:
            result=pinned_model(args.model_dir)
        else:
            if not args.fixture:
                p.error("--fixture required")
            result=transcribe_fixture(args.fixture,args.model_dir,args.model_sha256,
                                       args.package_version,args.confirm_network_denied_worker)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    finally:
        JOBS.close()


if __name__=="__main__":
    main()
