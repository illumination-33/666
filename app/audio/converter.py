"""FFmpeg audio normalization."""

from __future__ import annotations

import subprocess
from pathlib import Path

from app.audio.metadata import ensure_ffmpeg_tools
from app.config import AudioConfig
from app.errors import TranscriptionError


def normalize_audio(input_path: str | Path, output_path: str | Path, config: AudioConfig) -> Path:
    """Convert input audio to normalized mono wav for transcription."""

    ensure_ffmpeg_tools()
    source = Path(input_path)
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    command = [
        "ffmpeg",
        "-y",
        "-i",
        str(source),
        "-vn",
        "-ac",
        str(config.channels),
        "-ar",
        str(config.sample_rate),
    ]

    filters = _audio_filters(config)
    if filters:
        command.extend(["-af", ",".join(filters)])

    command.extend(["-f", "wav", str(target)])
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        raise TranscriptionError(
            "E004",
            "Audio conversion failed",
            {"input": str(source), "output": str(target), "stderr": completed.stderr.strip()},
        )
    return target


def _audio_filters(config: AudioConfig) -> list[str]:
    filters: list[str] = []
    if config.normalize_loudness:
        filters.append("loudnorm=I=-16:TP=-1.5:LRA=11")
    if config.silence_trim:
        filters.append("silenceremove=start_periods=1:start_duration=0.3:start_threshold=-50dB")
    return filters
