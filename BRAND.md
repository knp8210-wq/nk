# NeuroGrid Media — Brand & Reel Production Rules

## Permanent Production Rules

- **Rendering Method:** Render every frame with **Python Pillow** at `1080x1920`, `30fps`, then encode to MP4 with `ffmpeg`. Never use `ffmpeg drawtext` for graphics.
- **Voiceover Script — 100% Devanagari Only:**
  - Zero English letters (`A-Z`, `a-z`) and zero digits (`0-9`) in the voiceover script. Enforced by `validate_devanagari_voiceover()` in code before calling TTS.
  - Every English word written in Devanagari sound: `हिंट`, `टाइम अप`, `परसेंट`, `ऑप्शन`, `कमेंट`, `फॉलोवर्स`, `ऑफिस ऑवर्स`, `इंस्टेंट रिप्लाई`, `डीएम`, `बिज़नेस`, `कस्टमर`, `स्मार्ट`, `ब्रांड्स`, `सेकंड`, `आंसर`, `मैसेज`, `डिले`, `ट्रैप`.
  - Correct Hindi grammar: `रहे हैं`, `देते हैं`, `सोते हैं`, `निकलते हैं` (never `hai` with plural).
  - Numbers as spoken words (`नब्बे`, `दस`, `नौ`, `दो`).
  - 6 full natural sentences, 1 per scene, max 1 comma per sentence.
- **Caption Script — Roman Hinglish Only:**
  - ASCII letters, numbers, and basic punctuation only (`validate_ascii_captions()`).
  - Consistent spellings: `aapka`, `nahi`, `hai`, `karo`, `chahiye`, `business`, `customer`.
- **Single TTS Generation:** Always generate **ONE single TTS file** using `edge-tts`, voice `hi-IN-MadhurNeural`, rate **`+15%`**, pitch **`+4Hz`**.
- **Silence Trimming & Padding:** Trim only silence longer than **`0.35s`** using `ffmpeg silenceremove`. Keep **`0.15s` start padding** and **`0.20s` end padding**.
- **Background Music Ducking:** Soft calm loop synthesized with `ffmpeg` at **`-28dB`**, ducked via `sidechaincompress`.
- **Word- & Sentence-Synced Timing:** Use `faster-whisper` (`language="hi"`) ONLY for timestamps. Scene boundaries strictly follow sentence start timestamps; previous sentence caption finishes before scene changes.
- **Captions:** Pill centered at **`84%` height**, fixed font size, auto-fit width with **`40px` padding both sides**, hard cut only (zero fade, zero slide, zero overlap), tiny pop scale `1.0 -> 1.04` on new caption. Active spoken word green (`#22C55E`), rest white.
- **Headings:** Auto-shrink font so every heading fits inside `1080px` with **`60px` margin on both sides**.
- **Text Labels Only:** Never draw empty colored bars in inbox rows or on VS cards. Always render crisp dark-filled pills with readable text labels (`No Reply`, `9 Hrs Late`, `Seen`, `Pending`, `10% SMART BRANDS`, `90% SLOW BRANDS`).

---

## Living Animation Library (`generate_reel.py`)

- **Top Progress Bar:** Thin animated blue bar filling across the full reel duration.
- **Background:** Upward-drifting glowing particles + softly pulsing center glow.
- **Scene 1 (Inbox):** Staggered row slide-in, pulsing unread red dot, animating typing dots `...` on last row, clock counting forward.
- **Scene 2 (VS):** Green points tick in one by one, red points dim in, pulsing `VS` circle, animated counters `0 -> 2 Sec` and `0 -> 9 Hrs`.
- **Scene 3 (Question):** Option row glows and scales `1.03x` while spoken, bouncing `?`.
- **Scene 4 (Comment):** Comments slide up one by one, typing animation (`"A"`), blinking cursor, pulsing `POST` button.
- **Scene 5 (Hint):** Magnifier sweeps across card and locks on trap, pulsing orange ring, delay counter `0 -> 9 HRS`.
- **Scene 6 (Time Up):** Countdown scales down with shrinking ring, brief red edge flash at `TIME UP!`, subtle option shake.

---

## Topic Tracking
- **Pool:** `AI se reel`, `logo design galti`, `posting time myth`, `caption`, `DM automation`, `ad budget waste`, `Canva vs designer`, `hashtag myth`, `Google Maps ranking`, `WhatsApp automation`.
- **Used Topics:**
  - `DM automation` (`Export/reel_003.mp4`, `Export/reel_004.mp4`, `Export/reel_005.mp4`)
