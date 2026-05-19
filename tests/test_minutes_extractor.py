import json

import pytest

from app.meeting_minutes.errors import MeetingMinutesError
from app.meeting_minutes.extractor import (
    RuleBasedMinutesExtractor,
    has_long_common_substring,
    validate_not_transcript_copy,
)
from app.meeting_minutes.models import MeetingContext, MinutesInput


SMOKE_TEXT = (
    "오늘 회의는 CMS 브릿지 구축 일정 점검입니다. "
    "참석자는 조병규 대표, 신효철 이사, 양청우 책임입니다. "
    "6월 말 운영 목표에 맞춰 대시보드, 레이아웃, 공사, 네트워크 일정을 재정렬해야 합니다. "
    "네트워크 일정은 방영관 책임과 다시 협의하기로 했습니다. "
    "누락 항목은 Jira에 즉시 등록하기로 했습니다."
)

LONG_TRANSCRIPT = (
    "아니 지금 무슨 데이터를 어디서 가져와서 어떻게 반영하겠다는 건지 먼저 정리해야 합니다. "
    "사업계획서에 연동할 데이터 리스트와 키 기준이 아직 없습니다. "
    "스토리포인트만으로 인건비를 배분하면 부정확하니 Python 계산과 DAX 계산을 분리해야 합니다. "
    "M1 배열 변경 시 역산 기준도 문서화해야 합니다. "
    "1시 KFS 미팅 전까지 리스트를 작성하고 반영 위치를 정리하세요."
)

PROFANITY_TRANSCRIPT = "시발 왜 이 따위로 했냐. 이 새끼야 데이터 정리 다시 해."


def _input(text: str = SMOKE_TEXT, meeting_date: str | None = "2026-05-12") -> MinutesInput:
    return MinutesInput(
        transcript_id="sample",
        transcript_text=text,
        source_audio_file="sample.m4a",
        created_at="2026-05-12T09:00:00+09:00",
        language="ko",
        meeting_context=MeetingContext(project="CMS", meeting_date=meeting_date),
    )


def flatten_minutes(document) -> str:
    return json.dumps(document.to_dict(), ensure_ascii=False)


def test_extracts_date_from_hint() -> None:
    document = RuleBasedMinutesExtractor().extract(_input(meeting_date="2026-05-12"))
    assert document.meeting_minutes.date == "2026-05-12"


def test_extracts_participants() -> None:
    document = RuleBasedMinutesExtractor().extract(_input())
    assert document.meeting_minutes.participants == ["조병규 대표", "신효철 이사", "양청우 책임"]


def test_discussion_topics_split_and_notes_are_bullets() -> None:
    document = RuleBasedMinutesExtractor().extract(_input(LONG_TRANSCRIPT))
    topics = document.meeting_minutes.discussion_topics
    assert len(topics) >= 2
    for topic in topics:
        assert isinstance(topic.notes, list)
        assert 1 <= len(topic.notes) <= 6
        for note in topic.notes:
            assert len(note) <= 250


def test_extracts_action_items_owner_and_due_text() -> None:
    text = (
        "이진규야 1시 KFS 미팅 전까지 데이터 리스트 작성해. "
        "누락 항목은 Jira에 즉시 등록하기로 했습니다. "
        "Python 계산과 DAX 계산 기준도 문서화해야 합니다."
    )
    document = RuleBasedMinutesExtractor().extract(_input(text=text))
    actions = document.meeting_minutes.action_items
    assert len(actions) >= 2
    assert any(item.owner in ("이진규", "미확인") for item in actions)
    assert any(item.due_date_text for item in actions)


def test_separates_decisions_from_action_items() -> None:
    text = (
        "6월 말 운영 목표에 맞춰 대시보드, 레이아웃, 공사, 네트워크 일정을 재정렬하기로 결정했습니다. "
        "누락 항목은 Jira에 즉시 등록하기로 했습니다."
    )
    document = RuleBasedMinutesExtractor().extract(_input(text=text))
    decisions = [item.decision for item in document.meeting_minutes.decisions]
    actions = [item.action_item for item in document.meeting_minutes.action_items]
    assert len(actions) >= 1
    assert any("Jira 등록" in action for action in actions)
    assert all("Jira 등록" not in decision for decision in decisions)


def test_missing_date_is_quality_flag_not_failure() -> None:
    document = RuleBasedMinutesExtractor().extract(_input(meeting_date=None))
    assert any(flag.type == "missing_date" for flag in document.meeting_minutes.quality_flags)


def test_minutes_should_not_copy_long_transcript_chunks() -> None:
    transcript = ("아니 지금 무슨 데이터를 어디서 가져와서 어떻게 반영하겠다는 건지 먼저 정리해야 합니다. " * 5).strip()
    document = RuleBasedMinutesExtractor().extract(_input(text=transcript))
    rendered = flatten_minutes(document)
    assert not has_long_common_substring(rendered, transcript, min_length=80)


def test_action_item_should_be_short_executable_task() -> None:
    document = RuleBasedMinutesExtractor().extract(_input(text=LONG_TRANSCRIPT))
    for item in document.meeting_minutes.action_items:
        assert len(item.action_item) <= 120
        assert "?" not in item.action_item


def test_profanity_should_not_appear_in_minutes() -> None:
    document = RuleBasedMinutesExtractor().extract(_input(text=PROFANITY_TRANSCRIPT))
    text = flatten_minutes(document)
    for term in ("시발", "새끼", "병신", "등신"):
        assert term not in text


def test_validate_not_transcript_copy_detects_issues() -> None:
    document = RuleBasedMinutesExtractor().extract(_input(text=LONG_TRANSCRIPT))
    issues = validate_not_transcript_copy(document, LONG_TRANSCRIPT)
    assert isinstance(issues, list)


def test_ai_meeting_should_not_force_cms_topics() -> None:
    ai_text = (
        "CMUX 기반으로 오케스트레이터가 Generator와 Validator를 분리 운영하는 방식이 필요합니다. "
        "VS Code 터미널과 CLI로 멀티 에이전트 실행 흐름을 통합해야 합니다. "
        "Confluence 문서와 Jira 실행 항목 연계 기준도 정리해야 합니다."
    )
    document = RuleBasedMinutesExtractor().extract(_input(text=ai_text))
    topic_items = [topic.item for topic in document.meeting_minutes.discussion_topics]
    assert any("에이전트" in item or "실행 환경" in item for item in topic_items)
    assert all("사업계획서" not in item for item in topic_items)


def test_notes_should_keep_detail_not_only_generic_templates() -> None:
    text = (
        "M1 기준 월 배열을 2026년 6월 말 운영 목표에 맞춰 변경하고, "
        "Python 계산 로직과 DAX 계산 로직의 입력 키를 분리해야 합니다. "
        "Confluence 문서와 Jira 등록 필드를 동일 키로 맞춰야 합니다."
    )
    document = RuleBasedMinutesExtractor().extract(_input(text=text))
    notes = [note for topic in document.meeting_minutes.discussion_topics for note in topic.notes]
    assert any(("M1" in note or "Python" in note or "Jira" in note or "Confluence" in note) for note in notes)


def test_empty_transcript_fails() -> None:
    with pytest.raises(MeetingMinutesError) as exc:
        RuleBasedMinutesExtractor().extract(_input(text=""))
    assert exc.value.code == "EMPTY_TRANSCRIPT"
