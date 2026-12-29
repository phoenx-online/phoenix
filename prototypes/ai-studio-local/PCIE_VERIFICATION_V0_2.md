# PCIE V0.2 synthetic bundle acceptance — DEV only

Parent draft #54 at 14943bf7af06ac614f8031d0a0931dbed9efe5d7, with the stacked #45–#49 dependencies. Preserve current content contracts and Graph Engineering roles. This adds a read-only verifier and tests, not an approval service or an upload/runtime change.

## How to reproduce

Use Python 3.12, FFmpeg/FFprobe, and DejaVuSans on an isolated development executor. No network, third-party accounts, real client footage or API calls are needed.

    python3 -m unittest discover -s tests -v
    python3 tests/smoke_http.py
    python3 creative_engine.py --synthetic-demo --output /tmp/pcie-new-review
    python3 verify_preview.py /tmp/pcie-new-review

Use a new private output directory; verify only a quiescent operator-owned synthetic bundle. Remove the directory after review. The verifier does not authorize publication. It is not an authenticity signature, trust boundary for untrusted files, malware scanner, tenant/role checker, or source-image attestation. In particular, its digest comparison detects accidental or uncoordinated alteration, not an adversary who rewrites both media and manifest.

## Evidence (2026-12-30 PHT)

- Local executor, Python 3.12.16 and FFmpeg 7.1.6. Reconstructed 16 parent files; each matched its repository Git blob SHA. Not a complete Git checkout and not Server 2.
- Parent suite: 25/25 PASS, existing HTTP smoke PASS.
- Expanded local suite: 33/33 PASS, HTTP smoke PASS (success, failure cleanup, denied approval/cost/status, changed bytes, duplicate/missing variants, unsafe path, symlink, duplicate JSON key, actual FFprobe verification, same-destination concurrent CLI collision).
- Manual visual review: sampled each of three synthetic output variants. Captions and internal-preview watermark visible; no real product, host or branded ad evaluation.
- Separate process collision: one successful batch and one refused attempt on the same output path; three outputs retained and verified. This is not a host-wide throughput/resource cap.
- Read-only verification: all three silent H.264 720x1280 previews PASS; publication_enabled=false, approval=HOLD, provider spend=0. No external provider inference or charge.
- No database/ledger mutation; durable transaction rollback/tenant authorization N/A for this offline verifier only. Actual authenticated rights approval, cross-tenant denial, media quarantine, worker isolation, and production safety remain required for the product.
- Server 2 exact checkout, provider gateway, n8n, CI run at new head, security/tenant acceptance, real-client authorization, staging, rollback rehearsal, and production: NOT_RUN. Existing CI is not evidence of own-server acceptance.

## Release control

Keep this as a stacked draft. No merge, production deployment, changes to DNS, or paid API activation. Before real inputs, satisfy the parent security gates and demonstrate resource caps and authenticated permissions. The exact accepted release must be tested on the authorized DEV host before any further approval.
