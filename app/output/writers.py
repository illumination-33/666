"""Writer dispatch for configured output formats."""

from __future__ import annotations

from pathlib import Path

from app.errors import TranscriptionError
from app.output.writer_json import write_json
from app.output.writer_md import write_markdown
from app.output.writer_srt import write_srt
from app.output.writer_txt import write_txt


OUTPUT_FILENAMES = {
    "txt": "transcript.txt",
    "json": "transcript.json",
    "srt": "transcript.srt",
    "md": "transcript.md",
}


def build_output_paths(job_dir: str | Path, formats: tuple[str, ...]) -> dict[str, str]:
    normalized = normalize_formats(formats)
    base = Path(job_dir)
    return {fmt: str(base / OUTPUT_FILENAMES[fmt]) for fmt in normalized}


def normalize_formats(formats: tuple[str, ...] | list[str]) -> tuple[str, ...]:
    if any(str(fmt).lower() == "all" for fmt in formats):
        return ("txt", "json", "srt", "md")
    normalized = tuple(str(fmt).lower() for fmt in formats)
    unsupported = sorted(set(normalized) - OUTPUT_FILENAMES.keys())
    if unsupported:
        raise ValueError(f"Unsupported output format(s): {', '.join(unsupported)}")
    if "json" in normalized:
        return normalized
    return (*normalized, "json")


def write_outputs(payload: dict[str, object], output_paths: dict[str, str]) -> None:
    try:
        for fmt, path in output_paths.items():
            if fmt == "txt":
                write_txt(payload, path)
            elif fmt == "json":
                write_json(payload, path)
            elif fmt == "srt":
                write_srt(payload, path)
            elif fmt == "md":
                write_markdown(payload, path)
            else:
                raise ValueError(f"Unsupported output format: {fmt}")
    except TranscriptionError:
        raise
    except OSError as exc:
        raise TranscriptionError("E006", "Output write failed", {"error": str(exc)}) from exc
