"""Transcript data structures and lightweight validation."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from app.errors import TranscriptionError


Status = Literal["completed", "failed", "partial"]


@dataclass
class TranscriptSegment:
    segment_id: int
    start_sec: float
    end_sec: float
    text: str
    language: str = "ko"
    confidence: float | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        if not data["metadata"]:
            data.pop("metadata")
        return data


@dataclass
class TranscriptArtifact:
    job_id: str
    source_file: str
    language_primary: str
    language_secondary: str
    engine: str
    model: str
    created_at: str
    duration_sec: float | None
    segments: list[TranscriptSegment]
    outputs: dict[str, str]
    status: Status
    errors: list[dict[str, Any]] = field(default_factory=list)
    source_path: str | None = None
    audio_metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["segments"] = [segment.to_dict() for segment in self.segments]
        if self.source_path is None:
            data.pop("source_path")
        if not self.audio_metadata:
            data.pop("audio_metadata")
        return data


REQUIRED_TOP_LEVEL_KEYS = {
    "job_id",
    "source_file",
    "language_primary",
    "language_secondary",
    "engine",
    "model",
    "created_at",
    "duration_sec",
    "segments",
    "outputs",
    "status",
    "errors",
}

REQUIRED_SEGMENT_KEYS = {
    "segment_id",
    "start_sec",
    "end_sec",
    "text",
    "language",
    "confidence",
}


def validate_transcript_payload(payload: dict[str, Any]) -> None:
    """Validate the JSON structure used as the canonical transcript artifact."""

    missing = REQUIRED_TOP_LEVEL_KEYS - payload.keys()
    if missing:
        raise TranscriptionError("E007", details={"missing_keys": sorted(missing)})

    if payload["status"] not in {"completed", "failed", "partial"}:
        raise TranscriptionError("E007", "Invalid transcript status", {"status": payload["status"]})

    if not isinstance(payload["segments"], list):
        raise TranscriptionError("E007", "segments must be a list")

    previous_start = -1.0
    for index, segment in enumerate(payload["segments"], start=1):
        if not isinstance(segment, dict):
            raise TranscriptionError("E007", "segment must be an object", {"index": index})
        missing_segment_keys = REQUIRED_SEGMENT_KEYS - segment.keys()
        if missing_segment_keys:
            raise TranscriptionError(
                "E007",
                "segment is missing required keys",
                {"index": index, "missing_keys": sorted(missing_segment_keys)},
            )
        if segment["segment_id"] != index:
            raise TranscriptionError("E007", "segment_id must be sequential", {"index": index})
        if float(segment["start_sec"]) < previous_start:
            raise TranscriptionError("E007", "segments must be ordered by start_sec", {"index": index})
        if float(segment["end_sec"]) < float(segment["start_sec"]):
            raise TranscriptionError("E007", "segment end_sec must be >= start_sec", {"index": index})
        if not isinstance(segment["text"], str):
            raise TranscriptionError("E007", "segment text must be a string", {"index": index})
        previous_start = float(segment["start_sec"])
