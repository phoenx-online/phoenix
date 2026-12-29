# PCIE Motion V0.3 — local synthetic development

This increment is stacked on draft #55 (487c705bf8e10518c107c1a7725b9437ab7c7faf). It reuses the local FFmpeg and existing PCIE review/metrics policy, not a new external provider, application, HTTP service or production renderer. Public repository: synthetic examples only. No client names, footage, real products, prices, claims, creator data, credentials or approval documents.

## Reproduction

Use a trusted isolated operator-owned Linux DEV checkout; Python 3.12, FFmpeg/FFprobe with libx264 and drawtext, DejaVu Sans/Serif regular and bold system fonts. No dependency downloads or automatic installation. No source media arguments.

    python3 motion_engine.py --list
    python3 motion_engine.py --synthetic-demo --template demo-texture --palette botanical --font serif --seconds 3 --output /tmp/pcie-motion-demo
    python3 motion_engine.py --verify /tmp/pcie-motion-demo
    python3 -m unittest discover -s tests -v
    python3 tests/smoke_http.py

The trusted repository catalog provides 30 original concept templates (six categories, five layouts), three color palettes, two fonts, and 2/3/4 second durations. Each invocation produces three silent 24fps H.264 internal MP4s (720x1280, 720x720, 1280x720) plus a manifest. Concept copy and layout settings live in the versioned catalog; changing it requires new render and QA (not a runtime upload or real brand ingestion interface). The sample graphic is generic geometry, never a replacement for actual product photography. The renderer treats copy as literal text in private temporary files, not FFmpeg expressions. Motion is an entrance slide/fade, not a full timeline editor.

Graph: selected built-in template/settings -> deterministic allowlist -> exclusive private run directory -> sequential bounded local FFmpeg renders -> FFprobe plus digest manifest -> independent read-only re-probe -> mandatory HOLD -> terminal. Existing publication and role/rights design remain untouched. Fixed input, no URL, no source upload, no AI inference, no paid calls, no auto-retry or overwrite. On failure remove incomplete batch; rerun into a new output path. This offline operator tool is not a sandbox for hostile code/media. Per-run sequential limits are not host-wide capacity limits. Remove operator-owned outputs after review.

Verification protects against accidental/uncoordinated corruption, not an adversary changing both bytes and manifest. SHA is not an authenticated rights record or signature. Technical verification does not establish visual quality, rights, factual claims or publication authorization. All outputs remain HOLD. No durable transactions or tenant data access (N/A for this synthetic CLI).

## Local acceptance (2026-12-30 PHT)

- Reconstructed exact parent sources, 20/20 Git blob identities matched. Isolated executor only, not the designated DEV server.
- 42 tests PASS (33 parent plus 9 motion tests), parent HTTP smoke PASS. Motion tests cover catalog completeness, 540 graph combinations, invalid selection/catalog, concurrent same-destination refusal, injected failure cleanup, unchanged existing bundle, manifest cost/status/analytics/path/digest tampering, actual three-format output, and changed rendered video frame during motion.
- Batch of all 30 templates rendered and each of 90 MP4s independently re-probed and digest-verified, all silent, HOLD, zero provider spend. Two-second previews sampled rotating palettes and fonts; 540 tested graph settings are not 540 rendered videos. All 90 files are synthetic examples, not actual adverts.
- Playwright package present but Chrome/Chromium runtime unavailable in local executor; no browser renderer or unsandboxed browser fallback shipped. FFmpeg is the available deterministic renderer. Browser timeline, raw media editing, local ASR, real product assets/claim authorizations, creator usage rights, tenant authentication, hostile media isolation, gateway/webhooks, Server 2 runtime/CI/benchmark, staging, rollout, restore and rollback: NOT_RUN or not implemented. No prod changes.

The next executable increment should reuse the finalized catalog/scene validation contract for operator-selected approved assets, only after private media quarantine, scoped consent, product evidence, review, and Server 2 isolation pass. Build browser editing only after a pinned sandboxed browser is available; then add transcription/cut-list human review and non-destructive timeline rendering. No production enablement as part of this draft.
