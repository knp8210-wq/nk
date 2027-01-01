#!/usr/bin/env python3
"""NeuroGrid Media US/EU English Viral Reel Generator (100% JSON-Driven).

Reads all script text, hook lines, options, fake comments, and visual card data
from approved_script.json (default). Nothing is hardcoded in code.

Strict 60/30/10 theme:
- 60% Deep Navy: #00005C (depth shades #00003A, #06064A, #0A0A7A)
- 30% Cyan:      #2FD9E0 (light cyan #CFF7FA)
- 10% Orange:    #FF5500 (gradient end #FF8A3D)
ZERO green, red, yellow, or pink anywhere.

Voice: en-US-ChristopherNeural, rate +20%, pitch +2Hz.
"""

import argparse
import asyncio
import json
import math
import random
import re
import shutil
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
VOICE = "en-US-ChristopherNeural"
RATE = "+20%"
PITCH = "+2Hz"
REPO_DIR = Path(__file__).resolve().parent
EXPORT_DIR = REPO_DIR / "Export"
SCRIPTS_DIR = REPO_DIR / "scripts"

FONT_SANS_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_MONO_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"

# Strict 60/30/10 Palette
NAVY = (0, 0, 92)             # #00005C
NAVY_DEEP = (0, 0, 58)        # #00003A
NAVY_MID = (6, 6, 74)         # #06064A
NAVY_CARD = (10, 10, 122)     # #0A0A7A
NAVY_DIM = (22, 26, 72)       # dim navy-grey for secondary side
NAVY_GRID = (18, 56, 118)

CYAN = (47, 217, 224)         # #2FD9E0
CYAN_LIGHT = (207, 247, 250)  # #CFF7FA
CYAN_DARK = (16, 86, 108)

ORANGE = (255, 85, 0)         # #FF5500
ORANGE_LIGHT = (255, 138, 61) # #FF8A3D
ORANGE_BG = (58, 22, 10)

WHITE = (255, 255, 255)
DIM_TEXT = (140, 154, 186)

STOPWORDS = {"a", "an", "the", "in", "on", "of", "to", "for", "and", "or", "is", "your", "you", "this", "that"}
FORBIDDEN_NON_DM_RE = re.compile(r"\b(dms?|inbox|midnight|reply delay)\b", re.IGNORECASE)


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, max(12, int(size)))


def ease_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def ease_out_bounce(x: float) -> float:
    x = max(0.0, min(1.0, x))
    if x < 0.65:
        return (x / 0.65) ** 2
    t = (x - 0.65) / 0.35
    return 1.0 - 0.14 * math.sin(t * math.pi)


def fit_font(draw: ImageDraw.ImageDraw, text: str, path: str, max_size: int, max_width: int) -> ImageFont.FreeTypeFont:
    size = max_size
    while size >= 22:
        f = font(path, size)
        bb = draw.textbbox((0, 0), text, font=f)
        if bb[2] - bb[0] <= max_width:
            return f
        size -= 2
    return font(path, 22)


def flatten_strings(obj) -> list[str]:
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, list):
        out = []
        for x in obj:
            out.extend(flatten_strings(x))
        return out
    if isinstance(obj, dict):
        out = []
        for v in obj.values():
            out.extend(flatten_strings(v))
        return out
    return []


def validate_script_json(data: dict) -> None:
    """Safety check before render: required fields, title-topic match, and non-DM leak check."""
    required = [
        "date", "topic", "title", "hook_lines", "scene_lines",
        "options", "fake_comments", "visual_cards", "cta", "caption", "hashtags",
    ]
    missing = [k for k in required if k not in data]
    if missing:
        raise ValueError(f"Script JSON missing required fields: {missing}")

    if len(data["scene_lines"]) != 6:
        raise ValueError(f"Expected exactly 6 scene_lines, got {len(data['scene_lines'])}")

    for key in ("A", "B", "C"):
        if key not in data["options"]:
            raise ValueError(f"options missing key '{key}'")

    # Check title words overlap topic words
    topic_words = {w for w in re.findall(r"[a-z0-9]+", data["topic"].lower()) if w not in STOPWORDS}
    title_words = {w for w in re.findall(r"[a-z0-9]+", data["title"].lower()) if w not in STOPWORDS}
    overlap = topic_words & title_words
    if not overlap:
        raise ValueError(
            f"Safety check failed: title words {sorted(title_words)} do not match "
            f"topic words {sorted(topic_words)}."
        )

    # If topic is NOT DM automation, forbid DM/inbox/midnight/reply delay words
    is_dm_topic = bool(re.search(r"\bdms?\b", data["topic"], re.IGNORECASE))
    if not is_dm_topic:
        all_text = " ".join(flatten_strings([
            data["title"], data["hook_lines"], data["scene_lines"],
            data["options"], data["fake_comments"], data["visual_cards"],
        ]))
        hits = sorted({m.group(0).lower() for m in FORBIDDEN_NON_DM_RE.finditer(all_text)})
        if hits:
            raise ValueError(
                f"MISMATCH SAFETY CHECK FAILED! Topic is '{data['topic']}' (not DM automation), "
                f"but script/cards contain DM words: {hits}. Stopping before render."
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
        "stop_periods=-1:stop_duration=0.18:stop_threshold=-38dB,"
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
    segments, _ = model.transcribe(audio, language="en", word_timestamps=True)
    ts: list[tuple[float, float]] = []
    for seg in segments:
        if seg.words:
            for w in seg.words:
                s = max(0.0, float(w.start))
                e = max(s + 0.05, float(w.end))
                ts.append((s, e))
    return ts


def map_sentences_and_words(
    scene_sentences: list[str],
    whisper_ts: list[tuple[float, float]],
    duration: float,
) -> tuple[list[dict], list[dict]]:
    all_words: list[str] = []
    sent_ranges: list[tuple[int, int, str]] = []
    for sent in scene_sentences:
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
        for wi in range(s_i, e_i):
            mapped_words[wi]["scene"] = idx

    return mapped_words, scenes


def build_caption_chunks(words: list[dict], scenes: list[dict], max_words: int = 3, max_dur: float = 1.45) -> list[dict]:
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


def detect_longest_silence(media_path: Path, noise_db: str = "-35dB", min_dur: float = 0.20) -> tuple[float, list[float]]:
    res = subprocess.run(
        ["ffmpeg", "-i", str(media_path), "-af", f"silencedetect=noise={noise_db}:d={min_dur}", "-f", "null", "-"],
        text=True, capture_output=True,
    )
    gaps = [round(float(m.group(1)), 3) for m in re.finditer(r"silence_duration:\s*([0-9.]+)", res.stderr)]
    return (max(gaps) if gaps else 0.0), gaps


def build_base_background() -> Image.Image:
    img = Image.new("RGBA", (WIDTH, HEIGHT), NAVY_DEEP + (255,))
    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    cx, cy = WIDTH // 2, HEIGHT // 2 - 40
    for r in range(600, 0, -24):
        alpha = int(24 * (1 - r / 600) ** 1.6)
        gd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=CYAN + (alpha,))
    for r in range(360, 0, -20):
        alpha = int(20 * (1 - r / 360) ** 1.8)
        gd.ellipse((cx - r, 310 - r, cx + r, 310 + r), fill=ORANGE + (alpha,))
    img = Image.alpha_composite(img, glow)
    d = ImageDraw.Draw(img)
    for x in range(0, WIDTH, 72):
        d.line([(x, 0), (x, HEIGHT)], fill=NAVY_GRID + (140,), width=1)
    for y in range(0, HEIGHT, 72):
        d.line([(0, y), (WIDTH, y)], fill=NAVY_GRID + (140,), width=1)
    return img


def make_particles(seed: int = 101, count: int = 32) -> list[dict]:
    rng = random.Random(seed)
    return [
        {
            "x": rng.uniform(24, WIDTH - 24),
            "y": rng.uniform(60, HEIGHT - 60),
            "r": rng.randint(2, 4),
            "vx": rng.uniform(-6, 6),
            "vy": rng.uniform(-22, -9),
            "col": CYAN if rng.random() < 0.8 else ORANGE,
        }
        for _ in range(count)
    ]


def draw_heart(draw: ImageDraw.ImageDraw, cx: int, cy: int, size: int, fill: tuple) -> None:
    r = size // 2
    draw.ellipse((cx - size, cy - r, cx, cy + r), fill=fill)
    draw.ellipse((cx, cy - r, cx + size, cy + r), fill=fill)
    draw.polygon([(cx - size, cy + 1), (cx + size, cy + 1), (cx, cy + size + r // 2)], fill=fill)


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
    prog = max(0.0, min(1.0, t / max(0.1, total_dur)))
    draw.rectangle((0, 0, WIDTH, 8), fill=NAVY_CARD)
    draw.rectangle((0, 0, int(WIDTH * prog), 8), fill=CYAN)

    for p in particles:
        px = (p["x"] + p["vx"] * t) % WIDTH
        py = (p["y"] + p["vy"] * t) % HEIGHT
        r = p["r"]
        draw.ellipse((px - r, py - r, px + r, py + r), fill=p["col"])

    draw.rounded_rectangle((56, 60, 404, 122), radius=30, fill=NAVY_MID, outline=CYAN, width=2)
    draw.text((88, 73), "NeuroGrid Media", font=font(FONT_MONO_BOLD, 30), fill=CYAN)

    draw.text((WIDTH - 148, 74), f"{scene_idx + 1:02d}/{total_scenes:02d}", font=font(FONT_MONO_BOLD, 28), fill=WHITE)
    dot_x, dot_y = WIDTH - 340, 90
    for i in range(total_scenes):
        if i == scene_idx:
            draw.rounded_rectangle((dot_x, dot_y - 7, dot_x + 36, dot_y + 7), radius=7, fill=CYAN)
            dot_x += 48
        else:
            col = ORANGE if i < scene_idx else NAVY_GRID
            draw.ellipse((dot_x, dot_y - 7, dot_x + 14, dot_y + 7), fill=col)
            dot_x += 26


def draw_caption_pill(draw: ImageDraw.ImageDraw, chunks: list[dict], t: float) -> None:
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
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    cy = int(HEIGHT * 0.84)
    pad_x, pad_y = 40, 26
    x0 = (WIDTH - tw) // 2 - pad_x
    x1 = (WIDTH + tw) // 2 + pad_x
    y0 = cy - th // 2 - pad_y
    y1 = cy + th // 2 + pad_y
    draw.rounded_rectangle((x0, y0, x1, y1), radius=28, fill=NAVY_MID, outline=CYAN, width=3)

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
        draw.text((cur_x, ty), tok, font=f_cap, fill=CYAN if wi == active_wi else WHITE)
        cur_x += draw.textbbox((0, 0), tok, font=f_cap)[2]


def float_offset(t: float) -> int:
    return int(round(4 * math.sin(t * 2.4)))


# ---------------- GENERIC JSON-DRIVEN VISUAL COMPONENTS ----------------

def draw_scene_1_hook(draw: ImageDraw.ImageDraw, data: dict, local_t: float, t: float) -> None:
    fy = float_offset(t)
    hook_lines = data["hook_lines"]
    card = data["visual_cards"]["scene_1"]

    draw.rounded_rectangle((56, 175 + fy, WIDTH - 56, 445 + fy), radius=32, fill=ORANGE_BG, outline=ORANGE, width=4)
    l1 = hook_lines[0] if len(hook_lines) > 0 else data["title"]
    l2 = hook_lines[1] if len(hook_lines) > 1 else ""
    draw_centered_text(draw, l1, 232 + fy, fit_font(draw, l1, FONT_SANS_BOLD, 64, WIDTH - 160), ORANGE)
    if l2:
        draw_centered_text(draw, l2, 328 + fy, fit_font(draw, l2, FONT_SANS_BOLD, 56, WIDTH - 160), WHITE)

    draw.rounded_rectangle((56, 490 + fy, WIDTH - 56, 1485 + fy), radius=34, fill=NAVY_MID, outline=CYAN, width=3)
    pr = 10 + int(4 * math.sin(local_t * 9))
    draw.ellipse((116 - pr - 5, 548 + fy - pr - 5, 116 + pr + 5, 548 + fy + pr + 5), outline=ORANGE, width=2)
    draw.ellipse((108, 540 + fy, 124, 556 + fy), fill=ORANGE)
    draw.text((148, 530 + fy), card["header"], font=font(FONT_MONO_BOLD, 28), fill=CYAN)
    draw.text((WIDTH - 240, 530 + fy), card.get("clock_start", ""), font=font(FONT_MONO_BOLD, 28), fill=ORANGE_LIGHT)
    draw.line([(56, 594 + fy), (WIDTH - 56, 594 + fy)], fill=CYAN_DARK, width=2)

    ry = 638
    for idx, row in enumerate(card["rows"][:4]):
        appear = 0.0 if idx == 0 else idx * 0.25
        if local_t < appear and idx > 0:
            ry += 206
            continue
        b = 1.0 if (idx == 0 and local_t == 0.0) else ease_out_bounce((local_t - appear) / 0.32)
        dy = int((1 - b) * -60)
        draw.rounded_rectangle((96, ry + dy + fy, WIDTH - 96, ry + 178 + dy + fy), radius=24, fill=NAVY_CARD, outline=CYAN_DARK, width=2)
        draw.ellipse((128, ry + 45 + dy + fy, 214, ry + 131 + dy + fy), fill=NAVY, outline=CYAN, width=2)
        draw.text((156, ry + 64 + dy + fy), row["initial"], font=font(FONT_SANS_BOLD, 44), fill=WHITE)
        draw.text((244, ry + 36 + dy + fy), row["title"], font=font(FONT_SANS_BOLD, 40), fill=WHITE)
        draw.text((244, ry + 98 + dy + fy), row["subtitle"], font=font(FONT_SANS, 34), fill=CYAN_LIGHT)
        draw.text((WIDTH - 300, ry + 30 + dy + fy), row["meta"], font=font(FONT_MONO_BOLD, 24), fill=CYAN_LIGHT)
        badge_bg = ORANGE_BG if idx < 2 else NAVY
        badge_out = ORANGE if idx < 2 else CYAN
        draw.rounded_rectangle((WIDTH - 325, ry + 84 + dy + fy, WIDTH - 122, ry + 142 + dy + fy), radius=14, fill=badge_bg, outline=badge_out, width=2)
        fb = font(FONT_MONO_BOLD, 24)
        bb = draw.textbbox((0, 0), row["status"], font=fb)
        draw.text((WIDTH - 223 - (bb[2] - bb[0]) // 2, ry + 98 + dy + fy), row["status"], font=fb, fill=WHITE)
        ry += 206


def draw_scene_2_vs(draw: ImageDraw.ImageDraw, data: dict, local_t: float, t: float) -> None:
    fy = float_offset(t)
    card = data["visual_cards"]["scene_2"]
    s = ease_out_cubic(local_t / 0.28)
    shake = int(6 * math.sin(local_t * 45)) if 0.26 <= local_t <= 0.40 else 0
    dx_l = int((1 - s) * -140) + shake
    dx_r = int((1 - s) * 140) - shake

    draw_heading_autofit(draw, card["heading_left"], card["heading_right"], 185, 62, CYAN)
    draw_centered_text(draw, card["subheading"], 278, font(FONT_SANS, 38), CYAN_LIGHT)

    left, right = card["left"], card["right"]
    draw.rounded_rectangle((56 + dx_l, 360 + fy, 505 + dx_l, 1485 + fy), radius=34, fill=NAVY_CARD, outline=CYAN, width=4)
    draw.rounded_rectangle((86 + dx_l, 410 + fy, 475 + dx_l, 488 + fy), radius=18, fill=CYAN_DARK, outline=CYAN, width=2)
    fl = fit_font(draw, left["badge"], FONT_SANS_BOLD, 28, 360)
    bbl = draw.textbbox((0, 0), left["badge"], font=fl)
    draw.text((280 + dx_l - (bbl[2] - bbl[0]) // 2, 432 + fy), left["badge"], font=fl, fill=WHITE)

    lv = min(left["metric_target"], int(local_t * max(2, left["metric_target"])))
    draw.text((96 + dx_l, 560 + fy), f"{left.get('metric_prefix', '')}{lv}{left.get('metric_suffix', '')}", font=fit_font(draw, f"{left.get('metric_prefix', '')}{left['metric_target']}{left.get('metric_suffix', '')}", FONT_SANS_BOLD, 88, 380), fill=CYAN)
    draw.text((96 + dx_l, 690 + fy), left["subtitle"], font=fit_font(draw, left["subtitle"], FONT_SANS_BOLD, 42, 370), fill=WHITE)
    draw.line([(96 + dx_l, 775 + fy), (465 + dx_l, 775 + fy)], fill=CYAN, width=2)
    for idx, line in enumerate(left["points"][:4]):
        if local_t >= idx * 0.25:
            y_row = 855 + idx * 145 + fy
            draw.line([(94 + dx_l, y_row + 16), (106 + dx_l, y_row + 28), (126 + dx_l, y_row + 6)], fill=CYAN, width=5)
            draw.text((142 + dx_l, y_row), line, font=fit_font(draw, line, FONT_SANS_BOLD, 30, 325), fill=WHITE)

    flicker = 0.7 if (int(local_t * 14) % 7 == 0 and local_t > 0.5) else 1.0
    draw.rounded_rectangle((575 + dx_r, 360 + fy, WIDTH - 56 + dx_r, 1485 + fy), radius=34, fill=NAVY_DIM, outline=ORANGE if flicker > 0.8 else NAVY_GRID, width=3)
    draw.rounded_rectangle((605 + dx_r, 410 + fy, 994 + dx_r, 488 + fy), radius=18, fill=ORANGE_BG, outline=ORANGE, width=2)
    fr = fit_font(draw, right["badge"], FONT_SANS_BOLD, 28, 360)
    bbr = draw.textbbox((0, 0), right["badge"], font=fr)
    draw.text((799 + dx_r - (bbr[2] - bbr[0]) // 2, 432 + fy), right["badge"], font=fr, fill=WHITE)

    rv = min(right["metric_target"], int(local_t * max(2, right["metric_target"])))
    draw.text((615 + dx_r, 560 + fy), f"{right.get('metric_prefix', '')}{rv}{right.get('metric_suffix', '')}", font=fit_font(draw, f"{right.get('metric_prefix', '')}{right['metric_target']}{right.get('metric_suffix', '')}", FONT_SANS_BOLD, 88, 380), fill=ORANGE)
    draw.text((615 + dx_r, 690 + fy), right["subtitle"], font=fit_font(draw, right["subtitle"], FONT_SANS_BOLD, 42, 370), fill=DIM_TEXT)
    draw.line([(615 + dx_r, 775 + fy), (984 + dx_r, 775 + fy)], fill=NAVY_GRID, width=2)
    for idx, line in enumerate(right["points"][:4]):
        if local_t >= idx * 0.25:
            y_row = 855 + idx * 145 + fy
            txt = "x  " + line
            draw.text((612 + dx_r, y_row), txt, font=fit_font(draw, txt, FONT_SANS_BOLD, 28, 355), fill=DIM_TEXT)

    pulse = int(6 * math.sin(local_t * 7))
    cx, cy, r = WIDTH // 2, 920 + fy, 68 + pulse
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=ORANGE, outline=NAVY_DEEP, width=6)
    draw_centered_text(draw, "VS", cy - 28, font(FONT_SANS_BOLD, 50), WHITE)


def draw_scene_3_options(draw: ImageDraw.ImageDraw, data: dict, local_t: float, t: float, option_times: tuple[float, float, float]) -> None:
    fy = float_offset(t)
    card = data["visual_cards"]["scene_3"]
    draw_heading_autofit(draw, card["heading_left"], card["heading_right"], 185, 66, ORANGE)

    draw.rounded_rectangle((56, 300 + fy, WIDTH - 56, 610 + fy), radius=34, fill=NAVY_CARD, outline=CYAN, width=3)
    draw_centered_text(draw, card["question_line1"], 380 + fy, fit_font(draw, card["question_line1"], FONT_SANS_BOLD, 54, WIDTH - 160), WHITE)
    draw_centered_text(draw, card["question_line2"], 476 + fy, fit_font(draw, card["question_line2"], FONT_SANS_BOLD, 60, WIDTH - 160), CYAN)

    opts = [(k, data["options"][k]) for k in ("A", "B", "C")]
    t_a, t_b, t_c = option_times
    active_opt = 2 if t >= t_c else (1 if t >= t_b else (0 if t >= t_a else -1))
    bounce = int(6 * math.sin(local_t * 8))

    oy = 685
    for idx, (letter, text) in enumerate(opts):
        is_active = (idx == active_opt)
        pad = -8 if is_active else 0
        draw.rounded_rectangle((56 + pad, oy + pad + fy, WIDTH - 56 - pad, oy + 205 - pad + fy), radius=28, fill=NAVY_MID, outline=ORANGE if is_active else CYAN, width=5 if is_active else 3)
        draw.rounded_rectangle((94, oy + 42 + fy, 214, oy + 162 + fy), radius=22, fill=ORANGE if is_active else CYAN)
        draw.text((130, oy + 64 + fy), letter, font=font(FONT_SANS_BOLD, 66), fill=WHITE if is_active else NAVY_DEEP)
        draw.text((252, oy + 72 + fy), text, font=fit_font(draw, text, FONT_SANS_BOLD, 44, 560), fill=WHITE)
        draw.text((WIDTH - 155, oy + 62 + fy + (bounce if is_active else 0)), "?", font=font(FONT_SANS_BOLD, 68), fill=CYAN)
        if is_active:
            tr = 28 + int(10 * abs(math.sin(local_t * 6)))
            draw.ellipse((WIDTH - 230 - tr, oy + 102 + fy - tr, WIDTH - 230 + tr, oy + 102 + fy + tr), outline=CYAN_LIGHT, width=3)
        oy += 250

    draw.rounded_rectangle((310, 1440, WIDTH - 310, 1500), radius=30, fill=ORANGE_BG, outline=ORANGE, width=2)
    draw_centered_text(draw, card["prompt"], 1455, font(FONT_MONO_BOLD, 28), WHITE)


def draw_scene_4_comments(draw: ImageDraw.ImageDraw, data: dict, local_t: float, t: float) -> None:
    fy = float_offset(t)
    card = data["visual_cards"]["scene_4"]
    draw_heading_autofit(draw, card["heading_left"], card["heading_right"], 195, 58, CYAN)

    draw.rounded_rectangle((56, 315 + fy, WIDTH - 56, 1425 + fy), radius=34, fill=NAVY_MID, outline=CYAN, width=3)
    draw.text((104, 368 + fy), card["header"], font=font(FONT_MONO_BOLD, 34), fill=CYAN)
    draw.text((WIDTH - 365, 372 + fy), card["prompt"], font=font(FONT_MONO_BOLD, 24), fill=ORANGE_LIGHT)
    draw.line([(56, 434 + fy), (WIDTH - 56, 434 + fy)], fill=CYAN_DARK, width=2)

    by = 488
    for idx, c in enumerate(data["fake_comments"][:3]):
        appear = idx * 0.35
        if local_t < appear:
            by += 235
            continue
        b = ease_out_bounce((local_t - appear) / 0.30)
        dy = int((1 - b) * 45)
        draw.rounded_rectangle((100, by + dy + fy, WIDTH - 100, by + 190 + dy + fy), radius=26, fill=NAVY_CARD, outline=CYAN_DARK, width=2)
        draw.ellipse((134, by + 50 + dy + fy, 224, by + 140 + dy + fy), fill=NAVY, outline=CYAN, width=2)
        draw.text((162, by + 68 + dy + fy), c["initial"], font=font(FONT_SANS_BOLD, 44), fill=WHITE)
        draw.text((258, by + 44 + dy + fy), f"{c['name']}:", font=font(FONT_SANS_BOLD, 38), fill=CYAN)
        draw.text((258, by + 102 + dy + fy), c["text"], font=fit_font(draw, c["text"], FONT_SANS, 40, 580), fill=WHITE)
        hy = by + 95 + dy + fy - int((local_t * 35 + idx * 20) % 45)
        draw_heart(draw, WIDTH - 156, hy, 12, CYAN)
        by += 235

    cursor = "|" if int(local_t * 3) % 2 == 0 else ""
    draw.rounded_rectangle((100, 1245 + fy, WIDTH - 100, 1380 + fy), radius=30, fill=NAVY_DEEP, outline=CYAN, width=3)
    draw.text((142, 1286 + fy), f"Answer: {cursor}", font=font(FONT_SANS_BOLD, 44), fill=WHITE)
    pp = int(4 * math.sin(local_t * 8))
    draw.rounded_rectangle((WIDTH - 315 - pp, 1268 + fy - pp, WIDTH - 125 + pp, 1356 + fy + pp), radius=20, fill=ORANGE)
    draw.text((WIDTH - 270, 1290 + fy), "POST", font=font(FONT_SANS_BOLD, 36), fill=WHITE)
    draw_centered_text(draw, "v  v  v", 1455 + int(8 * math.sin(local_t * 8)), font(FONT_MONO_BOLD, 28), ORANGE)


def draw_scene_5_hint(draw: ImageDraw.ImageDraw, data: dict, local_t: float, t: float) -> None:
    fy = float_offset(t)
    card = data["visual_cards"]["scene_5"]
    draw_heading_autofit(draw, card["heading_left"], card["heading_right"], 195, 62, ORANGE)

    draw.rounded_rectangle((56, 315 + fy, WIDTH - 56, 1465 + fy), radius=34, fill=NAVY_MID, outline=ORANGE, width=4)
    draw.text((104, 368 + fy), card["header"], font=font(FONT_MONO_BOLD, 30), fill=ORANGE_LIGHT)
    draw.text((WIDTH - 350, 370 + fy), card["prompt"], font=font(FONT_MONO_BOLD, 24), fill=CYAN)
    draw.line([(56, 434 + fy), (WIDTH - 56, 434 + fy)], fill=ORANGE, width=2)

    draw.rounded_rectangle((100, 515 + fy, WIDTH - 100, 815 + fy), radius=28, fill=ORANGE_BG, outline=ORANGE, width=3)
    draw.text((144, 575 + fy), card["box_title"], font=fit_font(draw, card["box_title"], FONT_SANS_BOLD, 44, 790), fill=WHITE)
    draw.text((144, 675 + fy), card["box_subtitle"], font=fit_font(draw, card["box_subtitle"], FONT_SANS_BOLD, 40, 790), fill=ORANGE_LIGHT)

    sweep = ease_out_cubic(local_t / 0.75)
    cx = int(260 + (WIDTH // 2 - 260) * sweep)
    cy = 1125 + fy
    r = 175 + int(10 * math.sin(local_t * 7))
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=NAVY_CARD, outline=ORANGE, width=10)
    draw.line([(cx + int(r * 0.7), cy + int(r * 0.7)), (cx + int(r * 1.25), cy + int(r * 1.25))], fill=ORANGE, width=24)

    cv = min(card["counter_target"], int(local_t * max(2, card["counter_target"])))
    draw_centered_text(draw, f"{cv}{card['counter_suffix']}", cy - 64, font(FONT_SANS_BOLD, 68), CYAN)
    draw_centered_text(draw, card["counter_label"], cy + 20, font(FONT_SANS_BOLD, 46), WHITE)


def draw_scene_6_countdown(draw: ImageDraw.ImageDraw, data: dict, local_t: float, scene_dur: float, t: float) -> None:
    fy = float_offset(t)
    card = data["visual_cards"]["scene_6"]
    progress = local_t / max(0.1, scene_dur)
    if progress < 0.22:
        badge_text, badge_col = "3", CYAN
    elif progress < 0.44:
        badge_text, badge_col = "2", ORANGE_LIGHT
    elif progress < 0.66:
        badge_text, badge_col = "1", ORANGE
    else:
        badge_text, badge_col = "TIME IS UP!", ORANGE

    if 0.66 <= progress <= 0.78:
        draw.rectangle((0, 0, WIDTH - 1, HEIGHT - 1), outline=ORANGE, width=18)

    draw.rounded_rectangle((190, 175 + fy, WIDTH - 190, 395 + fy), radius=34, fill=ORANGE_BG, outline=badge_col, width=5)
    draw_centered_text(draw, badge_text, 228 + fy, font(FONT_SANS_BOLD, 102 if len(badge_text) == 1 else 74), badge_col)
    draw_centered_text(draw, card["subtext"], 442 + fy, font(FONT_SANS_BOLD, 42), CYAN_LIGHT)

    opts = [(k, data["options"][k]) for k in ("A", "B", "C")]
    shake = int(5 * math.sin(local_t * 28)) if progress >= 0.66 else 0
    oy = 530
    for letter, text in opts:
        draw.rounded_rectangle((56 + shake, oy + fy, WIDTH - 56 + shake, oy + 190 + fy), radius=26, fill=NAVY_MID, outline=CYAN, width=3)
        draw.rounded_rectangle((94 + shake, oy + 38 + fy, 206 + shake, oy + 150 + fy), radius=20, fill=CYAN)
        draw.text((126 + shake, oy + 58 + fy), letter, font=font(FONT_SANS_BOLD, 58), fill=NAVY_DEEP)
        draw.text((242 + shake, oy + 64 + fy), text, font=fit_font(draw, text, FONT_SANS_BOLD, 44, 560), fill=WHITE)
        draw.text((WIDTH - 150 + shake, oy + 58 + fy), "?", font=font(FONT_SANS_BOLD, 62), fill=CYAN)
        oy += 225

    draw.rounded_rectangle((56, 1240 + fy, WIDTH - 56, 1485 + fy), radius=30, fill=NAVY_CARD, outline=CYAN, width=3)
    draw_centered_text(draw, card["end_line1"], 1296 + fy, fit_font(draw, card["end_line1"], FONT_SANS_BOLD, 44, WIDTH - 160), WHITE)
    draw_centered_text(draw, card["end_line2"], 1372 + fy, fit_font(draw, card["end_line2"], FONT_SANS_BOLD, 48, WIDTH - 160), CYAN)


def render_reel_frames_to_mp4(
    data: dict,
    mixed_audio: Path,
    chunks: list[dict],
    scenes: list[dict],
    option_times: tuple[float, float, float],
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
            draw_scene_1_hook(draw, data, local_t, t)
        elif scene_idx == 1:
            draw_scene_2_vs(draw, data, local_t, t)
        elif scene_idx == 2:
            draw_scene_3_options(draw, data, local_t, t, option_times)
        elif scene_idx == 3:
            draw_scene_4_comments(draw, data, local_t, t)
        elif scene_idx == 4:
            draw_scene_5_hint(draw, data, local_t, t)
        else:
            draw_scene_6_countdown(draw, data, local_t, scene_dur, t)

        cap_layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        cap_draw = ImageDraw.Draw(cap_layer, "RGBA")
        draw_caption_pill(cap_draw, chunks, t)
        frame = Image.alpha_composite(frame, cap_layer)

        proc.stdin.write(frame.tobytes())

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg encoding failed with exit code {rc}")


def main() -> int:
    parser = argparse.ArgumentParser(description="NeuroGrid Media JSON-driven US/EU English Reel Generator.")
    parser.add_argument("--script-json", default=str(REPO_DIR / "approved_script.json"), help="Path to approved_script.json")
    parser.add_argument("--model", default="base", help="faster-whisper model size")
    args = parser.parse_args()

    json_path = Path(args.script_json)
    if not json_path.exists():
        raise FileNotFoundError(f"Script JSON not found: {json_path}")

    data = json.loads(json_path.read_text(encoding="utf-8"))
    validate_script_json(data)

    # Archive record copy under scripts/YYYY-MM-DD_topic.json
    SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "_", data["topic"].lower()).strip("_")[:40]
    archive_path = SCRIPTS_DIR / f"{data['date']}_{slug}.json"
    if not archive_path.exists():
        shutil.copy2(json_path, archive_path)

    scene_sentences = data["scene_lines"]
    full_script = " ".join(scene_sentences)
    output_path = get_next_output_path(EXPORT_DIR)
    print(f"[1/6] Script: {json_path} | Topic: {data['topic']}")
    print(f"      Output target: {output_path}")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        raw_tts = tmp_dir / "tts_raw.mp3"
        trimmed_wav = tmp_dir / "voice_trimmed.wav"
        bgm_wav = tmp_dir / "bgm.wav"
        mixed_m4a = tmp_dir / "mixed.m4a"

        print(f"[2/6] Generating single TTS file ({VOICE}, {RATE}, {PITCH})...")
        asyncio.run(generate_tts(full_script, raw_tts))

        print("[3/6] Trimming silences > 0.18s with 0.15s start & 0.20s end padding...")
        trim_silence_and_pad(raw_tts, trimmed_wav)
        duration = get_media_duration(trimmed_wav)

        print(f"[4/6] Extracting word timestamps with faster-whisper ({args.model}, language='en')...")
        whisper_ts = extract_whisper_timestamps(trimmed_wav, model_size=args.model)
        mapped_words, scenes = map_sentences_and_words(scene_sentences, whisper_ts, duration)
        chunks = build_caption_chunks(mapped_words, scenes, max_words=3, max_dur=1.45)

        print("\n=== SCENE TIMINGS (FROM VOICE) ===")
        for sc in scenes:
            print(f"  Scene {sc['scene']:02d} [{sc['start']:.2f}s -> {sc['end']:.2f}s]: {sc['sentence']}")

        s3_words = [w for w in mapped_words if w.get("scene") == 2]
        t_a = next((w["start"] for w in s3_words if w["word"].strip(",.").upper() == "A"), scenes[2]["start"] + 2.0)
        t_b = next((w["start"] for w in s3_words if w["word"].strip(",.").upper() == "B"), scenes[2]["start"] + 4.0)
        t_c = next((w["start"] for w in s3_words if w["word"].strip(",.").upper() == "C"), scenes[2]["start"] + 6.0)
        option_times = (t_a, t_b, t_c)
        print(f"  Option timestamps: A={t_a:.2f}s, B={t_b:.2f}s, C={t_c:.2f}s")

        print("\n[5/6] Synthesizing BGM loop at -28dB with sidechain ducking...")
        generate_bgm_loop(duration, bgm_wav)
        mix_audio_with_ducking(trimmed_wav, bgm_wav, mixed_m4a)

        print("[6/6] Rendering JSON-driven 6-scene interactive video (1080x1920, 30fps)...")
        render_reel_frames_to_mp4(data, mixed_audio=mixed_m4a, chunks=chunks, scenes=scenes, option_times=option_times, duration=duration, output_mp4=output_path)

    final_duration = get_media_duration(output_path)
    size_bytes = output_path.stat().st_size
    longest_gap, all_gaps = detect_longest_silence(output_path)

    report = {
        "profile": "US/EU English (JSON-driven)",
        "voice": f"{VOICE} ({RATE}, {PITCH})",
        "topic": data["topic"],
        "file": str(output_path),
        "duration_seconds": round(final_duration, 2),
        "file_size_mb": round(size_bytes / (1024 * 1024), 2),
        "longest_silence_seconds": round(longest_gap, 3),
        "silence_check_passed": longest_gap <= 0.3,
        "gaps_seconds": all_gaps,
    }
    print("\n=== REEL GENERATION REPORT ===")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
