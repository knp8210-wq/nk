#!/usr/bin/env python3
"""NeuroGrid Media Viral Reel Generator (Polished Pillow 6-Scene Engine).

Implements all BRAND.md rules:
- Single TTS file (hi-IN-MadhurNeural, rate +15%, pitch +4Hz) in Devanagari Hindi.
- Trim only silence > 0.35s, keep 0.15s start padding and 0.20s end padding.
- Soft ffmpeg BGM loop at -28dB with sidechaincompress ducking under voice.
- faster-whisper (language="hi") used ONLY for word/sentence timestamps.
- Scene boundaries strictly follow spoken sentence start timestamps.
- Roman Hinglish ASCII-only captions, auto-fit pill with 40px padding, fixed font,
  centered at 80% height, instant switch (no crossfade).
- Full-height layout (15%-88%), clean 0.0s frame, crisp text labels (no empty bars).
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

# Brand Palette
BG_DARK = (5, 11, 24)        # #050B18
GRID_COL = (18, 34, 62)
CARD_DARK = (10, 22, 40)     # #0A1628
CARD_RED = (42, 13, 16)      # #2A0D10
CARD_GREEN = (11, 36, 24)    # #0B2418
BLUE = (59, 130, 246)        # #3B82F6
BLUE_DARK = (23, 52, 102)
ORANGE = (249, 115, 22)      # #F97316
RED = (239, 68, 68)          # #EF4444
GREEN = (34, 197, 94)        # #22C55E
YELLOW = (250, 204, 21)      # #FACC15
WHITE = (255, 255, 255)
MUTED = (148, 163, 184)

ALLOWED_ASCII_RE = re.compile(r"^[A-Za-z0-9\s.,!?'\"\-:;()%&/+]+$")


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def ease_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def validate_ascii_captions(text: str, label: str = "caption") -> None:
    if not ALLOWED_ASCII_RE.match(text):
        bad = sorted({ch for ch in text if not ALLOWED_ASCII_RE.match(ch)})
        raise ValueError(
            f"Safety check failed for {label}: non-ASCII chars found: {bad}. "
            "Use Roman Hinglish (ASCII) only."
        )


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


async def generate_tts(script: str, output_mp3: Path) -> None:
    communicate = edge_tts.Communicate(script, VOICE, rate=RATE, pitch=PITCH)
    await communicate.save(str(output_mp3))


def trim_silence_and_pad(input_audio: Path, output_wav: Path) -> None:
    """Trim only silence > 0.35s; keep 0.15s start padding and 0.20s end padding."""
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
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(path),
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
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def map_words_and_scenes(
    sentences: list[str],
    whisper_ts: list[tuple[float, float]],
    duration: float,
) -> tuple[list[dict], list[dict]]:
    """Map Roman Hinglish sentence words to whisper timestamps and compute scene boundaries."""
    all_words: list[str] = []
    sent_ranges: list[tuple[int, int, str]] = []
    for sent in sentences:
        sw = sent.split()
        start_i = len(all_words)
        all_words.extend(sw)
        sent_ranges.append((start_i, len(all_words), sent))

    n_words = len(all_words)
    n_ts = len(whisper_ts)
    if n_words == 0:
        return [], []

    # Proportional monotonic mapping preserves whisper rhythm even when word counts differ slightly
    mapped_words: list[dict] = []
    if n_ts >= 2:
        for i, word in enumerate(all_words):
            ti = min(n_ts - 1, int(round(i * (n_ts - 1) / max(1, n_words - 1))))
            s, e = whisper_ts[ti]
            if mapped_words and s < mapped_words[-1]["start"] + 0.05:
                s = mapped_words[-1]["start"] + 0.05
            e = max(e, s + 0.08)
            mapped_words.append({"word": word, "start": s, "end": e})
        # Ensure final word ends near duration
        if mapped_words:
            mapped_words[-1]["end"] = max(mapped_words[-1]["end"], duration - 0.15)
    else:
        step = duration / n_words
        for i, word in enumerate(all_words):
            mapped_words.append({"word": word, "start": i * step, "end": (i + 1) * step})

    # Scene timings directly from sentence start timestamps
    scenes: list[dict] = []
    for idx, (s_i, e_i, sent_text) in enumerate(sent_ranges):
        st = 0.0 if idx == 0 else mapped_words[s_i]["start"]
        en = duration if idx == len(sent_ranges) - 1 else mapped_words[sent_ranges[idx + 1][0]]["start"]
        if en <= st:
            en = st + 0.5
        scenes.append({
            "scene": idx + 1,
            "start": st,
            "end": en,
            "sentence": sent_text,
        })

    return mapped_words, scenes


def build_caption_chunks(words: list[dict], duration: float, max_words: int = 3, max_dur: float = 1.45) -> list[dict]:
    """Group into continuous, non-overlapping 3-4 word chunks; never exceed 1.5s."""
    chunks = []
    i = 0
    while i < len(words):
        chunk_words = words[i:i + max_words]
        start = 0.0 if not chunks else chunks[-1]["end"]
        end = chunk_words[-1]["end"] if i + max_words < len(words) else duration
        if end - start > max_dur:
            end = start + max_dur
        if end <= start:
            end = start + 0.1
        chunks.append({"words": chunk_words, "start": start, "end": end})
        i += max_words
    if chunks:
        chunks[-1]["end"] = max(chunks[-1]["end"], duration)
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
    """Mix voice with BGM at -28dB, ducked via sidechaincompress."""
    filter_complex = (
        "[0:a]asplit=2[v_sc][v_mix];"
        "[1:a]volume=-28dB[m_low];"
        "[m_low][v_sc]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=250[m_duck];"
        "[v_mix][m_duck]amix=inputs=2:duration=first:dropout_transition=0[out]"
    )
    run_cmd([
        "ffmpeg", "-y", "-i", str(voice_wav), "-i", str(bgm_wav),
        "-filter_complex", filter_complex,
        "-map", "[out]", "-c:a", "aac", "-b:a", "192k",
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
    cx, cy = WIDTH // 2, HEIGHT // 2 - 40
    for r in range(560, 0, -20):
        alpha = int(20 * (1 - r / 560) ** 1.6)
        gd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(29, 78, 216, alpha))
    img = Image.alpha_composite(img, glow)

    d = ImageDraw.Draw(img)
    for x in range(0, WIDTH, 72):
        d.line([(x, 0), (x, HEIGHT)], fill=GRID_COL + (130,), width=1)
    for y in range(0, HEIGHT, 72):
        d.line([(0, y), (WIDTH, y)], fill=GRID_COL + (130,), width=1)
    return img


def make_particles(seed: int = 42, count: int = 26) -> list[dict]:
    rng = random.Random(seed)
    colors = [(59, 130, 246), (34, 197, 94), (249, 115, 22)]
    return [
        {
            "x": rng.uniform(30, WIDTH - 30),
            "y": rng.uniform(80, HEIGHT - 80),
            "r": rng.randint(2, 4),
            "vx": rng.uniform(-7, 7),
            "vy": rng.uniform(-14, -5),
            "col": rng.choice(colors),
            "alpha": rng.randint(100, 200),
        }
        for _ in range(count)
    ]


def draw_chrome(draw: ImageDraw.ImageDraw, scene_idx: int, total_scenes: int, t: float, particles: list[dict]) -> None:
    for p in particles:
        px = (p["x"] + p["vx"] * t) % WIDTH
        py = (p["y"] + p["vy"] * t) % HEIGHT
        r = p["r"]
        draw.ellipse((px - r, py - r, px + r, py + r), fill=p["col"] + (p["alpha"],))

    # Top-left brand pill
    draw.rounded_rectangle((56, 76, 404, 138), radius=30, fill=CARD_DARK + (240,), outline=BLUE, width=2)
    draw.text((88, 89), "NeuroGrid Media", font=font(FONT_MONO_BOLD, 30), fill=BLUE)

    # Top-right progress dots + scene number
    draw.text((WIDTH - 148, 90), f"{scene_idx + 1:02d}/{total_scenes:02d}", font=font(FONT_MONO_BOLD, 28), fill=WHITE)
    dot_x, dot_y = WIDTH - 340, 106
    for i in range(total_scenes):
        if i == scene_idx:
            draw.rounded_rectangle((dot_x, dot_y - 7, dot_x + 36, dot_y + 7), radius=7, fill=BLUE)
            dot_x += 48
        else:
            col = ORANGE if i < scene_idx else (71, 85, 105)
            draw.ellipse((dot_x, dot_y - 7, dot_x + 14, dot_y + 7), fill=col)
            dot_x += 26


def draw_caption_pill(draw: ImageDraw.ImageDraw, chunks: list[dict], t: float) -> None:
    """Fixed font size, auto-fit pill width with 40px padding both sides, centered at 80% height.
    Instant switch (no crossfade), never two captions visible together.
    """
    active = None
    for c in chunks:
        if c["start"] <= t < c["end"]:
            active = c
            break
    if active is None and chunks:
        active = chunks[-1] if t >= chunks[-1]["end"] else chunks[0]
    if not active:
        return

    f_cap = font(FONT_SANS_BOLD, 48)
    words = active["words"]
    full_str = " ".join(w["word"] for w in words)
    bb = draw.textbbox((0, 0), full_str, font=f_cap)
    tw = bb[2] - bb[0]
    th = bb[3] - bb[1]

    cy = int(HEIGHT * 0.80)
    pad_x = 40
    pad_y = 26
    x0 = (WIDTH - tw) // 2 - pad_x
    x1 = (WIDTH + tw) // 2 + pad_x
    y0 = cy - th // 2 - pad_y
    y1 = cy + th // 2 + pad_y

    draw.rounded_rectangle((x0, y0, x1, y1), radius=28, fill=CARD_DARK + (248,), outline=BLUE, width=3)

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


def draw_centered_text(draw: ImageDraw.ImageDraw, text: str, y: int, f: ImageFont.FreeTypeFont, fill: tuple) -> None:
    bb = draw.textbbox((0, 0), text, font=f)
    tw = bb[2] - bb[0]
    draw.text(((WIDTH - tw) // 2, y), text, font=f, fill=fill)


def draw_heading_two_tone(draw: ImageDraw.ImageDraw, left: str, right: str, y: int, size: int, accent: tuple) -> None:
    f = font(FONT_SANS_BOLD, size)
    w1 = draw.textbbox((0, 0), left + " ", font=f)[2]
    w2 = draw.textbbox((0, 0), right, font=f)[2]
    x = (WIDTH - (w1 + w2)) // 2
    draw.text((x, y), left + " ", font=f, fill=accent)
    draw.text((x + w1, y), right, font=f, fill=WHITE)


def draw_scene_1_hook(draw: ImageDraw.ImageDraw, local_t: float) -> None:
    # Clean frame at 0.0s: no half-slid or duplicated card!
    # Hook card occupies top zone (y=195..465)
    draw.rounded_rectangle((64, 195, WIDTH - 64, 465), radius=32, fill=CARD_RED + (248,), outline=ORANGE, width=4)
    draw_centered_text(draw, "90% BUSINESS DM ME", 252, font(FONT_SANS_BOLD, 62), ORANGE)
    draw_centered_text(draw, "CUSTOMERS KHO RAHE!", 348, font(FONT_SANS_BOLD, 56), WHITE)

    # Tall DM Inbox card fills middle to ~74% (y=515..1405)
    draw.rounded_rectangle((64, 515, WIDTH - 64, 1405), radius=34, fill=CARD_DARK + (248,), outline=BLUE, width=3)
    draw.ellipse((106, 558, 126, 578), fill=RED)
    draw.ellipse((138, 558, 158, 578), fill=YELLOW)
    draw.ellipse((170, 558, 190, 578), fill=GREEN)
    draw.text((WIDTH - 295, 550), "DM INBOX", font=font(FONT_MONO_BOLD, 32), fill=BLUE)
    draw.line([(64, 614), (WIDTH - 64, 614)], fill=BLUE_DARK, width=2)

    rows = [
        ("Riya S.", "Price kya hai?", "11:42 PM", RED, "No Reply"),
        ("Amit K.", "Available hai?", "11:50 PM", ORANGE, "9 Hrs Late"),
        ("Neha M.", "Link bhej do!", "12:15 AM", RED, "Missed"),
        ("Karan P.", "Book slot?", "08:30 AM", YELLOW, "Pending"),
    ]
    ry = 656
    for name, msg, ts, badge_col, status_text in rows:
        draw.rounded_rectangle((104, ry, WIDTH - 104, ry + 152), radius=24, fill=(14, 29, 54, 255), outline=(30, 58, 108), width=2)
        draw.ellipse((134, ry + 36, 214, ry + 116), fill=BLUE_DARK, outline=BLUE, width=2)
        draw.text((158, ry + 54), name[0], font=font(FONT_SANS_BOLD, 40), fill=WHITE)
        draw.text((242, ry + 32), name, font=font(FONT_SANS_BOLD, 38), fill=WHITE)
        draw.text((242, ry + 84), msg, font=font(FONT_SANS, 32), fill=MUTED)
        draw.text((WIDTH - 295, ry + 26), ts, font=font(FONT_MONO_BOLD, 24), fill=MUTED)
        draw.rounded_rectangle((WIDTH - 320, ry + 72, WIDTH - 130, ry + 124), radius=14, fill=badge_col + (40,), outline=badge_col, width=2)
        bb = draw.textbbox((0, 0), status_text, font=font(FONT_MONO_BOLD, 24))
        stw = bb[2] - bb[0]
        draw.text((WIDTH - 225 - stw // 2, ry + 83), status_text, font=font(FONT_MONO_BOLD, 24), fill=badge_col)
        ry += 178


def draw_scene_2_challenge(draw: ImageDraw.ImageDraw, local_t: float) -> None:
    s = ease_out_cubic(local_t / 0.25)
    dx_l = int((1 - s) * -120)
    dx_r = int((1 - s) * 120)

    draw_heading_two_tone(draw, "SMART", "VS SLOW REPLY", 215, 62, GREEN)
    draw_centered_text(draw, "DM automation ka asli farak dekho", 308, font(FONT_SANS, 38), MUTED)

    # Green card (left) - tall full-height fill (y=395..1405)
    draw.rounded_rectangle((64 + dx_l, 395, 505 + dx_l, 1405), radius=34, fill=CARD_GREEN + (248,), outline=GREEN, width=4)
    draw.rounded_rectangle((96 + dx_l, 445, 473 + dx_l, 520), radius=20, fill=GREEN + (35,), outline=GREEN, width=2)
    draw.text((114 + dx_l, 466), "10% SMART BRANDS", font=font(FONT_SANS_BOLD, 30), fill=GREEN)
    draw.text((104 + dx_l, 585), "2 Sec", font=font(FONT_SANS_BOLD, 92), fill=GREEN)
    draw.text((104 + dx_l, 705), "Instant Reply", font=font(FONT_SANS_BOLD, 42), fill=WHITE)
    draw.line([(104 + dx_l, 785), (465 + dx_l, 785)], fill=GREEN, width=2)
    for idx, line in enumerate(["Auto price share", "Link sent 24/7", "Hot leads booked", "3x more sales"]):
        draw.text((104 + dx_l, 845 + idx * 115), "+  " + line, font=font(FONT_SANS_BOLD, 34), fill=WHITE)

    # Red card (right) - tall full-height fill (y=395..1405)
    draw.rounded_rectangle((575 + dx_r, 395, WIDTH - 64 + dx_r, 1405), radius=34, fill=CARD_RED + (248,), outline=RED, width=4)
    draw.rounded_rectangle((607 + dx_r, 445, 984 + dx_r, 520), radius=20, fill=RED + (35,), outline=RED, width=2)
    draw.text((632 + dx_r, 466), "90% SLOW BRANDS", font=font(FONT_SANS_BOLD, 30), fill=RED)
    draw.text((615 + dx_r, 585), "9 Hrs", font=font(FONT_SANS_BOLD, 92), fill=RED)
    draw.text((615 + dx_r, 705), "Manual Reply", font=font(FONT_SANS_BOLD, 42), fill=WHITE)
    draw.line([(615 + dx_r, 785), (976 + dx_r, 785)], fill=RED, width=2)
    for idx, line in enumerate(["Late night missed", "Buyer moved on", "Zero follow-up", "Lost ad budget"]):
        draw.text((615 + dx_r, 845 + idx * 115), "x  " + line, font=font(FONT_SANS_BOLD, 34), fill=WHITE)

    # Yellow VS circle between
    cx, cy, r = WIDTH // 2, 900, 66
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=YELLOW, outline=BG_DARK, width=6)
    draw_centered_text(draw, "VS", cy - 28, font(FONT_SANS_BOLD, 50), BG_DARK)


def draw_scene_3_question(draw: ImageDraw.ImageDraw, local_t: float) -> None:
    draw_heading_two_tone(draw, "ASLI", "QUESTION!", 215, 66, ORANGE)

    draw.rounded_rectangle((64, 330, WIDTH - 64, 650), radius=34, fill=CARD_DARK + (248,), outline=BLUE, width=3)
    draw_centered_text(draw, "DM automation ka sabse", 412, font(FONT_SANS_BOLD, 54), WHITE)
    draw_centered_text(draw, "bada fayda kya hai?", 505, font(FONT_SANS_BOLD, 58), GREEN)

    options = [
        ("A", "Instant reply 24/7"),
        ("B", "Sirf office hours reply"),
        ("C", "Zyada followers milenge"),
    ]
    oy = 720
    for idx, (letter, text) in enumerate(options):
        appear = idx * 0.55
        if local_t < appear:
            continue
        os_ = ease_out_cubic((local_t - appear) / 0.25)
        odx = int((1 - os_) * 120)
        draw.rounded_rectangle((64 + odx, oy, WIDTH - 64 + odx, oy + 190), radius=28, fill=CARD_DARK + (248,), outline=BLUE, width=3)
        draw.rounded_rectangle((98 + odx, oy + 38, 210 + odx, oy + 152), radius=22, fill=BLUE)
        draw.text((132 + odx, oy + 58), letter, font=font(FONT_SANS_BOLD, 62), fill=WHITE)
        draw.text((246 + odx, oy + 66), text, font=font(FONT_SANS_BOLD, 46), fill=WHITE)
        draw.text((WIDTH - 155 + odx, oy + 58), "?", font=font(FONT_SANS_BOLD, 66), fill=YELLOW)
        oy += 226


def draw_scene_4_comment(draw: ImageDraw.ImageDraw, local_t: float) -> None:
    draw_heading_two_tone(draw, "APNA ANSWER", "COMMENT KARO!", 225, 58, GREEN)

    draw.rounded_rectangle((64, 345, WIDTH - 64, 1405), radius=34, fill=CARD_DARK + (248,), outline=BLUE, width=3)
    draw.text((112, 398), "COMMENTS", font=font(FONT_MONO_BOLD, 34), fill=BLUE)
    draw.line([(64, 464), (WIDTH - 64, 464)], fill=BLUE_DARK, width=2)

    bubbles = [
        ("R", "Rahul:", "A ya B, confuse ho gaya!"),
        ("S", "Sneha:", "Mujhe B lag raha hai"),
        ("V", "Vikram:", "C bhi ho sakta hai kya?"),
    ]
    by = 520
    for idx, (init, name, txt) in enumerate(bubbles):
        if local_t < idx * 0.4:
            continue
        draw.rounded_rectangle((108, by, WIDTH - 108, by + 185), radius=26, fill=(14, 29, 54, 255), outline=(30, 58, 108), width=2)
        draw.ellipse((140, by + 48, 226, by + 134), fill=BLUE_DARK, outline=BLUE, width=2)
        draw.text((166, by + 65), init, font=font(FONT_SANS_BOLD, 44), fill=WHITE)
        draw.text((260, by + 42), name, font=font(FONT_SANS_BOLD, 36), fill=ORANGE)
        draw.text((260, by + 98), txt, font=font(FONT_SANS, 38), fill=WHITE)
        by += 224

    cursor = "|" if int(local_t * 3) % 2 == 0 else ""
    draw.rounded_rectangle((108, 1215, WIDTH - 108, 1348), radius=30, fill=(5, 11, 24, 255), outline=GREEN, width=3)
    draw.text((148, 1256), f"Type A, B or C...{cursor}", font=font(FONT_SANS_BOLD, 40), fill=WHITE)
    draw.rounded_rectangle((WIDTH - 300, 1240, WIDTH - 130, 1322), radius=20, fill=GREEN)
    draw.text((WIDTH - 262, 1260), "POST", font=font(FONT_SANS_BOLD, 34), fill=BG_DARK)


def draw_scene_5_hint(draw: ImageDraw.ImageDraw, local_t: float) -> None:
    draw_heading_two_tone(draw, "HINT:", "YAHIN TRAP HAI!", 220, 64, ORANGE)

    draw.rounded_rectangle((64, 345, WIDTH - 64, 1405), radius=34, fill=CARD_DARK + (248,), outline=ORANGE, width=4)
    draw.text((112, 398), "ZOOM: DM RESPONSE TIME", font=font(FONT_MONO_BOLD, 32), fill=ORANGE)
    draw.line([(64, 464), (WIDTH - 64, 464)], fill=ORANGE, width=2)

    draw.rounded_rectangle((108, 540, WIDTH - 108, 820), radius=28, fill=CARD_RED + (248,), outline=RED, width=3)
    draw.text((150, 595), "Customer:  \"Price kya hai?\"", font=font(FONT_SANS_BOLD, 44), fill=WHITE)
    draw.text((150, 690), "Sent 11:42 PM  ->  No Reply", font=font(FONT_SANS_BOLD, 40), fill=RED)

    pulse = int(10 * math.sin(local_t * 6))
    cx, cy, r = WIDTH // 2, 1100, 160 + pulse
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(249, 115, 22, 38), outline=ORANGE, width=10)
    draw.line([(cx + int(r * 0.7), cy + int(r * 0.7)), (cx + int(r * 1.25), cy + int(r * 1.25))], fill=ORANGE, width=22)
    draw_centered_text(draw, "9 HRS", cy - 58, font(FONT_SANS_BOLD, 62), YELLOW)
    draw_centered_text(draw, "DELAY", cy + 16, font(FONT_SANS_BOLD, 44), WHITE)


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

    draw.rounded_rectangle((210, 200, WIDTH - 210, 410), radius=34, fill=CARD_RED + (248,), outline=badge_col, width=5)
    draw_centered_text(draw, badge_text, 248, font(FONT_SANS_BOLD, 96 if len(badge_text) == 1 else 78), badge_col)

    draw_centered_text(draw, "Aakhri mauka! Answer lock karo", 455, font(FONT_SANS_BOLD, 42), MUTED)

    options = [
        ("A", "Instant reply 24/7"),
        ("B", "Sirf office hours reply"),
        ("C", "Zyada followers milenge"),
    ]
    oy = 545
    for letter, text in options:
        draw.rounded_rectangle((64, oy, WIDTH - 64, oy + 168), radius=26, fill=CARD_DARK + (248,), outline=BLUE, width=3)
        draw.rounded_rectangle((98, oy + 32, 198, oy + 136), radius=20, fill=BLUE)
        draw.text((126, oy + 50), letter, font=font(FONT_SANS_BOLD, 56), fill=WHITE)
        draw.text((232, oy + 56), text, font=font(FONT_SANS_BOLD, 44), fill=WHITE)
        draw.text((WIDTH - 150, oy + 50), "?", font=font(FONT_SANS_BOLD, 58), fill=YELLOW)
        oy += 196

    draw.rounded_rectangle((64, 1175, WIDTH - 64, 1405), radius=30, fill=CARD_GREEN + (248,), outline=GREEN, width=3)
    draw_centered_text(draw, "Dekhte hain kitne log", 1228, font(FONT_SANS_BOLD, 48), WHITE)
    draw_centered_text(draw, "sahi nikalte hain!", 1296, font(FONT_SANS_BOLD, 52), GREEN)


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
        "-i", "-",
        "-i", str(mixed_audio),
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
        draw_chrome(draw, scene_idx, total_scenes, t, particles)

        if scene_idx == 0:
            draw_scene_1_hook(draw, local_t)
        elif scene_idx == 1:
            draw_scene_2_challenge(draw, local_t)
        elif scene_idx == 2:
            draw_scene_3_question(draw, local_t)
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
    parser = argparse.ArgumentParser(description="NeuroGrid Media polished Pillow 6-scene reel generator.")
    parser.add_argument("--topic", required=True, help="Topic name")
    parser.add_argument("--voiceover", required=True, help="Devanagari Hindi TTS script (6 sentences)")
    parser.add_argument("--captions", required=True, help="Roman Hinglish caption script (6 sentences, ASCII)")
    parser.add_argument("--model", default="base", help="faster-whisper model size")
    args = parser.parse_args()

    validate_ascii_captions(args.captions, label="captions")
    cap_sentences = split_sentences(args.captions)
    if len(cap_sentences) != 6:
        raise ValueError(f"Expected exactly 6 caption sentences (1 per scene), got {len(cap_sentences)}")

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
        chunks = build_caption_chunks(mapped_words, duration, max_words=3, max_dur=1.45)

        print("\n=== SCENE TIMINGS (FROM VOICE) ===")
        for sc in scenes:
            print(f"  Scene {sc['scene']:02d} [{sc['start']:.2f}s -> {sc['end']:.2f}s]: {sc['sentence']}")

        print("\n[5/6] Synthesizing BGM loop at -28dB with sidechain ducking...")
        generate_bgm_loop(duration, bgm_wav)
        mix_audio_with_ducking(trimmed_wav, bgm_wav, mixed_m4a)

        print("[6/6] Rendering polished 6-scene Pillow animation (1080x1920, 30fps)...")
        render_reel_frames_to_mp4(mixed_m4a, chunks, scenes, duration, output_path)

    final_duration = get_media_duration(output_path)
    size_bytes = output_path.stat().st_size
    final_gaps = detect_all_silences(output_path, noise_db="-35dB", min_dur=0.20)

    report = {
        "topic": args.topic,
        "file": str(output_path),
        "duration_seconds": round(final_duration, 2),
        "file_size_bytes": size_bytes,
        "file_size_mb": round(size_bytes / (1024 * 1024), 2),
        "voice_gaps_seconds": voice_gaps,
        "final_gaps_seconds": final_gaps,
        "scenes": scenes,
    }
    print("\n=== REEL GENERATION REPORT ===")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
