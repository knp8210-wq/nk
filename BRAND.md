# NeuroGrid Media — Brand & Reel Production Rules

## Permanent Production Rules

- **Single TTS Generation:** Voice is always generated as **ONE single TTS file** for the entire script. Never sentence by sentence, never join separate audio files.
- **Silence Trimming:** Trim silence: remove any silence longer than `0.25` seconds anywhere in the audio using `ffmpeg` `silenceremove`. Short natural pauses are fine.
- **Voice Profile:** `hi-IN-MadhurNeural`, rate `+8%`, energetic.
- **Word-Synced Scene Timing:** Scene timing comes from `faster-whisper` word timestamps of the final trimmed audio with **`language="hi"`** explicitly set. Scene changes exactly when the next sentence starts. No extra hold time.
- **Whisper Only for Timing:** Never use Whisper's transcribed text for captions. Always map the original script words to Whisper's word timestamps in order (if word counts differ, distribute timing evenly across the audio/sentence).
- **Roman Hinglish Captions Only:** Captions always come from the original script written in **Roman Hinglish** (English/ASCII letters only). No Urdu script and no Devanagari script in captions. Enforce an ASCII safety check before rendering.
- **Continuous Captions:** Captions are continuous, with no blank gaps between caption chunks.
- **Consistent Hinglish Spelling:** Always use consistent Hinglish spelling in captions and do not change spelling between reels: `aapka`, `nahi`, `hai`, `karo`, `chahiye`, `business`, `customer`.
- **Background Music:** Soft background music at low volume under the voice. Generate a calm loop with `ffmpeg`, no downloads.
- **Video Format & Layout:** `1080x1920`, `30fps` MP4. Dark navy/black animated background with subtle grid matching the reference reels (no random loud circles or green bars). Bold white captions in center/lower-center safe zone, current word highlighted yellow. Hook text at top for first 3 seconds.
- **Silence Verification Gate:** Before finishing any reel, run `ffmpeg` `silencedetect` and confirm no silence gap is longer than `0.3` seconds. Report the longest gap found.
- **Git Workflow:** After every working step, commit and push to GitHub with a clear message.

---

## Style Reference Analysis (Verified from Extracted Frames)

Based on 6 frames extracted from each unique reference video in `Style Reference/` (`Rference reel 1.mp4`, `Rference reel 2.mp4`, and `Referenve reel 4.mp4`; `Rference reel 3.mp4` is an exact duplicate of reel 2).

> **Originality Rule:** Never copy exact words, music, or visuals from any reference video, and never generate the same reel again.

### Exact Visual Style Observed
- **Background Type & Colors:** Very dark navy/near-black canvas (`#060A12`–`#0B1220`) with a faint square grid overlay (`~1px` dark blue/slate lines, low opacity), subtle dark blue/teal ambient gradient glow, and tiny sparse pinprick dots. **No** large random red/blue circles or green bars.
- **Top Header Bar:** Small rounded pill badge on the top-left (`NeuroGrid Media`) with a thin blue border (`#3B82F6`) and crisp text. Optional minimal dot progress indicator on the top-right.
- **Hook Text Style:** Bold uppercase sans-serif headline in the upper safe zone (~15–22% from top), contrasting bright accent color (orange/amber/yellow/blue) with crisp white. In the opening 3 seconds, framed cleanly inside a dark card or over the clean dark background.
- **Center Card / Graphics:** Minimal dark card (`#0A111F`) with a thin accent outline (`#3B82F6` blue or `#F97316` orange), subtle top bar/window dots, centered bold white text, and a clean slim progress line inside the bottom edge.
- **Caption Font, Size, Position & Highlight:**
  - **Position:** Center/lower-center safe zone (~70–78% down the frame, keeping clear of platform UI).
  - **Container:** Sleek dark translucent box/pill with a thin blue border (`#3B82F6`).
  - **Typography:** Large, bold sans-serif (`DejaVu Sans` Bold, ~56–68px on `1080x1920`).
  - **Colors & Highlight:** Short 2–4 word chunks; surrounding words in crisp **white** (`#FFFFFF`), currently spoken word highlighted in **yellow** (`#FFD60A` per NeuroGrid Media rule).
- **Voice Tone & Pacing:** Fast, punchy vertical short-form duration (~22s–45s at `30fps`), energetic conversational pacing (`+8%`) with no dead air.
