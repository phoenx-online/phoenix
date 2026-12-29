# PHOENIX Creative Intelligence Engine — local DEV slice

## Audit and reuse

Extend, do not replace, the local AI Studio stack: PR #45 renderer, #46 bounded jobs, #47 validated OpenAI-compatible plan, #48 integration acceptance and #49 preview expiry fix. Base: c0c4717e1239eea4be2e58c273db2e19278807d9. All remain pending review; no parent merge or production authority is implied. #41 content governance, #42/#43 consented avatar, #44 editor, #29 brand onboarding, #35 roles, #27 spend controls and #14–16 commerce foundations are dependencies, not production-verified services.

The source repository is public. Never commit customer footage, private Drive references, claim documents, credentials, rights contracts, real ledger rows or commercial terms. Connected operational records were reviewed separately and left unchanged. Keep existing production IDs/trackers canonical; reconcile rather than create competing inventory or orders.

## Execute one command

From this directory on an isolated development machine with Python, FFmpeg, FFprobe and DejaVuSans:

    python3 creative_engine.py --synthetic-demo --output /tmp/pcie-demo-001

Use a new output directory each time. Generates its own blank fixture (no source upload), then builds three distinct 720x1280 silent H.264 concept previews: intro, educational FAQ, LIVE teaser. The existing constrained scene plan and single-worker queue enforce the existing local-only zero-cost contract. A successful batch writes the three MP4s and manifest to a private new directory; explicitly delete that directory after review. No real claims, source footage, AI generation, music, publishing or cloud calls. The exported synthetic fixtures are not subject to the HTTP queue TTL; the operator deletes them. No new HTTP endpoint.

Manifest records source SHA, plan, format, stable demo content ID, renderer job ID, final SHA, duration, independently probed technical result, zero provider spend, HOLD and unavailable analytics. No overwrite; failed run removes incomplete output. Batch IDs are demo-local, not canonical production IDs. Preview result can never be represented as production-ready.

## Graph and approval

Input/ID -> recipe/AI plan suggestion -> deterministic allowlist -> trusted source/rights gate -> bounded local renderer -> FFprobe -> exact-version human reviewer gates -> HOLD or review complete -> authorized manual publisher (not implemented) -> authenticated evidence import (not implemented) -> deterministic analytics.

The pure review function is only a simulation of a fail-closed contract; does not authenticate actors or evidence. SKU/claim evidence, rights, channel eligibility and technical QA must be recorded against final digest. Three distinct roles and actors (creative owner, brand/regulatory, merchant) must approve the same exact cut. New output invalidates decisions. No API or CLI can clear publication. Signed, scoped, current authority records, trusted reviewer identity, server-side authorization, expiry/revocation and audit logs remain mandatory before real media ingestion. Write authority is deterministic, never granted to a model.

The metrics function illustrates one content/version measurement window. It distinguishes absent evidence from measured zero, uses integer PHP minor units and returns null for undefined CTR/ROAS. It does not verify external evidence, ingest orders, deduplicate snapshots across windows, calculate commissions or write a ledger. A caller-supplied verified label is NOT authentication. Future ingestion must use canonical source, event identity, exact post/version and separate paid/organic attribution, reconciled fulfilled/nonreturned orders and ad cost. Do not sum repeated cumulative snapshots.

## Next staged increments

1. Review parents; run exact commit tests on the dedicated DEV host after capacity, permissions and runner verification. Do not run public-PR untrusted code on a privileged self-hosted runner. Existing parent CI uses a hosted runner and must be reconciled with DEV runner policy separately.
2. Add protected Laravel staff-only tenant scope, private quarantined media storage, licensed source IDs, upload decoding limits/worker sandbox and signed/expiring rights records; retain original media and version hashes.
3. Implement authoritative product evidence registry and claim/visual review (including audio, disclosures and merchant offer/listing checks), immutable review decisions, durable job/approval transaction state, idempotent retry, audit/retention. Real media remains prohibited until these controls pass.
4. Integrate existing content trackers via scoped export/import and stable IDs; no automatic spreadsheet writes or source duplication. Then add authenticated commerce attribution import, deterministic KPI calculations and reviewer reporting. Measure approved outputs rather than raw variation count.
5. Evaluate OpenAI planning with validated JSON and separate human permission; no credits/subscriptions or third-party media transfers absent explicit approval. Video/voice sources and creator likeness require distinct licenses. Expand to real footage and more formats only after security and measured feasibility.
6. Server 2 isolated DEV acceptance, separate staging, exact immutable SHA+digest, smoke, restore and rollback, explicit owner release. No Server 1 changes.

## Local verification

    python3 -m unittest discover -s tests -v
    python3 tests/smoke_http.py

Tests use only synthetic media. Parent source files fetched by exact GitHub commit; local test executor is not the actual DEV server. No staging or production verification, full tenant-auth, signed consent, hostile-media isolation or real revenue validation claimed.
