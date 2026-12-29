"""PCIE v0.1: synthetic-only, local vertical creative batch; no network or publishing."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from editing_plan import PLAN_VERSION, build_local_preview_job
from server import JOBS, render_video, validate_project
from studio_jobs import RenderCoordinator

RECIPES = {
    "product_intro": [("hero", 2, "Product introduction"), ("detail", 2, "Check the actual label")],
    "educational_faq": [("reveal", 2, "What should you check?"), ("detail", 3, "Read the verified label"), ("closing", 2, "Review the details")],
    "live_teaser": [("reveal", 2, "Live preview concept"), ("closing", 2, "Schedule requires confirmation")],
}
ROLES = {"creative_owner", "brand_regulatory", "merchant"}
REQUIRED = ("source_rights", "sku_claims", "channel_authorization", "technical_qa")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def review_state(video_sha: str, evidence: dict, decisions: list[dict]) -> str:
    """Pure policy simulation, not authenticated approval or permission to publish."""
    if type(video_sha) is not str or len(video_sha) != 64 or any(c not in "0123456789abcdef" for c in video_sha):
        return "HOLD"
    if type(evidence) is not dict or set(evidence) != set(REQUIRED):
        return "HOLD"
    for item in evidence.values():
        if type(item) is not dict or item.get("status") != "VERIFIED" or item.get("sha256") != video_sha or not isinstance(item.get("ref"), str) or not item["ref"].strip():
            return "HOLD"
    if type(decisions) is not list or len(decisions) != len(ROLES):
        return "HOLD"
    roles = set()
    actors = set()
    for item in decisions:
        if type(item) is not dict:
            return "HOLD"
        role, actor = item.get("role"), item.get("actor")
        if type(role) is not str or role not in ROLES or role in roles:
            return "HOLD"
        if type(actor) is not str or not actor.strip() or actor.strip().casefold() in actors:
            return "HOLD"
        if item.get("decision") != "APPROVE" or item.get("sha256") != video_sha:
            return "HOLD"
        roles.add(role)
        actors.add(actor.strip().casefold())
    return "SIMULATED_REVIEW_COMPLETE"


def metrics(snapshot: dict | None) -> dict:
    """Read-only single-window arithmetic; source authentication remains upstream."""
    fields = ("views", "clicks", "fulfilled_orders", "net_sales_minor", "ad_spend_minor")
    missing = {"status": "NOT_VERIFIED", **dict.fromkeys(fields), "ctr": None, "roas": None}
    if type(snapshot) is not dict or snapshot.get("source_status") != "VERIFIED":
        return missing
    if any(type(snapshot.get(k)) is not str or not snapshot[k].strip()
           for k in ("content_id", "source_ref", "window")) or snapshot.get("currency") != "PHP":
        return missing
    if any(type(snapshot.get(k)) is not int or snapshot[k] < 0 for k in fields):
        return missing
    v, c, o, sales, spend = (snapshot[k] for k in fields)
    if c > v:
        return missing
    return {"status": "SOURCE_REPORTED_VERIFIED", **{k: snapshot[k] for k in fields},
            "currency": "PHP", "content_id": snapshot["content_id"],
            "source_ref": snapshot["source_ref"], "window": snapshot["window"],
            "ctr": c / v if v else None, "roas": sales / spend if spend else None}


def run_demo(destination: Path) -> dict:
    """One command creates 3 synthetic previews; no client inputs accepted.
    
    Exclusive run directory prevents clobber and concurrent reuse. Failure removes
    the entire incomplete batch. A new run is explicit, not an automatic retry.
    """
    destination.mkdir(mode=0o700, parents=False, exist_ok=False)
    worker = None
    try:
        with tempfile.TemporaryDirectory(prefix="pcie-fixture-") as tmp:
            image = Path(tmp) / "fixture.png"
            subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
                            "-f", "lavfi", "-i", "color=c=white:s=240x400",
                            "-frames:v", "1", "-threads", "1", str(image)], check=True, timeout=20)
            raw = image.read_bytes()
        data_url = "data:image/png;base64," + base64.b64encode(raw).decode("ascii")
        worker = RenderCoordinator(render_video, validate_project)
        manifest = {"schema": "pcie.preview.v1", "environment": "LOCAL_SYNTHETIC_DEV",
                    "source_sha256": digest(raw), "provider": "local_ffmpeg",
                    "max_cost_cents": 0, "publication_enabled": False, "variants": []}
        for name, recipe in RECIPES.items():
            plan = {"schema_version": PLAN_VERSION, "scenes": [
                {"style": style, "seconds": seconds, "caption": caption}
                for style, seconds, caption in recipe]}
            payload = build_local_preview_job(plan, image_data_url=data_url,
                                              rights_confirmed=True,
                                              idempotency_key="pcie-demo-" + name)
            job = worker.submit(payload)
            deadline = time.monotonic() + 450
            while job["state"] in ("QUEUED", "RUNNING") and time.monotonic() < deadline:
                time.sleep(0.05)
                job = worker.status(job["id"])
            if job["state"] != "DONE":
                raise RuntimeError("Preview failed or timed out")
            video = worker.result(job["id"])
            if not video:
                raise RuntimeError("Preview unavailable")
            target = destination / (name + ".mp4")
            target.write_bytes(video)
            probe = json.loads(subprocess.check_output([
                "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                "stream=codec_name,width,height:format=duration", "-of", "json", str(target)
            ], timeout=15))
            stream = probe["streams"][0]
            duration = sum(s[1] for s in recipe)
            if stream != {"codec_name": "h264", "width": 720, "height": 1280} or abs(float(probe["format"]["duration"]) - duration) > 0.2:
                raise RuntimeError("Output verification failed")
            sha = digest(video)
            manifest["variants"].append({"content_id": "DEMO-" + name, "format": name,
                "file": target.name, "sha256": sha, "duration_seconds": duration,
                "plan": plan, "renderer_job_id": job["id"], "production_status": "TEST_PREVIEW",
                "technical_probe": "PASS", "approval": review_state(sha, {}, []),
                "actual_provider_cost_cents": job["actual_cost_cents"], "analytics": metrics(None)})
        (destination / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        return manifest
    except BaseException:
        shutil.rmtree(destination)
        raise
    finally:
        if worker:
            worker.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthetic-demo", action="store_true", required=True)
    parser.add_argument("--output", type=Path, required=True, help="New private directory")
    args = parser.parse_args()
    try:
        print(json.dumps(run_demo(args.output), indent=2))
    finally:
        JOBS.close()
