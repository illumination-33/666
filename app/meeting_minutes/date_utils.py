"""Korean date extraction and due-date normalization helpers."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from app.meeting_minutes.models import UNKNOWN


WEEKDAY_INDEX = {
    "월요일": 0,
    "화요일": 1,
    "수요일": 2,
    "목요일": 3,
    "금요일": 4,
    "토요일": 5,
    "일요일": 6,
}

SHORT_WEEKDAY_INDEX = {
    "월": 0,
    "화": 1,
    "수": 2,
    "목": 3,
    "금": 4,
    "토": 5,
    "일": 6,
}


def extract_meeting_date(text: str, date_hint: str | None, created_at: str) -> tuple[str, bool]:
    if date_hint:
        parsed = normalize_date_text(date_hint, created_at)
        if parsed != UNKNOWN:
            return parsed, True

    match = re.search(r"(20\d{2})[-./년\s]*(\d{1,2})[-./월\s]*(\d{1,2})일?", text)
    if match:
        return _safe_iso_date(int(match.group(1)), int(match.group(2)), int(match.group(3))), True

    match = re.search(r"(\d{1,2})월\s*(\d{1,2})일", text)
    if match:
        year = _created_year(created_at)
        return _safe_iso_date(year, int(match.group(1)), int(match.group(2))), True

    return UNKNOWN, False


def normalize_date_text(value: str | None, created_at: str, meeting_date: str | None = None) -> str:
    if not value:
        return UNKNOWN
    text = value.strip()
    ref_year = _date_year(meeting_date) or _created_year(created_at)

    match = re.search(r"(20\d{2})[-./년\s]*(\d{1,2})[-./월\s]*(\d{1,2})일?", text)
    if match:
        return _safe_iso_date(int(match.group(1)), int(match.group(2)), int(match.group(3)))

    match = re.search(r"(\d{1,2})월\s*(\d{1,2})일", text)
    if match:
        return _safe_iso_date(ref_year, int(match.group(1)), int(match.group(2)))

    if "이번 주" in text or "다음 주" in text:
        if not meeting_date or meeting_date == UNKNOWN:
            return UNKNOWN
        base = datetime.strptime(meeting_date, "%Y-%m-%d").date()
        offset_weeks = 1 if "다음 주" in text else 0
        target_week = base - timedelta(days=base.weekday()) + timedelta(weeks=offset_weeks)
        day_index = _extract_weekday_index(text)
        if day_index is None:
            return UNKNOWN
        return (target_week + timedelta(days=day_index)).isoformat()

    return UNKNOWN


def extract_due_text(sentence: str) -> str | None:
    patterns = [
        r"20\d{2}[-./년\s]*\d{1,2}[-./월\s]*\d{1,2}일?",
        r"\d{1,2}월\s*\d{1,2}일",
        r"(?:이번 주|다음 주)\s*(?:월요일|화요일|수요일|목요일|금요일|토요일|일요일|월|화|수|목|금|토|일)",
        r"\d{1,2}시\s*[^\s,.!?]{0,20}\s*(?:전|까지)",
        r"오전 중|오후 중|금주 내|이번 주 내|다음 주 내",
    ]
    for pattern in patterns:
        match = re.search(pattern, sentence)
        if match:
            return match.group(0).strip()
    return None


def _extract_weekday_index(text: str) -> int | None:
    for name, index in WEEKDAY_INDEX.items():
        if name in text:
            return index
    for short, index in SHORT_WEEKDAY_INDEX.items():
        if short in text:
            return index
    return None


def _safe_iso_date(year: int, month: int, day: int) -> str:
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return UNKNOWN


def _created_year(created_at: str) -> int:
    try:
        return datetime.fromisoformat(created_at.replace("Z", "+00:00")).year
    except ValueError:
        return datetime.now().year


def _date_year(value: str | None) -> int | None:
    if not value or value == UNKNOWN:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").year
    except ValueError:
        return None

