from __future__ import annotations

from pathlib import Path

from app import cli


def test_minutes_and_confluence_flags_are_ignored_with_warning(monkeypatch, capsys, tmp_path: Path) -> None:
    captured = {}

    class FakePipeline:
        def __init__(self, config, progress=None):
            captured["config"] = config

        def run(self, input_paths):
            captured["input_paths"] = input_paths
            return [{"status": "completed", "job_id": "job1", "outputs": {"json": "outputs/job1/transcript.json"}}]

    monkeypatch.setattr(cli, "TranscriptionPipeline", FakePipeline)
    dummy_audio = tmp_path / "dummy.m4a"
    dummy_audio.write_bytes(b"audio")

    exit_code = cli.main(
        [
            "transcribe",
            "--input",
            str(dummy_audio),
            "--minutes",
            "--publish-confluence",
            "--minutes-engine",
            "ollama",
            "--compute-type",
            "int8",
            "--beam-size",
            "3",
            "--vad-filter",
        ]
    )

    out = capsys.readouterr().out
    assert exit_code == 0
    assert "Meeting minutes and Confluence publishing are disabled" in out
    config = captured["config"]
    assert config.meeting_minutes.enabled is False
    assert config.meeting_minutes.publish_to_confluence is False
    assert config.transcription.compute_type == "int8"
    assert config.transcription.beam_size == 3
    assert config.transcription.vad_filter is True

