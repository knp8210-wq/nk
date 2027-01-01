#!/usr/bin/env python3
"""NeuroGrid Media Viral Reel Generator (Pillow 6-Scene Animated Engine).

Renders every frame at 1080x1920, 30fps using Python Pillow and pipes raw RGBA
frames into ffmpeg for H.264 encoding. Strictly follows BRAND.md.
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
RATE = "+12%"
EXPORT_DIR = Path(__file__).resolve().parent / "Export"

FONT_SANS_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_MONO_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"

# Brand Palette
BG_DARK = (5, 11, 24)        # #050B18
GRID_COL = (18, 34, 62)      # faint grid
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
    communicate = edge_tts.Communicate(script, VOICE, rate=RATE)
    await communicate.save(str(output_mp3))


def trim_silence(input_audio: Path, output_wav: Path) -> None:
    af_filter = (
        "silenceremove="
        "start_periods=1:start_duration=0.05:start_threshold=-38dB:"
        "stop_periods=-1:stop_duration=0.22:stop_threshold=-38dB,"
        "areverse,"
        "silenceremove=start_periods=1:start_duration=0.05:start_threshold=-38dB,"
        "areverse"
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


def map_words_to_timestamps(script_words: list[str], whisper_ts: list[tuple[float, float]], duration: float) -> list[dict]:
    n = len(script_words)
    if n == 0:
        return []
    if len(whisper_ts) == n:
        return [{"word": w, "start": s, "end": e} for w, (s, e) in zip(script_words, whisper_ts)]
    step = duration / n
    return [{"word": w, "start": i * step, "end": (i + 1) * step} for i, w in enumerate(script_words)]


def build_caption_chunks(words: list[dict], duration: float, max_words: int = 3, max_dur: float = 1.45) -> list[dict]:
    """Group into continuous 3-4 word chunks; never exceed 1.5s per chunk."""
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
        "-af", f"lowpass=f=700,afade=t=in:st=0:d=0.6,afade=t=out:st={max(0.0, duration - 0.8):.3f}:d=0.8",
        str(output_wav),
    ])


def mix_audio(voice_wav: Path, bgm_wav: Path, output_m4a: Path) -> None:
    run_cmd([
        "ffmpeg", "-y", "-i", str(voice_wav), "-i", str(bgm_wav),
        "-filter_complex",
        "[0:a]volume=1.0[v];[1:a]volume=0.22[m];[v][m]amix=inputs=2:duration=first:dropout_transition=0[out]",
        "-map", "[out]", "-c:a", "aac", "-b:a", "192k",
        str(output_m4a),
    ])


def detect_longest_silence(media_path: Path, noise_db: str = "-35dB", min_dur: float = 0.25) -> float:
    res = subprocess.run(
        ["ffmpeg", "-i", str(media_path), "-af", f"silencedetect=noise={noise_db}:d={min_dur}", "-f", "null", "-"],
        text=True, capture_output=True,
    )
    durations = [float(m.group(1)) for m in re.finditer(r"silence_duration:\s*([0-9.]+)", res.stderr)]
    return max(durations) if durations else 0.0


def build_base_background() -> Image.Image:
    """Pre-render static dark navy background + faint grid + soft center blue glow."""
    img = Image.new("RGBA", (WIDTH, HEIGHT), BG_DARK + (255,))
    # Soft blue radial glow in center
    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    cx, cy = WIDTH // 2, HEIGHT // 2 - 60
    for r in range(520, 0, -20):
        alpha = int(18 * (1 - r / 520) ** 1.6)
        gd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(29, 78, 216, alpha))
    img = Image.alpha_composite(img, glow)

    # Faint grid lines
    d = ImageDraw.Draw(img)
    for x in range(0, WIDTH, 72):
        d.line([(x, 0), (x, HEIGHT)], fill=GRID_COL + (130,), width=1)
    for y in range(0, HEIGHT, 72):
        d.line([(0, y), (WIDTH, y)], fill=GRID_COL + (130,), width=1)
    return img


def make_particles(seed: int = 42, count: int = 28) -> list[dict]:
    rng = random.Random(seed)
    colors = [(59, 130, 246), (34, 197, 94), (249, 115, 22)]
    return [
        {
            "x": rng.uniform(30, WIDTH - 30),
            "y": rng.uniform(80, HEIGHT - 80),
            "r": rng.randint(2, 5),
            "vx": rng.uniform(-8, 8),
            "vy": rng.uniform(-16, -6),
            "col": rng.choice(colors),
            "alpha": rng.randint(110, 220),
        }
        for _ in range(count)
    ]


def draw_chrome(draw: ImageDraw.ImageDraw, scene_idx: int, total_scenes: int, t: float, particles: list[dict]) -> None:
    # Drifting glowing particles
    for p in particles:
        px = (p["x"] + p["vx"] * t) % WIDTH
        py = (p["y"] + p["vy"] * t) % HEIGHT
        r = p["r"]
        draw.ellipse((px - r, py - r, px + r, py + r), fill=p["col"] + (p["alpha"],))

    # Top-left brand pill
    draw.rounded_rectangle((56, 86, 404, 148), radius=30, fill=CARD_DARK + (235,), outline=BLUE, width=2)
    f_brand = font(FONT_MONO_BOLD, 30)
    draw.text((88, 99), "NeuroGrid Media", font=f_brand, fill=BLUE)

    # Top-right progress dots + scene number
    f_num = font(FONT_MONO_BOLD, 28)
    label = f"{scene_idx + 1:02d}/{total_scenes:02d}"
    draw.text((WIDTH - 148, 100), label, font=f_num, fill=WHITE)

    dot_x = WIDTH - 340
    dot_y = 116
    for i in range(total_scenes):
        if i == scene_idx:
            draw.rounded_rectangle((dot_x, dot_y - 7, dot_x + 36, dot_y + 7), radius=7, fill=BLUE)
            dot_x += 48
        else:
            col = ORANGE if i < scene_idx else (71, 85, 105)
            draw.ellipse((dot_x, dot_y - 7, dot_x + 14, dot_y + 7), fill=col)
            dot_x += 26


def draw_caption_pill(draw: ImageDraw.ImageDraw, chunks: list[dict], t: float) -> None:
    active = None
    for c in chunks:
        if c["start"] <= t <= c["end"]:
            active = c
            break
    if active is None and chunks:
        active = chunks[-1] if t > chunks[-1]["end"] else chunks[0]
    if not active:
        return

    f_cap = font(FONT_SANS_BOLD, 50)
    words = active["words"]
    texts = [w["word"] for w in words]
    full_str = " ".join(texts)
    bbox = draw.textbbox((0, 0), full_str, font=f_cap)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]

    cy = int(HEIGHT * 0.78)
    pad_x, pad_y = 44, 24
    x0 = max(48, (WIDTH - tw) // 2 - pad_x)
    x1 = min(WIDTH - 48, (WIDTH + tw) // 2 + pad_x)
    y0 = cy - th // 2 - pad_y
    y1 = cy + th // 2 + pad_y
    draw.rounded_rectangle((x0, y0, x1, y1), radius=26, fill=CARD_DARK + (245,), outline=BLUE, width=3)

    # Which word is active?
    active_wi = 0
    for wi, w in enumerate(words):
        if w["start"] <= t <= w["end"]:
            active_wi = wi
            break
        if t > w["end"]:
            active_wi = wi

    cur_x = (WIDTH - tw) // 2
    ty = cy - th // 2 - 4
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
    s = ease_out_cubic(local_t / 0.30)
    dx = int((1 - s) * -180)

    # Big red/orange hook card near top
    draw.rounded_rectangle((64 + dx, 230, WIDTH - 64 + dx, 470), radius=30, fill=CARD_RED + (245,), outline=ORANGE, width=4)
    draw_centered_text(draw, "90% BUSINESS DM ME", 272, font(FONT_SANS_BOLD, 62), ORANGE)
    draw_centered_text(draw, "CUSTOMERS KHO RAHE!", 360, font(FONT_SANS_BOLD, 56), WHITE)

    # Main visual card: DM Inbox Mockup
    dx2 = int((1 - s) * 180)
    draw.rounded_rectangle((64 + dx2, 540, WIDTH - 64 + dx2, 1300), radius=32, fill=CARD_DARK + (245,), outline=BLUE, width=3)
    draw.ellipse((104 + dx2, 578, 122 + dx2, 596), fill=RED)
    draw.ellipse((134 + dx2, 578, 152 + dx2, 596), fill=YELLOW)
    draw.ellipse((164 + dx2, 578, 182 + dx2, 596), fill=GREEN)
    draw.text((WIDTH - 290 + dx2, 572), "DM INBOX", font=font(FONT_MONO_BOLD, 30), fill=BLUE)
    draw.line([(64 + dx2, 628), (WIDTH - 64 + dx2, 628)], fill=BLUE_DARK, width=2)

    rows = [
        ("Riya S.", "Price kya hai?", "11:42 PM", RED, "UNREAD"),
        ("Amit K.", "Available hai?", "11:50 PM", ORANGE, "WAIT 9H"),
        ("Neha M.", "Link bhej do!", "12:15 AM", RED, "LOST"),
        ("Karan P.", "Book slot?", "08:30 AM", YELLOW, "PENDING"),
    ]
    ry = 670
    for name, msg, ts, badge_col, status in rows:
        draw.rounded_rectangle((106 + dx2, ry, WIDTH - 106 + dx2, ry + 122), radius=20, fill=(14, 29, 54, 255), outline=(30, 58, 108), width=2)
        draw.ellipse((132 + dx2, ry + 26, 200 + dx2, ry + 94), fill=BLUE_DARK, outline=BLUE, width=2)
        draw.text((153 + dx2, ry + 41), name[0], font=font(FONT_SANS_BOLD, 34), fill=WHITE)
        draw.text((226 + dx2, ry + 24), name, font=font(FONT_SANS_BOLD, 34), fill=WHITE)
        draw.text((226 + dx2, ry + 68), msg, font=font(FONT_SANS, 30), fill=MUTED)
        draw.text((WIDTH - 275 + dx2, ry + 20), ts, font=font(FONT_MONO_BOLD, 24), fill=MUTED)
        draw.rounded_rectangle((WIDTH - 280 + dx2, ry + 62, WIDTH - 132 + dx2, ry + 100), radius=12, fill=badge_col + (45,), outline=badge_col, width=2)
        draw.text((WIDTH - 262 + dx2, ry + 67), status, font=font(FONT_MONO_BOLD, 22), fill=badge_col)
        ry += 148


def draw_scene_2_challenge(draw: ImageDraw.ImageDraw, local_t: float) -> None:
    s = ease_out_cubic(local_t / 0.30)
    dx_l = int((1 - s) * -220)
    dx_r = int((1 - s) * 220)

    draw_heading_two_tone(draw, "SMART", "VS SLOW REPLY", 250, 58, GREEN)
    draw_centered_text(draw, "DM automation ka asli farak dekho", 336, font(FONT_SANS, 36), MUTED)

    # Green card (left)
    draw.rounded_rectangle((64 + dx_l, 450, 505 + dx_l, 1260), radius=32, fill=CARD_GREEN + (245,), outline=GREEN, width=4)
    draw.rounded_rectangle((104 + dx_l, 496, 465 + dx_l, 560), radius=18, fill=GREEN + (40,), outline=GREEN, width=2)
    draw.text((130 + dx_l, 509), "10% SMART BRANDS", font=font(FONT_SANS_BOLD, 28), fill=GREEN)
    draw.text((104 + dx_l, 610), "2 Sec", font=font(FONT_SANS_BOLD, 88), fill=GREEN)
    draw.text((104 + dx_l, 720), "Instant Reply", font=font(FONT_SANS_BOLD, 40), fill=WHITE)
    for idx, line in enumerate(["Auto price share", "Link sent 24/7", "Hot leads booked", "3x more sales"]):
        draw.text((104 + dx_l, 820 + idx * 80), "+  " + line, font=font(FONT_SANS_BOLD, 32), fill=WHITE)

    # Red card (right)
    draw.rounded_rectangle((575 + dx_r, 450, WIDTH - 64 + dx_r, 1260), radius=32, fill=CARD_RED + (245,), outline=RED, width=4)
    draw.rounded_rectangle((615 + dx_r, 496, 976 + dx_r, 560), radius=18, fill=RED + (40,), outline=RED, width=2)
    draw.text((645 + dx_r, 509), "90% TIME WASTE", font=font(FONT_SANS_BOLD, 28), fill=RED)
    draw.text((615 + dx_r, 610), "9 Hrs", font=font(FONT_SANS_BOLD, 88), fill=RED)
    draw.text((615 + dx_r, 720), "Manual Reply", font=font(FONT_SANS_BOLD, 40), fill=WHITE)
    for idx, line in enumerate(["Late night missed", "Buyer moved on", "Zero follow-up", "Lost ad budget"]):
        draw.text((615 + dx_r, 820 + idx * 80), "x  " + line, font=font(FONT_SANS_BOLD, 32), fill=WHITE)

    # Yellow VS circle between
    cx, cy, r = WIDTH // 2, 855, 62
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=YELLOW, outline=BG_DARK, width=6)
    draw_centered_text(draw, "VS", cy - 26, font(FONT_SANS_BOLD, 48), BG_DARK)


def draw_scene_3_question(draw: ImageDraw.ImageDraw, local_t: float) -> None:
    s = ease_out_cubic(local_t / 0.30)
    dy = int((1 - s) * 80)

    draw_heading_two_tone(draw, "ASLI", "QUESTION!", 240, 62, ORANGE)

    # Question card
    draw.rounded_rectangle((64, 340 + dy, WIDTH - 64, 620 + dy), radius=30, fill=CARD_DARK + (245,), outline=BLUE, width=3)
    draw_centered_text(draw, "DM automation ka sabse", 405 + dy, font(FONT_SANS_BOLD, 50), WHITE)
    draw_centered_text(draw, "bada fayda kya hai?", 485 + dy, font(FONT_SANS_BOLD, 54), GREEN)

    options = [
        ("A", "Instant 2 sec reply"),
        ("B", "Free followers gain"),
        ("C", "Blue tick milega"),
    ]
    oy = 700
    for idx, (letter, text) in enumerate(options):
        appear = idx * 0.65
        if local_t < appear:
            continue
        os_ = ease_out_cubic((local_t - appear) / 0.28)
        odx = int((1 - os_) * 160)
        draw.rounded_rectangle((64 + odx, oy, WIDTH - 64 + odx, oy + 150), radius=26, fill=CARD_DARK + (245,), outline=BLUE, width=3)
        draw.rounded_rectangle((96 + odx, oy + 28, 190 + odx, oy + 122), radius=20, fill=BLUE)
        draw.text((124 + odx, oy + 42), letter, font=font(FONT_SANS_BOLD, 54), fill=WHITE)
        draw.text((228 + odx, oy + 48), text, font=font(FONT_SANS_BOLD, 44), fill=WHITE)
        draw.text((WIDTH - 150 + odx, oy + 42), "?", font=font(FONT_SANS_BOLD, 58), fill=YELLOW)
        oy += 186


def draw_scene_4_comment(draw: ImageDraw.ImageDraw, local_t: float) -> None:
    s = ease_out_cubic(local_t / 0.30)
    dx = int((1 - s) * -180)

    draw_heading_two_tone(draw, "APNA ANSWER", "COMMENT KARO!", 260, 56, GREEN)

    # Comment box mockup card
    draw.rounded_rectangle((64 + dx, 410, WIDTH - 64 + dx, 1240), radius=32, fill=CARD_DARK + (245,), outline=BLUE, width=3)
    draw.text((112 + dx, 456), "COMMENTS", font=font(FONT_MONO_BOLD, 32), fill=BLUE)
    draw.line([(64 + dx, 514), (WIDTH - 64 + dx, 514)], fill=BLUE_DARK, width=2)

    bubbles = [
        ("R", "Rahul:", "Option A lag raha hai!"),
        ("S", "Sneha:", "Mere hisaab se A ya C?"),
        ("V", "Vikram:", "Definitely instant reply!"),
    ]
    by = 560
    for idx, (init, name, txt) in enumerate(bubbles):
        if local_t < idx * 0.45:
            continue
        draw.rounded_rectangle((108 + dx, by, WIDTH - 108 + dx, by + 130), radius=22, fill=(14, 29, 54, 255), outline=(30, 58, 108), width=2)
        draw.ellipse((136 + dx, by + 28, 210 + dx, by + 102), fill=BLUE_DARK, outline=BLUE, width=2)
        draw.text((159 + dx, by + 43), init, font=font(FONT_SANS_BOLD, 36), fill=WHITE)
        draw.text((238 + dx, by + 26), name, font=font(FONT_SANS_BOLD, 32), fill=ORANGE)
        draw.text((238 + dx, by + 70), txt, font=font(FONT_SANS, 34), fill=WHITE)
        by += 156

    # Input bar with blinking cursor
    cursor = "|" if int(local_t * 3) % 2 == 0 else ""
    draw.rounded_rectangle((108 + dx, 1060, WIDTH - 108 + dx, 1175), radius=28, fill=(5, 11, 24, 255), outline=GREEN, width=3)
    draw.text((146 + dx, 1094), f"Type A, B or C...{cursor}", font=font(FONT_SANS_BOLD, 36), fill=WHITE)
    draw.rounded_rectangle((WIDTH - 290 + dx, 1082, WIDTH - 130 + dx, 1152), radius=18, fill=GREEN)
    draw.text((WIDTH - 255 + dx, 1097), "POST", font=font(FONT_SANS_BOLD, 32), fill=BG_DARK)


def draw_scene_5_hint(draw: ImageDraw.ImageDraw, local_t: float) -> None:
    s = ease_out_cubic(local_t / 0.30)
    dy = int((1 - s) * 90)

    draw_heading_two_tone(draw, "HINT:", "YAHIN TRAP HAI!", 250, 62, ORANGE)

    # Zoomed trap card
    draw.rounded_rectangle((64, 380 + dy, WIDTH - 64, 1250 + dy), radius=32, fill=CARD_DARK + (245,), outline=ORANGE, width=4)
    draw.text((112, 428 + dy), "ZOOM: DM RESPONSE TIME", font=font(FONT_MONO_BOLD, 30), fill=ORANGE)
    draw.line([(64, 484 + dy), (WIDTH - 64, 484 + dy)], fill=ORANGE, width=2)

    # Zoomed message row highlighted as trap
    draw.rounded_rectangle((108, 560 + dy, WIDTH - 108, 790 + dy), radius=24, fill=CARD_RED + (245,), outline=RED, width=3)
    draw.text((150, 600 + dy), "Customer:  \"Price kya hai?\"", font=font(FONT_SANS_BOLD, 42), fill=WHITE)
    draw.text((150, 675 + dy), "Sent at 11:42 PM  ->  No Reply", font=font(FONT_SANS_BOLD, 38), fill=RED)

    # Pulsing magnifier circle
    pulse = int(8 * math.sin(local_t * 6))
    cx, cy, r = WIDTH // 2, 995 + dy, 130 + pulse
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(249, 115, 22, 35), outline=ORANGE, width=8)
    # Magnifier handle
    draw.line([(cx + int(r * 0.7), cy + int(r * 0.7)), (cx + int(r * 1.25), cy + int(r * 1.25))], fill=ORANGE, width=18)
    draw_centered_text(draw, "9 HRS", cy - 52, font(FONT_SANS_BOLD, 54), YELLOW)
    draw_centered_text(draw, "DELAY", cy + 8, font(FONT_SANS_BOLD, 40), WHITE)


def draw_scene_6_timeup(draw: ImageDraw.ImageDraw, local_t: float, scene_dur: float) -> None:
    s = ease_out_cubic(local_t / 0.30)
    # Countdown 3, 2, 1 then TIME UP
    progress = local_t / max(0.1, scene_dur)
    if progress < 0.22:
        badge_text, badge_col = "3", YELLOW
    elif progress < 0.44:
        badge_text, badge_col = "2", ORANGE
    elif progress < 0.66:
        badge_text, badge_col = "1", RED
    else:
        badge_text, badge_col = "TIME UP!", RED

    draw.rounded_rectangle((220, 230, WIDTH - 220, 410), radius=34, fill=CARD_RED + (245,), outline=badge_col, width=5)
    draw_centered_text(draw, badge_text, 268, font(FONT_SANS_BOLD, 88 if len(badge_text) == 1 else 74), badge_col)

    draw_centered_text(draw, "Aakhri mauka! Answer lock karo", 455, font(FONT_SANS_BOLD, 40), MUTED)

    options = [
        ("A", "Instant 2 sec reply"),
        ("B", "Free followers gain"),
        ("C", "Blue tick milega"),
    ]
    oy = 545
    dx = int((1 - s) * 140)
    for letter, text in options:
        draw.rounded_rectangle((64 + dx, oy, WIDTH - 64 + dx, oy + 132), radius=24, fill=CARD_DARK + (245,), outline=BLUE, width=3)
        draw.rounded_rectangle((96 + dx, oy + 24, 180 + dx, oy + 108), radius=18, fill=BLUE)
        draw.text((120 + dx, oy + 36), letter, font=font(FONT_SANS_BOLD, 48), fill=WHITE)
        draw.text((216 + dx, oy + 42), text, font=font(FONT_SANS_BOLD, 40), fill=WHITE)
        draw.text((WIDTH - 145 + dx, oy + 36), "?", font=font(FONT_SANS_BOLD, 50), fill=YELLOW)
        oy += 160

    draw.rounded_rectangle((64, 1085, WIDTH - 64, 1265), radius=28, fill=CARD_GREEN + (245,), outline=GREEN, width=3)
    draw_centered_text(draw, "Dekhte hain kitne log", 1122, font(FONT_SANS_BOLD, 44), WHITE)
    draw_centered_text(draw, "sahi nikalte hain!", 1182, font(FONT_SANS_BOLD, 48), GREEN)


def render_reel_frames_to_mp4(
    mixed_audio: Path,
    chunks: list[dict],
    duration: float,
    output_mp4: Path,
) -> None:
    total_frames = int(round(duration * FPS))
    total_scenes = 6
    scene_dur = duration / total_scenes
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
        scene_idx = min(total_scenes - 1, int(t / scene_dur))
        local_t = t - scene_idx * scene_dur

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
    parser = argparse.ArgumentParser(description="NeuroGrid Media Pillow 6-scene reel generator.")
    parser.add_argument("--topic", required=True, help="Topic name")
    parser.add_argument("--voiceover", required=True, help="Devanagari Hindi TTS script")
    parser.add_argument("--captions", required=True, help="Roman Hinglish caption script (ASCII)")
    parser.add_argument("--model", default="base", help="faster-whisper model size")
    args = parser.parse_args()

    validate_ascii_captions(args.captions, label="captions")

    output_path = get_next_output_path(EXPORT_DIR)
    print(f"[1/6] Output target: {output_path}")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        raw_tts = tmp_dir / "tts_raw.mp3"
        trimmed_wav = tmp_dir / "voice_trimmed.wav"
        bgm_wav = tmp_dir / "bgm.wav"
        mixed_m4a = tmp_dir / "mixed.m4a"

        print("[2/6] Generating single TTS file (hi-IN-MadhurNeural, +12%)...")
        asyncio.run(generate_tts(args.voiceover, raw_tts))

        print("[3/6] Trimming silences > 0.25s...")
        trim_silence(raw_tts, trimmed_wav)
        duration = get_media_duration(trimmed_wav)
        print(f"      Trimmed audio duration: {duration:.2f}s")

        print(f"[4/6] Extracting word timestamps with faster-whisper ({args.model}, language='hi')...")
        whisper_ts = extract_whisper_timestamps(trimmed_wav, model_size=args.model)
        cap_words = args.captions.split()
        mapped = map_words_to_timestamps(cap_words, whisper_ts, duration)
        chunks = build_caption_chunks(mapped, duration, max_words=3, max_dur=1.45)
        print(f"      Caption words: {len(cap_words)} | Whisper ts: {len(whisper_ts)} | Chunks: {len(chunks)}")

        print("[5/6] Synthesizing soft background music loop and mixing...")
        generate_bgm_loop(duration, bgm_wav)
        mix_audio(trimmed_wav, bgm_wav, mixed_m4a)

        print("[6/6] Rendering 6-scene Pillow animation (1080x1920, 30fps)...")
        render_reel_frames_to_mp4(mixed_m4a, chunks, duration, output_path)

    longest_silence = detect_longest_silence(output_path)
    final_duration = get_media_duration(output_path)
    size_bytes = output_path.stat().st_size

    report = {
        "topic": args.topic,
        "file": str(output_path),
        "duration_seconds": round(final_duration, 2),
        "file_size_bytes": size_bytes,
        "file_size_mb": round(size_bytes / (1024 * 1024), 2),
        "longest_silence_seconds": round(longest_silence, 3),
        "silence_check_passed": longest_silence <= 0.3,
    }
    print("\n=== REEL GENERATION REPORT ===")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
