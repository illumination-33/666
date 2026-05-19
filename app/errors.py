"""Application error types and stable error codes."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


ERROR_MESSAGES = {
    "E001": "Input file not found",
    "E002": "Unsupported format",
    "E003": "ffmpeg or ffprobe not installed",
    "E004": "Audio conversion failed",
    "E005": "Transcription failed",
    "E006": "Output write failed",
    "E007": "Schema validation failed",
    "E999": "Unknown error",
}


@dataclass
class TranscriptionError(Exception):
    """A stable, serializable error for batch processing."""

    code: str
    message: str | None = None
    details: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.message is None:
            self.message = ERROR_MESSAGES.get(self.code, ERROR_MESSAGES["E999"])
        super().__init__(f"{self.code}: {self.message}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "details": self.details,
        }
