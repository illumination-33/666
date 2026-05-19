"""Pluggable transcription engine contract."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from app.schemas.transcript_schema import TranscriptSegment


class TranscriptionEngine(ABC):
    """Interface implemented by all transcription engines."""

    @abstractmethod
    def transcribe(self, audio_path: str | Path, language: str) -> list[TranscriptSegment]:
        """Transcribe one audio file and return timestamped segments."""
