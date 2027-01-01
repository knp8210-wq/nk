# NeuroGrid Media — Brand & Reel Production Rules

## Permanent Production Rules

- **Single TTS Generation:** Voice is always generated as **ONE single TTS file** for the entire script. Never sentence by sentence, never join separate audio files.
- **Silence Trimming:** Trim silence: remove any silence longer than `0.25` seconds anywhere in the audio using `ffmpeg` `silenceremove`. Short natural pauses are fine.
- **Voice Profile:** `hi-IN-MadhurNeural`, rate `+8%`, energetic.
- **Word-Synced Scene Timing:** Scene timing comes from `faster-whisper` word timestamps of the final trimmed audio. Scene changes exactly when the next sentence starts. No extra hold time.
- **Continuous Captions:** Captions are continuous, with no blank gaps between caption chunks.
- **Consistent Hinglish Spelling:** Always use consistent Hinglish spelling in captions and do not change spelling between reels: `aapka`, `nahi`, `hai`, `karo`, `chahiye`, `business`, `customer`.
- **Background Music:** Soft background music at low volume under the voice. Generate a calm loop with `ffmpeg`, no downloads.
- **Video Format & Layout:** `1080x1920`, `30fps` MP4. Dark animated gradient background. Big bold white captions in center safe zone, current word highlighted yellow. Hook text at top for first 3 seconds.
- **Silence Verification Gate:** Before finishing any reel, run `ffmpeg` `silencedetect` and confirm no silence gap is longer than `0.3` seconds. Report the longest gap found.
- **Git Workflow:** After every working step, commit and push to GitHub with a clear message.

---

## Style Reference Analysis

Based on metadata and visual inspection of the 4 reference reels placed in `Style Reference/` (`Rference reel 1.mp4`, `Rference reel 2.mp4`, `Rference reel 3.mp4` [duplicate of reel 2], and `Referenve reel 4.mp4`).

> **Originality Rule:** Never copy exact words, music, or visuals from any reference video, and never generate the same reel again.

### Observed Style Characteristics
- **Hook:** Bold, high-contrast headline positioned in the upper safe zone during the opening seconds. Uses a crisp dark background and contrasting accent color to stop the scroll immediately.
- **Pacing:** Fast, punchy vertical short-form duration (~22s–45s at 30fps). Immediate entry into the core problem/curiosity gap with tight transitions synchronized to spoken beats.
- **Caption Style & Position:** Large, bold sans-serif captions displayed in short, readable chunks (2–5 words at a time) inside the center safe zone with high contrast. The currently spoken word is highlighted in **yellow** (`#FFD60A` / `#FFFF00`) while surrounding words stay crisp **white** (`#FFFFFF`).
- **Voice Tone:** Energetic, direct, conversational, and confident—paced briskly (`+8%`) to maintain retention without dead air.
- **Visual Aesthetic:** Minimal dark tech aesthetic with a deep animated gradient background so typography and active word highlights pop effortlessly on mobile screens.
