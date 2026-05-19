"""Minimal post-processing that preserves the source utterance."""

from __future__ import annotations

import re

from app.schemas.transcript_schema import TranscriptSegment


_WHITESPACE_RE = re.compile(r"\s+")


def clean_segment_text(text: str) -> str:
    """Collapse repeated whitespace without rewriting or translating content."""

    return _WHITESPACE_RE.sub(" ", text).strip()


def normalize_segments(segments: list[TranscriptSegment]) -> list[TranscriptSegment]:
    normalized: list[TranscriptSegment] = []
    for segment in sorted(segments, key=lambda item: (item.start_sec, item.end_sec)):
        text = clean_segment_text(segment.text)
        if not text:
            continue
        normalized.append(
            TranscriptSegment(
                segment_id=len(normalized) + 1,
                start_sec=round(float(segment.start_sec), 3),
                end_sec=round(float(segment.end_sec), 3),
                text=text,
                language=segment.language,
                confidence=segment.confidence,
                metadata=segment.metadata,
            )
        )
    return normalized


def offset_segments(
    segments: list[TranscriptSegment],
    offset_sec: float,
    language: str,
) -> list[TranscriptSegment]:
    shifted: list[TranscriptSegment] = []
    for segment in segments:
        shifted.append(
            TranscriptSegment(
                segment_id=segment.segment_id,
                start_sec=round(float(segment.start_sec) + offset_sec, 3),
                end_sec=round(float(segment.end_sec) + offset_sec, 3),
                text=segment.text,
                language=segment.language or language,
                confidence=segment.confidence,
                metadata=segment.metadata,
            )
        )
    return shifted
