from __future__ import annotations

import json
from pathlib import Path

from app.audio.splitter import AudioChunk
from app.config import AppConfig
from app.pipeline import TranscriptionPipeline
from app.schemas.transcript_schema import TranscriptSegment
from app.transcription.base import TranscriptionEngine


class _FakeMetadata:
    def __init__(self, duration_sec: float) -> None:
        self.duration_sec = duration_sec

    def to_dict(self) -> dict[str, object]:
        return {"duration_sec": self.duration_sec}


class _FakeEngine(TranscriptionEngine):
    def transcribe(self, audio_path: str | Path, language: str) -> list[TranscriptSegment]:
        return [
            TranscriptSegment(
                segment_id=1,
                start_sec=0.0,
                end_sec=1.0,
                text="테스트 전사",
                language=language,
                confidence=None,
            )
        ]


def test_transcription_run_does_not_generate_meeting_minutes_files(monkeypatch, tmp_path: Path) -> None:
    source = tmp_path / "sample.m4a"
    source.write_bytes(b"audio")

    config = AppConfig()
    config.output.output_dir = tmp_path / "outputs"
    config.output.formats = ("txt", "json", "srt", "md")

    monkeypatch.setattr("app.pipeline.validate_input_file", lambda p, _: Path(p))
    monkeypatch.setattr("app.pipeline.extract_audio_metadata", lambda _p: _FakeMetadata(1.0))
    monkeypatch.setattr("app.pipeline.normalize_audio", lambda _src, _dst, _cfg: source)
    monkeypatch.setattr(
        "app.pipeline.split_audio",
        lambda *_args, **_kwargs: [AudioChunk(index=1, path=source, start_sec=0.0, end_sec=1.0)],
    )

    def _fake_write_outputs(payload, output_paths):
        for path in output_paths.values():
            target = Path(path)
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.suffix == ".json":
                target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            else:
                target.write_text("ok\n", encoding="utf-8")

    monkeypatch.setattr("app.pipeline.write_outputs", _fake_write_outputs)

    result = TranscriptionPipeline(config, engine=_FakeEngine()).process_one(source)
    job_dir = Path(result["outputs"]["json"]).parent

    assert result["status"] == "completed"
    assert "meeting_minutes" not in result
    assert (job_dir / "transcript.md").exists()
    assert (job_dir / "transcript.txt").exists()
    assert (job_dir / "transcript.json").exists()
    assert (job_dir / "transcript.srt").exists()
    assert (job_dir / "processing_log.json").exists()

    assert not (job_dir / "meeting_minutes.html").exists()
    assert not (job_dir / "meeting_minutes.json").exists()
    assert not (job_dir / "meeting_minutes_processing_log.json").exists()
    assert not (job_dir / "meeting_minutes_confluence_payload.json").exists()

    assert "timing" in result
    assert "transcription_settings" in result
    assert result["transcription_settings"]["model"] == "medium"
    assert result["transcription_settings"]["compute_type"] == "int8"
    assert result["transcription_settings"]["beam_size"] == 3
    assert result["transcription_settings"]["vad_filter"] is True

