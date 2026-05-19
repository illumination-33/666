"""Plain text transcript writer."""

from __future__ import annotations

from pathlib import Path

from app.output.formatting import format_clock


def write_txt(payload: dict[str, object], path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    for segment in payload.get("segments", []):
        lines.append(f"[{format_clock(segment['start_sec'])} - {format_clock(segment['end_sec'])}] {segment['text']}")
    target.write_text("\n\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return target
