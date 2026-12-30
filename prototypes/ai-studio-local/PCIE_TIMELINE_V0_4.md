# PCIE timeline V0.4 — synthetic DEV acceptance

Stacked on draft #57, exact parent 080ad68415bb8a576c70391481a41ad5ba339392. This is a local operator prototype integrated with the existing motion catalog and PCIE HOLD/metrics policy. It is not the deployed editor, browser timeline, authenticated approval or a real media ingestion service. The repository is public; no client data, footage, identities, rights proofs, model weights, credentials or actual revenue records are committed.

## Repeatable two-step demonstration

Use the trusted isolated local DEV checkout with Python 3.12, FFmpeg/FFprobe including flite, drawtext, libx264, AAC, silencedetect, loudnorm, and DejaVu Sans/Serif regular/bold fonts. Do not install dependencies or activate a shared service automatically. Use a new private working directory and a separate new output folder.

    python3 timeline_engine.py --prepare --fixture /tmp/pcie-raw-001

Inspect the generated source.mp4, fixture.json, plan.json and review.txt. The three English/Taglish synthetic takes are generated offline from known text. They are *not* ASR. The repeated line receives a recommendation to retain the later exact duplicate only. The proposed retained ranges include conservative pads, align to three-frame increments, and require both cut boundaries inside measured quiet intervals. This is not semantic editing, de-noising for arbitrary acoustics, reliable retake detection, or a claim that silence proves irrelevant content. Review first; the tool does not authenticate reviewers or independently clear product claims/rights.

After review, use the exact plan SHA-256 printed by prepare (substitute the actual digest, do not trust a regenerated token without rereview):

    python3 timeline_engine.py --render --fixture /tmp/pcie-raw-001 --output /tmp/pcie-edit-001 --reviewed-plan-sha256 ACTUAL_REVIEWED_SHA256
    python3 timeline_engine.py --verify --fixture /tmp/pcie-raw-001 --output /tmp/pcie-edit-001

Three 24fps H.264/AAC mono previews: 720x1280, 720x720, 1280x720. The existing motion catalog adds a two-second internal intro. Original picture fits with padding (no automatic face or product crop); subtitles are burned in and exported as SRT with remapped timecodes. The audio high-pass and one-pass loudnorm target -16 LUFS are applied; this is not a loudness certification. Measured vertical sample integrated loudness -14.02 LUFS, true peak -1.49 dBTP; duration/stream/signal checks passed, target precision has not passed a production loudness gate. Output manifest includes exact source, plan, catalog-bound review, subtitle and media digests, zero external provider spend, HOLD, unverified metrics, publication disabled. Source is rehashed at completion. The verification command independently re-probes the bytes and rebuilds the cut plan using local source and measured silence.

No arbitrary media arguments or URL, network upload, automatic publication, external charges, overwrite or automatic retry. Exclusive output directory guards same destination; failed execution removes incomplete newly created bundle. Explicit rerun to a new directory. The generated files are trusted local fixtures; digest checks detect accidental or uncoordinated changes, not rewrites of *all* source/metadata, malicious local code, or hostile media. Local path and resource restrictions are not an OS sandbox, host-wide concurrency limit, authenticated rights service or signed evidence. Only use a quiescent trusted operator-owned fixture directory. No database/ledger side effects; tenant/transaction tests N/A for the synthetic CLI only. Remove generated fixture and preview directories under DEV retention policy.

## Optional Faster-Whisper candidate adapter — actual inference NOT_RUN

timeline_asr.py is an advisory, separate fixture-only path. It checks a flat, regular-file-only local model snapshot (including tokenizer and vocabulary; max 2 GiB total), approved model digest and exact installed package version, sets offline flags and local_files_only, CPU int8 two threads, and validates bounded monotonic segment times and text. It never changes the timeline plan, imports actual creator footage, automatically accepts the recognized text, or calls a cloud provider. Recognition language is automatically detected; Taglish accuracy and timing are unverified. Offline flags/acknowledgement are defense in depth, not an independently verified egress block.

On an independently verified, network-denied, isolated DEV worker with an approved installed/pinned Faster-Whisper version and pre-provisioned authoritative model snapshot only:

    python3 timeline_asr.py --inspect-model --model-dir /approved/absolute/model
    timeout 180s python3 timeline_asr.py --transcribe-fixture --fixture /tmp/pcie-raw-001 --model-dir /approved/absolute/model --model-sha256 APPROVED_MODEL_MANIFEST_SHA256 --package-version APPROVED_INSTALLED_VERSION --confirm-network-denied-worker

The approved model hash must come from separately verified provisioning, not automatic trust in current disk contents. The wrapper must enforce the external deadline and network-denied OS boundary on DEV. An absent package, missing model/tokenizer, digest mismatch, absent acknowledgement or invalid recognition result must fail; no download or cloud fallback. Review recognition against the fixture before future cut-list integration. Backend implementation reference: https://github.com/SYSTRAN/faster-whisper (WhisperModel; local file model, CPU/int8, transcribe). No package installation, model transfer, or inference executed in this increment.

## Graph and verification evidence (2026-12-31 PHT)

Trusted fixture -> known take annotations + measured silence -> deterministic plan proposal -> local exact-digest review checkpoint -> bounded sequential renderer, source unchanged -> independent probe/hash/SRT checks -> HOLD. Optional ASR candidate -> validated advisory output -> human review (no plan write). Canonical actor authority, cost reservations, creator rights, real-claims current clearance, merchant confirmation, signed scope, durable job state and content-ID attribution remain upstream production requirements; no provider/model may own these decisions.

- Exact parent snapshot: 23 local prototype source/test/doc files matched Git blob identities. Isolated executor only, not own Server 2.
- 59/59 automated tests PASS (42 parent plus 17 timeline/ASR tests); parent HTTP smoke PASS. Tests include actual full fixture, three-format render/probe, audible signal, unchanged source, remapped subtitles, silence boundary checks, non-identical-sentence preservation, changed plan even with new digest, absent/wrong acknowledgement, source/manifest/SRT/digest tampering, unsafe nested/symlink fixture, injected failure cleanup, concurrent same-destination refusal, pinned mock ASR constructor, wrong model/package/egress and invalid segment denial. No actual provider inference.
- Actual example: 12.000s synthetic raw, three spoken takes; one repeated line omitted; four measured quiet ranges, two retained cuts totaling 4.000s plus 2.000s intro, 6.000s per exported H.264/AAC MP4. All three re-probed, source digest unchanged, SRT 2 cues exact; audio signal nonzero. Sampled title and retained frames in each aspect ratio; improved vertical subtitle proximity. Not a real advertisement or full playback/client QA.
- New source only; no upload or runtime endpoint, no CI/production/DNS/ledger changes. Actual ASR, real data security/consent/compliance, production-quality loudness accuracy, interactive timeline, actual Server 2/CI/staging, workload isolation, backup/rollback and production are NOT_RUN or not implemented. No merge/deploy authority.

## Next milestone
Server 2 access and capacity/isolation preflight; provision a version-pinned local ASR package and model in an approved egress-denied worker. Benchmark real Taglish only after authorized inputs, private quarantine, rights/evidence, scoped reviewers and retention controls are verified. Compare timestamped recognition manually; allow operator-approved transcript correction and versioned editable timeline/preview next. No KAYAMO production media until gates pass.
