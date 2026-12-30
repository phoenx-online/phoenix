# PCIE V0.5 — voiceover localization and retiming (synthetic DEV)

Owner feedback: V0.4's English-oriented local speech was robotic. This increment separates script, provider, voice assets and timeline timing. It is **not** a live Grok API integration or voice-quality acceptance test. It never transmits text, retrieves credentials, spends money, uploads footage or publishes. No visual lip-sync is attempted; only the existing synthetic generic demo fixture is permitted.

## Local flow

1. Use Python 3.12 and existing V0.4 FFmpeg/FFprobe, fonts and dependency requirements. Run in a private, isolated DEV workspace. Create/retain the V0.4 fixture (`python3 timeline_engine.py --prepare --fixture /tmp/pcie-v04`).
2. Select fixed generic demonstration script: `taglish` (conversational), `tagalog` (clear Filipino), `ugc` (energetic Taglish), or `english`.
3. Create a Grok request recipe; it **does not call the API**:

       python3 voiceover_engine.py grok-request --preset taglish --voice ara

   The recipe lists two independent request bodies, voice, `auto` language (English explicitly `en`), MP3 settings and a dated pricing estimate. It does not contain a key. Grok's official documentation lists 20 languages; Tagalog is not listed and additional language accuracy varies. See https://docs.grok.com/developers/model-capabilities/audio/text-to-speech and https://docs.grok.com/developers/models/text-to-speech (checked 2026-12-31 PHT). An authorized operator may test these two generic lines through the approved Grok console after provider access and spending are confirmed; never disclose credentials in chat or paste them into source. Estimated cost at USD 15 per million input characters excludes taxes, minimum credits, retries and any other charges. No spend is asserted for imported files.
4. Obtain one local audio-only WAV (PCM) or MP3 per line, from the same approved voice. Listen for pronunciation, non-robotic prosody, exact words, absence of music and natural ending. No real person cloning without appropriate authorization. For an authorized recording from another provider, choose the corresponding declared provider. The importer does not authenticate attribution or validate words. `local_qa_tone` is technical testing only and must never be represented as narration.
5. Prepare exact source/audio/duration review:

       python3 voiceover_engine.py prepare --fixture /tmp/pcie-v04 --work /tmp/voice-plan --preset taglish --provider grok --audio /private/line1.mp3 /private/line2.mp3

   Read `plan.json`, `review.txt`, listen to original two audio clips and inspect source. The generated plan snapshots both audio files, bounds each to 15 seconds and 8 MB, validates a single audio stream, and binds audio bytes, source digest, old plan and exact new plan. Original source audio is muted in the new preview. Scenes hold the last synthetic frame rather than speed up speech. Captions derive from the fixed script across each entire audio asset; word-level timing and pronunciation verification are not implemented. Speech is padded 250ms at the beginning/end, aligned to 24fps, with no pitch/rate change.
6. Acknowledge the exact reviewed SHA, render and verify. Replace the sample token with the reviewed plan digest. This is a local technical acknowledgement, not authenticated human approval.

       python3 voiceover_engine.py render --fixture /tmp/pcie-v04 --work /tmp/voice-plan --output /tmp/voice-render --reviewed-plan-sha256 ACTUAL_REVIEWED_SHA
       python3 voiceover_engine.py verify --fixture /tmp/pcie-v04 --work /tmp/voice-plan --output /tmp/voice-render

   All videos are HOLD, internal-only. Outputs: 720x1280, 720x720, 1280x720 H.264/AAC; subtitle SRT and hash-bound manifest. The filter targets -16 LUFS, but exact loudness or content quality is not certified. Input/output directories must be separate and work/output must be new. Use trusted operator-owned paths with no concurrent changes; this is not a hardened media sandbox. An authenticated approval, a full compliance/rights gate, production tracking, actual cost reconciliation, pronunciation dictionaries, UI and real footage lip-sync are later work.

## QA evidence

- Original V0.4 fixture stays unchanged; exact draft #58 parent ec0c3ff8a172bb213cf20ec41e25ebac8431930a. 28 existing local files matched Git blob identities.
- 59 prior regression tests PASS; 9 new voiceover unit tests PASS. Three real FFmpeg renders using 4.2s and 5.1s diagnostic tones (not narration) PASS independent media/subtitle/digest verification. Original preview 6s; new output 12.375s. Visual sample checked. No diagnostic-tone file is a customer-facing voice sample.
- No Grok synthesis, real narration, model accuracy testing, live provider integration, actual cost, actual Server 2 execution, deployment, CI or production quality gate has been verified. No production changes. Human approval remains HOLD.

### Authorized private Sound comparison (separate from Grok)

After explicit owner approval, one fictional private Filipino voice was created for three comparison scripts, not a clone of a real person. Three 30-second Sound takes were each requested as repetitions of the two lines; the first pass was trimmed at measured quiet intervals and imported into the local renderer. All nine previews (three language/style selections × three formats) passed the local media/subtitle/source/digest verifier. Vertical durations: Taglish 14.375s, Tagalog 14.125s, UGC 13.125s. Integrated loudness respectively -17.2, -15.6, -16.8 LUFS; measured true peak -1.3 dBTP for all three. These are measurements, not a production loudness certification. No human listening or exact-word/accents check was possible in this environment, therefore voice quality **HOLD / owner listening review required**. No Grok synthesis or automatic fallback was executed. Voice ID, voice assets, provider receipts, and continuation files are private and are not committed. These are separate synthetic DEV previews only; no account charge claims for separately generated Sound assets.
