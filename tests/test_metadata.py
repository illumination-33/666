from pathlib import Path

import pytest

from app.audio.metadata import extract_audio_metadata, validate_input_file
from app.config import DEFAULT_SUPPORTED_EXTENSIONS
from app.errors import TranscriptionError


def test_validate_input_file_accepts_supported_extension(tmp_path: Path) -> None:
    audio = tmp_path / "meeting.m4a"
    audio.write_bytes(b"data")

    assert validate_input_file(audio, DEFAULT_SUPPORTED_EXTENSIONS) == audio


def test_validate_input_file_rejects_missing_path(tmp_path: Path) -> None:
    with pytest.raises(TranscriptionError) as exc:
        validate_input_file(tmp_path / "missing.mp3", DEFAULT_SUPPORTED_EXTENSIONS)

    assert exc.value.code == "E001"


def test_validate_input_file_rejects_unsupported_extension(tmp_path: Path) -> None:
    audio = tmp_path / "meeting.txt"
    audio.write_text("not audio", encoding="utf-8")

    with pytest.raises(TranscriptionError) as exc:
        validate_input_file(audio, DEFAULT_SUPPORTED_EXTENSIONS)

    assert exc.value.code == "E002"


def test_extract_audio_metadata_parses_ffprobe_json(monkeypatch, tmp_path: Path) -> None:
    audio = tmp_path / "meeting.wav"
    audio.write_bytes(b"data")

    monkeypatch.setattr("app.audio.metadata.shutil.which", lambda tool: tool)

    class Completed:
        returncode = 0
        stderr = ""
        stdout = (
            '{"format":{"duration":"12.5","format_name":"wav","size":"1000"},'
            '"streams":[{"codec_type":"audio","codec_name":"pcm_s16le","sample_rate":"16000","channels":1}]}'
        )

    monkeypatch.setattr("app.audio.metadata.subprocess.run", lambda *args, **kwargs: Completed())

    metadata = extract_audio_metadata(audio)

    assert metadata.duration_sec == 12.5
    assert metadata.codec_name == "pcm_s16le"
    assert metadata.sample_rate == 16000
    assert metadata.channels == 1
