"""Meeting minutes error codes."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


ERROR_MESSAGES = {
    "EMPTY_TRANSCRIPT": "transcript_text is empty",
    "CONFLUENCE_AUTH_FAILED": "Confluence authentication failed",
    "CONFLUENCE_PARENT_NOT_FOUND": "Confluence parent_page_id was not found",
    "CONFLUENCE_CONFIG_MISSING": "Confluence configuration is incomplete",
    "LLM_SCHEMA_VALIDATION_FAILED": "LLM response did not match meeting minutes schema",
    "MINUTES_SCHEMA_VALIDATION_FAILED": "meeting minutes schema validation failed",
    "CONFLUENCE_REQUEST_FAILED": "Confluence request failed",
}


@dataclass
class MeetingMinutesError(Exception):
    code: str
    message: str | None = None
    details: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.message is None:
            self.message = ERROR_MESSAGES.get(self.code, self.code)
        super().__init__(f"{self.code}: {self.message}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "details": self.details,
        }
