"""Manual schema validation for meeting minutes artifacts."""

from __future__ import annotations

from typing import Any

from app.meeting_minutes.errors import MeetingMinutesError


QUALITY_FLAG_TYPES = {
    "missing_date",
    "missing_owner",
    "ambiguous_decision",
    "low_confidence_summary",
}


def validate_minutes_payload(payload: dict[str, Any]) -> None:
    if not isinstance(payload, dict) or not isinstance(payload.get("meeting_minutes"), dict):
        raise MeetingMinutesError("MINUTES_SCHEMA_VALIDATION_FAILED", "missing meeting_minutes root")

    minutes = payload["meeting_minutes"]
    required = {
        "title",
        "date",
        "participants",
        "goals",
        "discussion_topics",
        "action_items",
        "decisions",
        "open_questions",
        "quality_flags",
    }
    missing = required - minutes.keys()
    if missing:
        raise MeetingMinutesError("MINUTES_SCHEMA_VALIDATION_FAILED", details={"missing": sorted(missing)})

    _require_list(minutes, "participants")
    _require_list(minutes, "goals")
    _require_list(minutes, "discussion_topics")
    _require_list(minutes, "action_items")
    _require_list(minutes, "decisions")
    _require_list(minutes, "open_questions")
    _require_list(minutes, "quality_flags")

    for topic in minutes["discussion_topics"]:
        _require_keys(topic, {"time", "presenter", "item", "notes", "evidence_quote"}, "discussion_topics")
        if not isinstance(topic["notes"], list):
            raise MeetingMinutesError("MINUTES_SCHEMA_VALIDATION_FAILED", "topic notes must be a list")

    for item in minutes["action_items"]:
        _require_keys(
            item,
            {"category", "action_item", "owner", "due_date", "due_date_text", "status", "source_evidence"},
            "action_items",
        )
        if item["status"] != "OPEN":
            raise MeetingMinutesError("MINUTES_SCHEMA_VALIDATION_FAILED", "action item status must be OPEN")

    for decision in minutes["decisions"]:
        _require_keys(decision, {"decision", "owner", "source_evidence"}, "decisions")

    for flag in minutes["quality_flags"]:
        _require_keys(flag, {"type", "message"}, "quality_flags")
        if flag["type"] not in QUALITY_FLAG_TYPES:
            raise MeetingMinutesError(
                "MINUTES_SCHEMA_VALIDATION_FAILED",
                "invalid quality flag type",
                {"type": flag["type"]},
            )


def _require_list(parent: dict[str, Any], key: str) -> None:
    if not isinstance(parent.get(key), list):
        raise MeetingMinutesError("MINUTES_SCHEMA_VALIDATION_FAILED", f"{key} must be a list")


def _require_keys(item: Any, keys: set[str], label: str) -> None:
    if not isinstance(item, dict):
        raise MeetingMinutesError("MINUTES_SCHEMA_VALIDATION_FAILED", f"{label} item must be object")
    missing = keys - item.keys()
    if missing:
        raise MeetingMinutesError(
            "MINUTES_SCHEMA_VALIDATION_FAILED",
            f"{label} item missing required keys",
            {"missing": sorted(missing)},
        )
