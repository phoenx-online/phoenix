# V0.11.1 adaptive commercial composition — development only

Stacked on #66 at 5260f16cd01e09879e2200801e4fedc17237d9b2.
Original narration plan, five cache keys, exact WAV/SRT, runtime, 384 frames,
source audio muted, lossless Product-Lock and publication HOLD remain.
No voice regeneration, investment, paid services, hardware, deployment, upload
or merge. Original baseline source remains mandatory even with new visuals.

## Design
One or two independently reviewed shots per sentence; frame budget
87/72/60/72/93. Deterministic greedy ranking prefers product prominence,
label readability, acceptable captions and fewer visual discontinuities.
Hook starts with prominent product, contextual second hook and real texture
may have no bottle; product/CTA require product visible and label requires
readable label throughout. Texture must be recorded video. End CTA uses an
approved product still; stills may be reused with explicit rights and byte
review. No unreviewed video interval reuse. Failed coverage is a refusal,
not an automatic fallback to unrelated footage. Greedy selection is not an
optimal global solver; change reviewed windows if it cannot find coverage.
Original stills are contain-fitted, never regenerated, cropped or retouched.
Only margin graphics change, with frame-exact hard cuts and brief margin
accents, never crossfade over a protected source. CTA uses approved plan
text + existing KAYAMO brand treatment, not an unverified logo.
Per-shot reference hashes plus full sentence protected-region proof and
final frame count checks. Existing template and V0.11 compatibility remain.

Higher resolution localized contrast flags supplement the old full-width
heuristic (2 Hz, 288x512, local 48x16 bands). These are NOT OCR or semantic
caption detection, may miss tiny or low-contrast text, and flag scenery,
labels or patterns. A human must screen every full window, including any
caption text, rights and claims. No caption erasure or concealment.
Still images separately reviewed and digest-pinned; no external network in
the engine. Drive metadata audit is not visual/rights approval. No private
assets or Drive URLs committed.

## Server 2
Run only in a new, pinned checkout under craniumtek-lab-01. Run both
test suites with PYTHONDONTWRITEBYTECODE=1. Use the previously verified V0.10
baseline, original approved plan and runtime. Download the exact original
300 mL product PNG from authorized Drive using your existing authorized
session. Verify the file SHA-256 against the provider checksum, inspect full
resolution for correct product, label, captions and source rights, then
place the unmodified PNG in the owner-only assets folder. Do not use another
SKU, generated image, screenshot or edited file. No public sharing needed.

Make these commands in the same interactive shell:
```bash
set -e
set -o pipefail
test "$(hostname -s)" = "craniumtek-lab-01"
export PYTHONDONTWRITEBYTECODE=1
umask 077
ROOT="$HOME/phoenix-voice-dev"
APP="$ROOT/phoenix-finish-v0111-dev/prototypes/ai-studio-local"
cd "$APP"
BASE="$ROOT/KAYAMO-VIDEO-001-v010-20270101-202946"
PLAN="$ROOT/KAYAMO-VIDEO-001-plan.json"
PS=3824ed7b90f82a529256c45785519d77fce878dc20ff2c60275b88ed8b362850
RS=582143f1a81eb0c7cd5b029bb553f9f4cef34708c2ecd9efae359eadfd062ddd
ASSETS="$ROOT/finish-assets"
SRC=copy_17B20B22-032C-4B3E-90FE-F89E4E69801B.mov
PHOTO="THERASEN HYDRATING LOTION 300ml.png"
REVIEW=$(mktemp -d "$ROOT/KAYAMO-V0111-review-XXXXXXXX")
printf '%s  %s\n' \
  5475c2454ccfcc84a3cc9948889b7b8bf52f3cbdd9db30a8ee1b83d85c16e4e8 "$BASE/narration.wav" \
  59e764cabbea1a94a78bb5655e4356e8cd16bd805b106a10eaad407f32b0ac19 "$BASE/captions.srt" | sha256sum -c -
python3 -m json.tool "$BASE/timeline.json"
BS=$(sha256sum "$BASE/timeline.json" | cut -d' ' -f1)
python3 finish_adaptive.py analyze --assets "$ASSETS" --plan "$PLAN" \
  --reviewed-plan-sha256 "$PS" > "$REVIEW/analysis.json"
AH=$(sha256sum "$REVIEW/analysis.json" | cut -d' ' -f1)
sha256sum "$ASSETS/$PHOTO" "$REVIEW/analysis.json"
xdg-open "$ASSETS/$PHOTO"
xdg-open "$ASSETS/$SRC"
```

Review exact full video in normal playback. Suggested starting points only:
hook presenter around 0–4s, bottle reveal around 6–8s, texture 11–23s,
closing bottle around 36–38s; verify frame boundaries and baked captions.
Photo can support multiple roles (hook, product, label, CTA), but only if
actually eligible. Product rating 0 absent, 1 visible, 2 prominent, 3 hero;
label 0 absent/unreadable, 1 partial, 2 readable, 3 clearly readable.
For still use start 0, end 5000 to authorize up to a five-second hold.
Use separate entries per role. A caption conflict or unconfirmed source
rights means skip the window. No tags are preapproved by this guide.

```bash
python3 - "$REVIEW" "$AH" "$ASSETS" "$PHOTO" "$SRC" <<'PY'
import sys
from pathlib import Path
from filipino_voice import canonical
from finish_video import source_hash
r,ah,assets,photo,src=Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]),sys.argv[4],sys.argv[5]
tty=open('/dev/tty')
def ask(s):
    print(s,end='',flush=True);return tty.readline().strip()
digest=source_hash(assets,photo)
print('Photo SHA256:',digest)
if ask('Paste independently verified Drive SHA256: ')!=digest:
    raise SystemExit('Photo mismatch')
if ask('Original photo, correct SKU and rights reviewed? Type REVIEWED: ')!='REVIEWED':
    raise SystemExit('No rights review')
stills=[dict(source=photo,sha256=digest,rights_reviewed=True,
             provenance='Owner-reviewed original KAYAMO Drive product PNG')]
windows=[]
while len(windows)<100:
    role=ask('Role hook/product/texture/label/cta or done: ')
    if role=='done':break
    if role not in ('hook','product','texture','label','cta'):continue
    kind=ask('Source video or still: ')
    if kind not in ('video','still'):continue
    start=int(ask('Start ms: '));end=int(ask('End ms: '))
    product=int(ask('Product 0-3: '));label=int(ask('Label 0-3: '))
    embedded=ask('Embedded caption clear/present-reviewed (otherwise skip): ')
    if embedded not in ('clear','present-reviewed'):continue
    if ask('Viewed full window and checked compatibility? Type REVIEWED: ')!='REVIEWED':continue
    windows.append(dict(source=photo if kind=='still' else src,start_ms=start,end_ms=end,
        roles=[role],product=product,label=label,embedded_caption=embedded,reviewed=True))
if not windows:raise SystemExit('No reviewed windows')
with (r/'tags.json').open('xb') as out:
    out.write(canonical(dict(schema='pcie.adaptive.tags.v1',analysis_sha256=ah,stills=stills,windows=windows)))
PY
TH=$(sha256sum "$REVIEW/tags.json" | cut -d' ' -f1)
COMMON=(--assets "$ASSETS" --plan "$PLAN" --reviewed-plan-sha256 "$PS"
  --baseline "$BASE/timeline.json" --reviewed-baseline-sha256 "$BS"
  --reviewed-runtime-sha256 "$RS" --analysis "$REVIEW/analysis.json"
  --reviewed-analysis-sha256 "$AH" --tags "$REVIEW/tags.json" --reviewed-tags-sha256 "$TH")
python3 finish_adaptive.py propose "${COMMON[@]}" > "$REVIEW/proposal.json"
python3 -m json.tool "$REVIEW/proposal.json"
sha256sum "$REVIEW/proposal.json"
```

Review each selected full-duration shot against source playback, including
still placements, caption timing, rights and CTA. If unsuitable, stop, correct
tags in a new private directory and review again. Do not automatically approve.
When approved, manually retain the proposal digest, independently review
local runtime/system libraries and use:
```bash
read -r -p 'Paste human-reviewed proposal SHA256: ' PH
printf '%s  %s\n' "$PH" "$REVIEW/proposal.json" | sha256sum -c -
read -r -p 'Type APPROVE_DEVELOPMENT_ONLY after security and footage review: ' APPROVAL
test "$APPROVAL" = APPROVE_DEVELOPMENT_ONLY || exit 1
OUT="$ROOT/KAYAMO-VIDEO-001-v0111-$(date +%Y%m%d-%H%M%S)"
python3 -u finish_adaptive.py run "${COMMON[@]}" \
  --proposal "$REVIEW/proposal.json" --reviewed-proposal-sha256 "$PH" \
  --build "$ROOT/llama.cpp-omni/build-amd-a8/bin" \
  --model "$ROOT/models/qnvoice-filipino" --cache "$ROOT/voice08-cache" \
  --out "$OUT" --approval "$APPROVAL" --formats vertical square landscape
cmp "$BASE/narration.wav" "$OUT/narration.wav"
cmp "$BASE/captions.srt" "$OUT/captions.srt"
python3 -m json.tool "$OUT/timeline.json"
xdg-open "$OUT/vertical.mp4"
```

Inspect three formats and evidence: all 384 frames, five cache hits,
identical audio/SRT, original label, safe margins, caption legibility,
commercial appeal. Publication HOLD; no production deployment.
