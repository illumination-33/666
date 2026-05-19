"""Confluence REST client with token-safe payload helpers."""

from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.meeting_minutes.errors import MeetingMinutesError
from app.meeting_minutes.models import ConfluencePublishResult


@dataclass
class ConfluenceConfig:
    base_url: str
    email: str
    api_token: str
    space_key: str | None = None
    parent_page_id: str | None = None

    @classmethod
    def from_env(cls, env_path: str | Path = ".env") -> "ConfluenceConfig":
        values = read_env_file(env_path)
        merged = {**values, **os.environ}
        base_url = _resolve_base_url(merged)
        email = merged.get("CONFLUENCE_EMAIL") or merged.get("JIRA_EMAIL")
        api_token = merged.get("CONFLUENCE_API_TOKEN") or merged.get("JIRA_API_TOKEN")
        space_key = merged.get("CONFLUENCE_SPACE_KEY")
        parent_page_id = merged.get("CONFLUENCE_PARENT_PAGE_ID")

        required = [
            ("CONFLUENCE_BASE_URL", base_url),
            ("CONFLUENCE_EMAIL or JIRA_EMAIL", email),
            ("CONFLUENCE_API_TOKEN or JIRA_API_TOKEN", api_token),
        ]
        missing = [key for key, value in required if not value]
        if missing:
            raise MeetingMinutesError("CONFLUENCE_CONFIG_MISSING", details={"missing": missing})
        return cls(
            base_url=base_url.rstrip("/"),
            email=str(email),
            api_token=str(api_token),
            space_key=str(space_key) if space_key else None,
            parent_page_id=str(parent_page_id) if parent_page_id else None,
        )


class ConfluenceClient:
    def __init__(self, config: ConfluenceConfig) -> None:
        self.config = config

    def create_page(self, title: str, html: str) -> ConfluencePublishResult:
        target = self._resolve_target()
        payload = build_create_page_payload(
            title=title,
            html=html,
            space_key=target["space_key"],
            parent_page_id=target.get("parent_page_id"),
        )
        url = f"{self.config.base_url}/rest/api/content/"
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
                "Authorization": basic_auth_header(self.config.email, self.config.api_token),
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            code = map_confluence_error(exc.code)
            raise MeetingMinutesError(code, details={"status": exc.code, "reason": exc.reason}) from exc
        except urllib.error.URLError as exc:
            raise MeetingMinutesError("CONFLUENCE_REQUEST_FAILED", details={"reason": str(exc.reason)}) from exc

        links = body.get("_links", {})
        page_url = None
        if links.get("base") and links.get("webui"):
            page_url = f"{links['base']}{links['webui']}"
        return ConfluencePublishResult(status="published", page_id=str(body.get("id")), page_url=page_url)

    def _resolve_target(self) -> dict[str, str]:
        if self.config.space_key:
            return {
                "space_key": self.config.space_key,
                "parent_page_id": self.config.parent_page_id,
            }

        current = self._request_json("/rest/api/user/current?expand=personalSpace")
        personal_space = current.get("personalSpace", {}) if isinstance(current, dict) else {}
        space_key = personal_space.get("key")
        if not space_key:
            raise MeetingMinutesError(
                "CONFLUENCE_CONFIG_MISSING",
                "Could not resolve personal space key from Confluence user profile",
            )

        parent_page_id = self.config.parent_page_id
        if not parent_page_id:
            encoded_key = urllib.parse.quote(str(space_key), safe="")
            space_info = self._request_json(f"/rest/api/space/{encoded_key}?expand=homepage")
            homepage = space_info.get("homepage", {}) if isinstance(space_info, dict) else {}
            home_id = homepage.get("id")
            parent_page_id = str(home_id) if home_id else None

        return {"space_key": str(space_key), "parent_page_id": parent_page_id}

    def _request_json(self, path: str) -> dict[str, Any]:
        url = f"{self.config.base_url}{path}"
        request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/json",
                "Authorization": basic_auth_header(self.config.email, self.config.api_token),
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            code = map_confluence_error(exc.code)
            raise MeetingMinutesError(code, details={"status": exc.code, "reason": exc.reason, "path": path}) from exc
        except urllib.error.URLError as exc:
            raise MeetingMinutesError("CONFLUENCE_REQUEST_FAILED", details={"reason": str(exc.reason), "path": path}) from exc


def build_create_page_payload(
    title: str,
    html: str,
    space_key: str,
    parent_page_id: str | None = None,
) -> dict[str, Any]:
    payload = {
        "type": "page",
        "title": title,
        "space": {"key": space_key},
        "body": {
            "storage": {
                "value": html,
                "representation": "storage",
            }
        },
    }
    if parent_page_id:
        payload["ancestors"] = [{"id": str(parent_page_id)}]
    return payload


def safe_payload_for_log(payload: dict[str, Any]) -> dict[str, Any]:
    return json.loads(json.dumps(payload))


def basic_auth_header(email: str, token: str) -> str:
    raw = f"{email}:{token}".encode("utf-8")
    return "Basic " + base64.b64encode(raw).decode("ascii")


def map_confluence_error(status_code: int) -> str:
    if status_code == 401:
        return "CONFLUENCE_AUTH_FAILED"
    if status_code == 404:
        return "CONFLUENCE_PARENT_NOT_FOUND"
    return "CONFLUENCE_REQUEST_FAILED"


def _resolve_base_url(values: dict[str, str]) -> str | None:
    explicit = values.get("CONFLUENCE_BASE_URL")
    if explicit:
        return explicit

    jira_base = values.get("JIRA_BASE_URL")
    if not jira_base:
        return None
    jira_base = jira_base.rstrip("/")
    if jira_base.endswith("/wiki"):
        return jira_base
    return f"{jira_base}/wiki"


def read_env_file(env_path: str | Path) -> dict[str, str]:
    path = Path(env_path)
    if not path.exists():
        return {}
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values
