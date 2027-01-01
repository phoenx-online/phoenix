# Finish Mode — local reviewed video pilot

Development only, stacked on V0.8. Existing two-second synthetic Product-Lock and
voice gates remain unchanged. Freeze voice experimentation: use Taglish Pro,
six CFM timesteps, existing pinned QnVoice runtime and reference, existing cache,
sentence-level mastering. Owner PH-003 preference: 80/100 for both profiles;
preferred six timesteps. PH-003 six: 2.56 s audio, 129.559 s inference, RTF 50.609,
2.8G reported peak, zero service swap. Four: 118.111 s, RTF 46.137, same score;
cache hit for six: 9.939 s operator wall time. PH-001: 1.44 s, 84.402 s,
RTF 58.613, 2.7 GiB reported, zero swap, 80/100. These are operator evidence,
not new measurements, and different sentences cannot establish a speedup.

## Server 2 procedure

Review source/runtime security, NOTICE, LICENSE and reference voice authorization;
do not assume a model license covers separate voice/personality rights. The
runtime manifest binds build and model bytes; underlying system libraries still
require operator review. Use the existing patched local runtime. Keep all private
footage, plans, cache, output and approvals outside Git. No network service,
paid APIs, original soundtrack, uploader, or production deployment.

1. Download only footage authorized for this new edit through the existing Drive
   account, not a public mirror. Use product-only/B-roll sections, not mismatched
   lip-synced testimonials; review source audio rights separately. Store originals
   in an owner-only directory; never alter them. Verify duration and visual
   content with ffprobe and playback. The filename shall be simple and local.
2. Prepare private spec JSON with four to eight sentences, each mapped to an
   actual source filename and verified start time, e.g.:

```json
{
  "title": "Product preview",
  "cta": "View product details",
  "scenes": [
    {"caption":"First reviewed sentence.","source":"source-01.mov","start_ms":0},
    {"caption":"Second reviewed sentence.","source":"source-01.mov","start_ms":5000},
    {"caption":"Third reviewed sentence.","source":"source-01.mov","start_ms":10000},
    {"caption":"Fourth reviewed sentence.","source":"source-01.mov","start_ms":15000}
  ]
}
```

These are placeholders, not a viable 15-second script. Use enough words to
target 15–30 seconds and ensure footage covers the actual sentence durations.
Optional private dictionary: a JSON object of verified brand spelling to spoken
form. Review captions and normalized speech independently; captions stay original.
No automatic claims or pronunciation approvals.

From prototypes/ai-studio-local:

```bash
umask 077
ROOT="$HOME/phoenix-voice-dev"
python3 finish_video.py plan --assets "$ROOT/finish-assets" \
  --spec "$ROOT/finish-spec.json" --dictionary "$ROOT/finish-dictionary.json" \
  > "$ROOT/finish-plan.json"
cat "$ROOT/finish-plan.json"
sha256sum "$ROOT/finish-plan.json" "$ROOT/runtime-v08.json"
```

After explicit source rights, narration, runtime and pronunciation review, use
the actual reviewed digests (not newly computed after review) below:

```bash
python3 finish_video.py run \
  --assets "$ROOT/finish-assets" \
  --build "$ROOT/llama.cpp-omni/build-amd-a8/bin" \
  --model "$ROOT/models/qnvoice-filipino" \
  --cache "$ROOT/voice08-cache" \
  --plan "$ROOT/finish-plan.json" \
  --reviewed-plan-sha256 REVIEWED_PLAN_DIGEST \
  --reviewed-runtime-sha256 REVIEWED_RUNTIME_DIGEST \
  --out "$ROOT/finish-preview-001" \
  --approval APPROVE_DEVELOPMENT_ONLY
```

Run on Server 2 only; a single sequential cache-backed voice call per sentence
under existing systemd/bwrap resource controls. Render local-only with capped
FFmpeg threads and bounded subprocesses. Each preview uses a fitted original
source rectangle, unchanged after scale/pad, no generative video, crop, speed
change, overlay or transition inside that region. Scene hard cuts and
progress graphics outside the source rectangle. Original sound is muted.
A still original photo is also supported if separately approved. Never expose
the cache over unauthenticated HTTP. Use owner-only output and local transfer.

Outputs: mastered joined narration.wav, captions.srt, sentence-level timeline.json
with cache and source hashes, three 24fps MP4 review exports plus FFV1 masters
and matching protected-region evidence by scene. Duration based on actual
sample count, with a 250 ms pause and frame rounding. V0.9.1: if the base timeline is below
15 seconds, extend only the closing scene with continuous original source
footage and zero-valued PCM silence to exactly 16 seconds. Timelines already
15–30 seconds are unchanged; above 30 seconds is rejected. Preflight all cuts
against the shorter available video/container duration when both are known;
verify decoded frame count during rendering. If a source segment is too short, revise plan and reuse identical
approved voice sentences through cache. Never force-fit by stretching speech or
looping a video. For a failed job use a fresh output directory after review.

Inspect actual narration for missing words, brand stress, cadence and emotion.
Inspect each MP4 for readable labels, non-misleading cuts, captions/CTA,
aspect fit and synchronization. Decoded-region match proves no additional
alteration of the scaled reference during lossless compositing, not that
original resolution, label legibility or lossy MP4 fidelity is guaranteed.
Manual review is required; manifest remains HOLD and publication disabled.

## V0.9.1 recovery of a cached short timeline

For an already approved plan, keep the exact plan and runtime digests. Use
the same command with `--cache-only` and a fresh output directory. This flag
retains the original voice runtime checks, locks, cache key and asset hash
verification; it aborts on a missing or invalid take before any inference.
It does not change the voice version, parameters, dictionary or cache identity.
A 359-frame base at 24 FPS becomes 384 frames (16 seconds): 25 additional
frames and 50,000 mono 48 kHz zero-valued samples at the tail. All underlying
speech samples, subtitle endpoints, source offsets and source file bytes stay
unchanged. A closing cut with insufficient source frames fails with the
available/required/missing frame counts; do not loop, stretch or silently
change offsets. The timeline JSON records the adjustment and cache-only flag
and retains publication HOLD. The original clip still requires human review
of the extended closing cut; metadata alone does not demonstrate visual suitability.

## Test scope

Synthetic test pattern and diagnostic PCM only; no customer media, no model
inference. Integration test reproduces a 359-frame base from five synthetic PCM takes,
extends to exactly 384 frames, checks speech bytes and tail silence, renders
three formats at reduced test resolutions, and validates protected regions,
source/plan tamper and path rejection. Additional tests cover exact minimum,
in-range and maximum durations, insufficient closing footage, shorter video
stream duration, and cache-only missing/mismatched take rejection. Real Server 2 video/voice pilot, full
resolution performance, voice quality, product fidelity and creator rights
are not verified by these tests.
