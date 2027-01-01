# NeuroGrid Media — Brand & Reel Production Rules

## Permanent Production Rules

- **Rendering Method:** Render every frame with **Python Pillow** at `1080x1920`, `30fps`, then encode to MP4 with `ffmpeg`. Never use `ffmpeg drawtext` for graphics.
- **Two Scripts:**
  - **Voiceover Script (`--voiceover`):** Written in **Devanagari Hindi** for TTS. Numbers written as words. English domain words (`AI`, `reel`, `post`, `comment`, `design`, `DM`, etc.) stay in English letters. Short sentences, comma for breath, full stop at end, question mark for questions.
  - **Caption Script (`--captions`):** Exact same words in **Roman Hinglish** (ASCII letters, numbers, basic punctuation only). Enforce ASCII safety check before rendering. No Urdu, no Devanagari in captions.
- **Single TTS Generation:** Always generate **ONE single TTS file** for the entire voiceover script using `edge-tts`, voice `hi-IN-MadhurNeural`, rate **`+12%`**.
- **Silence Trimming:** Remove any silence longer than `0.25s` anywhere in the audio using `ffmpeg silenceremove`.
- **Word-Synced Timing:** Use `faster-whisper` with **`language="hi"`** explicitly ONLY for word timestamps of the final trimmed audio. Never use Whisper text for captions. Map Roman Hinglish caption words to timestamps in order (distribute evenly if counts differ).
- **Caption Pacing:** 3 to 4 words at a time, continuous with no blank gaps, and **no caption stays longer than 1.5 seconds**.
- **Consistent Hinglish Spelling:** `aapka`, `nahi`, `hai`, `karo`, `chahiye`, `business`, `customer`.
- **Background Music:** Soft low-volume background music loop synthesized with `ffmpeg` (no downloads).
- **Silence Verification Gate:** Run `ffmpeg silencedetect` on the final MP4 and confirm no silence gap > `0.3s`. Report the longest gap found.
- **Git Workflow:** After every working step, commit and push to GitHub with a clear message.

---

## Visual Design System (Exact Reference Style)

- **Background:** Very dark navy (`#050B18`), faint square grid lines, small glowing drifting particles, soft blue radial glow in center.
- **Top Left:** Small rounded pill badge, thin blue border (`#3B82F6`), text `NeuroGrid Media` in monospace.
- **Top Right:** 6 progress dots (active pill highlighted blue) + scene number (`01/06` .. `06/06`).
- **Scene 1 — HOOK:** Big rounded card near top (dark red fill `#2A0D10`, orange border `#F97316`), huge bold uppercase text (first line orange, second line white) + main visual card below (`#0A1628`, thin blue border).
- **Scene 2 — CHALLENGE:** Comparison layout with green card (`#0B2418`, `#22C55E` border) vs red card (`#2A0D10`, `#EF4444` border) and a yellow `VS` circle between them.
- **Scene 3 — QUESTION:** Bold uppercase heading (key words green/orange, rest white), main question visual card, and 3 full-width rounded option rows (`A`, `B`, `C` blue letter badges on left, bold text, `?` on right) appearing one by one.
- **Scene 4 — COMMENT:** `"Apna answer comment mein karo"` heading with animated comment box UI.
- **Scene 5 — HINT:** Magnified/zoomed trap section of the visual with red/orange highlight circle & magnifier handle, heading `"HINT: YAHIN TRAP HAI!"`.
- **Scene 6 — TIME UP:** Countdown `3 2 1`, `TIME UP` badge, options A/B/C shown again, ending line `"Dekhte hain kitne log sahi nikalte hain!"`.
- **Captions:** Centered at ~78% height inside a rounded pill with thin blue border (`#3B82F6`) and dark fill (`#0A1628`), bold white text with current spoken words highlighted **green** (`#22C55E`).
- **Animations:** Cards slide in from side in `0.3s` (ease-out), options appear one by one, slight scale pop on new elements, slow drifting background particles.

---

## Niche & Format

- **Niche:** AI automation, graphics design, social media marketing for business owners and creators.
- **No** coding reels, **no** generic local business reels.
- **Visual Cards:** Phone mockup, DM inbox, analytics graph, chat window, design canvas, calendar, price comparison.
- **Rule:** Never reveal the correct answer. Duration `20`–`24` seconds, voice script `55`–`65` words.

### Topic Pool & Used Topics
- **Pool:** `AI se reel`, `logo design galti`, `posting time myth`, `caption`, `DM automation`, `ad budget waste`, `Canva vs designer`, `hashtag myth`, `Google Maps ranking`, `WhatsApp automation`.
- **Used Topics:**
  - `DM automation` (`Export/reel_003.mp4`)
