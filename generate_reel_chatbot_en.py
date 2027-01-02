#!/usr/bin/env python3
"""NeuroGrid Media 12-Scene 24/7 Chatbot Growth Reel (Active Charts & Live Animations).

Reuses the US/EU English pipeline & strict #00005C / #2FD9E0 / #FF5500 theme
from generate_reel_list_en.py.
"""

import asyncio
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

from generate_reel_list_en import (
    CYAN,
    CYAN_DARK,
    CYAN_LIGHT,
    EXPORT_DIR,
    FONT_MONO_BOLD,
    FONT_SANS,
    FONT_SANS_BOLD,
    FPS,
    HEIGHT,
    NAVY,
    NAVY_CARD,
    NAVY_DEEP,
    NAVY_GRID,
    NAVY_MID,
    ORANGE,
    ORANGE_BG,
    ORANGE_LIGHT,
    PITCH,
    RATE,
    REPO_DIR,
    SCRIPTS_DIR,
    VOICE,
    WHITE,
    WIDTH,
    build_base_background,
    build_caption_chunks,
    detect_longest_silence,
    draw_caption_pill,
    draw_centered_text,
    draw_chrome,
    ease_out_cubic,
    extract_whisper_timestamps,
    fit_font,
    font,
    generate_bgm_loop,
    generate_tts,
    get_media_duration,
    get_next_output_path,
    make_particles,
    map_sentences_and_words,
    mix_audio_with_ducking,
    trim_silence_and_pad,
)


def draw_chatbot_scene(draw: ImageDraw.ImageDraw, sc_idx: int, local_t: float, sc_dur: float, t: float) -> None:
    fy = int(round(4 * math.sin(t * 2.4)))
    prog = max(0.0, min(1.0, local_t / max(0.1, sc_dur)))
    s = ease_out_cubic(local_t / 0.35)

    if sc_idx == 0:  # Midnight hook
        draw.rounded_rectangle((64, 210 + fy, WIDTH - 64, 480 + fy), radius=34, fill=ORANGE_BG, outline=ORANGE, width=5)
        draw_centered_text(draw, "12:00 AM MESSAGE", 270 + fy, font(FONT_SANS_BOLD, 62), ORANGE)
        draw_centered_text(draw, "NOBODY REPLIED!", 362 + fy, font(FONT_SANS_BOLD, 58), WHITE)

        draw.rounded_rectangle((110, 560 + fy, WIDTH - 110, 1180 + fy), radius=40, fill=NAVY_CARD, outline=CYAN, width=4)
        pr = 130 + int(12 * math.sin(local_t * 6))
        cx, cy = WIDTH // 2, 830 + fy
        draw.ellipse((cx - pr, cy - pr, cx + pr, cy + pr), outline=ORANGE, width=4)
        draw.ellipse((cx - 108, cy - 108, cx + 108, cy + 108), fill=NAVY_MID, outline=CYAN, width=4)
        draw_centered_text(draw, "12:00", cy - 42, font(FONT_MONO_BOLD, 58), WHITE)
        draw_centered_text(draw, "AM", cy + 28, font(FONT_MONO_BOLD, 34), ORANGE_LIGHT)
        draw_centered_text(draw, "1 UNREAD LEAD WAITING...", 1045 + fy, font(FONT_MONO_BOLD, 34), CYAN_LIGHT)

        drop_y = int((1 - ease_out_cubic(local_t / 0.45)) * -90)
        draw.rounded_rectangle((96, 1250 + drop_y + fy, WIDTH - 96, 1410 + drop_y + fy), radius=26, fill=NAVY_MID, outline=ORANGE, width=3)
        draw.ellipse((134, 1295 + drop_y + fy, 200, 1361 + drop_y + fy), fill=ORANGE)
        draw.text((156, 1306 + drop_y + fy), "!", font=font(FONT_SANS_BOLD, 42), fill=WHITE)
        draw.text((228, 1282 + drop_y + fy), "New Buyer Inquiry", font=font(FONT_SANS_BOLD, 38), fill=WHITE)
        draw.text((228, 1336 + drop_y + fy), "\"Ready to book right now!\"", font=font(FONT_SANS, 30), fill=CYAN_LIGHT)

    elif sc_idx == 1:  # Falling bar chart: Lead Interest dropping over time
        draw_centered_text(draw, "LEAD INTEREST", 205 + fy, font(FONT_SANS_BOLD, 62), ORANGE)
        draw_centered_text(draw, "DROPS EVERY MINUTE", 285 + fy, font(FONT_SANS_BOLD, 50), WHITE)
        draw.rounded_rectangle((64, 410 + fy, WIDTH - 64, 1410 + fy), radius=34, fill=NAVY_MID, outline=CYAN, width=3)
        draw.text((112, 460 + fy), "BUYER INTENT %", font=font(FONT_MONO_BOLD, 30), fill=CYAN_LIGHT)

        bars = [("2 MIN", 0.96, CYAN), ("15 MIN", 0.68, CYAN), ("1 HR", 0.42, ORANGE_LIGHT), ("9 HRS", 0.16, ORANGE)]
        bx = 135
        base_y = 1230 + fy
        max_h = 650
        for idx, (lbl, pct, col) in enumerate(bars):
            anim = ease_out_cubic((local_t - idx * 0.25) / 0.5)
            bh = int(max_h * pct * anim)
            draw.rounded_rectangle((bx, base_y - bh, bx + 150, base_y), radius=16, fill=col)
            draw.text((bx + 32, base_y - bh - 54), f"{int(pct * 100)}%", font=font(FONT_SANS_BOLD, 36), fill=WHITE)
            draw.text((bx + 20, base_y + 26), lbl, font=font(FONT_MONO_BOLD, 30), fill=CYAN_LIGHT)
            bx += 215
        draw.line([(104, base_y), (WIDTH - 104, base_y)], fill=CYAN_DARK, width=3)

    elif sc_idx == 2:  # Upward line chart: 24/7 Growth Curve
        draw_centered_text(draw, "24/7 CHATBOT", 205 + fy, font(FONT_SANS_BOLD, 62), CYAN)
        draw_centered_text(draw, "GROWTH ON AUTOPILOT", 285 + fy, font(FONT_SANS_BOLD, 50), WHITE)
        draw.rounded_rectangle((64, 410 + fy, WIDTH - 64, 1410 + fy), radius=34, fill=NAVY_MID, outline=CYAN, width=3)
        draw.text((112, 460 + fy), "BOOKINGS TREND (LIVE)", font=font(FONT_MONO_BOLD, 30), fill=CYAN)

        pts = [(140, 1180), (310, 1080), (480, 960), (650, 770), (820, 620), (940, 520)]
        visible = max(2, int(round(2 + (len(pts) - 2) * min(1.0, prog * 1.3))))
        for gy in (600, 780, 960, 1140):
            draw.line([(110, gy + fy), (WIDTH - 110, gy + fy)], fill=NAVY_GRID, width=2)
        for i in range(visible - 1):
            x1, y1 = pts[i]
            x2, y2 = pts[i + 1]
            draw.line([(x1, y1 + fy), (x2, y2 + fy)], fill=CYAN, width=8)
        for i in range(visible):
            px, py = pts[i]
            pr = 14 + (int(5 * math.sin(local_t * 8)) if i == visible - 1 else 0)
            draw.ellipse((px - pr, py + fy - pr, px + pr, py + fy + pr), fill=ORANGE if i == visible - 1 else CYAN, outline=WHITE, width=3)
        draw_centered_text(draw, "+3.2x MORE BOOKINGS", 1265 + fy, font(FONT_SANS_BOLD, 52), ORANGE)

    elif sc_idx == 3:  # Title 01 + Speed Gauge
        draw.rounded_rectangle((74, 300 + fy, WIDTH - 74, 1340 + fy), radius=38, fill=NAVY_CARD, outline=CYAN, width=4)
        draw.rounded_rectangle((WIDTH // 2 - 110, 380 + fy, WIDTH // 2 + 110, 510 + fy), radius=26, fill=ORANGE_BG, outline=ORANGE, width=4)
        draw_centered_text(draw, "01", 408 + fy, font(FONT_SANS_BOLD, 70), ORANGE)
        draw_centered_text(draw, "INSTANT ANSWERS", 560 + fy, font(FONT_SANS_BOLD, 66), WHITE)
        draw_centered_text(draw, "At peak buying intent", 650 + fy, font(FONT_SANS_BOLD, 42), CYAN_LIGHT)
        cx, cy, r = WIDTH // 2, 1000 + fy, 200
        draw.arc((cx - r, cy - r, cx + r, cy + r), start=180, end=360, fill=NAVY_GRID, width=28)
        sweep_deg = int(180 * ease_out_cubic(prog * 1.4))
        draw.arc((cx - r, cy - r, cx + r, cy + r), start=180, end=180 + sweep_deg, fill=CYAN, width=28)
        draw_centered_text(draw, "2 SEC", cy - 20, font(FONT_SANS_BOLD, 88), ORANGE)
        draw_centered_text(draw, "AVG RESPONSE TIME", cy + 95, font(FONT_MONO_BOLD, 30), CYAN_LIGHT)

    elif sc_idx == 4:  # Live Chat Flow Demo
        draw_centered_text(draw, "LIVE CHAT DEMO", 215 + fy, font(FONT_SANS_BOLD, 60), CYAN)
        draw.rounded_rectangle((64, 340 + fy, WIDTH - 64, 1410 + fy), radius=34, fill=NAVY_MID, outline=CYAN, width=3)
        draw.text((108, 390 + fy), "24/7 ASSISTANT  •  ONLINE", font=font(FONT_MONO_BOLD, 28), fill=CYAN)
        draw.line([(64, 450 + fy), (WIDTH - 64, 450 + fy)], fill=CYAN_DARK, width=2)

        msgs = [
            (True, "Hi, what is the price?", 0.0),
            (False, "Plans start at $99/mo! Here is the link.", 0.6),
            (True, "Can I book a call tomorrow?", 1.3),
            (False, "Booked! Tomorrow 10:00 AM confirmed.", 2.0),
        ]
        my = 495
        for is_user, txt, delay in msgs:
            if local_t < delay:
                my += 215
                continue
            b = ease_out_cubic((local_t - delay) / 0.25)
            dx = int((1 - b) * (-80 if is_user else 80))
            if is_user:
                draw.rounded_rectangle((96 + dx, my + fy, 740 + dx, my + 160 + fy), radius=26, fill=NAVY_CARD, outline=CYAN, width=2)
                draw.text((130 + dx, my + 24 + fy), "CUSTOMER", font=font(FONT_MONO_BOLD, 22), fill=CYAN_LIGHT)
                draw.text((130 + dx, my + 72 + fy), txt, font=fit_font(draw, txt, FONT_SANS_BOLD, 36, 570), fill=WHITE)
            else:
                draw.rounded_rectangle((280 + dx, my + fy, WIDTH - 96 + dx, my + 160 + fy), radius=26, fill=ORANGE_BG, outline=ORANGE, width=3)
                draw.text((314 + dx, my + 24 + fy), "CHATBOT  •  2s", font=font(FONT_MONO_BOLD, 22), fill=ORANGE_LIGHT)
                draw.text((314 + dx, my + 72 + fy), txt, font=fit_font(draw, txt, FONT_SANS_BOLD, 34, 620), fill=WHITE)
            my += 215

    elif sc_idx == 5:  # Title 02 + Ticking Qualification Checklist
        draw.rounded_rectangle((74, 280 + fy, WIDTH - 74, 1380 + fy), radius=38, fill=NAVY_CARD, outline=CYAN, width=4)
        draw.rounded_rectangle((WIDTH // 2 - 110, 355 + fy, WIDTH // 2 + 110, 485 + fy), radius=26, fill=ORANGE_BG, outline=ORANGE, width=4)
        draw_centered_text(draw, "02", 383 + fy, font(FONT_SANS_BOLD, 70), ORANGE)
        draw_centered_text(draw, "AUTO QUALIFICATION", 535 + fy, fit_font(draw, "AUTO QUALIFICATION", FONT_SANS_BOLD, 62, WIDTH - 220), WHITE)
        items = ["Asks budget & timeline", "Filters out window shoppers", "Tags hot buyers instantly", "Syncs straight to CRM"]
        oy = 690
        for idx, it in enumerate(items):
            draw.rounded_rectangle((124, oy + fy, WIDTH - 124, oy + 122 + fy), radius=22, fill=NAVY_MID, outline=CYAN, width=2)
            if local_t >= idx * 0.35:
                draw.line([(160, oy + 62 + fy), (176, oy + 78 + fy), (202, oy + 46 + fy)], fill=CYAN, width=6)
            draw.text((232, oy + 40 + fy), it, font=font(FONT_SANS_BOLD, 38), fill=WHITE)
            oy += 155

    elif sc_idx == 6:  # Animated Funnel Chart + Retention Hook
        draw_centered_text(draw, "AUTOMATED FUNNEL", 205 + fy, font(FONT_SANS_BOLD, 60), CYAN)
        stages = [
            ("100 CHATS", 860, CYAN_DARK, CYAN),
            ("42 QUALIFIED", 640, NAVY_CARD, CYAN),
            ("18 BOOKED", 420, ORANGE_BG, ORANGE),
        ]
        sy = 410
        for idx, (lbl, w, bg, out) in enumerate(stages):
            anim = ease_out_cubic((local_t - idx * 0.25) / 0.4)
            cw = int(w * max(0.3, anim))
            x0 = (WIDTH - cw) // 2
            draw.rounded_rectangle((x0, sy + fy, x0 + cw, sy + 185 + fy), radius=28, fill=bg, outline=out, width=4)
            draw_centered_text(draw, lbl, sy + 64 + fy, font(FONT_SANS_BOLD, 52), WHITE)
            sy += 240
        draw.rounded_rectangle((84, 1210 + fy, WIDTH - 84, 1365 + fy), radius=28, fill=ORANGE_BG, outline=ORANGE, width=4)
        draw_centered_text(draw, "WAIT FOR #3 — MULTIPLIES REVENUE!", 1264 + fy, fit_font(draw, "WAIT FOR #3 — MULTIPLIES REVENUE!", FONT_SANS_BOLD, 42, WIDTH - 220), WHITE)

    elif sc_idx == 7:  # Title 03 + Pulsing Scale Ring
        draw.rounded_rectangle((74, 300 + fy, WIDTH - 74, 1340 + fy), radius=38, fill=NAVY_CARD, outline=CYAN, width=4)
        draw.rounded_rectangle((WIDTH // 2 - 110, 380 + fy, WIDTH // 2 + 110, 510 + fy), radius=26, fill=ORANGE_BG, outline=ORANGE, width=4)
        draw_centered_text(draw, "03", 408 + fy, font(FONT_SANS_BOLD, 70), ORANGE)
        draw_centered_text(draw, "EFFORTLESS SCALE", 560 + fy, font(FONT_SANS_BOLD, 64), WHITE)
        cx, cy = WIDTH // 2, 960 + fy
        for i, rr in enumerate((220, 175, 130)):
            p = int(8 * math.sin(local_t * 5 + i))
            draw.ellipse((cx - rr - p, cy - rr - p, cx + rr + p, cy + rr + p), outline=ORANGE if i == 2 else CYAN, width=4)
        mult = min(10, 1 + int(local_t * 4))
        draw_centered_text(draw, f"{mult}x", cy - 52, font(FONT_SANS_BOLD, 96), CYAN)
        draw_centered_text(draw, "CAPACITY, ZERO HIRING", cy + 250, font(FONT_MONO_BOLD, 30), CYAN_LIGHT)

    elif sc_idx == 8:  # Side-by-side Live Bar Chart: Manual vs 24/7 Bot
        draw_centered_text(draw, "MANUAL VS 24/7 BOT", 205 + fy, font(FONT_SANS_BOLD, 60), CYAN)
        draw_centered_text(draw, "Simultaneous chats handled", 285 + fy, font(FONT_SANS, 40), CYAN_LIGHT)
        draw.rounded_rectangle((64, 410 + fy, WIDTH - 64, 1410 + fy), radius=34, fill=NAVY_MID, outline=CYAN, width=3)
        base_y = 1230 + fy
        h_man = int(120 * ease_out_cubic(prog * 1.3))
        h_bot = int(680 * ease_out_cubic(prog * 1.2))
        draw.rounded_rectangle((170, base_y - h_man, 440, base_y), radius=20, fill=ORANGE_BG, outline=ORANGE, width=4)
        draw.text((235, base_y - h_man - 64), f"{max(1, int(10 * prog))}", font=font(FONT_SANS_BOLD, 56), fill=ORANGE)
        draw.text((192, base_y + 28), "MANUAL", font=font(FONT_MONO_BOLD, 36), fill=CYAN_LIGHT)

        draw.rounded_rectangle((620, base_y - h_bot, 890, base_y), radius=20, fill=CYAN_DARK, outline=CYAN, width=4)
        draw.text((665, base_y - h_bot - 64), f"{min(1000, int(1000 * prog))}", font=font(FONT_SANS_BOLD, 56), fill=CYAN)
        draw.text((645, base_y + 28), "24/7 BOT", font=font(FONT_MONO_BOLD, 36), fill=WHITE)
        draw.line([(104, base_y), (WIDTH - 104, base_y)], fill=CYAN_DARK, width=3)

    elif sc_idx == 9:  # Quick Quiz A/B/C
        draw_centered_text(draw, "QUICK QUIZ!", 210 + fy, font(FONT_SANS_BOLD, 64), ORANGE)
        draw_centered_text(draw, "Which hurts your business more?", 295 + fy, font(FONT_SANS_BOLD, 44), WHITE)
        opts = [("A", "Slow replies"), ("B", "Missed night leads"), ("C", "No follow-up")]
        active = min(2, int(prog * 3))
        oy = 470
        for idx, (letter, text) in enumerate(opts):
            is_act = (idx == active)
            draw.rounded_rectangle((64, oy + fy, WIDTH - 64, oy + 210 + fy), radius=28, fill=NAVY_MID, outline=ORANGE if is_act else CYAN, width=5 if is_act else 3)
            draw.rounded_rectangle((100, oy + 44 + fy, 220, oy + 164 + fy), radius=22, fill=ORANGE if is_act else CYAN)
            draw.text((136, oy + 66 + fy), letter, font=font(FONT_SANS_BOLD, 66), fill=WHITE if is_act else NAVY_DEEP)
            draw.text((258, oy + 76 + fy), text, font=font(FONT_SANS_BOLD, 48), fill=WHITE)
            oy += 265

    elif sc_idx == 10:  # Revenue Growth Bar Chart Recap
        draw_centered_text(draw, "BOOKINGS GROWTH", 205 + fy, font(FONT_SANS_BOLD, 62), CYAN)
        draw_centered_text(draw, "Double or triple your pipeline", 285 + fy, font(FONT_SANS, 40), CYAN_LIGHT)
        draw.rounded_rectangle((64, 410 + fy, WIDTH - 64, 1410 + fy), radius=34, fill=NAVY_MID, outline=CYAN, width=3)
        base_y = 1230 + fy
        cols = [("MONTH 1", 0.30, CYAN_DARK), ("MONTH 3", 0.62, CYAN), ("MONTH 6", 0.94, ORANGE)]
        bx = 140
        for idx, (lbl, pct, col) in enumerate(cols):
            bh = int(660 * pct * ease_out_cubic((local_t - idx * 0.25) / 0.45))
            draw.rounded_rectangle((bx, base_y - bh, bx + 200, base_y), radius=20, fill=col)
            mult = ["1.0x", "2.1x", "3.2x"][idx]
            draw.text((bx + 42, base_y - bh - 62), mult, font=font(FONT_SANS_BOLD, 48), fill=WHITE)
            draw.text((bx + 26, base_y + 28), lbl, font=font(FONT_MONO_BOLD, 30), fill=CYAN_LIGHT)
            bx += 280
        draw.line([(104, base_y), (WIDTH - 104, base_y)], fill=CYAN_DARK, width=3)

    else:  # CTA
        draw.rounded_rectangle((64, 340 + fy, WIDTH - 64, 1260 + fy), radius=38, fill=NAVY_CARD, outline=CYAN, width=4)
        draw_centered_text(draw, "BUILD YOUR 24/7", 440 + fy, font(FONT_SANS_BOLD, 64), WHITE)
        draw_centered_text(draw, "CHATBOT TODAY!", 530 + fy, font(FONT_SANS_BOLD, 64), CYAN)
        pp = int(6 * math.sin(local_t * 7))
        draw.rounded_rectangle((110 - pp, 700 + fy - pp, WIDTH - 110 + pp, 880 + fy + pp), radius=34, fill=ORANGE)
        draw_centered_text(draw, "COMMENT 'Neurogrid'", 756 + fy, fit_font(draw, "COMMENT 'Neurogrid'", FONT_SANS_BOLD, 56, WIDTH - 280), WHITE)
        draw_centered_text(draw, "Follow for Daily Growth Systems", 980 + fy, font(FONT_SANS_BOLD, 44), CYAN_LIGHT)
        draw_centered_text(draw, "NeuroGrid Media", 1110 + fy, font(FONT_MONO_BOLD, 38), CYAN)


def main() -> int:
    json_path = REPO_DIR / "approved_script.json"
    data = json.loads(json_path.read_text(encoding="utf-8"))
    scene_lines = [s["line"] for s in data["scenes"]]
    full_script = " ".join(scene_lines)

    SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(json_path, SCRIPTS_DIR / f"{data['date']}_24x7_automated_chatbot.json")
    output_path = get_next_output_path(EXPORT_DIR)
    print(f"[1/6] Output target: {output_path}")

    with tempfile.TemporaryDirectory() as tmp:
        td = Path(tmp)
        raw_tts, trimmed_wav, bgm_wav, mixed_m4a = td / "tts.mp3", td / "voice.wav", td / "bgm.wav", td / "mixed.m4a"
        print(f"[2/6] Generating single TTS file ({VOICE}, {RATE}, {PITCH})...")
        asyncio.run(generate_tts(full_script, raw_tts))
        print("[3/6] Trimming silences > 0.25s with 0.15s start & 0.20s end padding...")
        trim_silence_and_pad(raw_tts, trimmed_wav)
        duration = get_media_duration(trimmed_wav)
        print(f"[4/6] Extracting whisper timestamps (language='en')... Duration={duration:.2f}s")
        whisper_ts = extract_whisper_timestamps(trimmed_wav, model_size="base")
        mapped_words, scenes = map_sentences_and_words(scene_lines, whisper_ts, duration)
        chunks = build_caption_chunks(mapped_words, scenes, max_words=3, max_dur=1.45)
        print("[5/6] Synthesizing BGM loop at -28dB with sidechain ducking...")
        generate_bgm_loop(duration, bgm_wav)
        mix_audio_with_ducking(trimmed_wav, bgm_wav, mixed_m4a)
        print("[6/6] Rendering 12-scene animated charts video (1080x1920, 30fps)...")
        base_bg = build_base_background()
        particles = make_particles()
        proc = subprocess.Popen([
            "ffmpeg", "-y", "-f", "rawvideo", "-vcodec", "rawvideo",
            "-s", f"{WIDTH}x{HEIGHT}", "-pix_fmt", "rgba", "-r", str(FPS),
            "-i", "-", "-i", str(mixed_m4a),
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "copy", "-shortest", "-movflags", "+faststart", str(output_path),
        ], stdin=subprocess.PIPE)
        assert proc.stdin is not None
        for fi in range(int(round(duration * FPS))):
            t = fi / FPS
            sc_idx = next((i for i, sc in enumerate(scenes) if sc["start"] <= t < sc["end"]), len(scenes) - 1)
            local_t = max(0.0, t - scenes[sc_idx]["start"])
            sc_dur = max(0.1, scenes[sc_idx]["end"] - scenes[sc_idx]["start"])
            frame = base_bg.copy()
            draw = ImageDraw.Draw(frame, "RGBA")
            draw_chrome(draw, sc_idx, len(scenes), t, duration, particles)
            draw_chatbot_scene(draw, sc_idx, local_t, sc_dur, t)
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
