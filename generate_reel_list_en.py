#!/usr/bin/env python3
"""NeuroGrid Media 12-Scene List/How-To Reel Generator (55-65s, JSON-Driven).

Strict 60/30/10 palette:
- Deep Navy: #00005C (#00003A, #06064A, #0A0A7A)
- Cyan:      #2FD9E0 (#CFF7FA)
- Orange:    #FF5500 (#FF8A3D)
Voice: en-US-ChristopherNeural, rate +12%, pitch +2Hz.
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
RATE = "+12%"
PITCH = "+2Hz"
REPO_DIR = Path(__file__).resolve().parent
EXPORT_DIR = REPO_DIR / "Export"
SCRIPTS_DIR = REPO_DIR / "scripts"

FONT_SANS_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_MONO_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"

NAVY = (0, 0, 92)
NAVY_DEEP = (0, 0, 58)
NAVY_MID = (6, 6, 74)
NAVY_CARD = (10, 10, 122)
NAVY_GRID = (18, 56, 118)
CYAN = (47, 217, 224)
CYAN_LIGHT = (207, 247, 250)
CYAN_DARK = (16, 86, 108)
ORANGE = (255, 85, 0)
ORANGE_LIGHT = (255, 138, 61)
ORANGE_BG = (58, 22, 10)
WHITE = (255, 255, 255)


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, max(12, int(size)))


def ease_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def fit_font(draw: ImageDraw.ImageDraw, text: str, path: str, max_size: int, max_width: int) -> ImageFont.FreeTypeFont:
    size = max_size
    while size >= 22:
        f = font(path, size)
        bb = draw.textbbox((0, 0), text, font=f)
        if bb[2] - bb[0] <= max_width:
            return f
        size -= 2
    return font(path, 22)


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
        "stop_periods=-1:stop_duration=0.25:stop_threshold=-38dB,"
        "areverse,"
        "silenceremove=start_periods=1:start_duration=0.05:start_threshold=-40dB,"
        "areverse,"
        "adelay=150|150,"
        "apad=pad_dur=0.20"
    )
    run_cmd([
        "ffmpeg", "-y", "-i", str(input_audio),
        "-af", af_filter, "-ar", "44100", "-ac", "1", str(output_wav),
    ])


def get_media_duration(path: Path) -> float:
    return float(run_cmd([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path),
    ], capture=True).stdout.strip())


def extract_whisper_timestamps(audio_path: Path, model_size: str = "base") -> list[tuple[float, float]]:
    import numpy as np
    pcm = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(audio_path), "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
        check=True, capture_output=True,
    ).stdout
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(np.frombuffer(pcm, dtype=np.float32), language="en", word_timestamps=True)
    ts: list[tuple[float, float]] = []
    for seg in segments:
        if seg.words:
            for w in seg.words:
                s = max(0.0, float(w.start))
                ts.append((s, max(s + 0.05, float(w.end))))
    return ts


def map_sentences_and_words(scene_lines: list[str], whisper_ts: list[tuple[float, float]], duration: float):
    all_words: list[str] = []
    sent_ranges: list[tuple[int, int, str]] = []
    for sent in scene_lines:
        sw = sent.split()
        s_i = len(all_words)
        all_words.extend(sw)
        sent_ranges.append((s_i, len(all_words), sent))

    n_words, n_ts = len(all_words), len(whisper_ts)
    mapped_words: list[dict] = []
    if n_ts >= 2:
        for i, word in enumerate(all_words):
            ti = min(n_ts - 1, int(round(i * (n_ts - 1) / max(1, n_words - 1))))
            s, e = whisper_ts[ti]
            if mapped_words and s < mapped_words[-1]["start"] + 0.05:
                s = mapped_words[-1]["start"] + 0.05
            mapped_words.append({"word": word, "start": s, "end": max(e, s + 0.08)})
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
        "-filter_complex", fc, "-map", "[out]", "-c:a", "aac", "-b:a", "192k", str(output_m4a),
    ])


def detect_longest_silence(media_path: Path, noise_db: str = "-35dB", min_dur: float = 0.20) -> float:
    res = subprocess.run(
        ["ffmpeg", "-i", str(media_path), "-af", f"silencedetect=noise={noise_db}:d={min_dur}", "-f", "null", "-"],
        text=True, capture_output=True,
    )
    gaps = [float(m.group(1)) for m in re.finditer(r"silence_duration:\s*([0-9.]+)", res.stderr)]
    return max(gaps) if gaps else 0.0


def build_base_background() -> Image.Image:
    img = Image.new("RGBA", (WIDTH, HEIGHT), NAVY_DEEP + (255,))
    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    cx, cy = WIDTH // 2, HEIGHT // 2 - 40
    for r in range(600, 0, -24):
        gd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=CYAN + (int(22 * (1 - r / 600) ** 1.6),))
    img = Image.alpha_composite(img, glow)
    d = ImageDraw.Draw(img)
    for x in range(0, WIDTH, 72):
        d.line([(x, 0), (x, HEIGHT)], fill=NAVY_GRID + (140,), width=1)
    for y in range(0, HEIGHT, 72):
        d.line([(0, y), (WIDTH, y)], fill=NAVY_GRID + (140,), width=1)
    return img


def make_particles(seed: int = 202, count: int = 30) -> list[dict]:
    rng = random.Random(seed)
    return [
        {"x": rng.uniform(24, WIDTH - 24), "y": rng.uniform(60, HEIGHT - 60),
         "r": rng.randint(2, 4), "vx": rng.uniform(-6, 6), "vy": rng.uniform(-22, -9),
         "col": CYAN if rng.random() < 0.8 else ORANGE}
        for _ in range(count)
    ]


def draw_centered_text(draw, text: str, y: int, f, fill) -> None:
    bb = draw.textbbox((0, 0), text, font=f)
    draw.text(((WIDTH - (bb[2] - bb[0])) // 2, y), text, font=f, fill=fill)


def draw_chrome(draw, scene_idx: int, total_scenes: int, t: float, total_dur: float, particles) -> None:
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

    # Compact 12 progress dots
    dot_x = WIDTH - 418
    for i in range(total_scenes):
        if i == scene_idx:
            draw.rounded_rectangle((dot_x, 84, dot_x + 26, 98), radius=7, fill=CYAN)
            dot_x += 32
        else:
            col = ORANGE if i < scene_idx else NAVY_GRID
            draw.ellipse((dot_x, 85, dot_x + 12, 97), fill=col)
            dot_x += 20


def draw_caption_pill(draw, chunks, t: float) -> None:
    active = next((c for c in chunks if c["start"] <= t < c["end"]), None)
    if active is None and chunks and t >= chunks[-1]["end"]:
        active = chunks[-1]
    if not active:
        return
    f_cap = font(FONT_SANS_BOLD, 46)
    words = active["words"]
    full_str = " ".join(w["word"] for w in words)
    bb = draw.textbbox((0, 0), full_str, font=f_cap)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    cy = int(HEIGHT * 0.84)
    draw.rounded_rectangle(((WIDTH - tw) // 2 - 40, cy - th // 2 - 26, (WIDTH + tw) // 2 + 40, cy + th // 2 + 26),
                           radius=28, fill=NAVY_MID, outline=CYAN, width=3)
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


def draw_scene(draw, sc_data: dict, local_t: float, scene_dur: float, t: float) -> None:
    fy = int(round(4 * math.sin(t * 2.4)))
    beat = sc_data["beat"]
    s = ease_out_cubic(local_t / 0.30)

    if beat == "hook":
        draw.rounded_rectangle((64, 240 + fy, WIDTH - 64, 580 + fy), radius=34, fill=ORANGE_BG, outline=ORANGE, width=5)
        draw_centered_text(draw, sc_data["card_title"], 315 + fy, fit_font(draw, sc_data["card_title"], FONT_SANS_BOLD, 74, WIDTH - 180), ORANGE)
        draw_centered_text(draw, sc_data["card_subtitle"], 430 + fy, fit_font(draw, sc_data["card_subtitle"], FONT_SANS_BOLD, 56, WIDTH - 180), WHITE)
        hrs = min(10, int(local_t * 6))
        draw.rounded_rectangle((120, 680 + fy, WIDTH - 120, 1280 + fy), radius=34, fill=NAVY_CARD, outline=CYAN, width=4)
        draw_centered_text(draw, f"{hrs}", 790 + fy, font(FONT_SANS_BOLD, 190), CYAN)
        draw_centered_text(draw, "HOURS BURNED / WEEK", 1060 + fy, font(FONT_SANS_BOLD, 44), CYAN_LIGHT)

    elif beat == "problem":
        draw_centered_text(draw, "WHAT MANUAL WORK", 220 + fy, font(FONT_SANS_BOLD, 60), ORANGE)
        draw_centered_text(draw, "COSTS YOU DAILY", 300 + fy, font(FONT_SANS_BOLD, 56), WHITE)
        oy = 470
        for idx, item in enumerate(sc_data["items"]):
            if local_t < idx * 0.25:
                oy += 290
                continue
            dx = int((1 - ease_out_cubic((local_t - idx * 0.25) / 0.28)) * 120)
            draw.rounded_rectangle((64 + dx, oy + fy, WIDTH - 64 + dx, oy + 230 + fy), radius=28, fill=ORANGE_BG, outline=ORANGE, width=3)
            draw.ellipse((110 + dx, oy + 72 + fy, 196 + dx, oy + 158 + fy), fill=ORANGE)
            draw.text((138 + dx, oy + 88 + fy), "!", font=font(FONT_SANS_BOLD, 52), fill=WHITE)
            draw.text((236 + dx, oy + 90 + fy), item, font=fit_font(draw, item, FONT_SANS_BOLD, 48, 690), fill=WHITE)
            oy += 290

    elif beat == "promise":
        draw_centered_text(draw, "AUTOMATE THESE 3", 215 + fy, font(FONT_SANS_BOLD, 62), CYAN)
        draw_centered_text(draw, "THIS WEEK", 295 + fy, font(FONT_SANS_BOLD, 54), WHITE)
        # Checklist card
        oy = 440
        for idx, item in enumerate(sc_data["items"]):
            draw.rounded_rectangle((64, oy + fy, WIDTH - 64, oy + 170 + fy), radius=26, fill=NAVY_CARD, outline=CYAN, width=3)
            if local_t >= idx * 0.35:
                draw.line([(112, oy + 88 + fy), (128, oy + 106 + fy), (156, oy + 68 + fy)], fill=CYAN, width=7)
            draw.text((196, oy + 60 + fy), f"0{idx + 1}.  {item}", font=font(FONT_SANS_BOLD, 46), fill=WHITE)
            oy += 210
        # Mini weekly calendar filling
        draw_centered_text(draw, "THIS WEEK'S SETUP", 1115 + fy, font(FONT_MONO_BOLD, 30), CYAN_LIGHT)
        days = ["M", "T", "W", "T", "F", "S", "S"]
        bx = 98
        for i, d_lbl in enumerate(days):
            filled = local_t >= i * 0.3
            draw.rounded_rectangle((bx, 1180 + fy, bx + 110, 1310 + fy), radius=18, fill=CYAN_DARK if filled else NAVY_MID, outline=CYAN if filled else NAVY_GRID, width=3)
            draw.text((bx + 40, 1222 + fy), d_lbl, font=font(FONT_SANS_BOLD, 42), fill=WHITE)
            bx += 128

    elif beat == "title_card":
        dy = int((1 - s) * 80)
        draw.rounded_rectangle((84, 380 + dy + fy, WIDTH - 84, 1220 + dy + fy), radius=38, fill=NAVY_CARD, outline=CYAN, width=5)
        draw.rounded_rectangle((WIDTH // 2 - 120, 470 + dy + fy, WIDTH // 2 + 120, 620 + dy + fy), radius=30, fill=ORANGE_BG, outline=ORANGE, width=4)
        draw_centered_text(draw, sc_data["number"], 502 + dy + fy, font(FONT_SANS_BOLD, 80), ORANGE)
        draw_centered_text(draw, sc_data["title"], 720 + dy + fy, fit_font(draw, sc_data["title"], FONT_SANS_BOLD, 78, WIDTH - 220), WHITE)
        draw_centered_text(draw, sc_data["subtitle"], 880 + dy + fy, fit_font(draw, sc_data["subtitle"], FONT_SANS_BOLD, 46, WIDTH - 220), CYAN_LIGHT)

    elif beat in ("demo_flow", "demo_hook"):
        draw_centered_text(draw, "HOW IT WORKS", 220 + fy, font(FONT_SANS_BOLD, 60), CYAN)
        # Top card
        draw.rounded_rectangle((96, 360 + fy, WIDTH - 96, 650 + fy), radius=30, fill=NAVY_CARD, outline=CYAN, width=3)
        draw_centered_text(draw, sc_data["from_label"], 418 + fy, font(FONT_MONO_BOLD, 32), CYAN)
        draw_centered_text(draw, sc_data["from_text"], 500 + fy, fit_font(draw, sc_data["from_text"], FONT_SANS_BOLD, 58, WIDTH - 260), WHITE)
        # Animated flow arrow
        ay = 710 + int(16 * math.sin(local_t * 6))
        draw.line([(WIDTH // 2, 680 + fy), (WIDTH // 2, 820 + fy)], fill=ORANGE, width=10)
        draw.polygon([(WIDTH // 2 - 28, 795 + ay // 10 + fy), (WIDTH // 2 + 28, 795 + ay // 10 + fy), (WIDTH // 2, 855 + fy)], fill=ORANGE)
        # Bottom card
        draw.rounded_rectangle((96, 885 + fy, WIDTH - 96, 1175 + fy), radius=30, fill=NAVY_MID, outline=ORANGE if beat == "demo_hook" else CYAN, width=4)
        draw_centered_text(draw, sc_data["to_label"], 943 + fy, font(FONT_MONO_BOLD, 32), ORANGE_LIGHT if beat == "demo_hook" else CYAN)
        draw_centered_text(draw, sc_data["to_text"], 1025 + fy, fit_font(draw, sc_data["to_text"], FONT_SANS_BOLD, 58, WIDTH - 260), WHITE)
        if beat == "demo_hook":
            draw.rounded_rectangle((84, 1255 + fy, WIDTH - 84, 1385 + fy), radius=26, fill=ORANGE_BG, outline=ORANGE, width=4)
            draw_centered_text(draw, sc_data["hook_badge"], 1298 + fy, fit_font(draw, sc_data["hook_badge"], FONT_SANS_BOLD, 40, WIDTH - 220), WHITE)

    elif beat == "quiz":
        draw_centered_text(draw, "QUICK QUIZ!", 210 + fy, font(FONT_SANS_BOLD, 64), ORANGE)
        draw_centered_text(draw, "Which one first?", 295 + fy, font(FONT_SANS_BOLD, 52), WHITE)
        opts = [(k, sc_data["options"][k]) for k in ("A", "B", "C")]
        active = int((local_t / max(0.1, scene_dur)) * 3)
        oy = 460
        for idx, (letter, text) in enumerate(opts):
            is_act = (idx == min(2, active))
            draw.rounded_rectangle((64, oy + fy, WIDTH - 64, oy + 210 + fy), radius=28, fill=NAVY_MID, outline=ORANGE if is_act else CYAN, width=5 if is_act else 3)
            draw.rounded_rectangle((100, oy + 44 + fy, 220, oy + 164 + fy), radius=22, fill=ORANGE if is_act else CYAN)
            draw.text((136, oy + 66 + fy), letter, font=font(FONT_SANS_BOLD, 66), fill=WHITE if is_act else NAVY_DEEP)
            draw.text((258, oy + 76 + fy), text, font=font(FONT_SANS_BOLD, 50), fill=WHITE)
            oy += 265

    elif beat == "recap":
        draw_centered_text(draw, "ALL 3 TOGETHER", 220 + fy, font(FONT_SANS_BOLD, 64), CYAN)
        oy = 390
        for item in sc_data["items"]:
            draw.rounded_rectangle((64, oy + fy, WIDTH - 64, oy + 180 + fy), radius=28, fill=NAVY_CARD, outline=CYAN, width=3)
            draw.line([(108, oy + 92 + fy), (124, oy + 110 + fy), (154, oy + 72 + fy)], fill=CYAN, width=7)
            draw.text((192, oy + 66 + fy), item, font=fit_font(draw, item, FONT_SANS_BOLD, 44, 730), fill=WHITE)
            oy += 225
        hrs = min(sc_data["counter_target"], int(local_t * 6))
        draw.rounded_rectangle((120, 1110 + fy, WIDTH - 120, 1380 + fy), radius=32, fill=ORANGE_BG, outline=ORANGE, width=4)
        draw_centered_text(draw, f"{hrs}", 1145 + fy, font(FONT_SANS_BOLD, 110), ORANGE)
        draw_centered_text(draw, sc_data["counter_label"], 1290 + fy, font(FONT_SANS_BOLD, 42), WHITE)

    elif beat == "cta":
        draw.rounded_rectangle((64, 340 + fy, WIDTH - 64, 1260 + fy), radius=38, fill=NAVY_CARD, outline=CYAN, width=4)
        draw_centered_text(draw, "WANT THE", 440 + fy, font(FONT_SANS_BOLD, 64), WHITE)
        draw_centered_text(draw, "SETUP CHECKLIST?", 530 + fy, font(FONT_SANS_BOLD, 64), CYAN)
        pp = int(6 * math.sin(local_t * 7))
        draw.rounded_rectangle((110 - pp, 700 + fy - pp, WIDTH - 110 + pp, 880 + fy + pp), radius=34, fill=ORANGE)
        draw_centered_text(draw, sc_data["cta_button"], 756 + fy, fit_font(draw, sc_data["cta_button"], FONT_SANS_BOLD, 56, WIDTH - 280), WHITE)
        draw_centered_text(draw, sc_data["cta_sub"], 980 + fy, font(FONT_SANS_BOLD, 52), CYAN_LIGHT)
        draw_centered_text(draw, "NeuroGrid Media", 1110 + fy, font(FONT_MONO_BOLD, 38), CYAN)


def main() -> int:
    parser = argparse.ArgumentParser(description="NeuroGrid Media 12-scene list/how-to reel generator.")
    parser.add_argument("--script-json", default=str(REPO_DIR / "approved_script.json"))
    parser.add_argument("--model", default="base")
    args = parser.parse_args()

    json_path = Path(args.script_json)
    data = json.loads(json_path.read_text(encoding="utf-8"))
    scene_objs = data["scenes"]
    scene_lines = [s["line"] for s in scene_objs]
    full_script = " ".join(scene_lines)

    SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    archive = SCRIPTS_DIR / f"{data['date']}_3_things_to_automate_60s.json"
    shutil.copy2(json_path, archive)

    output_path = get_next_output_path(EXPORT_DIR)
    print(f"[1/6] Output target: {output_path} | Scenes: {len(scene_objs)}")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        raw_tts = tmp_dir / "tts.mp3"
        trimmed_wav = tmp_dir / "voice.wav"
        bgm_wav = tmp_dir / "bgm.wav"
        mixed_m4a = tmp_dir / "mixed.m4a"

        print(f"[2/6] Generating single TTS file ({VOICE}, {RATE}, {PITCH})...")
        asyncio.run(generate_tts(full_script, raw_tts))

        print("[3/6] Trimming silences > 0.25s with 0.15s start & 0.20s end padding...")
        trim_silence_and_pad(raw_tts, trimmed_wav)
        duration = get_media_duration(trimmed_wav)
        print(f"      Duration: {duration:.2f}s")

        print(f"[4/6] Extracting word timestamps with faster-whisper ({args.model}, language='en')...")
        whisper_ts = extract_whisper_timestamps(trimmed_wav, model_size=args.model)
        mapped_words, scenes = map_sentences_and_words(scene_lines, whisper_ts, duration)
        chunks = build_caption_chunks(mapped_words, scenes, max_words=3, max_dur=1.45)

        print("[5/6] Synthesizing BGM loop at -28dB with sidechain ducking...")
        generate_bgm_loop(duration, bgm_wav)
        mix_audio_with_ducking(trimmed_wav, bgm_wav, mixed_m4a)

        print("[6/6] Rendering 12-scene Pillow video (1080x1920, 30fps)...")
        base_bg = build_base_background()
        particles = make_particles()
        total_frames = int(round(duration * FPS))
        proc = subprocess.Popen([
            "ffmpeg", "-y", "-f", "rawvideo", "-vcodec", "rawvideo",
            "-s", f"{WIDTH}x{HEIGHT}", "-pix_fmt", "rgba", "-r", str(FPS),
            "-i", "-", "-i", str(mixed_m4a),
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "copy", "-shortest", "-movflags", "+faststart", str(output_path),
        ], stdin=subprocess.PIPE)
        assert proc.stdin is not None
        for fi in range(total_frames):
            t = fi / FPS
            sc_idx = len(scenes) - 1
            for i, sc in enumerate(scenes):
                if sc["start"] <= t < sc["end"]:
                    sc_idx = i
                    break
            local_t = max(0.0, t - scenes[sc_idx]["start"])
            sc_dur = max(0.1, scenes[sc_idx]["end"] - scenes[sc_idx]["start"])
            frame = base_bg.copy()
            draw = ImageDraw.Draw(frame, "RGBA")
            draw_chrome(draw, sc_idx, len(scenes), t, duration, particles)
            draw_scene(draw, scene_objs[sc_idx], local_t, sc_dur, t)
            cap_layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
            draw_caption_pill(ImageDraw.Draw(cap_layer, "RGBA"), chunks, t)
            frame = Image.alpha_composite(frame, cap_layer)
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg failed")

    final_dur = get_media_duration(output_path)
    longest_gap = detect_longest_silence(output_path)
    print(json.dumps({
        "file": str(output_path),
        "duration_seconds": round(final_dur, 2),
        "file_size_mb": round(output_path.stat().st_size / (1024 * 1024), 2),
        "longest_silence_seconds": round(longest_gap, 3),
        "scenes": len(scenes),
    }, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
