# Finish Mode V0.10 — local motion graphics and editorial layouts

Development-only stacked on draft #64 (7186e77ca3ff2e8e6f505ce40b4bd27e27b055a7);
#63 introduced reviewed source-locked rendering, #64 added adaptive duration
and fail-closed cache recovery. No changes to voice code, cache identity,
runtime manifest, approved script, original media or source offsets.

## Built-in styles

* `kayamo-premium-skincare`: warm ivory, navy and gold editorial layout.
* `kayamo-clean-hygiene`: cool white and teal editorial layout.
* `legacy`: original V0.9.1 rendering, default for compatibility.

The new styles use local FFmpeg drawbox/drawtext with existing DejaVu Sans and
DejaVu Sans Bold. Title and CTA come from the approved plan; no new claims,
generated product artwork, soundtrack, uploads, downloads or paid service.
The portrait layout places footage above a sentence caption panel; square and
landscape use an intact source panel and separate copy column. Background
padding is template-colored. Source is resized to fit without cropping.
A margin accent highlights the source window, rather than tracking or
highlighting individual products. A 160 ms sentence-caption fade-in is
limited to the measured speech cue; at cue end the caption disappears. A
180 ms accent transition is restricted to the margin; source cuts stay hard,
not crossfaded. Discrete progress and a final-scene CTA remain outside the
protected rectangle. No word-level alignment, advanced scene detection,
color correction, or commercial publication integration.

## Safety and limits

Select one built-in template explicitly and require `--cache-only`.
The unchanged voice runtime verifies the exact approved plan/runtime/profile,
model and executable hashes, then reads existing verified cache entries only.
Any missing or invalid take fails; no inference. The reviewed digest remains
for the original plan, not a new script. The pinned development revision and
explicit operator approval bind the separate render template. Output is new
and private; previous output is not overwritten. Source duration preflight,
original hash rechecks and frame-for-frame decoded region proof remain in
place; new templates also count final decoded master and MP4 video frames.
The protected rectangle refers to the new fitted source, including padding;
its dimensions can differ from legacy. The lossless proof does not guarantee
MP4 compression/label legibility. Manual review of actual source footage,
captions, claims, rights, pronunciation, release and local system libraries
remains required. Publication stays HOLD.

## Server 2

Create a separate pinned development checkout. Run the existing
`test_filipino_voice*.py` and `test_finish*.py` suites with
`PYTHONDONTWRITEBYTECODE=1`. From prototypes/ai-studio-local, after independent
runtime/footage review, use the same approved plan, model, assets and digest
as V0.9.1, with a **new** output folder:

```bash
python3 -u finish_video.py run \
  --assets "$ROOT/finish-assets" \
  --build "$ROOT/llama.cpp-omni/build-amd-a8/bin" \
  --model "$ROOT/models/qnvoice-filipino" \
  --cache "$ROOT/voice08-cache" \
  --plan "$ROOT/finish-plan.json" \
  --reviewed-plan-sha256 REVIEWED_PLAN_DIGEST \
  --reviewed-runtime-sha256 REVIEWED_RUNTIME_DIGEST \
  --out "$ROOT/finish-motion-preview" \
  --approval APPROVE_DEVELOPMENT_ONLY --cache-only \
  --template kayamo-premium-skincare --formats vertical square landscape
```

Compare narration.wav and captions.srt hashes with the prior approved render,
as well as all take keys, source hashes, source start offsets, scene frames,
duration and plan/runtime digests. Review new MP4 visuals in all three sizes.
Synthetic fixture tests use diagnostic PCM and pattern footage only; no real
private media in Git. Actual Server 2 performance and visual quality require
an operator run. No merging, hardware acquisition or production deployment.
