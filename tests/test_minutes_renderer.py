from app.meeting_minutes.extractor import RuleBasedMinutesExtractor
from app.meeting_minutes.models import MeetingContext, MinutesInput
from app.meeting_minutes.renderer import build_page_title, render_confluence_html


def _document(text: str, meeting_date: str | None = "2026-05-12"):
    return RuleBasedMinutesExtractor().extract(
        MinutesInput(
            transcript_id="sample",
            transcript_text=text,
            source_audio_file="sample.m4a",
            created_at="2026-05-12T09:00:00+09:00",
            language="ko",
            meeting_context=MeetingContext(project="CMS", meeting_date=meeting_date),
        )
    )


def test_confluence_html_contains_required_sections() -> None:
    document = _document("오늘 회의는 CMS 브릿지 구축 일정 점검입니다. 참석자는 조병규 대표입니다.")
    html = render_confluence_html(document, transcript_id="sample", source_audio_file="sample.m4a")

    assert "<h2>Date</h2>" in html
    assert "<h2>Participants</h2>" in html
    assert "<h2>Goals</h2>" in html
    assert "<h2>Discussion topics</h2>" in html
    assert "<h2>Action items</h2>" in html
    assert "<h2>Decisions</h2>" in html
    assert "<th>구분</th>" in html
    assert "<th>담당자</th>" in html


def test_discussion_notes_rendered_as_list_not_br_text() -> None:
    document = _document(
        "오늘 회의는 사업계획서 데이터 연동 점검입니다. "
        "데이터 리스트를 먼저 작성해야 하고, 계산 로직은 Python과 DAX를 구분해야 합니다."
    )
    html = render_confluence_html(document)
    assert "<ul><li>" in html
    assert "<br />" not in html


def test_page_title_uses_created_date_when_meeting_date_missing() -> None:
    document = _document("오늘 회의는 CMS 브릿지 구축 일정 점검입니다.", meeting_date=None)
    title, used_created = build_page_title(document, "2026-05-12")
    assert title == "[회의록] 2026-05-12 CMS 브릿지 구축 일정 점검함"
    assert used_created is True
