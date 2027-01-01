# NeuroGrid Media — Brand & Reel Production Rules

## Permanent Production Rules

- **Rendering Method:** Render every frame with **Python Pillow** at `1080x1920`, `30fps`, then encode to MP4 with `ffmpeg`. Never use `ffmpeg drawtext` for graphics.
- **Voiceover Script — 100% Devanagari Only:**
  - Zero English letters (`A-Z`, `a-z`) and zero digits (`0-9`) in the voiceover script. Enforced by `validate_devanagari_voiceover()` in code before calling TTS.
  - **Banned Spoken Words:** Never use `Hint` / `हिंट`, `Time up` / `टाइम अप`, or `percent` / `परसेंट` in voiceover. Always replace with pure Hindi: `Dhyaan se suno` (`ध्यान से सुनो`), `Samay khatam` (`समय ख़तम`), `har das me se nau` (`हर दस में से नौ`).
  - Correct Hindi grammar: `रहे हैं`, `देते हैं`, `सोते हैं`, `निकलते हैं` (never `hai` with plural).
  - Numbers as spoken words (`दस`, `नौ`, `दो`).
  - 6 full natural sentences, 1 per scene, max 1 comma per sentence.
- **Caption Script — Roman Hinglish Only:**
  - ASCII letters, numbers, and basic punctuation only (`validate_ascii_captions()`).
  - Consistent spellings: `aapka`, `nahi`, `hai`, `karo`, `chahiye`, `business`, `customer`.
- **Single TTS Generation:** Always generate **ONE single TTS file** using `edge-tts`, voice `hi-IN-MadhurNeural`, rate **`+15%`**, pitch **`+4Hz`**.
- **Silence Trimming & Padding:** Trim only silence longer than **`0.35s`** using `ffmpeg silenceremove`. Keep **`0.15s` start padding** and **`0.20s` end padding**.
- **Background Music Ducking:** Soft calm loop synthesized with `ffmpeg` at **`-28dB`**, ducked via `sidechaincompress`.
- **Word- & Sentence-Synced Timing:** Use `faster-whisper` (`language="hi"`) ONLY for timestamps. Scene boundaries strictly follow sentence start timestamps; previous sentence caption finishes before scene changes.
- **Captions:** Pill centered at **`84%` height**, fixed font size (`48px`), auto-fit width with **`40px` padding both sides**, hard cut only (zero fade, zero slide, zero pop scale, zero overlap), drawn last on top layer. Active spoken word green (`#22C55E`), rest white.
- **Answer Leak Prevention:** Active option highlight while speaking must be **blue or yellow** glow (never green). Comment box typing stops at `"Answer:"` with blinking cursor (never types `A`, `B`, or `C`).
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

---

## US/EU English Profile (`generate_reel_en.py`)

- **Language & Voice:** Full American English. `edge-tts` voice **`en-US-ChristopherNeural`**, rate **`+20%`**, pitch **`+2Hz`**. Single TTS file per script. Target duration under **`23s`**.
- **Strict 60/30/10 Color Theme (NO green, red, yellow, or pink anywhere):**
  - **60% Deep Navy:** `#00005C` (with depth shades `#00003A`, `#06064A`, `#0A0A7A`).
  - **30% Cyan:** `#2FD9E0` (borders, headings accent, option badges, caption highlight, progress, icons, glows). Light cyan text `#CFF7FA`.
  - **10% Orange:** `#FF5500` (with `#FF8A3D` gradient end — hook card border & key words, CTA button, countdown, trap highlight, VS circle).
- **Caption Layer:** Rendered on a fresh transparent RGBA layer each frame, hard cut only, zero ghosting.
- **Interactive Motion Graphics (6 scenes):**
  - **Scene 1 (Hook):** Notification banners drop from top with bounce, unread badge counts `1→4`, orange pulse ring, clock spins from `11:42 PM` to `8:30 AM`.
  - **Scene 2 (VS):** Cards slide in and bump with small shake, counters count up, checkmarks draw stroke-by-stroke, auto-fit bullet text with `>=24px` padding, dim side flickers.
  - **Scene 3 (Question):** Staggered options; no option highlighted until spoken. Highlight & tap ring sync exactly to whisper timestamps of `"A"`, `"B"`, `"C"`.
  - **Scene 4 (Comment):** Comment bubbles pop in with scale bounce, drawn cyan heart shapes float up, typing `"Answer: |"` (never leaks A/B/C), pulsing orange `POST` button, bouncing arrow pointing down, `"COMMENT A B OR C"` prompt.
  - **Scene 5 (Hint):** Magnifier sweeps across card, locks & zooms `1.2x` on delay, pulsing orange ring, delay counter `0→9 HRS` with tick marks, `"WAIT FOR THE TRAP"` badge.
  - **Scene 6 (Time Up):** Countdown `3→2→1` with shrinking ring & orange edge flash, subtle option shake, final card slides up.
- **Used Topics (US/EU):**
  - `DM automation` (`Export/reel_007.mp4`, fixed `Export/reel_008.mp4`)

---

## Content Plan Workflow (`topics.xlsx`)

- **`plan_original.xlsx`:** Untouched backup of the original uploaded 7-day reels plan.
- **`topics.xlsx`:** Clean queue with columns `Date`, `Topic`, `Type`, `Format`, `Hook`, `CTA`, `Caption`, `Hashtags`, `IST Time`, `US/EU Time (EST)`, `Status`, `Reel File`.
- **When user says `"next script"`:**
  1. Pick the **first `Pending` `Motion Quiz` row** by `Date` in `topics.xlsx`.
  2. Write the **script only** using that row's `Hook` and `CTA`, following the **US/EU English profile**.
  3. **Do NOT render** — stop and wait for user approval.
- **When user says `"approved"`:**
  1. Render the reel with `generate_reel_en.py` (new numbered file in `Export/`).
  2. Update that row's `Status` to `Done` and fill in `Reel File` in `topics.xlsx`.
  3. Commit and push `topics.xlsx`, `BRAND.md`, and the new reel to GitHub.
- **Manual Rows:** Never pick `Manual` rows unless the user explicitly names them.
- **US/EU Posting Time Conversion:** Sheet times are IST (UTC+5:30). To land at **7:00 PM US Eastern (EST, UTC-5)**, post at **5:30 AM IST the next day**.

---

## Permanent JSON-Driven Architecture Rule

- **Script Always From JSON, Nothing Hardcoded:** `generate_reel_en.py` reads 100% of its data from `approved_script.json` (`date`, `topic`, `title`, `hook_lines`, `scene_lines`, `options`, `fake_comments`, `visual_cards`, `cta`, `caption`, `hashtags`). Zero hardcoded scripts, hooks, options, comments, or card text in code.
- **Record Archive:** Every approved script is archived under `scripts/YYYY-MM-DD_topic.json`.
- **Pre-Render Safety Check:** Title words must match topic words. If the topic is not DM automation, any occurrence of `DM`, `DMs`, `inbox`, `midnight`, or `reply delay` halts rendering immediately.

---

## Reel Duration & Format Rules (Updated)

- **Quiz Reels:** `20`–`25` seconds (6 scenes).
- **List / How-To Reels:** `55`–`65` seconds (**12 scenes**, `140`–`150` words).
  - Voice rate stays **`+12%`** (never slow voice to fill time; length comes from more content).
  - Scene change every `4`–`5` seconds at sentence boundaries.
  - Progress dots `01/12` .. `12/12`, top progress bar fills across full reel.
  - New visual every scene (reuses animation library + checklist ticking, calendar filling, message flow arrows between cards, hours-saved counter).
  - Captions: `3`–`4` words, hard cut, zero overlap.
  - Midway retention hook at Scene 7: `"But number three is the one nobody does."`
  - **12-Scene Structure:**
    1. Hook (bold claim)
    2. Problem (what manual work costs you)
    3. Promise (three things, set up this week)
    4. Thing 1 title card
    5. Thing 1 visual demo card
    6. Thing 2 title card
    7. Thing 2 visual demo card + midway retention hook
    8. Thing 3 title card
    9. Thing 3 visual demo card
    10. Quick quiz (options A, B, C)
    11. Recap (all 3 in one card with tick marks)
    12. CTA (`Comment Neurogrid`, follow for day 3)
- **Permanent CTA Rule:** The CTA in every reel is **always** `Comment Neurogrid` (never `GUIDE` or other keywords unless the user explicitly overrides it).
