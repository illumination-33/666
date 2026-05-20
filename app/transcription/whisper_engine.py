"""faster-whisper transcription engine."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.config import TranscriptionConfig
from app.errors import TranscriptionError
from app.schemas.transcript_schema import TranscriptSegment
from app.transcription.base import TranscriptionEngine


class FasterWhisperEngine(TranscriptionEngine):
    """Local faster-whisper adapter with lazy dependency loading."""

    def __init__(self, config: TranscriptionConfig) -> None:
        self.config = config
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:  # pragma: no cover - depends on optional runtime package
            raise TranscriptionError(
                "E005",
                "faster-whisper is not installed. Run: pip install -r requirements.txt",
                {"engine": "faster_whisper"},
            ) from exc

        self.model = WhisperModel(
            config.model_size,
            device=config.device,
            compute_type=config.compute_type,
        )

    def transcribe(self, audio_path: str | Path, language: str) -> list[TranscriptSegment]:
        try:
            raw_segments, info = self.model.transcribe(
                str(audio_path),
                language=language,
                task=self.config.task,
                beam_size=self.config.beam_size,
                vad_filter=self.config.vad_filter,
            )
            detected_language = getattr(info, "language", None) or language
            return [
                _segment_from_faster_whisper(index, segment, detected_language)
                for index, segment in enumerate(raw_segments, start=1)
            ]
        except TranscriptionError:
            raise
        except Exception as exc:  # pragma: no cover - model/runtime dependent
            raise TranscriptionError(
                "E005",
                "faster-whisper transcription failed",
                {"audio_path": str(audio_path), "error": str(exc)},
            ) from exc


def build_transcription_engine(config: TranscriptionConfig) -> TranscriptionEngine:
    engine_name = config.engine.strip().lower().replace("-", "_")
    if engine_name == "faster_whisper":
        return FasterWhisperEngine(config)
    raise TranscriptionError("E005", "Unsupported transcription engine", {"engine": config.engine})


def _segment_from_faster_whisper(index: int, segment: Any, language: str) -> TranscriptSegment:
    metadata = {
        "avg_logprob": getattr(segment, "avg_logprob", None),
        "no_speech_prob": getattr(segment, "no_speech_prob", None),
    }
    metadata = {key: value for key, value in metadata.items() if value is not None}
    return TranscriptSegment(
        segment_id=index,
        start_sec=round(float(getattr(segment, "start", 0.0)), 3),
        end_sec=round(float(getattr(segment, "end", 0.0)), 3),
        text=str(getattr(segment, "text", "")),
        language=language,
        confidence=None,
        metadata=metadata,
    )
