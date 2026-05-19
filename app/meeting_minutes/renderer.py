"""Render meeting minutes to Confluence storage-compatible HTML."""

from __future__ import annotations

from html import escape

from app.meeting_minutes.extractor import summarize_action_text
from app.meeting_minutes.models import MeetingMinutesDocument, QualityFlag, UNKNOWN


def build_page_title(document: MeetingMinutesDocument, created_date: str) -> tuple[str, bool]:
    minutes = document.meeting_minutes
    date_value = minutes.date if minutes.date != UNKNOWN else created_date
    raw_title = (minutes.title or "").strip()
    title = raw_title if raw_title and raw_title != UNKNOWN else "전사 기반 회의록"
    return f"[회의록] {date_value} {title}", minutes.date == UNKNOWN


def render_confluence_html(
    document: MeetingMinutesDocument,
    transcript_id: str | None = None,
    source_audio_file: str | None = None,
    created_date: str | None = None,
) -> str:
    minutes = document.meeting_minutes
    warning = ""
    if minutes.date == UNKNOWN and created_date:
        warning = (
            "<p><strong>⚠ 회의일자가 전사 내용에서 명확히 확인되지 않아 "
            "생성일 기준으로 작성됨.</strong></p>"
        )

    _enforce_action_item_length(document)

    parts = [
        "<h1>회의록</h1>",
        warning,
        "<h2>Date</h2>",
        f"<p>{escape(minutes.date)}</p>",
        "<h2>Participants</h2>",
        render_list(minutes.participants),
        "<h2>Goals</h2>",
        render_list(minutes.goals),
        "<h2>Discussion topics</h2>",
        render_discussion_table(document),
        "<h2>Action items</h2>",
        render_action_table(document),
        "<h2>Decisions</h2>",
        render_list([item.decision for item in minutes.decisions]),
        "<h2>Open Questions / 확인 필요</h2>",
        render_list([f"{item.question} - {item.reason}" for item in minutes.open_questions]),
    ]

    if transcript_id or source_audio_file:
        parts.extend(
            [
                "<h2>Source Transcript</h2>",
                "<ul>",
                f"<li>transcript_id: {escape(transcript_id or '')}</li>",
                f"<li>source_audio_file: {escape(source_audio_file or '')}</li>",
                "</ul>",
            ]
        )

    return "\n".join(part for part in parts if part)


def render_list(values: list[str]) -> str:
    if not values:
        return f"<p>{escape(UNKNOWN)}</p>"
    return "<ul>\n" + "\n".join(f"  <li>{escape(value)}</li>" for value in values) + "\n</ul>"


def render_discussion_table(document: MeetingMinutesDocument) -> str:
    rows = []
    for topic in document.meeting_minutes.discussion_topics:
        notes_html = render_notes_cell(topic.notes)
        rows.append(
            "<tr>"
            f"<td>{escape(topic.presenter)}</td>"
            f"<td>{escape(topic.item)}</td>"
            f"<td>{notes_html}</td>"
            "</tr>"
        )
    if not rows:
        rows.append(
            f"<tr><td>{escape(UNKNOWN)}</td><td>{escape(UNKNOWN)}</td>"
            f"<td>{escape(UNKNOWN)}</td></tr>"
        )
    return (
        "<table data-layout='default' style='table-layout:fixed; width:1100px;'>"
        "<colgroup>"
        "<col style='width:90px;' />"
        "<col style='width:180px;' />"
        "<col style='width:830px;' />"
        "</colgroup>"
        "<thead><tr>"
        "<th>Presenter</th>"
        "<th>Item</th>"
        "<th>Notes</th>"
        "</tr></thead>"
        "<tbody>"
        + "".join(rows)
        + "</tbody></table>"
    )


def render_notes_cell(notes: list[str] | str) -> str:
    if isinstance(notes, str):
        note_items = [item.strip("- ").strip() for item in notes.splitlines() if item.strip()]
    else:
        note_items = [item.strip() for item in notes if item and item.strip()]
    if not note_items:
        return escape(UNKNOWN)
    note_items = note_items[:6]
    return "<ul>" + "".join(f"<li>{escape(item)}</li>" for item in note_items) + "</ul>"


def render_action_table(document: MeetingMinutesDocument) -> str:
    rows = []
    for item in document.meeting_minutes.action_items:
        rows.append(
            "<tr>"
            f"<td>{escape(item.category)}</td>"
            f"<td>{escape(item.action_item)}</td>"
            f"<td>{escape(item.owner)}</td>"
            f"<td>{escape(item.due_date)}</td>"
            "</tr>"
        )
    if not rows:
        rows.append(
            f"<tr><td>{escape(UNKNOWN)}</td><td>{escape(UNKNOWN)}</td>"
            f"<td>{escape(UNKNOWN)}</td><td>{escape(UNKNOWN)}</td></tr>"
        )
    return (
        "<table><thead><tr><th>구분</th><th>Action Item</th><th>담당자</th><th>기한</th></tr></thead>"
        "<tbody>"
        + "".join(rows)
        + "</tbody></table>"
    )


def _enforce_action_item_length(document: MeetingMinutesDocument) -> None:
    for item in document.meeting_minutes.action_items:
        if len(item.action_item) <= 120:
            continue
        item.action_item = summarize_action_text(item.action_item)
        if len(item.action_item) > 120:
            item.action_item = item.action_item[:117].rstrip() + "..."
        document.meeting_minutes.quality_flags.append(
            QualityFlag(
                type="low_confidence_summary",
                message=f"Action Item 길이 초과로 축약됨: {item.action_item[:40]}",
            )
        )

