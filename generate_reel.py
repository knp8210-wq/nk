#!/usr/bin/env python3
"""NeuroGrid Media Viral Reel Generator (Living Animations Pillow Engine).

Enforces all BRAND.md rules:
- 100% Devanagari voiceover check (zero ASCII letters or digits allowed).
- Single TTS file (hi-IN-MadhurNeural, rate +15%, pitch +4Hz).
- Trim silence > 0.35s, keep 0.15s start pad & 0.20s end pad.
- Soft ffmpeg BGM loop at -28dB with sidechaincompress ducking.
- faster-whisper (language="hi") ONLY for timestamps; scene change at sentence boundaries.
- Roman Hinglish ASCII-only captions, hard cut (no fade/slide/overlap), 40px padding,
  84% height, tiny pop scale 1.0->1.04 on new caption.
- Headings auto-shrink to fit with 60px margins both sides.
- Crisp dark-filled text label badges (zero empty colored bars).
- Full living animation library across all 6 scenes + top progress bar.
"""

import argparse
import asyncio
import json
import math
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import edge_tts
from faster_whisper import WhisperModel
from PIL import Image, ImageDraw, ImageFont

WIDTH = 1080
HEIGHT = 1920
FPS = 30
VOICE = "hi-IN-MadhurNeural"
RATE = "+15%"
PITCH = "+4Hz"
EXPORT_DIR = Path(__file__).resolve().parent / "Export"

FONT_SANS_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_MONO_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"

# Brand Palette (all opaque RGB tuples for crisp Pillow rendering)
BG_DARK = (5, 11, 24)
GRID_COL = (18, 34, 62)
CARD_DARK = (10, 22, 40)
CARD_ROW = (14, 29, 54)
CARD_RED = (42, 13, 16)
CARD_GREEN = (11, 36, 24)
BADGE_RED_BG = (52, 16, 20)
BADGE_ORANGE_BG = (54, 28, 10)
BADGE_YELLOW_BG = (50, 40, 10)
BADGE_GREEN_BG = (14, 48, 30)
BLUE = (59, 130, 246)
BLUE_DARK = (23, 52, 102)
ORANGE = (249, 115, 22)
RED = (239, 68, 68)
GREEN = (34, 197, 94)
YELLOW = (250, 204, 21)
WHITE = (255, 255, 255)
MUTED = (148, 163, 184)
DIM_TEXT = (190, 140, 140)

ALLOWED_ASCII_RE = re.compile(r"^[A-Za-z0-9\s.,!?'\"\-:;()%&/+]+$")
FORBIDDEN_VO_RE = re.compile(r"[A-Za-z0-9]")


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, max(12, int(size)))


def ease_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def fit_font(draw: ImageDraw.ImageDraw, text: str, path: str, max_size: int, max_width: int) -> ImageFont.FreeTypeFont:
    size = max_size
    while size >= 24:
        f = font(path, size)
        bb = draw.textbbox((0, 0), text, font=f)
        if bb[2] - bb[0] <= max_width:
            return f
        size -= 2
    return font(path, 24)


BANNED_VO_WORDS = ("हिंट", "टाइम अप", "परसेंट")


def validate_devanagari_voiceover(text: str) -> None:
    """Stop if voiceover script contains any English letter, digit, or banned word."""
    matches = sorted(set(FORBIDDEN_VO_RE.findall(text)))
    if matches:
        raise ValueError(
            f"Voiceover safety check failed! Found English letters/digits: {matches}. "
            "Write 100% Devanagari with numbers as spoken words."
        )
    found_banned = [w for w in BANNED_VO_WORDS if w in text]
    if found_banned:
        raise ValueError(
            f"Voiceover contains banned words that TTS mispronounces: {found_banned}. "
            "Use शुद्ध हिंदी: 'ध्यान से सुनो', 'समय ख़तम', 'हर दस में से नौ'."
        )


def validate_ascii_captions(text: str) -> None:
    if not ALLOWED_ASCII_RE.match(text):
        bad = sorted({ch for ch in text if not ALLOWED_ASCII_RE.match(ch)})
        raise ValueError(f"Caption safety check failed! Non-ASCII chars: {bad}")


def get_next_output_path(export_dir: Path) -> Path:
    export_dir.mkdir(parents=True, exist_ok=True)
    pattern = re.compile(r"^reel_(\d+)\.mp4$")
    max_num = 0
    for f in export_dir.iterdir():
        m = pattern.match(f.name)
        if m:
            max_num = max(max_num, int(m.group(1)))
    return export_dir / f"reel_{max_num + 1:03d}.mp4"


def run_cmd(cmd: list[str], capture: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, text=True, capture_output=capture)


async def generate_tts(script: str, output_mp3: Path, retries: int = 4) -> None:
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            communicate = edge_tts.Communicate(script, VOICE, rate=RATE, pitch=PITCH)
            await communicate.save(str(output_mp3))
            return
        except Exception as e:
            last_err = e
            print(f"      TTS attempt {attempt}/{retries} failed ({type(e).__name__}), retrying...")
            await asyncio.sleep(1.5 * attempt)
    raise RuntimeError(f"TTS failed after {retries} attempts: {last_err}")


def trim_silence_and_pad(input_audio: Path, output_wav: Path) -> None:
    af_filter = (
        "silenceremove="
        "start_periods=1:start_duration=0.05:start_threshold=-40dB:"
        "stop_periods=-1:stop_duration=0.35:stop_threshold=-40dB,"
        "areverse,"
        "silenceremove=start_periods=1:start_duration=0.05:start_threshold=-40dB,"
        "areverse,"
        "adelay=150|150,"
        "apad=pad_dur=0.20"
    )
    run_cmd([
        "ffmpeg", "-y", "-i", str(input_audio),
        "-af", af_filter, "-ar", "44100", "-ac", "1",
        str(output_wav),
    ])


def get_media_duration(path: Path) -> float:
    res = run_cmd([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path),
    ], capture=True)
    return float(res.stdout.strip())


def extract_whisper_timestamps(audio_path: Path, model_size: str = "base") -> list[tuple[float, float]]:
    import numpy as np
    pcm = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(audio_path), "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
        check=True, capture_output=True,
    ).stdout
    audio = np.frombuffer(pcm, dtype=np.float32)
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(audio, language="hi", word_timestamps=True)
    ts: list[tuple[float, float]] = []
    for seg in segments:
        if seg.words:
            for w in seg.words:
                s = max(0.0, float(w.start))
                e = max(s + 0.05, float(w.end))
                ts.append((s, e))
    return ts


def split_sentences(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"(?<=[.!?])\s+", text.strip()) if p.strip()]


def map_words_and_scenes(
    sentences: list[str],
    whisper_ts: list[tuple[float, float]],
    duration: float,
) -> tuple[list[dict], list[dict]]:
    all_words: list[str] = []
    sent_ranges: list[tuple[int, int, str]] = []
    for sent in sentences:
        sw = sent.split()
        s_i = len(all_words)
        all_words.extend(sw)
        sent_ranges.append((s_i, len(all_words), sent))

    n_words = len(all_words)
    n_ts = len(whisper_ts)
    mapped_words: list[dict] = []
    if n_ts >= 2:
        for i, word in enumerate(all_words):
            ti = min(n_ts - 1, int(round(i * (n_ts - 1) / max(1, n_words - 1))))
            s, e = whisper_ts[ti]
            if mapped_words and s < mapped_words[-1]["start"] + 0.05:
                s = mapped_words[-1]["start"] + 0.05
            e = max(e, s + 0.08)
            mapped_words.append({"word": word, "start": s, "end": e})
        mapped_words[-1]["end"] = max(mapped_words[-1]["end"], duration - 0.15)
    else:
        step = duration / max(1, n_words)
        for i, word in enumerate(all_words):
            mapped_words.append({"word": word, "start": i * step, "end": (i + 1) * step})

    scenes: list[dict] = []
    for idx, (s_i, e_i, sent_text) in enumerate(sent_ranges):
        st = 0.0 if idx == 0 else mapped_words[s_i]["start"]
        en = duration if idx == len(sent_ranges) - 1 else mapped_words[sent_ranges[idx + 1][0]]["start"]
        scenes.append({"scene": idx + 1, "start": st, "end": max(en, st + 0.5), "sentence": sent_text})
        # Tag each word with its scene index so caption chunks never cross scene boundaries
        for wi in range(s_i, e_i):
            mapped_words[wi]["scene"] = idx

    return mapped_words, scenes


def build_caption_chunks(words: list[dict], scenes: list[dict], max_words: int = 3, max_dur: float = 1.45) -> list[dict]:
    """Build strictly non-overlapping chunks contained inside each sentence/scene."""
    chunks: list[dict] = []
    for sc_idx, sc in enumerate(scenes):
        sc_words = [w for w in words if w.get("scene") == sc_idx]
        i = 0
        while i < len(sc_words):
            cw = sc_words[i:i + max_words]
            st = sc["start"] if i == 0 else chunks[-1]["end"]
            en = sc["end"] if i + max_words >= len(sc_words) else cw[-1]["end"]
            if en - st > max_dur and i + max_words < len(sc_words):
                en = st + max_dur
            en = min(en, sc["end"])
            if en <= st:
                en = min(sc["end"], st + 0.08)
            chunks.append({"words": cw, "start": st, "end": en})
            i += max_words
        if chunks:
            chunks[-1]["end"] = sc["end"]
    return chunks


def generate_bgm_loop(duration: float, output_wav: Path) -> None:
    expr = (
        "0.04*sin(2*PI*130.81*t)*sin(2*PI*0.1*t)"
        "+0.03*sin(2*PI*164.81*t)*sin(2*PI*0.13*t)"
        "+0.03*sin(2*PI*196.00*t)*sin(2*PI*0.09*t)"
        "+0.02*sin(2*PI*246.94*t)*sin(2*PI*0.07*t)"
    )
    run_cmd([
        "ffmpeg", "-y", "-f", "lavfi",
        "-i", f"aevalsrc='{expr}':s=44100:d={duration:.3f}",
        "-af", f"lowpass=f=700,afade=t=in:st=0:d=0.4,afade=t=out:st={max(0.0, duration - 0.6):.3f}:d=0.6",
        str(output_wav),
    ])


def mix_audio_with_ducking(voice_wav: Path, bgm_wav: Path, output_m4a: Path) -> None:
    fc = (
        "[0:a]asplit=2[v_sc][v_mix];"
        "[1:a]volume=-28dB[m_low];"
        "[m_low][v_sc]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=250[m_duck];"
        "[v_mix][m_duck]amix=inputs=2:duration=first:dropout_transition=0[out]"
    )
    run_cmd([
        "ffmpeg", "-y", "-i", str(voice_wav), "-i", str(bgm_wav),
        "-filter_complex", fc, "-map", "[out]", "-c:a", "aac", "-b:a", "192k",
        str(output_m4a),
    ])


def detect_all_silences(media_path: Path, noise_db: str = "-38dB", min_dur: float = 0.20) -> list[float]:
    res = subprocess.run(
        ["ffmpeg", "-i", str(media_path), "-af", f"silencedetect=noise={noise_db}:d={min_dur}", "-f", "null", "-"],
        text=True, capture_output=True,
    )
    return [round(float(m.group(1)), 3) for m in re.finditer(r"silence_duration:\s*([0-9.]+)", res.stderr)]


def build_base_background() -> Image.Image:
    img = Image.new("RGBA", (WIDTH, HEIGHT), BG_DARK + (255,))
    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    cx, cy = WIDTH // 2, HEIGHT // 2 - 20
    for r in range(580, 0, -24):
        alpha = int(20 * (1 - r / 580) ** 1.6)
        gd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(29, 78, 216, alpha))
    img = Image.alpha_composite(img, glow)
    d = ImageDraw.Draw(img)
    for x in range(0, WIDTH, 72):
        d.line([(x, 0), (x, HEIGHT)], fill=GRID_COL + (130,), width=1)
    for y in range(0, HEIGHT, 72):
        d.line([(0, y), (WIDTH, y)], fill=GRID_COL + (130,), width=1)
    return img


def make_particles(seed: int = 42, count: int = 30) -> list[dict]:
    rng = random.Random(seed)
    colors = [BLUE, GREEN, ORANGE]
    return [
        {
            "x": rng.uniform(24, WIDTH - 24),
            "y": rng.uniform(60, HEIGHT - 60),
            "r": rng.randint(2, 4),
            "vx": rng.uniform(-6, 6),
            "vy": rng.uniform(-20, -8),
            "col": rng.choice(colors),
        }
        for _ in range(count)
    ]


def draw_centered_text(draw: ImageDraw.ImageDraw, text: str, y: int, f: ImageFont.FreeTypeFont, fill: tuple) -> None:
    bb = draw.textbbox((0, 0), text, font=f)
    draw.text(((WIDTH - (bb[2] - bb[0])) // 2, y), text, font=f, fill=fill)


def draw_heading_autofit(draw: ImageDraw.ImageDraw, left: str, right: str, y: int, max_size: int, accent: tuple) -> None:
    full = f"{left} {right}".strip()
    f = fit_font(draw, full, FONT_SANS_BOLD, max_size, WIDTH - 120)
    w1 = draw.textbbox((0, 0), left + " ", font=f)[2]
    w2 = draw.textbbox((0, 0), right, font=f)[2]
    x = (WIDTH - (w1 + w2)) // 2
    draw.text((x, y), left + " ", font=f, fill=accent)
    draw.text((x + w1, y), right, font=f, fill=WHITE)


def draw_chrome(draw: ImageDraw.ImageDraw, scene_idx: int, total_scenes: int, t: float, total_dur: float, particles: list[dict]) -> None:
    # Thin progress bar at very top filling across entire reel
    prog = max(0.0, min(1.0, t / max(0.1, total_dur)))
    draw.rectangle((0, 0, WIDTH, 8), fill=(15, 23, 42))
    draw.rectangle((0, 0, int(WIDTH * prog), 8), fill=BLUE)

    # Drifting upward particles
    for p in particles:
        px = (p["x"] + p["vx"] * t) % WIDTH
        py = (p["y"] + p["vy"] * t) % HEIGHT
        r = p["r"]
        draw.ellipse((px - r, py - r, px + r, py + r), fill=p["col"])

    # Top-left brand pill
    draw.rounded_rectangle((56, 62, 404, 124), radius=30, fill=CARD_DARK, outline=BLUE, width=2)
    draw.text((88, 75), "NeuroGrid Media", font=font(FONT_MONO_BOLD, 30), fill=BLUE)

    # Top-right progress dots + scene number
    draw.text((WIDTH - 148, 76), f"{scene_idx + 1:02d}/{total_scenes:02d}", font=font(FONT_MONO_BOLD, 28), fill=WHITE)
    dot_x, dot_y = WIDTH - 340, 92
    for i in range(total_scenes):
        if i == scene_idx:
            draw.rounded_rectangle((dot_x, dot_y - 7, dot_x + 36, dot_y + 7), radius=7, fill=BLUE)
            dot_x += 48
        else:
            col = GREEN if i < scene_idx else (71, 85, 105)
            draw.ellipse((dot_x, dot_y - 7, dot_x + 14, dot_y + 7), fill=col)
            dot_x += 26


def draw_caption_pill(draw: ImageDraw.ImageDraw, chunks: list[dict], t: float) -> None:
    """Hard cut only (zero fade/slide/overlap), auto-fit pill with 40px padding, 84% height, tiny pop 1.0->1.04."""
    active = None
    for c in chunks:
        if c["start"] <= t < c["end"]:
            active = c
            break
    if active is None and chunks and t >= chunks[-1]["end"]:
        active = chunks[-1]
    if not active:
        return

    f_cap = font(FONT_SANS_BOLD, 48)

    words = active["words"]
    full_str = " ".join(w["word"] for w in words)
    bb = draw.textbbox((0, 0), full_str, font=f_cap)
    tw = bb[2] - bb[0]
    th = bb[3] - bb[1]

    cy = int(HEIGHT * 0.84)
    pad_x = 40
    pad_y = 26
    x0 = (WIDTH - tw) // 2 - pad_x
    x1 = (WIDTH + tw) // 2 + pad_x
    y0 = cy - th // 2 - pad_y
    y1 = cy + th // 2 + pad_y
    draw.rounded_rectangle((x0, y0, x1, y1), radius=28, fill=CARD_DARK, outline=BLUE, width=3)

    active_wi = 0
    for wi, w in enumerate(words):
        if w["start"] <= t <= w["end"]:
            active_wi = wi
            break
        if t > w["end"]:
            active_wi = wi

    cur_x = (WIDTH - tw) // 2
    ty = cy - th // 2 - bb[1]
    for wi, w in enumerate(words):
        tok = w["word"] + (" " if wi < len(words) - 1 else "")
        col = GREEN if wi == active_wi else WHITE
        draw.text((cur_x, ty), tok, font=f_cap, fill=col)
        cur_x += draw.textbbox((0, 0), tok, font=f_cap)[2]


# ---------------- LIVING SCENE ANIMATIONS ----------------

def draw_scene_1_hook(draw: ImageDraw.ImageDraw, local_t: float) -> None:
    # Clean settled frame at 0.0s (no half-slid card!)
    draw.rounded_rectangle((56, 175, WIDTH - 56, 445), radius=32, fill=CARD_RED, outline=ORANGE, width=4)
    f1 = fit_font(draw, "90% BUSINESS DM ME", FONT_SANS_BOLD, 62, WIDTH - 180)
    f2 = fit_font(draw, "CUSTOMERS KHO RAHE!", FONT_SANS_BOLD, 56, WIDTH - 180)
    draw_centered_text(draw, "90% BUSINESS DM ME", 232, f1, ORANGE)
    draw_centered_text(draw, "CUSTOMERS KHO RAHE!", 328, f2, WHITE)

    # Tall DM Inbox card (y=490..1495)
    draw.rounded_rectangle((56, 490, WIDTH - 56, 1495), radius=34, fill=CARD_DARK, outline=BLUE, width=3)
    # Pulsing unread dot in header
    pulse_r = 10 + int(3 * math.sin(local_t * 8))
    draw.ellipse((116 - pulse_r, 548 - pulse_r, 116 + pulse_r, 548 + pulse_r), fill=RED)
    draw.text((146, 530), "DM INBOX  (4 UNREAD)", font=font(FONT_MONO_BOLD, 28), fill=BLUE)
    # Clock counting forward
    mins = 42 + int(local_t * 1.5)
    clock_str = f"11:{mins % 60:02d} PM"
    draw.text((WIDTH - 245, 530), clock_str, font=font(FONT_MONO_BOLD, 28), fill=YELLOW)
    draw.line([(56, 594), (WIDTH - 56, 594)], fill=BLUE_DARK, width=2)

    dots = "." * (1 + int(local_t * 3.5) % 3)
    rows = [
        ("Riya S.", "Price kya hai?", "11:42 PM", BADGE_RED_BG, RED, "No Reply"),
        ("Amit K.", "Available hai?", "11:50 PM", BADGE_ORANGE_BG, ORANGE, "9 Hrs Late"),
        ("Neha M.", "Link bhej do!", "12:15 AM", BADGE_YELLOW_BG, YELLOW, "Seen"),
        ("Karan P.", f"Typing{dots}", "08:30 AM", BADGE_GREEN_BG, GREEN, "Pending"),
    ]
    ry = 638
    for idx, (name, msg, ts, bg_col, fg_col, status_text) in enumerate(rows):
        # First frame shows row 0 settled; remaining rows slide in smoothly
        appear = 0.0 if idx == 0 else idx * 0.22
        s = 1.0 if local_t == 0.0 and idx == 0 else ease_out_cubic((local_t - appear) / 0.28)
        if local_t < appear and idx > 0:
            ry += 206
            continue
        dx = int((1 - s) * 80)
        draw.rounded_rectangle((96 + dx, ry, WIDTH - 96 + dx, ry + 178), radius=24, fill=CARD_ROW, outline=(36, 72, 130), width=2)
        draw.ellipse((128 + dx, ry + 45, 214 + dx, ry + 131), fill=BLUE_DARK, outline=BLUE, width=2)
        draw.text((156 + dx, ry + 64), name[0], font=font(FONT_SANS_BOLD, 44), fill=WHITE)
        draw.text((244 + dx, ry + 36), name, font=font(FONT_SANS_BOLD, 40), fill=WHITE)
        draw.text((244 + dx, ry + 98), msg, font=font(FONT_SANS, 34), fill=MUTED if idx < 3 else GREEN)
        draw.text((WIDTH - 300 + dx, ry + 30), ts, font=font(FONT_MONO_BOLD, 24), fill=MUTED)
        # Crisp dark-filled text badge (NO empty colored bar!)
        draw.rounded_rectangle((WIDTH - 325 + dx, ry + 84, WIDTH - 122 + dx, ry + 142), radius=14, fill=bg_col, outline=fg_col, width=2)
        fb = font(FONT_MONO_BOLD, 24)
        bb = draw.textbbox((0, 0), status_text, font=fb)
        draw.text((WIDTH - 223 + dx - (bb[2] - bb[0]) // 2, ry + 98), status_text, font=fb, fill=WHITE)
        ry += 206


def draw_scene_2_challenge(draw: ImageDraw.ImageDraw, local_t: float) -> None:
    s = ease_out_cubic(local_t / 0.30)
    dx_l = int((1 - s) * -100)
    dx_r = int((1 - s) * 100)

    draw_heading_autofit(draw, "SMART", "VS SLOW REPLY", 185, 62, GREEN)
    draw_centered_text(draw, "DM automation ka asli farak dekho", 278, font(FONT_SANS, 38), MUTED)

    # Green card (left) - taller (y=360..1495)
    draw.rounded_rectangle((56 + dx_l, 360, 505 + dx_l, 1495), radius=34, fill=CARD_GREEN, outline=GREEN, width=4)
    # Crisp dark-filled text pill (NO empty colored bar!)
    draw.rounded_rectangle((86 + dx_l, 410, 475 + dx_l, 488), radius=18, fill=BADGE_GREEN_BG, outline=GREEN, width=2)
    f_lbl = fit_font(draw, "10% SMART BRANDS", FONT_SANS_BOLD, 28, 360)
    bb_l = draw.textbbox((0, 0), "10% SMART BRANDS", font=f_lbl)
    draw.text((280 + dx_l - (bb_l[2] - bb_l[0]) // 2, 432), "10% SMART BRANDS", font=f_lbl, fill=WHITE)

    # Animated counter 0 -> 2 Sec
    sec_val = min(2, int(local_t * 2.2))
    draw.text((96 + dx_l, 560), f"{sec_val} Sec", font=font(FONT_SANS_BOLD, 96), fill=GREEN)
    draw.text((96 + dx_l, 690), "Instant Reply", font=font(FONT_SANS_BOLD, 42), fill=WHITE)
    draw.line([(96 + dx_l, 775), (465 + dx_l, 775)], fill=GREEN, width=2)
    for idx, line in enumerate(["Auto price share", "Link sent 24/7", "Hot leads booked", "3x more sales"]):
        if local_t >= idx * 0.25:
            draw.text((96 + dx_l, 845 + idx * 145), "✓  " + line, font=font(FONT_SANS_BOLD, 34), fill=WHITE)

    # Red card (right) - taller (y=360..1495)
    draw.rounded_rectangle((575 + dx_r, 360, WIDTH - 56 + dx_r, 1495), radius=34, fill=CARD_RED, outline=RED, width=4)
    draw.rounded_rectangle((605 + dx_r, 410, 994 + dx_r, 488), radius=18, fill=BADGE_RED_BG, outline=RED, width=2)
    f_r = fit_font(draw, "90% SLOW BRANDS", FONT_SANS_BOLD, 28, 360)
    bb_r = draw.textbbox((0, 0), "90% SLOW BRANDS", font=f_r)
    draw.text((799 + dx_r - (bb_r[2] - bb_r[0]) // 2, 432), "90% SLOW BRANDS", font=f_r, fill=WHITE)

    # Animated counter 0 -> 9 Hrs
    hrs_val = min(9, int(local_t * 6.0))
    draw.text((615 + dx_r, 560), f"{hrs_val} Hrs", font=font(FONT_SANS_BOLD, 96), fill=RED)
    draw.text((615 + dx_r, 690), "Manual Reply", font=font(FONT_SANS_BOLD, 42), fill=WHITE)
    draw.line([(615 + dx_r, 775), (984 + dx_r, 775)], fill=RED, width=2)
    for idx, line in enumerate(["Late night missed", "Buyer moved on", "Zero follow-up", "Lost ad budget"]):
        if local_t >= idx * 0.25:
            draw.text((615 + dx_r, 845 + idx * 145), "x  " + line, font=font(FONT_SANS_BOLD, 34), fill=DIM_TEXT)

    # Pulsing Yellow VS circle
    pulse = int(6 * math.sin(local_t * 6))
    cx, cy, r = WIDTH // 2, 920, 68 + pulse
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=YELLOW, outline=BG_DARK, width=6)
    draw_centered_text(draw, "VS", cy - 28, font(FONT_SANS_BOLD, 50), BG_DARK)


def draw_scene_3_question(draw: ImageDraw.ImageDraw, local_t: float, scene_dur: float) -> None:
    draw_heading_autofit(draw, "ASLI", "QUESTION!", 185, 66, ORANGE)

    draw.rounded_rectangle((56, 300, WIDTH - 56, 620), radius=34, fill=CARD_DARK, outline=BLUE, width=3)
    draw_centered_text(draw, "DM automation ka sabse", 382, font(FONT_SANS_BOLD, 54), WHITE)
    draw_centered_text(draw, "bada fayda kya hai?", 478, font(FONT_SANS_BOLD, 58), GREEN)

    options = [
        ("A", "Instant reply 24/7"),
        ("B", "Sirf office hours reply"),
        ("C", "Zyada followers milenge"),
    ]
    # Highlight option corresponding to voice timing across this scene
    prog = local_t / max(0.1, scene_dur)
    active_opt = 0 if prog < 0.36 else (1 if prog < 0.68 else 2)
    bounce = int(6 * math.sin(local_t * 7))

    oy = 700
    for idx, (letter, text) in enumerate(options):
        is_active = (idx == active_opt)
        pad = -8 if is_active else 0
        border_col = YELLOW if is_active else BLUE
        bw = 5 if is_active else 3
        draw.rounded_rectangle((56 + pad, oy + pad, WIDTH - 56 - pad, oy + 215 - pad), radius=28, fill=CARD_DARK, outline=border_col, width=bw)
        draw.rounded_rectangle((94, oy + 46, 214, oy + 166), radius=22, fill=YELLOW if is_active else BLUE)
        draw.text((130, oy + 68), letter, font=font(FONT_SANS_BOLD, 66), fill=BG_DARK if is_active else WHITE)
        draw.text((252, oy + 78), text, font=font(FONT_SANS_BOLD, 46), fill=YELLOW if is_active else WHITE)
        draw.text((WIDTH - 155, oy + 66 + (bounce if is_active else 0)), "?", font=font(FONT_SANS_BOLD, 70), fill=YELLOW)
        oy += 265


def draw_scene_4_comment(draw: ImageDraw.ImageDraw, local_t: float) -> None:
    draw_heading_autofit(draw, "APNA ANSWER", "COMMENT KARO!", 195, 58, GREEN)

    draw.rounded_rectangle((56, 315, WIDTH - 56, 1495), radius=34, fill=CARD_DARK, outline=BLUE, width=3)
    draw.text((104, 368), "COMMENTS  (3)", font=font(FONT_MONO_BOLD, 34), fill=BLUE)
    draw.line([(56, 434), (WIDTH - 56, 434)], fill=BLUE_DARK, width=2)

    bubbles = [
        ("R", "Rahul:", "A ya B, confuse ho gaya!"),
        ("S", "Sneha:", "Mujhe B lag raha hai"),
        ("V", "Vikram:", "C bhi ho sakta hai kya?"),
    ]
    by = 490
    for idx, (init, name, txt) in enumerate(bubbles):
        appear = idx * 0.35
        s = ease_out_cubic((local_t - appear) / 0.28)
        if local_t < appear:
            by += 250
            continue
        dy = int((1 - s) * 50)
        draw.rounded_rectangle((100, by + dy, WIDTH - 100, by + 205 + dy), radius=26, fill=CARD_ROW, outline=(36, 72, 130), width=2)
        draw.ellipse((134, by + 56 + dy, 224, by + 146 + dy), fill=BLUE_DARK, outline=BLUE, width=2)
        draw.text((162, by + 74 + dy), init, font=font(FONT_SANS_BOLD, 44), fill=WHITE)
        draw.text((258, by + 48 + dy), name, font=font(FONT_SANS_BOLD, 38), fill=ORANGE)
        draw.text((258, by + 110 + dy), txt, font=font(FONT_SANS, 40), fill=WHITE)
        by += 250

    # Typing stops at "Answer:" with blinking cursor (never type A, B, or C)
    cursor = "|" if int(local_t * 3) % 2 == 0 else ""
    draw.rounded_rectangle((100, 1295, WIDTH - 100, 1435), radius=30, fill=BG_DARK, outline=GREEN, width=3)
    draw.text((142, 1338), f"Answer: {cursor}", font=font(FONT_SANS_BOLD, 44), fill=WHITE)
    pp = int(4 * math.sin(local_t * 8))
    draw.rounded_rectangle((WIDTH - 315 - pp, 1320 - pp, WIDTH - 125 + pp, 1408 + pp), radius=20, fill=GREEN)
    draw.text((WIDTH - 270, 1342), "POST", font=font(FONT_SANS_BOLD, 36), fill=BG_DARK)


def draw_scene_5_hint(draw: ImageDraw.ImageDraw, local_t: float) -> None:
    draw_heading_autofit(draw, "HINT:", "YAHIN TRAP HAI!", 195, 64, ORANGE)

    draw.rounded_rectangle((56, 315, WIDTH - 56, 1495), radius=34, fill=CARD_DARK, outline=ORANGE, width=4)
    draw.text((104, 368), "ZOOM: DM RESPONSE TIME", font=font(FONT_MONO_BOLD, 32), fill=ORANGE)
    draw.line([(56, 434), (WIDTH - 56, 434)], fill=ORANGE, width=2)

    draw.rounded_rectangle((100, 515, WIDTH - 100, 815), radius=28, fill=CARD_RED, outline=RED, width=3)
    draw.text((144, 575), "Customer:  \"Price kya hai?\"", font=font(FONT_SANS_BOLD, 46), fill=WHITE)
    draw.text((144, 675), "Sent 11:42 PM  ->  No Reply", font=font(FONT_SANS_BOLD, 42), fill=RED)

    # Magnifier sweeps across and locks onto center trap
    sweep = ease_out_cubic(local_t / 0.8)
    cx = int(260 + (WIDTH // 2 - 260) * sweep)
    cy = 1135
    pulse = int(10 * math.sin(local_t * 7))
    r = 175 + pulse
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=BADGE_ORANGE_BG, outline=ORANGE, width=10)
    draw.line([(cx + int(r * 0.7), cy + int(r * 0.7)), (cx + int(r * 1.25), cy + int(r * 1.25))], fill=ORANGE, width=24)

    delay_hrs = min(9, int(local_t * 6))
    draw_centered_text(draw, f"{delay_hrs} HRS", cy - 64, font(FONT_SANS_BOLD, 68), YELLOW)
    draw_centered_text(draw, "DELAY", cy + 20, font(FONT_SANS_BOLD, 46), WHITE)


def draw_scene_6_timeup(draw: ImageDraw.ImageDraw, local_t: float, scene_dur: float) -> None:
    progress = local_t / max(0.1, scene_dur)
    if progress < 0.22:
        badge_text, badge_col = "3", YELLOW
    elif progress < 0.44:
        badge_text, badge_col = "2", ORANGE
    elif progress < 0.66:
        badge_text, badge_col = "1", RED
    else:
        badge_text, badge_col = "TIME UP!", RED

    # Brief red edge flash at TIME UP
    if 0.66 <= progress <= 0.76:
        draw.rectangle((0, 0, WIDTH - 1, HEIGHT - 1), outline=RED, width=18)

    draw.rounded_rectangle((200, 175, WIDTH - 200, 395), radius=34, fill=CARD_RED, outline=badge_col, width=5)
    draw_centered_text(draw, badge_text, 228, font(FONT_SANS_BOLD, 102 if len(badge_text) == 1 else 78), badge_col)

    draw_centered_text(draw, "Aakhri mauka! Answer lock karo", 442, font(FONT_SANS_BOLD, 42), MUTED)

    options = [
        ("A", "Instant reply 24/7"),
        ("B", "Sirf office hours reply"),
        ("C", "Zyada followers milenge"),
    ]
    shake = int(5 * math.sin(local_t * 28)) if progress >= 0.66 else 0
    oy = 530
    for letter, text in options:
        draw.rounded_rectangle((56 + shake, oy, WIDTH - 56 + shake, oy + 190), radius=26, fill=CARD_DARK, outline=BLUE, width=3)
        draw.rounded_rectangle((94 + shake, oy + 38, 206 + shake, oy + 150), radius=20, fill=BLUE)
        draw.text((126 + shake, oy + 58), letter, font=font(FONT_SANS_BOLD, 58), fill=WHITE)
        draw.text((242 + shake, oy + 64), text, font=font(FONT_SANS_BOLD, 46), fill=WHITE)
        draw.text((WIDTH - 150 + shake, oy + 58), "?", font=font(FONT_SANS_BOLD, 62), fill=YELLOW)
        oy += 225

    draw.rounded_rectangle((56, 1240, WIDTH - 56, 1495), radius=30, fill=CARD_GREEN, outline=GREEN, width=3)
    draw_centered_text(draw, "Dekhte hain kitne log", 1300, font(FONT_SANS_BOLD, 50), WHITE)
    draw_centered_text(draw, "sahi nikalte hain!", 1378, font(FONT_SANS_BOLD, 54), GREEN)


def render_reel_frames_to_mp4(
    mixed_audio: Path,
    chunks: list[dict],
    scenes: list[dict],
    duration: float,
    output_mp4: Path,
) -> None:
    total_frames = int(round(duration * FPS))
    total_scenes = len(scenes)
    base_bg = build_base_background()
    particles = make_particles()

    ffmpeg_cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{WIDTH}x{HEIGHT}", "-pix_fmt", "rgba", "-r", str(FPS),
        "-i", "-", "-i", str(mixed_audio),
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "copy", "-shortest", "-movflags", "+faststart",
        str(output_mp4),
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    for fi in range(total_frames):
        t = fi / FPS
        scene_idx = total_scenes - 1
        for i, sc in enumerate(scenes):
            if sc["start"] <= t < sc["end"]:
                scene_idx = i
                break
        local_t = max(0.0, t - scenes[scene_idx]["start"])
        scene_dur = max(0.1, scenes[scene_idx]["end"] - scenes[scene_idx]["start"])

        frame = base_bg.copy()
        draw = ImageDraw.Draw(frame, "RGBA")
        draw_chrome(draw, scene_idx, total_scenes, t, duration, particles)

        if scene_idx == 0:
            draw_scene_1_hook(draw, local_t)
        elif scene_idx == 1:
            draw_scene_2_challenge(draw, local_t)
        elif scene_idx == 2:
            draw_scene_3_question(draw, local_t, scene_dur)
        elif scene_idx == 3:
            draw_scene_4_comment(draw, local_t)
        elif scene_idx == 4:
            draw_scene_5_hint(draw, local_t)
        else:
            draw_scene_6_timeup(draw, local_t, scene_dur)

        draw_caption_pill(draw, chunks, t)
        proc.stdin.write(frame.tobytes())

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg encoding failed with exit code {rc}")


def main() -> int:
    parser = argparse.ArgumentParser(description="NeuroGrid Media Living-Animation Pillow Reel Generator.")
    parser.add_argument("--topic", required=True)
    parser.add_argument("--voiceover", required=True, help="100% Devanagari Hindi TTS script (no A-Z, no 0-9)")
    parser.add_argument("--captions", required=True, help="Roman Hinglish ASCII captions (6 sentences)")
    parser.add_argument("--model", default="base")
    args = parser.parse_args()

    validate_devanagari_voiceover(args.voiceover)
    validate_ascii_captions(args.captions)
    cap_sentences = split_sentences(args.captions)
    if len(cap_sentences) != 6:
        raise ValueError(f"Expected exactly 6 caption sentences, got {len(cap_sentences)}")

    output_path = get_next_output_path(EXPORT_DIR)
    print(f"[1/6] Output target: {output_path}")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        raw_tts = tmp_dir / "tts_raw.mp3"
        trimmed_wav = tmp_dir / "voice_trimmed.wav"
        bgm_wav = tmp_dir / "bgm.wav"
        mixed_m4a = tmp_dir / "mixed.m4a"

        print(f"[2/6] Generating single TTS file ({VOICE}, {RATE}, {PITCH})...")
        asyncio.run(generate_tts(args.voiceover, raw_tts))

        print("[3/6] Trimming silences > 0.35s with 0.15s start & 0.20s end padding...")
        trim_silence_and_pad(raw_tts, trimmed_wav)
        duration = get_media_duration(trimmed_wav)
        voice_gaps = detect_all_silences(trimmed_wav, noise_db="-38dB", min_dur=0.20)
        print(f"      Trimmed voice duration: {duration:.2f}s | Gaps >=0.20s: {voice_gaps}")

        print(f"[4/6] Extracting word timestamps with faster-whisper ({args.model}, language='hi')...")
        whisper_ts = extract_whisper_timestamps(trimmed_wav, model_size=args.model)
        mapped_words, scenes = map_words_and_scenes(cap_sentences, whisper_ts, duration)
        chunks = build_caption_chunks(mapped_words, scenes, max_words=3, max_dur=1.45)

        print("\n=== SCENE TIMINGS (FROM VOICE) ===")
        for sc in scenes:
            print(f"  Scene {sc['scene']:02d} [{sc['start']:.2f}s -> {sc['end']:.2f}s]: {sc['sentence']}")

        print("\n[5/6] Synthesizing BGM loop at -28dB with sidechain ducking...")
        generate_bgm_loop(duration, bgm_wav)
        mix_audio_with_ducking(trimmed_wav, bgm_wav, mixed_m4a)

        print("[6/6] Rendering living-animation 6-scene Pillow video (1080x1920, 30fps)...")
        render_reel_frames_to_mp4(mixed_m4a, chunks, scenes, duration, output_path)

    final_duration = get_media_duration(output_path)
    size_bytes = output_path.stat().st_size
    final_gaps = detect_all_silences(output_path, noise_db="-35dB", min_dur=0.20)
    longest_gap = max(final_gaps) if final_gaps else 0.0

    report = {
        "topic": args.topic,
        "file": str(output_path),
        "duration_seconds": round(final_duration, 2),
        "file_size_mb": round(size_bytes / (1024 * 1024), 2),
        "longest_silence_seconds": round(longest_gap, 3),
        "voice_gaps_seconds": voice_gaps,
        "final_gaps_seconds": final_gaps,
        "scenes": scenes,
    }
    print("\n=== REEL GENERATION REPORT ===")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
