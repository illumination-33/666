from pathlib import Path

from app.config import AppConfig
from app.pipeline import TranscriptionPipeline, stable_job_id


def test_pipeline_writes_failed_artifact_for_unsupported_file(tmp_path: Path) -> None:
    source = tmp_path / "notes.txt"
    source.write_text("not audio", encoding="utf-8")
    config = AppConfig()
    config.output.output_dir = tmp_path / "outputs"
    config.output.formats = ("json",)

    result = TranscriptionPipeline(config).process_one(source)

    assert result["status"] == "failed"
    assert result["errors"][0]["code"] == "E002"
    json_path = Path(result["outputs"]["json"])
    assert json_path.exists()
    assert json_path.parent.name == stable_job_id(source)
