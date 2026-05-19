"""LLM helpers for meeting minutes generation."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from app.meeting_minutes.confluence_client import read_env_file
from app.meeting_minutes.errors import MeetingMinutesError
from app.meeting_minutes.models import (
    UNKNOWN,
    ActionItem,
    Decision,
    DiscussionTopic,
    MeetingMinutes,
    MeetingMinutesDocument,
    MinutesInput,
    OpenQuestion,
    QualityFlag,
)
from app.meeting_minutes.schema import QUALITY_FLAG_TYPES, validate_minutes_payload


SYSTEM_PROMPT = """You are an enterprise meeting-minutes recorder for Korean meetings.
Use only transcript evidence. Do not invent facts.
Output ONLY JSON that matches the required schema.

Rules:
1) Structure must contain: Date, Participants, Goals, Discussion topics, Action items, Decisions.
2) Keep details: numbers, dates, owners, systems, artifacts.
3) Notes must be concise bullet-like lines, not raw transcript copy.
4) Action item must be executable single task.
5) If owner is unclear -> "미확인".
6) If due date is unclear -> "미확인", and keep raw due text in due_date_text when present.
7) Keep decisions separate from action items.
8) Uncertain points go to quality_flags.
"""


USER_PROMPT_TEMPLATE = """다음 전사본으로 공식 회의록을 작성하라.

[회의 컨텍스트]
- 프로젝트: {project}
- 회의명 힌트: {meeting_title}
- 회의일자 힌트: {meeting_date}
- 참석자 힌트: {participants_hint}

[필수 구조]
- Date
- Participants
- Goals
- Discussion topics: Time / Presenter / Item / Notes
- Action items: 구분 / Action Item / 담당자 / 기한
- Decisions

[작성 규칙]
- 전사에 없는 사실 생성 금지
- 원문 장문 복사 금지
- Notes는 핵심 bullet 형태(3~6개 권장)
- Action Item은 실행 가능한 단일 업무
- 기한/담당자 불명확하면 "미확인"

[전사본]
{transcript_text}

[추가 컨텍스트]
- 레퍼런스 요약: {reference_summary}
"""


RETRY_INSTRUCTION = """이전 응답은 스키마/품질 기준을 만족하지 못했다.
JSON 스키마를 정확히 맞추고, Notes/Action item을 더 간결한 업무형으로 재작성하라.
"""


def parse_llm_json_response(raw_response: str) -> dict[str, Any]:
    payload = _load_json_candidate(raw_response)
    normalized = _normalize_minutes_payload(payload)
    _ensure_minutes_not_empty(normalized)
    try:
        validate_minutes_payload(normalized)
    except MeetingMinutesError as exc:
        raise MeetingMinutesError("LLM_SCHEMA_VALIDATION_FAILED", details=exc.details) from exc
    return normalized


def call_llm_with_retry(callable_llm: Callable[[str | None], str], max_attempts: int = 2) -> dict[str, Any]:
    last_error: MeetingMinutesError | None = None
    retry_hint: str | None = None
    for _ in range(max_attempts):
        try:
            return parse_llm_json_response(callable_llm(retry_hint))
        except MeetingMinutesError as exc:
            last_error = exc
            retry_hint = RETRY_INSTRUCTION
    assert last_error is not None
    raise last_error


def generate_minutes_with_chatgpt(
    data: MinutesInput,
    model: str,
    api_key_env: str = "OPENAI_API_KEY",
    env_path: str = ".env",
    timeout_sec: int = 120,
) -> MeetingMinutesDocument:
    env_values = read_env_file(env_path)
    api_key = (os.getenv(api_key_env) or env_values.get(api_key_env) or "").strip()
    if not api_key:
        raise MeetingMinutesError(
            "LLM_SCHEMA_VALIDATION_FAILED",
            f"Missing API key env: {api_key_env}",
        )

    def _invoke(retry_hint: str | None) -> str:
        user_prompt = _build_user_prompt(data)
        if retry_hint:
            user_prompt = f"{user_prompt}\n\n[재시도 지시]\n{retry_hint}"
        return _chat_completion_json(
            api_key=api_key,
            model=model,
            system_prompt=SYSTEM_PROMPT,
            user_prompt=user_prompt,
            timeout_sec=timeout_sec,
        )

    payload = call_llm_with_retry(_invoke, max_attempts=2)
    return document_from_payload(payload)


def generate_minutes_with_ollama(
    data: MinutesInput,
    model: str,
    base_url: str = "http://127.0.0.1:11434",
    timeout_sec: int = 180,
    transcript_max_chars: int = 24000,
) -> MeetingMinutesDocument:
    def _invoke(retry_hint: str | None) -> str:
        user_prompt = _build_user_prompt(data, transcript_max_chars=transcript_max_chars)
        if retry_hint:
            user_prompt = f"{user_prompt}\n\n[재시도 지시]\n{retry_hint}"
        return _ollama_chat_json(
            base_url=base_url,
            model=model,
            system_prompt=SYSTEM_PROMPT,
            user_prompt=user_prompt,
            timeout_sec=timeout_sec,
        )

    payload = call_llm_with_retry(_invoke, max_attempts=2)
    return document_from_payload(payload)


def document_from_payload(payload: dict[str, Any]) -> MeetingMinutesDocument:
    validate_minutes_payload(payload)
    minutes = payload["meeting_minutes"]

    return MeetingMinutesDocument(
        meeting_minutes=MeetingMinutes(
            title=str(minutes.get("title", "")),
            date=str(minutes.get("date", UNKNOWN)),
            participants=[str(value) for value in minutes.get("participants", [])],
            goals=[str(value) for value in minutes.get("goals", [])],
            discussion_topics=[
                DiscussionTopic(
                    time=str(topic.get("time", UNKNOWN)),
                    presenter=str(topic.get("presenter", UNKNOWN)),
                    item=str(topic.get("item", UNKNOWN)),
                    notes=[str(value) for value in topic.get("notes", [])],
                    evidence_quote=topic.get("evidence_quote"),
                )
                for topic in minutes.get("discussion_topics", [])
            ],
            action_items=[
                ActionItem(
                    category=str(item.get("category", UNKNOWN)),
                    action_item=str(item.get("action_item", UNKNOWN)),
                    owner=str(item.get("owner", UNKNOWN)),
                    due_date=str(item.get("due_date", UNKNOWN)),
                    due_date_text=item.get("due_date_text"),
                    status=str(item.get("status", "OPEN")),
                    source_evidence=item.get("source_evidence"),
                )
                for item in minutes.get("action_items", [])
            ],
            decisions=[
                Decision(
                    decision=str(item.get("decision", UNKNOWN)),
                    owner=str(item.get("owner", UNKNOWN)),
                    source_evidence=item.get("source_evidence"),
                )
                for item in minutes.get("decisions", [])
            ],
            open_questions=[
                OpenQuestion(
                    question=str(item.get("question", UNKNOWN)),
                    reason=str(item.get("reason", UNKNOWN)),
                )
                for item in minutes.get("open_questions", [])
            ],
            quality_flags=[
                QualityFlag(
                    type=str(item.get("type", "low_confidence_summary")),
                    message=str(item.get("message", "")),
                )
                for item in minutes.get("quality_flags", [])
            ],
        )
    )


def _build_user_prompt(data: MinutesInput, transcript_max_chars: int | None = None) -> str:
    context = data.meeting_context
    participants_hint = ", ".join(context.participants_hint) if context.participants_hint else UNKNOWN
    reference_summary = context.reference_summary or UNKNOWN
    transcript_text = data.transcript_text
    if transcript_max_chars and transcript_max_chars > 0 and len(transcript_text) > transcript_max_chars:
        head_len = transcript_max_chars // 2
        tail_len = transcript_max_chars - head_len
        transcript_text = (
            transcript_text[:head_len]
            + "\n\n[...중간 전사 생략...]\n\n"
            + transcript_text[-tail_len:]
        )

    return USER_PROMPT_TEMPLATE.format(
        project=context.project,
        meeting_title=context.meeting_title or UNKNOWN,
        meeting_date=context.meeting_date or UNKNOWN,
        participants_hint=participants_hint,
        transcript_text=transcript_text,
        reference_summary=reference_summary,
    )


def _chat_completion_json(
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    timeout_sec: int,
) -> str:
    url = "https://api.openai.com/v1/chat/completions"
    body = {
        "model": model,
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    request = urllib.request.Request(
        url=url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_sec) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")
        raise MeetingMinutesError(
            "LLM_SCHEMA_VALIDATION_FAILED",
            "OpenAI API request failed",
            {"status": exc.code, "body": detail[:500]},
        ) from exc
    except urllib.error.URLError as exc:
        raise MeetingMinutesError(
            "LLM_SCHEMA_VALIDATION_FAILED",
            "OpenAI API network error",
            {"reason": str(exc.reason)},
        ) from exc

    choices = payload.get("choices") or []
    if not choices:
        raise MeetingMinutesError("LLM_SCHEMA_VALIDATION_FAILED", "OpenAI response missing choices")
    message = choices[0].get("message") or {}
    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        raise MeetingMinutesError("LLM_SCHEMA_VALIDATION_FAILED", "OpenAI response content is empty")
    return content


def _ollama_chat_json(
    base_url: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    timeout_sec: int,
) -> str:
    url = base_url.rstrip("/") + "/api/chat"
    body = {
        "model": model,
        "stream": False,
        "format": "json",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "options": {
            "temperature": 0.1,
        },
    }
    request = urllib.request.Request(
        url=url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_sec) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")
        raise MeetingMinutesError(
            "LLM_SCHEMA_VALIDATION_FAILED",
            "Ollama API request failed",
            {"status": exc.code, "body": detail[:500]},
        ) from exc
    except urllib.error.URLError as exc:
        raise MeetingMinutesError(
            "LLM_SCHEMA_VALIDATION_FAILED",
            "Ollama API network error",
            {"reason": str(exc.reason), "base_url": base_url},
        ) from exc

    message = payload.get("message") if isinstance(payload, dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise MeetingMinutesError("LLM_SCHEMA_VALIDATION_FAILED", "Ollama response content is empty")
    return content


def _load_json_candidate(raw_response: str) -> dict[str, Any]:
    text = (raw_response or "").strip()
    if not text:
        raise MeetingMinutesError("LLM_SCHEMA_VALIDATION_FAILED", "LLM response is empty")

    # First try direct parse.
    try:
        value = json.loads(text)
        if isinstance(value, dict):
            return value
    except json.JSONDecodeError:
        pass

    # Remove markdown code fences if present.
    fenced = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE | re.DOTALL).strip()
    if fenced:
        try:
            value = json.loads(fenced)
            if isinstance(value, dict):
                return value
        except json.JSONDecodeError:
            pass

    # Extract first plausible JSON object.
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        candidate = text[start : end + 1]
        try:
            value = json.loads(candidate)
            if isinstance(value, dict):
                return value
        except json.JSONDecodeError as exc:
            raise MeetingMinutesError(
                "LLM_SCHEMA_VALIDATION_FAILED",
                "LLM response is not valid JSON",
                {"error": str(exc)},
            ) from exc

    raise MeetingMinutesError("LLM_SCHEMA_VALIDATION_FAILED", "LLM response did not contain a JSON object")


def _normalize_minutes_payload(payload: dict[str, Any]) -> dict[str, Any]:
    root = payload.get("meeting_minutes") if isinstance(payload.get("meeting_minutes"), dict) else payload
    if not isinstance(root, dict):
        raise MeetingMinutesError("LLM_SCHEMA_VALIDATION_FAILED", "meeting_minutes root is not an object")

    minutes: dict[str, Any] = {
        "title": _as_text(root.get("title"), UNKNOWN),
        "date": _as_text(root.get("date"), UNKNOWN),
        "participants": _as_text_list(root.get("participants")),
        "goals": _as_text_list(root.get("goals")),
        "discussion_topics": _normalize_topics(root.get("discussion_topics")),
        "action_items": _normalize_actions(root.get("action_items")),
        "decisions": _normalize_decisions(root.get("decisions")),
        "open_questions": _normalize_open_questions(root.get("open_questions")),
        "quality_flags": _normalize_quality_flags(root.get("quality_flags")),
    }
    return {"meeting_minutes": minutes}


def _ensure_minutes_not_empty(payload: dict[str, Any]) -> None:
    minutes = payload.get("meeting_minutes", {})
    if not isinstance(minutes, dict):
        raise MeetingMinutesError("LLM_SCHEMA_VALIDATION_FAILED", "meeting_minutes root is not an object")
    content_size = (
        len(minutes.get("participants", []))
        + len(minutes.get("goals", []))
        + len(minutes.get("discussion_topics", []))
        + len(minutes.get("action_items", []))
        + len(minutes.get("decisions", []))
    )
    if content_size == 0:
        raise MeetingMinutesError(
            "LLM_SCHEMA_VALIDATION_FAILED",
            "LLM returned empty minutes payload",
            {"reason": "empty_minutes"},
        )


def _normalize_topics(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    rows: list[dict[str, Any]] = []
    for row in value:
        if not isinstance(row, dict):
            continue
        notes = row.get("notes")
        if isinstance(notes, str):
            notes_list = [line.strip("- ").strip() for line in notes.splitlines() if line.strip()]
        else:
            notes_list = _as_text_list(notes)
        rows.append(
            {
                "time": _as_text(row.get("time"), UNKNOWN),
                "presenter": _as_text(row.get("presenter"), UNKNOWN),
                "item": _as_text(row.get("item"), UNKNOWN),
                "notes": notes_list[:6],
                "evidence_quote": row.get("evidence_quote"),
            }
        )
    return rows


def _normalize_actions(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    rows: list[dict[str, Any]] = []
    for row in value:
        if not isinstance(row, dict):
            continue
        status = _as_text(row.get("status"), "OPEN")
        if status != "OPEN":
            status = "OPEN"
        rows.append(
            {
                "category": _as_text(row.get("category"), UNKNOWN),
                "action_item": _as_text(row.get("action_item"), UNKNOWN),
                "owner": _as_text(row.get("owner"), UNKNOWN),
                "due_date": _as_text(row.get("due_date"), UNKNOWN),
                "due_date_text": row.get("due_date_text"),
                "status": status,
                "source_evidence": row.get("source_evidence"),
            }
        )
    return rows


def _normalize_decisions(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    rows: list[dict[str, Any]] = []
    for row in value:
        if not isinstance(row, dict):
            continue
        rows.append(
            {
                "decision": _as_text(row.get("decision"), UNKNOWN),
                "owner": _as_text(row.get("owner"), UNKNOWN),
                "source_evidence": row.get("source_evidence"),
            }
        )
    return rows


def _normalize_open_questions(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    rows: list[dict[str, Any]] = []
    for row in value:
        if not isinstance(row, dict):
            continue
        rows.append(
            {
                "question": _as_text(row.get("question"), UNKNOWN),
                "reason": _as_text(row.get("reason"), UNKNOWN),
            }
        )
    return rows


def _normalize_quality_flags(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    rows: list[dict[str, Any]] = []
    for row in value:
        if not isinstance(row, dict):
            continue
        flag_type = _as_text(row.get("type"), "low_confidence_summary")
        if flag_type not in QUALITY_FLAG_TYPES:
            flag_type = "low_confidence_summary"
        rows.append({"type": flag_type, "message": _as_text(row.get("message"), "")})
    return rows


def _as_text(value: Any, default: str = "") -> str:
    if value is None:
        return default
    text = str(value).strip()
    return text if text else default


def _as_text_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    result: list[str] = []
    for item in value:
        text = _as_text(item, "")
        if text:
            result.append(text)
    return result
