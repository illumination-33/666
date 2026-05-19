"""Input validation and ffprobe metadata extraction."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

from app.config import DEFAULT_SUPPORTED_EXTENSIONS
from app.errors import TranscriptionError


@dataclass
class AudioMetadata:
    path: str
    duration_sec: float
    codec_name: str | None = None
    sample_rate: int | None = None
    channels: int | None = None
    format_name: str | None = None
    size_bytes: int | None = None

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def validate_input_file(
    input_path: str | Path,
    supported_extensions: tuple[str, ...] = DEFAULT_SUPPORTED_EXTENSIONS,
) -> Path:
    path = Path(input_path).expanduser()
    if not path.exists():
        raise TranscriptionError("E001", details={"path": str(path)})
    if not path.is_file():
        raise TranscriptionError("E001", "Input path is not a file", {"path": str(path)})

    normalized_extensions = tuple(ext.lower() if ext.startswith(".") else f".{ext.lower()}" for ext in supported_extensions)
    if path.suffix.lower() not in normalized_extensions:
        raise TranscriptionError(
            "E002",
            details={"path": str(path), "extension": path.suffix.lower(), "supported": list(normalized_extensions)},
        )
    return path


def ensure_ffmpeg_tools() -> None:
    missing = [tool for tool in ("ffmpeg", "ffprobe") if shutil.which(tool) is None]
    if missing:
        raise TranscriptionError(
            "E003",
            "ffmpeg/ffprobe is required. Install FFmpeg and make sure it is available on PATH.",
            {"missing": missing},
        )


def extract_audio_metadata(path: str | Path) -> AudioMetadata:
    ensure_ffmpeg_tools()
    audio_path = Path(path)
    command = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=format_name,duration,size:stream=codec_type,codec_name,sample_rate,channels",
        "-of",
        "json",
        str(audio_path),
    ]
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        raise TranscriptionError(
            "E004",
            "Audio metadata extraction failed",
            {"path": str(audio_path), "stderr": completed.stderr.strip()},
        )

    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise TranscriptionError("E004", "ffprobe returned invalid JSON", {"path": str(audio_path)}) from exc

    fmt = payload.get("format", {})
    duration = _safe_float(fmt.get("duration"))
    if duration is None or duration <= 0:
        raise TranscriptionError("E004", "Audio duration must be greater than 0 seconds", {"path": str(audio_path)})

    stream = _first_audio_stream(payload.get("streams", []))
    return AudioMetadata(
        path=str(audio_path),
        duration_sec=duration,
        codec_name=stream.get("codec_name") if stream else None,
        sample_rate=_safe_int(stream.get("sample_rate")) if stream else None,
        channels=_safe_int(stream.get("channels")) if stream else None,
        format_name=fmt.get("format_name"),
        size_bytes=_safe_int(fmt.get("size")),
    )


def _first_audio_stream(streams: list[dict[str, object]]) -> dict[str, object]:
    for stream in streams:
        if stream.get("codec_type") == "audio":
            return stream
    return {}


def _safe_float(value: object) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _safe_int(value: object) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
