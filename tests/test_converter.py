from pathlib import Path

from app.audio.converter import normalize_audio
from app.config import AudioConfig


def test_normalize_audio_builds_expected_ffmpeg_command(monkeypatch, tmp_path: Path) -> None:
    source = tmp_path / "input.m4a"
    target = tmp_path / "out" / "normalized.wav"
    source.write_bytes(b"data")
    commands = []

    monkeypatch.setattr("app.audio.metadata.shutil.which", lambda tool: tool)

    class Completed:
        returncode = 0
        stderr = ""

    def fake_run(command, capture_output, text, check):
        commands.append(command)
        Path(command[-1]).write_bytes(b"RIFF")
        return Completed()

    monkeypatch.setattr("app.audio.converter.subprocess.run", fake_run)

    result = normalize_audio(source, target, AudioConfig(normalize_loudness=True))

    assert result == target
    assert target.exists()
    command = commands[0]
    assert "-ac" in command
    assert command[command.index("-ac") + 1] == "1"
    assert "-ar" in command
    assert command[command.index("-ar") + 1] == "16000"
    assert "-af" in command
