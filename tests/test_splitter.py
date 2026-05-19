from pathlib import Path

from app.audio.splitter import plan_chunks, split_audio
from app.config import AudioConfig


def test_plan_chunks_uses_overlap() -> None:
    chunks = plan_chunks(duration_sec=1205, chunk_length_sec=600, overlap_sec=5)

    assert chunks == [(0.0, 600.0), (595.0, 1195.0), (1190.0, 1205)]


def test_split_audio_writes_deterministic_chunk_names(monkeypatch, tmp_path: Path) -> None:
    source = tmp_path / "normalized.wav"
    source.write_bytes(b"RIFF")
    chunks_dir = tmp_path / "chunks"

    monkeypatch.setattr("app.audio.metadata.shutil.which", lambda tool: tool)

    class Completed:
        returncode = 0
        stderr = ""

    def fake_run(command, capture_output, text, check):
        Path(command[-1]).write_bytes(b"RIFF")
        return Completed()

    monkeypatch.setattr("app.audio.splitter.subprocess.run", fake_run)

    chunks = split_audio(source, chunks_dir, 605, AudioConfig(chunk_length_sec=600, overlap_sec=5))

    assert [chunk.path.name for chunk in chunks] == ["chunk_0001.wav", "chunk_0002.wav"]
    assert chunks[1].start_sec == 595.0
