"""Markdown transcript writer."""

from __future__ import annotations

from pathlib import Path

from app.output.formatting import format_clock


def write_markdown(payload: dict[str, object], path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    created_at = str(payload.get("created_at", ""))
    lines = [
        "# 전사 결과",
        "",
        f"- 원본 파일: {payload.get('source_file', '')}",
        f"- 처리 일시: {created_at}",
        f"- 주 언어: {payload.get('language_primary', '')}",
        f"- 보조 언어: {payload.get('language_secondary', '')}",
        f"- 전사 엔진: {payload.get('engine', '')}",
        f"- 모델: {payload.get('model', '')}",
        f"- 길이: {format_clock(payload.get('duration_sec'))}",
        f"- 상태: {payload.get('status', '')}",
        "",
        "---",
        "",
        "## Transcript",
        "",
    ]
    for segment in payload.get("segments", []):
        lines.append(f"[{format_clock(segment['start_sec'])} - {format_clock(segment['end_sec'])}] {segment['text']}")
        lines.append("")

    target.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return target
