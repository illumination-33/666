import json
from pathlib import Path

from app.meeting_minutes.cms_reference import CMSReferenceBundle
from app.meeting_minutes.models import MeetingMinutes, MeetingMinutesDocument
from app.meeting_minutes.pipeline import MeetingMinutesPipeline


def test_minutes_pipeline_writes_artifacts(tmp_path: Path) -> None:
    transcript_payload = {
        "job_id": "sample_job",
        "source_file": "sample.m4a",
        "created_at": "2026-05-12T09:00:00+09:00",
        "language_primary": "ko",
        "segments": [
            {"text": "오늘 회의는 CMS 브릿지 구축 일정 점검입니다."},
            {"text": "참석자는 조병규 대표, 신효철 이사, 양청우 책임입니다."},
            {"text": "6월 말 운영 목표에 맞춰 대시보드와 네트워크 일정을 재정렬하기로 결정했습니다."},
            {"text": "네트워크 일정은 방영관 책임과 다시 협의하기로 했습니다."},
            {"text": "누락 항목은 Jira에 즉시 등록하기로 했습니다."},
        ],
    }

    result = MeetingMinutesPipeline(meeting_date="2026-05-12").run_from_transcript_artifact(
        transcript_payload,
        tmp_path,
    )

    assert result["status"] == "completed"
    assert Path(result["outputs"]["json"]).exists()
    assert Path(result["outputs"]["html"]).exists()
    saved = json.loads(Path(result["outputs"]["json"]).read_text(encoding="utf-8"))
    owners = [item["owner"] for item in saved["meeting_minutes"]["action_items"]]
    assert "방영관 책임" in owners or "미확인" in owners


def test_minutes_pipeline_loads_cms_reference_context(tmp_path: Path, monkeypatch) -> None:
    transcript_payload = {
        "job_id": "cms_job",
        "source_file": "sample.m4a",
        "created_at": "2026-05-12T09:00:00+09:00",
        "language_primary": "ko",
        "segments": [{"text": "오늘 회의는 CMS TF 운영 기준 점검입니다."}],
    }

    def fake_loader(_path):
        return CMSReferenceBundle(
            files=["CMS Master Definition.pdf", "MN_CMS_TF_JD_Pack_v1.0.pdf"],
            summary="reference_files=2\nterms=cms, tf, r&r",
            terms=["cms", "tf", "r&r"],
        )

    monkeypatch.setattr("app.meeting_minutes.pipeline.load_cms_reference", fake_loader)

    result = MeetingMinutesPipeline(
        project="CMS",
        meeting_date="2026-05-12",
        cms_reference_enabled=True,
        cms_reference_dir="source",
    ).run_from_transcript_artifact(transcript_payload, tmp_path)

    assert result["status"] == "completed"
    saved = json.loads(Path(result["outputs"]["json"]).read_text(encoding="utf-8"))
    assert "meeting_minutes" in saved


def test_minutes_pipeline_can_use_chatgpt_generator(tmp_path: Path, monkeypatch) -> None:
    transcript_payload = {
        "job_id": "chatgpt_job",
        "source_file": "sample.m4a",
        "created_at": "2026-05-12T09:00:00+09:00",
        "language_primary": "ko",
        "segments": [{"text": "오늘 회의는 자동화 기준 정리입니다."}],
    }

    def fake_generate(**_kwargs):
        return MeetingMinutesDocument(
            meeting_minutes=MeetingMinutes(
                title="테스트 회의록",
                date="2026-05-12",
                participants=["미확인"],
                goals=["자동화 기준 정리함"],
                discussion_topics=[],
                action_items=[],
                decisions=[],
                open_questions=[],
                quality_flags=[],
            )
        )

    monkeypatch.setattr("app.meeting_minutes.pipeline.generate_minutes_with_chatgpt", fake_generate)

    result = MeetingMinutesPipeline(
        generator="chatgpt",
        llm_fallback_to_rule_based=False,
        meeting_date="2026-05-12",
    ).run_from_transcript_artifact(transcript_payload, tmp_path)

    assert result["status"] == "completed"
    saved = json.loads(Path(result["outputs"]["json"]).read_text(encoding="utf-8"))
    assert saved["meeting_minutes"]["title"] == "테스트 회의록"


def test_minutes_pipeline_can_use_ollama_generator(tmp_path: Path, monkeypatch) -> None:
    transcript_payload = {
        "job_id": "ollama_job",
        "source_file": "sample.m4a",
        "created_at": "2026-05-12T09:00:00+09:00",
        "language_primary": "ko",
        "segments": [{"text": "오늘 회의는 자동화 기준 정리입니다."}],
    }

    def fake_generate(**_kwargs):
        return MeetingMinutesDocument(
            meeting_minutes=MeetingMinutes(
                title="로컬 LLM 회의록",
                date="2026-05-12",
                participants=["미확인"],
                goals=["자동화 기준 정리함"],
                discussion_topics=[],
                action_items=[],
                decisions=[],
                open_questions=[],
                quality_flags=[],
            )
        )

    monkeypatch.setattr("app.meeting_minutes.pipeline.generate_minutes_with_ollama", fake_generate)

    result = MeetingMinutesPipeline(
        generator="ollama",
        llm_fallback_to_rule_based=False,
        meeting_date="2026-05-12",
    ).run_from_transcript_artifact(transcript_payload, tmp_path)

    assert result["status"] == "completed"
    saved = json.loads(Path(result["outputs"]["json"]).read_text(encoding="utf-8"))
    assert saved["meeting_minutes"]["title"] == "로컬 LLM 회의록"
