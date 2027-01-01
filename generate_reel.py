#!/usr/bin/env python3
"""NeuroGrid Media Viral Reel Generator.

Follows every permanent rule in BRAND.md:
- Single TTS file per script (edge-tts, hi-IN-MadhurNeural, rate +8%).
- Silence trimming > 0.25s with ffmpeg silenceremove.
- Word timestamps from faster-whisper on the final trimmed audio.
- Continuous captions (no blank gaps) with active word highlighted yellow.
- Soft synthesized background music loop created with ffmpeg (no downloads).
- 1080x1920, 30fps MP4 with dark animated gradient background and 3s top hook.
- Silence detection check confirming no gap > 0.3s.
- Auto-numbered output in Export/ (never overwrites).
"""

import argparse
import asyncio
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import edge_tts
from faster_whisper import WhisperModel

VOICE = "hi-IN-MadhurNeural"
RATE = "+8%"
WIDTH = 1080
HEIGHT = 1920
FPS = 30
EXPORT_DIR = Path(__file__).resolve().parent / "Export"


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
    return subprocess.run(
        cmd,
        check=True,
        text=True,
        capture_output=capture,
    )


async def generate_tts(script: str, output_mp3: Path) -> None:
    """Generate ONE single TTS audio file for the entire script."""
    communicate = edge_tts.Communicate(script, VOICE, rate=RATE)
    await communicate.save(str(output_mp3))


def trim_silence(input_audio: Path, output_wav: Path) -> None:
    """Remove any silence longer than 0.25s anywhere in the audio."""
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
        "-af", af_filter,
        "-ar", "44100", "-ac", "1",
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


def transcribe_words(audio_path: Path, model_size: str = "base") -> list[dict]:
    """Extract word-level timestamps using faster-whisper."""
    import numpy as np

    pcm = subprocess.run(
        [
            "ffmpeg", "-v", "error",
            "-i", str(audio_path),
            "-f", "f32le", "-ac", "1", "-ar", "16000", "-",
        ],
        check=True,
        capture_output=True,
    ).stdout
    audio = np.frombuffer(pcm, dtype=np.float32)

    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(audio, word_timestamps=True)
    words = []
    for seg in segments:
        if seg.words:
            for w in seg.words:
                text = w.word.strip()
                if text:
                    words.append({
                        "word": text,
                        "start": max(0.0, float(w.start)),
                        "end": max(float(w.start) + 0.05, float(w.end)),
                    })
    return words


def format_ass_time(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    cs = int(round((s - int(s)) * 100))
    if cs == 100:
        cs = 0
        s += 1
    return f"{h}:{m:02d}:{int(s):02d}.{cs:02d}"


def escape_ass_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def build_ass_subtitles(
    words: list[dict],
    hook_text: str,
    total_duration: float,
    ass_path: Path,
    chunk_size: int = 3,
) -> None:
    """Create ASS subtitle file with 3s top hook and continuous word-highlighted captions."""
    # ASS colors are &HAABBGGRR&
    # White: &H00FFFFFF&, Yellow: &H000AD6FF&, Dark box bg: &H80101018&
    header = f"""[Script Info]
Title: NeuroGrid Media Reel
ScriptType: v4.00+
PlayResX: {WIDTH}
PlayResY: {HEIGHT}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Hook,DejaVu Sans,68,&H000AD6FF&,&H00FFFFFF&,&H00000000&,&H90080814&,-1,0,0,0,100,100,2,0,3,2,0,8,70,70,220,1
Style: Caption,DejaVu Sans,84,&H00FFFFFF&,&H000AD6FF&,&H00000000&,&H800A0A14&,-1,0,0,0,100,100,1,0,1,5,3,5,80,80,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]

    # Top hook for first 3 seconds (or full duration if shorter)
    hook_end = min(3.0, total_duration)
    clean_hook = escape_ass_text(hook_text.upper().strip())
    lines.append(
        f"Dialogue: 2,{format_ass_time(0.0)},{format_ass_time(hook_end)},Hook,,0,0,0,,{clean_hook}\n"
    )

    if not words:
        ass_path.write_text("".join(lines), encoding="utf-8")
        return

    # Group words into chunks
    chunks = [words[i:i + chunk_size] for i in range(0, len(words), chunk_size)]

    # Make chunks continuous: each chunk spans until the next chunk starts
    for ci, chunk in enumerate(chunks):
        chunk_start = 0.0 if ci == 0 else chunk[0]["start"]
        chunk_end = total_duration if ci == len(chunks) - 1 else chunks[ci + 1][0]["start"]
        if chunk_end <= chunk_start:
            chunk_end = chunk_start + 0.05

        for wi, target in enumerate(chunk):
            ev_start = chunk_start if wi == 0 else target["start"]
            ev_end = chunk_end if wi == len(chunk) - 1 else chunk[wi + 1]["start"]
            if ev_end <= ev_start:
                continue

            parts = []
            for j, w in enumerate(chunk):
                safe_w = escape_ass_text(w["word"])
                if j == wi:
                    parts.append(r"{\c&H000AD6FF&}" + safe_w + r"{\c&H00FFFFFF&}")
                else:
                    parts.append(safe_w)
            text = " ".join(parts)
            lines.append(
                f"Dialogue: 1,{format_ass_time(ev_start)},{format_ass_time(ev_end)},Caption,,0,0,0,,{text}\n"
            )

    ass_path.write_text("".join(lines), encoding="utf-8")


def generate_bgm_loop(duration: float, output_wav: Path) -> None:
    """Synthesize a calm, soft ambient background music loop using ffmpeg (no downloads)."""
    expr = (
        "0.04*sin(2*PI*130.81*t)*sin(2*PI*0.1*t)"
        "+0.03*sin(2*PI*164.81*t)*sin(2*PI*0.13*t)"
        "+0.03*sin(2*PI*196.00*t)*sin(2*PI*0.09*t)"
        "+0.02*sin(2*PI*246.94*t)*sin(2*PI*0.07*t)"
    )
    run_cmd([
        "ffmpeg", "-y",
        "-f", "lavfi",
        "-i", f"aevalsrc='{expr}':s=44100:d={duration:.3f}",
        "-af", "lowpass=f=700,afade=t=in:st=0:d=0.6,afade=t=out:st="
               f"{max(0.0, duration - 0.8):.3f}:d=0.8",
        str(output_wav),
    ])


def mix_audio(voice_wav: Path, bgm_wav: Path, output_m4a: Path) -> None:
    """Mix voice with soft background music under it."""
    run_cmd([
        "ffmpeg", "-y",
        "-i", str(voice_wav),
        "-i", str(bgm_wav),
        "-filter_complex",
        "[0:a]volume=1.0[v];[1:a]volume=0.25[m];[v][m]amix=inputs=2:duration=first:dropout_transition=0[out]",
        "-map", "[out]",
        "-c:a", "aac", "-b:a", "192k",
        str(output_m4a),
    ])


def render_video(mixed_audio: Path, ass_path: Path, duration: float, output_mp4: Path) -> None:
    """Render 1080x1920 30fps MP4 with dark animated gradient background and ASS overlays."""
    # Escape path for ffmpeg ass filter
    ass_esc = str(ass_path).replace("\\", "/").replace(":", "\\:")
    # Smooth dark animated gradient using lavfi geq on a small canvas scaled up (fast & smooth)
    vf = (
        f"scale={WIDTH}:{HEIGHT}:flags=bicubic,"
        f"ass='{ass_esc}',"
        f"format=yuv420p"
    )
    bg_src = (
        f"color=c=#070b14:s=270x480:r={FPS}:d={duration:.3f},"
        f"geq="
        f"r='10+18*sin(T*0.7+Y/120)*sin(T*0.4+X/150)+10*Y/H':"
        f"g='14+22*sin(T*0.5+Y/140)+14*(1-Y/H)':"
        f"b='30+40*sin(T*0.6+X/130+Y/200)+20*Y/H'"
    )
    run_cmd([
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", bg_src,
        "-i", str(mixed_audio),
        "-vf", vf,
        "-t", f"{duration:.3f}",
        "-r", str(FPS),
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-c:a", "copy",
        "-movflags", "+faststart",
        str(output_mp4),
    ])


def detect_longest_silence(media_path: Path, noise_db: str = "-35dB", min_dur: float = 0.25) -> float:
    """Run ffmpeg silencedetect and return the longest silence gap duration in seconds."""
    res = subprocess.run(
        [
            "ffmpeg", "-i", str(media_path),
            "-af", f"silencedetect=noise={noise_db}:d={min_dur}",
            "-f", "null", "-",
        ],
        text=True,
        capture_output=True,
    )
    stderr = res.stderr
    durations = [float(m.group(1)) for m in re.finditer(r"silence_duration:\s*([0-9.]+)", stderr)]
    return max(durations) if durations else 0.0


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a NeuroGrid Media viral reel.")
    parser.add_argument("--topic", required=True, help="Reel topic / hook headline")
    parser.add_argument("--script", required=True, help="Full script text to narrate")
    parser.add_argument("--model", default="base", help="faster-whisper model size (default: base)")
    args = parser.parse_args()

    output_path = get_next_output_path(EXPORT_DIR)
    print(f"[1/6] Output target: {output_path}")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        raw_tts = tmp_dir / "tts_raw.mp3"
        trimmed_wav = tmp_dir / "voice_trimmed.wav"
        bgm_wav = tmp_dir / "bgm.wav"
        mixed_m4a = tmp_dir / "mixed.m4a"
        ass_path = tmp_dir / "captions.ass"

        print("[2/6] Generating single TTS file...")
        asyncio.run(generate_tts(args.script, raw_tts))

        print("[3/6] Trimming silences > 0.25s...")
        trim_silence(raw_tts, trimmed_wav)
        duration = get_media_duration(trimmed_wav)
        print(f"      Trimmed audio duration: {duration:.2f}s")

        print(f"[4/6] Extracting word timestamps with faster-whisper ({args.model})...")
        words = transcribe_words(trimmed_wav, model_size=args.model)
        print(f"      Detected {len(words)} words")

        build_ass_subtitles(words, args.topic, duration, ass_path, chunk_size=3)

        print("[5/6] Synthesizing soft background music loop and mixing...")
        generate_bgm_loop(duration, bgm_wav)
        mix_audio(trimmed_wav, bgm_wav, mixed_m4a)

        print("[6/6] Rendering 1080x1920 30fps MP4...")
        render_video(mixed_m4a, ass_path, duration, output_path)

    longest_silence = detect_longest_silence(output_path)
    final_duration = get_media_duration(output_path)
    size_bytes = output_path.stat().st_size

    report = {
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
