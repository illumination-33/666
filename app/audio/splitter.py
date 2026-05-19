"""Chunk planning and FFmpeg chunk generation."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from app.audio.metadata import ensure_ffmpeg_tools
from app.config import AudioConfig
from app.errors import TranscriptionError


@dataclass
class AudioChunk:
    index: int
    path: Path
    start_sec: float
    end_sec: float

    @property
    def duration_sec(self) -> float:
        return max(0.0, self.end_sec - self.start_sec)


def plan_chunks(duration_sec: float, chunk_length_sec: int, overlap_sec: int) -> list[tuple[float, float]]:
    if duration_sec <= 0:
        raise TranscriptionError("E004", "Audio duration must be greater than 0 seconds")
    if chunk_length_sec <= 0:
        raise ValueError("chunk_length_sec must be greater than 0")
    if overlap_sec < 0:
        raise ValueError("overlap_sec must be >= 0")
    if overlap_sec >= chunk_length_sec:
        raise ValueError("overlap_sec must be smaller than chunk_length_sec")

    chunks: list[tuple[float, float]] = []
    start = 0.0
    while start < duration_sec:
        end = min(duration_sec, start + chunk_length_sec)
        chunks.append((round(start, 3), round(end, 3)))
        if end >= duration_sec:
            break
        start = end - overlap_sec
    return chunks


def split_audio(
    input_wav_path: str | Path,
    chunks_dir: str | Path,
    duration_sec: float,
    config: AudioConfig,
) -> list[AudioChunk]:
    """Split normalized wav into deterministic chunk files."""

    ensure_ffmpeg_tools()
    source = Path(input_wav_path)
    target_dir = Path(chunks_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    planned = plan_chunks(duration_sec, config.chunk_length_sec, config.overlap_sec)
    chunks: list[AudioChunk] = []
    for index, (start, end) in enumerate(planned, start=1):
        chunk_path = target_dir / f"chunk_{index:04d}.wav"
        _write_chunk(source, chunk_path, start, end, config)
        chunks.append(AudioChunk(index=index, path=chunk_path, start_sec=start, end_sec=end))
    return chunks


def _write_chunk(source: Path, target: Path, start: float, end: float, config: AudioConfig) -> None:
    duration = max(0.0, end - start)
    command = [
        "ffmpeg",
        "-y",
        "-ss",
        f"{start:.3f}",
        "-i",
        str(source),
        "-t",
        f"{duration:.3f}",
        "-ac",
        str(config.channels),
        "-ar",
        str(config.sample_rate),
        "-f",
        "wav",
        str(target),
    ]
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        raise TranscriptionError(
            "E004",
            "Audio chunk split failed",
            {"source": str(source), "target": str(target), "stderr": completed.stderr.strip()},
        )
