"""Canonical JSON writer."""

from __future__ import annotations

import json
from pathlib import Path

from app.schemas.transcript_schema import validate_transcript_payload


def write_json(payload: dict[str, object], path: str | Path) -> Path:
    validate_transcript_payload(payload)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return target
