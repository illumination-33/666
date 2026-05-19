"""SRT subtitle writer."""

from __future__ import annotations

from pathlib import Path

from app.output.formatting import format_srt_timestamp


def write_srt(payload: dict[str, object], path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    blocks = []
    for segment in payload.get("segments", []):
        blocks.append(
            "\n".join(
                [
                    str(segment["segment_id"]),
                    f"{format_srt_timestamp(segment['start_sec'])} --> {format_srt_timestamp(segment['end_sec'])}",
                    str(segment["text"]),
                ]
            )
        )
    target.write_text("\n\n".join(blocks) + ("\n" if blocks else ""), encoding="utf-8")
    return target
