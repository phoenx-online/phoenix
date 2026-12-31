# PHOENIX V0.8 Natural Taglish Edition — DEV operator pilot

**HOLD; no production deployment, no paid credits, no purchases, no publication.**
Stacked on draft #61 (0aaef1d6ce781e78b11942d3110ab04456f3dca0). No Product-Lock or existing editor code is modified. The old 2-second remux bridge rejects narration longer than the visual and checks all decoded pixels; do not bypass it. Longer commercial scenes need a separately reviewed Product-Lock timing extension.

## Evidence and gap audit

Owner-provided PH-001 Server 2 baseline: 1.44 s valid mono 48 kHz PCM WAV, 84.402 s model inference, RTF 58.613, systemd-reported peak memory 2.7G, zero swap, owner score 80/100 (six ratings of 4/5). This is one short phrase, not a general Filipino/Taglish benchmark. Whole service was 87.768 s; V0.8 measures end-to-end wall time, not the same interval as the runtime RTF. Original peak -21.37 dBFS, listening copy +18 dB and peak -3.37 dBFS. No raw recording, owner identity, host path or private brand dictionary is committed.

V0.7's fixed-case advisory normalization preserved captions but did not make a reviewed spoken plan. It had no actual sandbox enforcement in the adapter, no cache, no mastering, and no native listening record. Its strict profile layout also does not accommodate the observed dynamically linked runtime. V0.8 is a separate operator CLI; V0.7 tests and import paths remain available. V0.7 optional TagLID remains advisory, uninstalled and unvalidated; no new package dependencies.

## What V0.8 implements

- Original display caption preserved; deterministic spelling and exact word/phrase boundary pronunciation suggestions form a separate spoken plan. Operator inspects and approves its exact canonical SHA before inference. Optional JSON pronunciation dictionary lives outside the public repository. Proposed phonetics must be reviewed by a native speaker and brand owner; do not alter claims, labels or product facts.
- Three **candidate presets**, not three voice identities: baseline and Taglish-pro use the same pinned synthetic reference and publisher parameters; fast-experiment changes only CFM timesteps to 4. No unauthorized voice replication. Test the same script and seed before comparing; no claim of speed or quality improvement yet.
- A single isolated CPU worker invocation uses the previously successful systemd user transient service / Bubblewrap command, with CPU affinity 2,3; CPU quota 200%; 6 GiB memory; zero swap; 300 or 600 s runtime limit. No automatic retry, cloud fallback or installation. Lock prevents one cache's concurrent requests, not multiple unrelated operators/cache roots.
- Exact observed executable SHA and publisher weight/reference/license digests, plus hashes of runtime directory entries and model metadata. Review and record manifest digest externally. Host system libraries, tools, compiler provenance, kernel, source security and dependency/SBOM review remain necessary; inspecting hashes is not a security certification. Protect the reviewed directories against concurrent writes; pre/post hash checks cannot prevent TOCTOU. Bubblewrap mounts /usr read-only and only the runtime, model and output directories; no production data. A trusted host and user account are prerequisites.
- Caching keyed on exact reviewed runtime and text plan, preset/settings, timeout, version, mastering recipe. Raw/mastered/log hashes verified on reuse. Cache never transfers human approval. Private cache only; failure dirs retained for diagnosis, clean up manually. Do not share cache roots across tenants.
- Audio mastering preserves raw WAV, caps gain at +18 dB targeting peak -3 dBFS, rejects clipped/silent input. This is not integrated LUFS mastering; quality, pronunciation and transcript remain human-reviewed.
- Review command records six integer scores against exact mastered SHA; 90/100 candidate threshold; all outputs remain HOLD and publication disabled. Identity is operator declared, not authenticated; review output is local JSON, no approval of ad claims.

## Provenance and safety review

Pinned runtime: https://github.com/tc-mb/llama.cpp-omni/tree/e0eca9d8f57ac8f5a5ad6191a8007b93436c1e71/tools/omni/voxcpm2 ; observed local Linux compatibility patch 2871f6aed4141cb78848950f608b66921d48b4c9d131f69bfd68439da046a09b. The patch guards unavailable F_NOCACHE and defaults to ordinary cached Linux reads. Upstream source and full library chain have not been independently security audited. Inspect local source diff, build flags, linked libraries and package inventory before approving the exact runtime manifest. Do not execute unknown binaries, relax isolation or use production hosts.

QnVoice pinned model: https://huggingface.co/CholoAsis/qnvoice-filipino-voxcpm2-gguf/tree/87f3d9dffcea97c195755a171da6802bc841ecfc ; Apache 2.0 weights; bundled synthetic reference separately permits commercial synthesis conditional on app/public documentation attribution. Retain LICENSE, NOTICE, README and revision; publisher notes systematic Taglish and listener evaluation pending. Credit: Asis, O. P. (2026), *Offline Filipino Speech on iOS with Quantized VoxCPM2*, https://doi.org/10.5281/zenodo.24022272. Verify terms and upstream runtime licensing before redistribution. No model assets distributed here.

## Server 2 procedure (operator, after review)

Use an authorized development checkout of this draft branch, not Server 1. Verify clean checkout, inspect code, and review the local runtime source and patch. Do not use sudo. All output outside checkout.

    cd prototypes/ai-studio-local
    python3 -m unittest discover -s tests -p 'test_filipino_voice*.py' -v
    ROOT="$HOME/phoenix-voice-dev"
    BUILD="$ROOT/llama.cpp-omni/build-amd-a8/bin"
    MODEL="$ROOT/models/qnvoice-filipino"
    umask 077
    python3 filipino_voice_v08.py inspect --build "$BUILD" --model "$MODEL" > "$ROOT/runtime-v08.json"
    python3 filipino_voice_v08.py plan --case PH-003 > "$ROOT/PH-003-plan.json"
    cat "$ROOT/PH-003-plan.json"
    sha256sum "$ROOT/runtime-v08.json" "$ROOT/PH-003-plan.json"

Compare runtime inventory with independently approved build evidence; review the full text plan including pronunciation. Copy each exact approved SHA into the variables (do not calculate and automatically approve). The following is a single attempt; do not retry automatically. Set REVIEWED_RUNTIME and REVIEWED_PLAN from actual reviewed results:

    python3 filipino_voice_v08.py run --build "$BUILD" --model "$MODEL" --cache "$ROOT/voice08-cache" --plan "$ROOT/PH-003-plan.json" --reviewed-runtime-sha256 "$REVIEWED_RUNTIME" --reviewed-plan-sha256 "$REVIEWED_PLAN" --profile taglish-pro --timeout 600

Inspect take manifest, listen to raw and mastered files, compare actual pronunciation and naturalness. Record reviewer ratings with the exact output SHA; example syntax (replace variables with reviewed results, and use actual ratings, not example numbers):

    python3 filipino_voice_v08.py review --take "$TAKE" --audio-sha256 "$REVIEWED_AUDIO" --ratings 4 4 4 4 4 4 --reviewer operator

For controlled speed testing use the same plan and reviewed digest with fast-experiment; compare actual output times, supervisor memory and swap log, and separate blind listening ratings. No commercial integration until a native panel meets agreed criteria, all claims and rights approved, no visual fidelity regression, and security review complete.

## Tests and limitations

24 focused Python tests passed in development workspace: 15 V0.7 regressions and 9 V0.8 tests (including FFmpeg mastering of diagnostic waveform). No new actual QnVoice inference or Server 2 execution from this workspace; no real Product-Lock remux run in this change. Existing bridge remains unchanged. No full repository regression or CI status claimed. Cache/readback and run command construction tested, not the actual systemd/Bubblewrap V0.8 worker. No authenticated reviewer UI, persistence service, runtime context/thread tuning, alternative voice reference, TagLID installation, real media, or deployment yet.
