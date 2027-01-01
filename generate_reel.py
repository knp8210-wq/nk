#!/usr/bin/env python3
"""NeuroGrid Media Viral Reel Generator.

Follows every permanent rule in BRAND.md:
- Single TTS file per script (edge-tts, hi-IN-MadhurNeural, rate +8%).
- Silence trimming > 0.25s with ffmpeg silenceremove.
- faster-whisper with language="hi" used ONLY for word timestamps.
- Caption text comes from the original Roman Hinglish script (ASCII safety check).
- Continuous captions (no blank gaps) with active word highlighted yellow.
- Soft synthesized background music loop created with ffmpeg (no downloads).
- 1080x1920, 30fps MP4 with dark navy subtle-grid background matching reference reels.
- Silence detection check confirming no gap > 0.3s.
- Auto-numbered output in Export/ (never overwrites).
"""

import argparse
import asyncio
import json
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

ALLOWED_ASCII_RE = re.compile(r"^[A-Za-z0-9\s.,!?'\"\-:;()%&/+]+$")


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


def validate_ascii_captions(text: str, label: str = "caption") -> None:
    """Safety check: reject any non-ASCII character (no Urdu, no Devanagari)."""
    if not ALLOWED_ASCII_RE.match(text):
        bad = sorted({ch for ch in text if not ALLOWED_ASCII_RE.match(ch)})
        raise ValueError(
            f"Safety check failed for {label}: non-ASCII/disallowed characters found: {bad}. "
            "Use Roman Hinglish (ASCII letters, numbers, basic punctuation) only."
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


def extract_whisper_timestamps(audio_path: Path, model_size: str = "base") -> list[tuple[float, float]]:
    """Extract word timestamps ONLY using faster-whisper with language='hi'."""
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
    segments, _ = model.transcribe(audio, language="hi", word_timestamps=True)
    timestamps: list[tuple[float, float]] = []
    for seg in segments:
        if seg.words:
            for w in seg.words:
                s = max(0.0, float(w.start))
                e = max(s + 0.05, float(w.end))
                timestamps.append((s, e))
    return timestamps


def map_script_to_timestamps(
    script_words: list[str],
    whisper_timestamps: list[tuple[float, float]],
    total_duration: float,
) -> list[dict]:
    """Map original Roman Hinglish script words to Whisper timestamps in order.

    If word counts differ, distribute timing evenly across the audio span.
    """
    n_script = len(script_words)
    if n_script == 0:
        return []

    n_whisper = len(whisper_timestamps)
    if n_whisper == n_script:
        return [
            {"word": word, "start": s, "end": e}
            for word, (s, e) in zip(script_words, whisper_timestamps)
        ]

    # Distribute timing evenly across the detected speech span (or full duration)
    span_start = whisper_timestamps[0][0] if whisper_timestamps else 0.0
    span_end = whisper_timestamps[-1][1] if whisper_timestamps else total_duration
    span_end = max(span_end, total_duration)
    span = max(0.1, span_end - span_start)
    step = span / n_script
    return [
        {
            "word": word,
            "start": span_start + i * step,
            "end": span_start + (i + 1) * step,
        }
        for i, word in enumerate(script_words)
    ]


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
    """Create ASS subtitle file matching reference style:
    - Top-left brand badge: NeuroGrid Media
    - Upper safe-zone bold hook for first 3 seconds
    - Continuous bold white captions in lower-center safe zone, active word yellow
    """
    # ASS colors are &HAABBGGRR&
    # White: &H00FFFFFF&, Yellow: &H000AD6FF&, Dark box: &H20140A06&, Blue accent: &H00F6823B&
    header = f"""[Script Info]
Title: NeuroGrid Media Reel
ScriptType: v4.00+
PlayResX: {WIDTH}
PlayResY: {HEIGHT}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Brand,DejaVu Sans,34,&H00F6823B&,&H00FFFFFF&,&H00000000&,&HC01F110A&,-1,0,0,0,100,100,1,0,3,10,0,7,70,70,120,1
Style: Hook,DejaVu Sans,62,&H000AD6FF&,&H00FFFFFF&,&H00000000&,&HC01F110A&,-1,0,0,0,100,100,2,0,3,18,0,8,70,70,250,1
Style: Caption,DejaVu Sans,72,&H00FFFFFF&,&H000AD6FF&,&H00000000&,&HC81F110A&,-1,0,0,0,100,100,1,0,3,18,0,2,80,80,520,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]

    # Persistent subtle brand pill at top-left
    lines.append(
        f"Dialogue: 2,{format_ass_time(0.0)},{format_ass_time(total_duration)},Brand,,0,0,0,,  NeuroGrid Media  \n"
    )

    # Top hook for first 3 seconds
    hook_end = min(3.0, total_duration)
    clean_hook = escape_ass_text(hook_text.upper().strip())
    lines.append(
        f"Dialogue: 2,{format_ass_time(0.0)},{format_ass_time(hook_end)},Hook,,0,0,0,,{clean_hook}\n"
    )

    if not words:
        ass_path.write_text("".join(lines), encoding="utf-8")
        return

    # Group words into short readable chunks
    chunks = [words[i:i + chunk_size] for i in range(0, len(words), chunk_size)]

    # Continuous chunks: no blank gaps between caption chunks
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
    """Render 1080x1920 30fps MP4 with dark navy subtle-grid background matching reference reels."""
    ass_esc = str(ass_path).replace("\\", "/").replace(":", "\\:")
    # Deep dark navy background (#060A12) with very subtle slow ambient blue gradient + faint square grid
    # No random red/blue circles or green bars.
    bg_src = (
        f"color=c=#060A12:s=270x480:r={FPS}:d={duration:.3f},"
        f"geq="
        f"r='6+4*(1-Y/H)+2*sin(T*0.4)':"
        f"g='10+7*(1-Y/H)+3*sin(T*0.35)':"
        f"b='18+16*(1-Y/H)+5*sin(T*0.3+Y/240)'"
    )
    vf = (
        f"scale={WIDTH}:{HEIGHT}:flags=bicubic,"
        f"drawgrid=width=72:height=72:thickness=1:color=#172338@0.45,"
        f"ass='{ass_esc}',"
        f"format=yuv420p"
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
    parser.add_argument("--topic", required=True, help="Reel topic / hook headline (Roman Hinglish/ASCII)")
    parser.add_argument("--script", required=True, help="Full script text in Roman Hinglish (ASCII)")
    parser.add_argument("--model", default="base", help="faster-whisper model size (default: base)")
    args = parser.parse_args()

    # Safety check: ensure hook and script captions are strictly ASCII Roman Hinglish
    validate_ascii_captions(args.topic, label="topic/hook")
    validate_ascii_captions(args.script, label="script/captions")

    script_words = args.script.split()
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

        print(f"[4/6] Extracting word timestamps with faster-whisper ({args.model}, language='hi')...")
        whisper_ts = extract_whisper_timestamps(trimmed_wav, model_size=args.model)
        print(f"      Script words: {len(script_words)} | Whisper timestamps: {len(whisper_ts)}")

        mapped_words = map_script_to_timestamps(script_words, whisper_ts, duration)
        build_ass_subtitles(mapped_words, args.topic, duration, ass_path, chunk_size=3)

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
