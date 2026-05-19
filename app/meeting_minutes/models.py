"""Data structures for meeting minutes output."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


UNKNOWN = "미확인"


@dataclass
class MeetingContext:
    project: str = "CMS"
    meeting_title: str | None = None
    meeting_date: str | None = None
    participants_hint: list[str] = field(default_factory=list)
    confluence_space_key: str | None = None
    confluence_parent_page_id: str | None = None
    reference_files: list[str] = field(default_factory=list)
    reference_summary: str | None = None


@dataclass
class SpeakerSegment:
    speaker: str
    start_time: str
    end_time: str
    text: str


@dataclass
class UserOptions:
    create_new_page: bool = True
    update_existing_page_id: str | None = None
    include_raw_transcript_link: bool = True
    include_confidence_flags: bool = True
    publish_to_confluence: bool = False


@dataclass
class MinutesInput:
    transcript_id: str
    transcript_text: str
    source_audio_file: str | None
    created_at: str
    language: str
    meeting_context: MeetingContext
    speaker_segments: list[SpeakerSegment] = field(default_factory=list)
    user_options: UserOptions = field(default_factory=UserOptions)


@dataclass
class DiscussionTopic:
    time: str = UNKNOWN
    presenter: str = UNKNOWN
    item: str = UNKNOWN
    notes: list[str] = field(default_factory=list)
    evidence_quote: str | None = None


@dataclass
class ActionItem:
    category: str
    action_item: str
    owner: str = UNKNOWN
    due_date: str = UNKNOWN
    due_date_text: str | None = None
    status: str = "OPEN"
    source_evidence: str | None = None


@dataclass
class Decision:
    decision: str
    owner: str = UNKNOWN
    source_evidence: str | None = None


@dataclass
class OpenQuestion:
    question: str
    reason: str


@dataclass
class QualityFlag:
    type: str
    message: str


@dataclass
class MeetingMinutes:
    title: str
    date: str = UNKNOWN
    participants: list[str] = field(default_factory=list)
    goals: list[str] = field(default_factory=list)
    discussion_topics: list[DiscussionTopic] = field(default_factory=list)
    action_items: list[ActionItem] = field(default_factory=list)
    decisions: list[Decision] = field(default_factory=list)
    open_questions: list[OpenQuestion] = field(default_factory=list)
    quality_flags: list[QualityFlag] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class MeetingMinutesDocument:
    meeting_minutes: MeetingMinutes

    def to_dict(self) -> dict[str, Any]:
        return {"meeting_minutes": self.meeting_minutes.to_dict()}


@dataclass
class ConfluencePublishResult:
    status: str
    page_id: str | None = None
    page_url: str | None = None
    error: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

