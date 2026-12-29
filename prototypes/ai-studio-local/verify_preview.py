"""Read-only verifier for PCIE synthetic DEV exports; never grants publication."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import subprocess
from pathlib import Path

from creative_engine import RECIPES, metrics
from editing_plan import PLAN_VERSION
from studio_jobs import RenderCoordinator


class VerificationError(ValueError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise VerificationError(message)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate JSON key")
        result[key] = value
    return result


def bounded_file(path: Path, limit: int) -> bytes:
    # For operator-owned, quiescent synthetic bundles only, not untrusted uploads.
    require(not path.is_symlink() and path.is_file(), "Expected regular bundle file")
    require(0 < path.stat().st_size <= limit, "Bundle file size outside limit")
    with path.open("rb") as file:
        data = file.read(limit + 1)
    require(0 < len(data) <= limit, "Bundle file size outside limit")
    return data


def probe_video(path: Path, duration: int) -> None:
    try:
        raw = subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries",
            "stream=codec_type,codec_name,width,height:format=duration",
            "-of", "json", str(path.resolve()),
        ], timeout=15, stderr=subprocess.DEVNULL)
        data = json.loads(raw)
        value = float(data["format"]["duration"])
        require(data["streams"] == [{"codec_name": "h264", "codec_type": "video",
                                     "width": 720, "height": 1280}],
                "Expected a single silent 720x1280 H.264 video")
        require(math.isfinite(value) and abs(value - duration) <= .2,
                "Unexpected duration")
    except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError) as exc:
        raise VerificationError("Media probe failed") from exc


def verify_bundle(directory: Path) -> dict:
    require(directory.is_dir() and not directory.is_symlink(), "Expected bundle directory")
    expected_files = {"manifest.json", *(name + ".mp4" for name in RECIPES)}
    require({p.name for p in directory.iterdir()} == expected_files, "Unexpected bundle files")
    try:
        data = json.loads(bounded_file(directory / "manifest.json", 128 * 1024),
                          object_pairs_hook=unique_object)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise VerificationError("Invalid manifest") from exc
    expected_keys = {"schema", "environment", "source_sha256", "provider",
                     "max_cost_cents", "publication_enabled", "variants"}
    require(type(data) is dict and set(data) == expected_keys, "Manifest schema mismatch")
    require(data["schema"] == "pcie.preview.v1" and data["environment"] == "LOCAL_SYNTHETIC_DEV"
            and data["provider"] == "local_ffmpeg" and type(data["max_cost_cents"]) is int
            and data["max_cost_cents"] == 0 and data["publication_enabled"] is False,
            "Non-synthetic, paid or publishable manifest")
    require(isinstance(data["source_sha256"], str)
            and re.fullmatch("[0-9a-f]{64}", data["source_sha256"]) is not None,
            "Invalid source digest")
    variants = data["variants"]
    require(type(variants) is list and len(variants) == len(RECIPES), "Variant coverage mismatch")
    names = set()
    for row in variants:
        require(type(row) is dict and set(row) == {
            "content_id", "format", "file", "sha256", "duration_seconds", "plan",
            "renderer_job_id", "production_status", "technical_probe", "approval",
            "actual_provider_cost_cents", "analytics"}, "Variant schema mismatch")
        name = row["format"]
        require(type(name) is str and name in RECIPES and name not in names, "Unknown or duplicate variant")
        names.add(name)
        recipe = RECIPES[name]
        duration = sum(scene[1] for scene in recipe)
        plan = {"schema_version": PLAN_VERSION, "scenes": [
            {"style": style, "seconds": seconds, "caption": caption}
            for style, seconds, caption in recipe]}
        require(row["file"] == name + ".mp4" and row["content_id"] == "DEMO-" + name
                and type(row["duration_seconds"]) is int and row["duration_seconds"] == duration
                and row["plan"] == plan, "Variant identity or recipe mismatch")
        require(row["production_status"] == "TEST_PREVIEW" and row["technical_probe"] == "PASS"
                and row["approval"] == "HOLD" and type(row["actual_provider_cost_cents"]) is int
                and row["actual_provider_cost_cents"] == 0 and row["analytics"] == metrics(None),
                "Unsafe preview status or cost")
        require(isinstance(row["renderer_job_id"], str)
                and re.fullmatch("[0-9a-f-]{36}", row["renderer_job_id"]) is not None,
                "Invalid render job reference")
        path = directory / (name + ".mp4")
        require(row["sha256"] == hashlib.sha256(
            bounded_file(path, RenderCoordinator.MAX_RESULT_BYTES)).hexdigest(), "Output digest mismatch")
        probe_video(path, duration)
    return {"status": "PASS", "scope": "synthetic_bundle_integrity",
            "variants_verified": len(names), "approval": "HOLD",
            "publication_enabled": False, "provider_cost_cents": 0}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(verify_bundle(args.directory), sort_keys=True))
    except (VerificationError, OSError) as exc:
        parser.exit(1, f"Verification failed: {exc}\n")


if __name__ == "__main__":
    main()
