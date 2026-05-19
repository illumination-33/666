"""Meeting minutes post-processing pipeline."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from app.meeting_minutes.confluence_client import (
    ConfluenceClient,
    ConfluenceConfig,
    build_create_page_payload,
    safe_payload_for_log,
)
from app.meeting_minutes.cms_reference import load_cms_reference
from app.meeting_minutes.errors import MeetingMinutesError
from app.meeting_minutes.extractor import RuleBasedMinutesExtractor
from app.meeting_minutes.llm import generate_minutes_with_chatgpt, generate_minutes_with_ollama
from app.meeting_minutes.models import (
    ConfluencePublishResult,
    MeetingContext,
    MinutesInput,
    UserOptions,
)
from app.meeting_minutes.renderer import build_page_title, render_confluence_html


class MeetingMinutesPipeline:
    def __init__(
        self,
        generator: str = "rule_based",
        llm_model: str = "gpt-4.1-mini",
        llm_api_key_env: str = "OPENAI_API_KEY",
        llm_timeout_sec: int = 120,
        llm_fallback_to_rule_based: bool = True,
        ollama_base_url: str = "http://127.0.0.1:11434",
        ollama_model: str = "qwen2.5:14b",
        ollama_timeout_sec: int = 180,
        ollama_transcript_max_chars: int = 24000,
        project: str = "CMS",
        meeting_title: str | None = None,
        meeting_date: str | None = None,
        participants_hint: list[str] | None = None,
        confluence_space_key: str | None = None,
        confluence_parent_page_id: str | None = None,
        publish_to_confluence: bool = False,
        env_path: str | Path = ".env",
        cms_reference_dir: str | Path = "source",
        cms_reference_enabled: bool = True,
    ) -> None:
        self.generator = generator
        self.llm_model = llm_model
        self.llm_api_key_env = llm_api_key_env
        self.llm_timeout_sec = llm_timeout_sec
        self.llm_fallback_to_rule_based = llm_fallback_to_rule_based
        self.ollama_base_url = ollama_base_url
        self.ollama_model = ollama_model
        self.ollama_timeout_sec = ollama_timeout_sec
        self.ollama_transcript_max_chars = ollama_transcript_max_chars
        self.project = project
        self.meeting_title = meeting_title
        self.meeting_date = meeting_date
        self.participants_hint = participants_hint or []
        self.confluence_space_key = confluence_space_key
        self.confluence_parent_page_id = confluence_parent_page_id
        self.publish_to_confluence = publish_to_confluence
        self.env_path = env_path
        self.cms_reference_dir = Path(cms_reference_dir)
        self.cms_reference_enabled = cms_reference_enabled
        self.extractor = RuleBasedMinutesExtractor()

    def run_from_transcript_artifact(
        self,
        transcript_payload: dict[str, Any],
        job_dir: str | Path,
    ) -> dict[str, Any]:
        target_dir = Path(job_dir)
        target_dir.mkdir(parents=True, exist_ok=True)

        data = self._input_from_transcript_artifact(transcript_payload)
        result: dict[str, Any] = {
            "status": "started",
            "transcript_id": data.transcript_id,
            "outputs": {},
            "confluence": ConfluencePublishResult(status="skipped").to_dict(),
            "reference_context": {
                "files": data.meeting_context.reference_files,
                "enabled": bool(data.meeting_context.reference_files),
            },
            "errors": [],
        }
        try:
            document, generator_used = self._generate_document(data)
            created_date = _date_from_created_at(data.created_at)
            title, used_created_date = build_page_title(document, created_date)
            html = render_confluence_html(
                document,
                transcript_id=data.transcript_id,
                source_audio_file=data.source_audio_file,
                created_date=created_date,
            )
            space_key = data.meeting_context.confluence_space_key or ""
            parent_page_id = data.meeting_context.confluence_parent_page_id or ""
            confluence_payload = build_create_page_payload(title, html, space_key, parent_page_id)

            minutes_json_path = target_dir / "meeting_minutes.json"
            html_path = target_dir / "meeting_minutes.html"
            payload_path = target_dir / "meeting_minutes_confluence_payload.json"
            log_path = target_dir / "meeting_minutes_processing_log.json"

            minutes_json_path.write_text(json.dumps(document.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            html_path.write_text(html + "\n", encoding="utf-8")
            payload_path.write_text(json.dumps(safe_payload_for_log(confluence_payload), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

            publish_result = ConfluencePublishResult(status="skipped")
            if data.user_options.publish_to_confluence:
                publish_result = self._publish(title, html, data)

            result.update(
                {
                    "status": "completed",
                    "title": title,
                    "generator_used": generator_used,
                    "used_created_date_for_title": used_created_date,
                    "outputs": {
                        "json": minutes_json_path.as_posix(),
                        "html": html_path.as_posix(),
                        "confluence_payload": payload_path.as_posix(),
                        "processing_log": log_path.as_posix(),
                    },
                    "confluence": publish_result.to_dict(),
                }
            )
        except MeetingMinutesError as exc:
            result.update({"status": "failed", "errors": [exc.to_dict()]})
        except Exception as exc:  # pragma: no cover - defensive boundary
            error = MeetingMinutesError("MINUTES_SCHEMA_VALIDATION_FAILED", str(exc))
            result.update({"status": "failed", "errors": [error.to_dict()]})

        log_path = target_dir / "meeting_minutes_processing_log.json"
        result["outputs"]["processing_log"] = log_path.as_posix()
        log_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return result

    def _generate_document(self, data: MinutesInput):
        engine = (self.generator or "rule_based").strip().lower()
        if engine in ("chatgpt", "openai"):
            try:
                document = generate_minutes_with_chatgpt(
                    data=data,
                    model=self.llm_model,
                    api_key_env=self.llm_api_key_env,
                    env_path=str(self.env_path),
                    timeout_sec=self.llm_timeout_sec,
                )
                return document, "chatgpt"
            except MeetingMinutesError:
                if not self.llm_fallback_to_rule_based:
                    raise
        if engine == "ollama":
            try:
                document = generate_minutes_with_ollama(
                    data=data,
                    model=self.ollama_model,
                    base_url=self.ollama_base_url,
                    timeout_sec=self.ollama_timeout_sec,
                    transcript_max_chars=self.ollama_transcript_max_chars,
                )
                return document, "ollama"
            except MeetingMinutesError:
                if not self.llm_fallback_to_rule_based:
                    raise
        return self.extractor.extract(data), "rule_based"

    def _publish(self, title: str, html: str, data: MinutesInput) -> ConfluencePublishResult:
        config = ConfluenceConfig.from_env(self.env_path)
        if data.meeting_context.confluence_space_key:
            config.space_key = data.meeting_context.confluence_space_key
        if data.meeting_context.confluence_parent_page_id:
            config.parent_page_id = data.meeting_context.confluence_parent_page_id
        client = ConfluenceClient(config)
        try:
            return client.create_page(title, html)
        except MeetingMinutesError as exc:
            details = exc.details or {}
            if exc.code == "CONFLUENCE_REQUEST_FAILED" and details.get("status") == 400:
                retry_title = f"{title} {datetime.now().strftime('%H%M%S')}"
                return client.create_page(retry_title, html)
            raise

    def _input_from_transcript_artifact(self, transcript_payload: dict[str, Any]) -> MinutesInput:
        transcript_text = "\n".join(segment.get("text", "") for segment in transcript_payload.get("segments", []))
        reference_files: list[str] = []
        reference_summary: str | None = None
        if self.cms_reference_enabled and "CMS" in self.project.upper():
            bundle = load_cms_reference(self.cms_reference_dir)
            reference_files = bundle.files
            reference_summary = bundle.summary or None

        context = MeetingContext(
            project=self.project,
            meeting_title=self.meeting_title,
            meeting_date=self.meeting_date,
            participants_hint=self.participants_hint,
            confluence_space_key=self.confluence_space_key,
            confluence_parent_page_id=self.confluence_parent_page_id,
            reference_files=reference_files,
            reference_summary=reference_summary,
        )
        options = UserOptions(publish_to_confluence=self.publish_to_confluence)
        return MinutesInput(
            transcript_id=str(transcript_payload.get("job_id", "")),
            transcript_text=transcript_text,
            source_audio_file=transcript_payload.get("source_file"),
            created_at=str(transcript_payload.get("created_at", datetime.now().astimezone().isoformat(timespec="seconds"))),
            language=str(transcript_payload.get("language_primary", "ko")),
            meeting_context=context,
            user_options=options,
        )


def _date_from_created_at(created_at: str) -> str:
    try:
        return datetime.fromisoformat(created_at.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return datetime.now().date().isoformat()
