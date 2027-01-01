# NeuroGrid Media — Brand & Reel Production Rules

## Permanent Production Rules

- **Rendering Method:** Render every frame with **Python Pillow** at `1080x1920`, `30fps`, then encode to MP4 with `ffmpeg`. Never use `ffmpeg drawtext` for graphics.
- **Two Separate Scripts:**
  - **Voiceover Script (Devanagari Hindi):** Written exactly how a person speaks in full natural sentences (6 sentences only, 1 per scene, 10–14 words each). Every English word written in Devanagari sound (डीएम, कस्टमर, बिज़नेस, ऑटोमेशन, रिप्लाई, कमेंट, ऑप्शन, फॉलोवर्स). Numbers as spoken words (नब्बे, दस, नौ, दो). Never digits in voiceover script.
  - **Caption Script (Roman Hinglish):** ASCII letters, numbers, basic punctuation only. Enforce ASCII safety check before rendering. No Urdu, no Devanagari in captions.
- **Punctuation & Breath:** Maximum one comma per sentence, only where the speaker naturally pauses. No full stop in middle of a thought. One sentence = one breath = one scene line. Use `!` for hook/time up and `?` for question.
- **Single TTS Generation:** Always generate **ONE single TTS file** for the entire voiceover script using `edge-tts`, voice `hi-IN-MadhurNeural`, rate **`+15%`**, pitch **`+4Hz`**.
- **Silence Trimming & Padding:** Trim only silence longer than **`0.35s`** using `ffmpeg silenceremove`. Keep **`0.15s` silence padding at start** and **`0.20s` at end** so first and last words are never clipped. Target inter-sentence gaps: `0.25s–0.35s`.
- **Background Music Ducking:** Soft low-volume background music loop synthesized with `ffmpeg` (no downloads) at **`-28dB`** under voice, ducked with `ffmpeg sidechaincompress` (drops when voice speaks, rises slightly in gaps).
- **Word- & Sentence-Synced Timing:** Use `faster-whisper` with **`language="hi"`** explicitly ONLY for word timestamps of the final trimmed audio. Never use Whisper text for captions. Scene boundaries come directly from sentence start timestamps (not fixed equal time).
- **Captions:** Pill width auto-fits text with `40px` padding on both sides (text never touches/crosses border). Fixed font size, centered at **`80%` height**. Instant switch (no crossfade, never two captions visible together). 3–4 words at a time, active spoken word green (`#22C55E`), rest white.
- **Consistent Hinglish Spelling:** `aapka`, `nahi`, `hai`, `karo`, `chahiye`, `business`, `customer`.
- **Silence Verification Gate:** Run `ffmpeg silencedetect` on the final MP4 and report all gaps.
- **Git Workflow:** After every working step, commit and push to GitHub with a clear message.

---

## Visual Design System

- **Background:** Very dark navy (`#050B18`), faint square grid lines, small glowing drifting particles, soft blue radial glow in center.
- **Top Left:** Small rounded pill badge, thin blue border (`#3B82F6`), text `NeuroGrid Media` in monospace.
- **Top Right:** 6 progress dots + scene number (`01/06` .. `06/06`).
- **Full-Height Layout:** Content occupies `15%` to `88%` of frame height with no large empty area at bottom. First frame (`0.0s`) is clean with no half-slid or duplicated card.
- **Scene 1 — HOOK:** Big dark red card with orange border, first line orange, second line white + DM Inbox card below with crisp text status labels (`No Reply`, `9 Hrs Late`, `Missed`, `Pending` — no empty colored bars).
- **Scene 2 — CHALLENGE:** Green card (`10% SMART BRANDS`) vs red card (`90% SLOW BRANDS`) with yellow `VS` circle between them (no empty colored bars).
- **Scene 3 — QUESTION:** Plausible options `A`, `B`, `C` (common myths, no silly options) appearing one by one while spoken.
- **Scene 4 — COMMENT:** `"Apna answer comment mein karo"` with confused fake comments that never reveal the answer.
- **Scene 5 — HINT:** `"HINT: YAHIN TRAP HAI!"` with zoomed trap highlight and magnifier.
- **Scene 6 — TIME UP:** Countdown `3 2 1`, `TIME UP!` badge, options A/B/C shown again, ending `"Dekhte hain kitne log sahi nikalte hain!"`.

---

## Niche & Topic Tracking

- **Niche:** AI automation, graphics design, social media marketing for business owners and creators.
- **Topic Pool:** `AI se reel`, `logo design galti`, `posting time myth`, `caption`, `DM automation`, `ad budget waste`, `Canva vs designer`, `hashtag myth`, `Google Maps ranking`, `WhatsApp automation`.
- **Used Topics:**
  - `DM automation` (`Export/reel_003.mp4`, polished `Export/reel_004.mp4`)
