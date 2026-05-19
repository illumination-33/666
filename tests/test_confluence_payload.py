import json
from pathlib import Path

import pytest

from app.meeting_minutes.confluence_client import ConfluenceConfig, build_create_page_payload, safe_payload_for_log
from app.meeting_minutes.errors import MeetingMinutesError
from app.meeting_minutes.llm import call_llm_with_retry


def test_confluence_payload_contains_storage_sections_and_no_token() -> None:
    payload = build_create_page_payload(
        title="[회의록] 2026-05-12 CMS",
        html="<h1>회의록</h1>",
        space_key="CMS",
        parent_page_id="123456789",
    )
    safe = safe_payload_for_log(payload)
    serialized = json.dumps(safe, ensure_ascii=False)

    assert payload["space"]["key"] == "CMS"
    assert payload["ancestors"][0]["id"] == "123456789"
    assert payload["body"]["storage"]["representation"] == "storage"
    assert "TOKEN" not in serialized
    assert "CONFLUENCE_API_TOKEN" not in serialized


def test_confluence_payload_allows_missing_parent() -> None:
    payload = build_create_page_payload(
        title="[회의록] 2026-05-12 CMS",
        html="<h1>회의록</h1>",
        space_key="~user",
        parent_page_id=None,
    )
    assert payload["space"]["key"] == "~user"
    assert "ancestors" not in payload


def test_llm_json_parse_failure_retries_then_fails() -> None:
    attempts = {"count": 0}

    def bad_llm(_retry_hint: str | None) -> str:
        attempts["count"] += 1
        return "not-json"

    with pytest.raises(MeetingMinutesError) as exc:
        call_llm_with_retry(bad_llm, max_attempts=2)

    assert attempts["count"] == 2
    assert exc.value.code == "LLM_SCHEMA_VALIDATION_FAILED"


def test_confluence_config_falls_back_to_jira_credentials(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "JIRA_BASE_URL=https://example.atlassian.net",
                "JIRA_EMAIL=user@example.com",
                "JIRA_API_TOKEN=token-123",
                "CONFLUENCE_SPACE_KEY=CMS",
                "CONFLUENCE_PARENT_PAGE_ID=123456",
            ]
        ),
        encoding="utf-8",
    )
    config = ConfluenceConfig.from_env(env_file)
    assert config.base_url == "https://example.atlassian.net/wiki"
    assert config.email == "user@example.com"
    assert config.api_token == "token-123"
    assert config.space_key == "CMS"
    assert config.parent_page_id == "123456"


def test_confluence_config_allows_missing_space_and_parent_with_jira_fallback(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "JIRA_BASE_URL=https://example.atlassian.net",
                "JIRA_EMAIL=user@example.com",
                "JIRA_API_TOKEN=token-123",
            ]
        ),
        encoding="utf-8",
    )
    config = ConfluenceConfig.from_env(env_file)
    assert config.base_url == "https://example.atlassian.net/wiki"
    assert config.email == "user@example.com"
    assert config.api_token == "token-123"
    assert config.space_key is None
    assert config.parent_page_id is None

