import json
from pathlib import Path

from app.output.writers import build_output_paths, normalize_formats, write_outputs
from app.schemas.transcript_schema import validate_transcript_payload


def _payload() -> dict[str, object]:
    return {
        "job_id": "meeting_abc123",
        "source_file": "meeting.m4a",
        "language_primary": "ko",
        "language_secondary": "en",
        "engine": "faster_whisper",
        "model": "medium",
        "created_at": "2026-05-11T15:30:00+09:00",
        "duration_sec": 12.5,
        "segments": [
            {
                "segment_id": 1,
                "start_sec": 0.0,
                "end_sec": 12.5,
                "text": "오늘 회의는 CMS bridge 기준부터 보겠습니다.",
                "language": "ko",
                "confidence": None,
            }
        ],
        "outputs": {},
        "status": "completed",
        "errors": [],
    }


def test_write_outputs_creates_all_formats(tmp_path: Path) -> None:
    payload = _payload()
    output_paths = build_output_paths(tmp_path / "meeting_abc123", ("txt", "json", "srt", "md"))
    payload["outputs"] = output_paths

    write_outputs(payload, output_paths)

    for path in output_paths.values():
        assert Path(path).exists()

    saved = json.loads(Path(output_paths["json"]).read_text(encoding="utf-8"))
    validate_transcript_payload(saved)
    assert "CMS bridge" in Path(output_paths["txt"]).read_text(encoding="utf-8")
    assert "-->" in Path(output_paths["srt"]).read_text(encoding="utf-8")


def test_normalize_formats_always_includes_json() -> None:
    assert normalize_formats(("txt",)) == ("txt", "json")
