import pytest

from app.errors import TranscriptionError
from app.schemas.transcript_schema import validate_transcript_payload


def test_schema_rejects_non_sequential_segment_ids() -> None:
    payload = {
        "job_id": "job",
        "source_file": "source.wav",
        "language_primary": "ko",
        "language_secondary": "en",
        "engine": "faster_whisper",
        "model": "medium",
        "created_at": "2026-05-11T15:30:00+09:00",
        "duration_sec": 1.0,
        "segments": [
            {
                "segment_id": 2,
                "start_sec": 0.0,
                "end_sec": 1.0,
                "text": "hello",
                "language": "ko",
                "confidence": None,
            }
        ],
        "outputs": {},
        "status": "completed",
        "errors": [],
    }

    with pytest.raises(TranscriptionError) as exc:
        validate_transcript_payload(payload)

    assert exc.value.code == "E007"
