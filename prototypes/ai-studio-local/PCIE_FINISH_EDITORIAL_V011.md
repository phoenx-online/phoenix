# V0.11 Intelligent Editorial and Commercial Video Engine

Development-only, stacked on #65 (1b9547c35d9b5bb00147a9d6647150581ad880e8).
#63 introduced approved sentence narration and original-source compositing,
#64 adaptive closing duration and cache-only recovery, #65 motion graphics.
All remain draft. No voice changes, new model, purchases, cloud calls, source
alteration, merge, production deployment or publishing.

## Design and comparison

Operator-uploaded 16-second vertical lossless masters: V0.9.1
5dfcd0fe68682178859b99239d3eadc26b24cc0d3dccf490ec81baf0ad8a2916
and V0.10
ef233f9c3866acdf6f09384ed0dd886c1661f894b6deda0bd4a448f132b54e96.
Prior sampled comparison: V0.10 typography and framing improved, but scenery
opening, competing baked captions, small product presentation and low CTA
remain. Both decoded PCM hashes matched. V0.9.1 owner score 80/100; no new
V0.10 owner score assumed. This revision targets those observed issues.

* 2 Hz grayscale sampling over authorized plan sources, up to 120s per source.
  Mean luma, horizontal edge energy, adjacent frame absolute difference and
  caption-like contrast bands are local deterministic heuristics, **not**
  semantic segmentation, OCR, product recognition or calibrated confidence.
  Cuts can be missed or falsely flagged, particularly with camera motion.
* Owner tags complete windows after viewing original footage, rating product
  and label visibility 0–3, marking relevant narration roles and embedded
  captions. Only human-reviewed windows can be candidates. Captions remain
  unchanged on the source; prioritize clear windows, never erase original
  graphics. "present-reviewed" is an explicit exception for an acceptable
  baked caption, not approval to conceal or rewrite it.
* Match five existing narration slots in order: hook, product, texture,
  label, CTA. Favor product-visible hook, readable label, role fit, caption
  clarity, fewer detected cuts and edge energy. Greedy deterministic ranking
  avoids source interval reuse; if no viable combination is found, fail with
  an actionable role/duration diagnostic. Add more reviewed intervals or
  retain prior edit; no auto-fallback to unreviewed footage.
* New portrait style places intact footage higher with a compact brand/caption
  area and final CTA within conservative inset. Square/landscape reuse V0.10
  side-by-side layout. No graphics overlap fitted source; no crop, dynamic
  zoom, color manipulation or lip-sync. Inset is a local heuristic, not an
  official platform-safe-zone certification; check actual mobile player UI.
* Separate proposal binds original plan, baseline timeline, analysis, tags,
  exact proposed footage plan, and runtime. Only source/offset fields may
  change and only previously approved source identities are allowed. Owner
  approves a new exact proposal hash, not the old plan hash alone. Run
  requires five original cached takes, identical times, joined WAV and SRT
  hashes before compositing. Source and runtime checks still execute.
* Lossless protected-region hashes and decoded frame count gates remain.
  Publication HOLD and original attribution retained. Verify creator rights,
  model/reference authorization, local runtime/system libraries, mobile
  caption/CTA placement, claims and actual label legibility independently.

## Operator procedure (Server 2)

Use a new pinned checkout and all regression tests; use existing assets,
cache, runtime and reviewed original plan. Set variables in the same terminal:

```bash
export PYTHONDONTWRITEBYTECODE=1
umask 077
ROOT="$HOME/phoenix-voice-dev"
APP="$ROOT/phoenix-finish-v011-dev/prototypes/ai-studio-local"
BASE="$ROOT/KAYAMO-VIDEO-001-v010-20270101-202946"
PLAN="$ROOT/KAYAMO-VIDEO-001-plan.json"
PS=3824ed7b90f82a529256c45785519d77fce878dc20ff2c60275b88ed8b362850
RS=582143f1a81eb0c7cd5b029bb553f9f4cef34708c2ecd9efae359eadfd062ddd
ASSETS="$ROOT/finish-assets"
REVIEW=$(mktemp -d "$ROOT/KAYAMO-VIDEO-001-editorial-XXXXXXXX")
cd "$APP"
```

Run only on craniumtek-lab-01. Inspect and verify the old manifest, actual
narration/SRT, reviewed source and runtime. Confirm the old manifest bytes
match canonical JSON, read its timeline, then retain the baseline digest:
```bash
sha256sum "$BASE/timeline.json" "$BASE/narration.wav" "$BASE/captions.srt"
python3 -m json.tool "$BASE/timeline.json"
printf '%s  %s\n' \
  5475c2454ccfcc84a3cc9948889b7b8bf52f3cbdd9db30a8ee1b83d85c16e4e8 "$BASE/narration.wav" \
  59e764cabbea1a94a78bb5655e4356e8cd16bd805b106a10eaad407f32b0ac19 "$BASE/captions.srt" | sha256sum -c -
BS=$(sha256sum "$BASE/timeline.json" | cut -d' ' -f1)
python3 finish_editorial.py analyze --assets "$ASSETS" --plan "$PLAN" \
  --reviewed-plan-sha256 "$PS" > "$REVIEW/analysis.json"
sha256sum "$REVIEW/analysis.json"
AH=$(sha256sum "$REVIEW/analysis.json" | cut -d' ' -f1)
```

Review original source at normal playback, and use a one-second contact sheet
for navigation. One source is approved for this pilot:
```bash
SRC=copy_17B20B22-032C-4B3E-90FE-F89E4E69801B.mov
ffmpeg -hide_banner -loglevel error -nostdin -n -threads 2 \
  -i "$ASSETS/$SRC" -an -vf 'fps=1,scale=144:256,tile=5x8' \
  -frames:v 1 -update 1 "$REVIEW/contact.jpg"
xdg-open "$REVIEW/contact.jpg"
xdg-open "$ASSETS/$SRC"
```

Read analysis.json alongside the original. Review 1–100 windows in the clip.
Each window must truly correspond to the role throughout its full duration;
do not label scenery or unrelated products as product. Product rating:
0 absent, 1 visible, 2 prominent, 3 clear hero. Label rating: 0 absent/unreadable,
1 partly visible, 2 readable, 3 clearly readable. Hook requires >=2 product,
label slot >=2 label, all slots >=1 product. Roles: hook, product, texture,
label, cta. Any baked caption must be visually checked for conflict with
approved narration; reject conflicting windows instead of tagging them.
Only mark present-reviewed where compatible. The CTA cut must cover its
full 93 frames (3.875s). Other slot durations: 3.625, 3, 2.5, 3 seconds.
Use multiple reasonable alternatives; nonoverlap is enforced.

Create private canonical tags JSON using interactive verified input (one role
per entry; repeat a window for another role if genuinely applicable).
```bash
python3 - "$REVIEW" "$AH" "$SRC" <<'PY'
import sys
from pathlib import Path
from filipino_voice import canonical
review, ah, src = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
tty=open("/dev/tty")
def ask(prompt):
    print(prompt,end="",flush=True)
    return tty.readline().rstrip("\n")
windows=[]
while True:
    role=ask("Reviewed role (hook/product/texture/label/cta; done): ").strip()
    if role=="done": break
    if role not in ("hook","product","texture","label","cta"):
        print("Invalid role"); continue
    start=int(ask("Reviewed start milliseconds: "))
    end=int(ask("Reviewed end milliseconds: "))
    product=int(ask("Product visibility 0-3: "))
    label=int(ask("Label visibility 0-3: "))
    embedded=ask("Embedded caption (clear/present-reviewed; otherwise skip): ").strip()
    if embedded not in ("clear","present-reviewed"): continue
    if ask("Viewed entire window? Type REVIEWED: ")!="REVIEWED": continue
    windows.append(dict(source=src,start_ms=start,end_ms=end,roles=[role],
        product=product,label=label,embedded_caption=embedded,reviewed=True))
    if len(windows)==100: break
if not windows: raise SystemExit("No approved windows")
with (review/"tags.json").open("xb") as stream:
    stream.write(canonical(dict(schema="pcie.editorial.tags.v1",analysis_sha256=ah,windows=windows)))
PY
TH=$(sha256sum "$REVIEW/tags.json" | cut -d' ' -f1)
python3 finish_editorial.py propose --assets "$ASSETS" --plan "$PLAN" \
  --reviewed-plan-sha256 "$PS" --baseline "$BASE/timeline.json" \
  --reviewed-baseline-sha256 "$BS" --reviewed-runtime-sha256 "$RS" \
  --analysis "$REVIEW/analysis.json" --reviewed-analysis-sha256 "$AH" \
  --tags "$REVIEW/tags.json" --reviewed-tags-sha256 "$TH" \
  > "$REVIEW/proposal.json"
python3 -m json.tool "$REVIEW/proposal.json"
sha256sum "$REVIEW/proposal.json"
```

Review the exact proposal and each selected time interval in original footage,
including full label and embedded caption checks. Do not regenerate the plan
after review. Record its exact SHA-256 as PH manually. If it has unsuitable
cuts, review new windows and start a new private review directory.

```bash
read -r -p 'Paste human-reviewed proposal SHA256: ' PH
printf '%s  %s\n' "$PH" "$REVIEW/proposal.json" | sha256sum -c -
read -r -p 'After security/footage review type APPROVE_DEVELOPMENT_ONLY: ' APPROVAL
test "$APPROVAL" = APPROVE_DEVELOPMENT_ONLY || exit 1
OUT="$ROOT/KAYAMO-VIDEO-001-v011-$(date +%Y%m%d-%H%M%S)"
python3 -u finish_editorial.py run --assets "$ASSETS" --plan "$PLAN" \
  --reviewed-plan-sha256 "$PS" --baseline "$BASE/timeline.json" \
  --reviewed-baseline-sha256 "$BS" --reviewed-runtime-sha256 "$RS" \
  --proposal "$REVIEW/proposal.json" --reviewed-proposal-sha256 "$PH" \
  --build "$ROOT/llama.cpp-omni/build-amd-a8/bin" \
  --model "$ROOT/models/qnvoice-filipino" --cache "$ROOT/voice08-cache" \
  --out "$OUT" --approval "$APPROVAL" --formats vertical square landscape
cmp "$BASE/narration.wav" "$OUT/narration.wav"
cmp "$BASE/captions.srt" "$OUT/captions.srt"
python3 -m json.tool "$OUT/timeline.json"
xdg-open "$OUT/vertical.mp4"
```

Inspect all three MP4 variants, source fidelity, CTA, safe zones, retained
caption readability and real audio sync. No upload. Store the private review
and proposal with output evidence. Publication HOLD.
