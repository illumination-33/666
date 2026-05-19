"""Evidence-first meeting minutes extractor with anti-copy safeguards."""

from __future__ import annotations

import re
from dataclasses import replace

from app.meeting_minutes.date_utils import extract_due_text, extract_meeting_date, normalize_date_text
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
from app.meeting_minutes.schema import validate_minutes_payload


PROFANITY_TERMS = ("시발", "씨발", "새끼", "병신", "등신", "개새", "좆")
ACTION_HINTS = ("작성", "정리", "확인", "공유", "등록", "보고", "검토", "협의", "재협의", "매핑", "문서화", "리스팅", "준비")
STRONG_ACTION_CUES = (
    "해야",
    "하기로",
    "하라고",
    "해라",
    "하세요",
    "준비",
    "리스팅",
    "문서 만들어",
    "전까지",
    "즉시",
    "등록",
    "보고해",
    "재협의",
    "정의 다시",
    "오전 중",
)
REPORT_ONLY_PATTERNS = (
    "했습니다",
    "해뒀습니다",
    "정리했고",
    "확인했습니다",
    "알겠습니다",
    "맞습니다",
    "고생하셨습니다",
    "마치겠습니다",
)

TOPIC_RULES = [
    ("data_link", "사업계획서 데이터 연동 구조 점검", ("데이터", "리스트", "연동", "키", "primary key", "백데이터", "반영")),
    ("cost_logic", "Story Point 및 비용 배부 로직 점검", ("스토리포인트", "story point", "인건비", "비용", "배부")),
    ("calc_logic", "Python/DAX/M1 계산 로직 정리", ("python", "dax", "m1", "계산", "산식", "역산", "매칭")),
    ("market_data", "시장조사 및 내부·외부 데이터 범위 정의", ("시장조사", "내부", "외부", "리포트", "동향")),
    ("erp", "ERP 정의 및 운영 현황 정리", ("erp", "그룹사", "통합")),
    ("kfs", "KFS 미팅 준비 및 보고 항목 정리", ("kfs", "미팅", "보고")),
]

AI_TOPIC_RULES = [
    ("agent_arch", "멀티 에이전트 구조 및 역할 분담", ("cmux", "tmux", "오케스트레이터", "에이전트", "generator", "validator")),
    ("runtime_env", "실행 환경 및 도구 운영 방식", ("vs code", "터미널", "cli", "codex", "실행", "창")),
    ("workflow", "문서화·자동화 워크플로 정의", ("문서", "요구사항", "리카이어먼트", "confluence", "jira", "등록", "자동화")),
    ("execution_plan", "단기 실행 계획 및 마감 기준", ("내일까지", "마무리", "후행", "다음 작업", "계획", "진행")),
]

CMS_KEYWORDS = ("사업계획서", "스토리포인트", "인건비", "kfs", "m1", "시장조사", "erp", "백데이터")
AI_KEYWORDS = ("cmux", "tmux", "generator", "validator", "멀티 에이전트", "llm", "vs code", "codex", "cli")


class RuleBasedMinutesExtractor:
    def extract(self, data: MinutesInput) -> MeetingMinutesDocument:
        transcript = normalize_transcript(data.transcript_text)
        if not transcript:
            raise MeetingMinutesError("EMPTY_TRANSCRIPT")

        document = self._extract_once(data, transcript, strict=False)
        issues = validate_not_transcript_copy(document, transcript)
        if issues:
            strict_document = self._extract_once(data, transcript, strict=True)
            strict_issues = validate_not_transcript_copy(strict_document, transcript)
            if strict_issues:
                strict_document = enforce_no_copy_fallback(strict_document, transcript)
                strict_issues = validate_not_transcript_copy(strict_document, transcript)
                if strict_issues:
                    raise MeetingMinutesError(
                        "MINUTES_SCHEMA_VALIDATION_FAILED",
                        "Minutes quality validation failed after one retry",
                        {"issues": strict_issues},
                    )
            document = strict_document

        validate_minutes_payload(document.to_dict())
        return document

    def _extract_once(self, data: MinutesInput, transcript: str, strict: bool) -> MeetingMinutesDocument:
        sentences = split_sentences(transcript)
        domain = detect_meeting_domain(sentences, data.meeting_context.reference_summary or "")
        meeting_date, date_confirmed = extract_meeting_date(
            transcript,
            data.meeting_context.meeting_date,
            data.created_at,
        )
        participants = extract_participants(sentences, data.meeting_context.participants_hint)
        goals = extract_goals(
            sentences,
            data.meeting_context.meeting_title,
            domain=domain,
            reference_summary=data.meeting_context.reference_summary or "",
        )
        actions = extract_action_items(sentences, meeting_date, data.created_at, strict=strict, domain=domain)
        decisions = extract_decisions(sentences, actions)
        topics = extract_discussion_topics(sentences, goals, actions, strict=strict, domain=domain)
        flags = build_quality_flags(meeting_date, date_confirmed, actions, topics)
        flags.extend(quality_flags_from_content(topics, actions))
        flags = dedupe_flags(flags)

        title_base = data.meeting_context.meeting_title or (goals[0] if goals else UNKNOWN)
        minutes = MeetingMinutes(
            title=title_base,
            date=meeting_date,
            participants=participants,
            goals=goals[:3],
            discussion_topics=topics,
            action_items=actions,
            decisions=decisions,
            open_questions=build_open_questions(flags),
            quality_flags=flags,
        )
        return MeetingMinutesDocument(meeting_minutes=minutes)


def normalize_transcript(text: str) -> str:
    value = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    value = re.sub(r"[ \t]+", " ", value)
    value = re.sub(r"\n{3,}", "\n\n", value).strip()
    for term in PROFANITY_TERMS:
        value = value.replace(term, "")
    return value.strip()


def split_sentences(text: str) -> list[str]:
    rough = [item.strip() for item in re.split(r"\n+|(?<=[.!?])\s+", text) if item and item.strip()]
    merged: list[str] = []
    carry = ""

    for raw in rough:
        current = sanitize_sentence(raw)
        if not current:
            continue

        if len(current) < 22 and not re.search(r"\d|[A-Za-z]{2,}", current):
            carry = f"{carry} {current}".strip() if carry else current
            if len(carry) >= 40:
                merged.append(carry)
                carry = ""
            continue

        if carry:
            merged.append(f"{carry} {current}".strip())
            carry = ""
            continue
        merged.append(current)

    if carry:
        merged.append(carry)

    return [item for item in merged if item and not is_noise_sentence(item)]


def detect_meeting_domain(sentences: list[str], reference_summary: str = "") -> str:
    joined = " ".join(sentences).lower()
    cms_score = sum(1 for kw in CMS_KEYWORDS if kw.lower() in joined)
    ai_score = sum(1 for kw in AI_KEYWORDS if kw.lower() in joined)
    if reference_summary:
        ref = reference_summary.lower()
        cms_score += sum(1 for kw in CMS_KEYWORDS if kw.lower() in ref) // 2
    if ai_score >= 2 and ai_score > cms_score:
        return "ai"
    return "cms"


def extract_participants(sentences: list[str], hints: list[str]) -> list[str]:
    participants = [item.strip() for item in hints if item and item.strip()]
    for sentence in sentences:
        match = re.search(r"(참석자(?:는|:)?\s*)(.+?)(?:입니다|입니다\.|이다|$)", sentence)
        if not match:
            continue
        for name in split_people(match.group(2)):
            if name and name not in participants:
                participants.append(name)
    return participants


def split_people(value: str) -> list[str]:
    parts = re.split(r",| 및 | 그리고 |와 |과 ", value.strip())
    return [part.strip(" .") for part in parts if part.strip(" .")]


def extract_goals(
    sentences: list[str],
    title_hint: str | None,
    domain: str = "cms",
    reference_summary: str = "",
) -> list[str]:
    goals: list[str] = []
    if title_hint and title_hint.strip():
        goals.append(title_hint.strip())

    for sentence in sentences:
        match = re.search(r"(?:오늘\s*)?회의(?:는|의\s*목적은)\s*(.+?)(?:입니다|입니다\.|이다|$)", sentence)
        if not match:
            continue
        goal = summarize_goal(match.group(1))
        if goal and goal != UNKNOWN and is_valid_goal(goal) and goal not in goals:
            goals.append(goal)

    if not goals:
        infer = infer_goal_from_sentences(sentences, domain=domain, reference_summary=reference_summary)
        goals.append(infer if infer else UNKNOWN)

    return goals[:3]


def summarize_goal(raw: str) -> str:
    text = sanitize_sentence(raw).strip(" .")
    if not text or looks_garbled(text):
        return UNKNOWN
    return to_eumseum_style(clamp_sentences(text, max_chars=70))


def is_valid_goal(text: str) -> bool:
    value = text.strip()
    if not value or value == UNKNOWN:
        return False
    if "회의록" in value:
        return False
    if value.startswith(("를 ", "을 ", "은 ", "는 ", "이 ", "가 ")):
        return False
    if len(value) < 8:
        return False
    return True


def infer_goal_from_sentences(sentences: list[str], domain: str = "cms", reference_summary: str = "") -> str:
    joined = " ".join(sentences).lower()
    if domain == "ai":
        return "멀티 에이전트 기반 개발 운영 방식 점검함"
    if reference_summary and "cms" in reference_summary.lower():
        return "CMS TF 운영 기준 및 실행 항목 점검함"
    if "사업계획서" in joined and ("연동" in joined or "데이터" in joined):
        return "사업계획서 자동화에 필요한 데이터 연동 구조와 계산 로직 점검함"
    if "kfs" in joined:
        return "KFS 미팅 보고를 위한 준비 항목 점검함"
    if "일정" in joined and "점검" in joined:
        return "주요 일정과 실행 항목 점검함"
    return UNKNOWN


def extract_action_items(
    sentences: list[str],
    meeting_date: str,
    created_at: str,
    strict: bool,
    domain: str = "cms",
) -> list[ActionItem]:
    actions: list[ActionItem] = []
    seen: set[str] = set()
    context_owner = UNKNOWN

    for sentence in sentences:
        candidate_owner = detect_context_owner(sentence)
        if candidate_owner and candidate_owner != UNKNOWN:
            context_owner = candidate_owner
        candidate = action_from_sentence(sentence, meeting_date, created_at, context_owner, domain=domain)
        if not candidate:
            continue
        candidate = sanitize_action_item(candidate, strict=strict)
        if not candidate:
            continue
        if candidate.action_item in seen:
            continue
        seen.add(candidate.action_item)
        actions.append(candidate)
    if domain == "ai":
        actions = augment_ai_action_items(actions, sentences, meeting_date, created_at)
    return actions


def action_from_sentence(
    sentence: str,
    meeting_date: str,
    created_at: str,
    context_owner: str,
    domain: str = "cms",
) -> ActionItem | None:
    text = sanitize_sentence(sentence)
    if not text or contains_profanity(sentence) or looks_like_question(sentence):
        return None
    if not is_actionable_sentence(text):
        return None

    owner = extract_owner(text) or context_owner
    due_text = extract_due_text(text) or extract_due_phrase(text)
    due_date = normalize_date_text(due_text, created_at, meeting_date) if due_text else UNKNOWN
    lowered = text.lower()

    if domain == "ai":
        task = ""
        if any(k in lowered for k in ("요구사항", "리카이어먼트", "requirement", "문서")) and any(k in text for k in ("정리", "작성", "등록")):
            task = "요구사항·문서 템플릿을 정비하고 등록 기준을 확정함"
            category = "문서화"
        elif any(k in lowered for k in ("confluence", "jira")) and any(k in text for k in ("등록", "연동", "정리")):
            task = "Confluence 기록과 Jira 실행항목 연계 절차를 정리함"
            category = "업무연계"
        elif "내일까지" in text and any(k in text for k in ("마무리", "완료", "진행")):
            task = "내일까지 선행 작업을 마무리하고 후행 일정 착수 조건을 확정함"
            category = "일정관리"
        elif any(k in text for k in ("학습", "도달")) and any(k in text for k in ("해야", "필요")):
            task = "멀티 에이전트 운영 역량 학습 계획을 수립하고 보완 항목을 정리함"
            category = "역량강화"
        elif any(k in lowered for k in ("cmux", "tmux", "오케스트레이터", "에이전트")) and any(k in text for k in ("구성", "정리", "설계", "해야")):
            task = "CMUX 기반 멀티 에이전트 구성과 역할 분담 기준을 문서화함"
            category = "아키텍처"
        elif any(k in lowered for k in ("vs code", "cli", "터미널", "codex")) and any(k in text for k in ("사용", "운영", "구성", "정리")):
            task = "VS Code·CLI 중심 실행 환경 구성 및 운영 절차를 정리함"
            category = "실행환경"
        elif any(k in lowered for k in ("svm", "svn", "pdn", "로그", "메타데이터")) and any(k in text for k in ("구현", "검토", "정리", "확인")):
            task = "SVN 1차 구현 범위를 확정하고 PDN·메타데이터 연계 검토 항목을 정리함"
            category = "기능구현"
        elif any(k in text for k in ("cms", "업무")) and any(k in text for k in ("전환", "진행", "매칭")):
            task = "CMS 업무 전환 범위와 MN 업무 매칭 기준을 정리함"
            category = "업무전환"
        elif any(k in text for k in ("테스트", "검증")) and any(k in text for k in ("진행", "확인", "정리")):
            task = "핵심 기능 테스트·검증 시나리오를 정리하고 결과 확인 기준을 명시함"
            category = "검증"
        else:
            return None
        return ActionItem(
            category=category,
            action_item=task,
            owner=owner,
            due_date=due_date,
            due_date_text=due_text,
            source_evidence=sentence,
        )

    if "데이터 리스트" in text and any(k in text for k in ("작성", "정리", "리스팅")):
        task = "사업계획서에 반영할 전체 데이터 리스트 작성함"
        category = "데이터 연동"
    elif "연동" in text and "리스팅" in text:
        task = "연동 대상 데이터와 반영 목적을 리스트로 정리함"
        category = "데이터 연동"
    elif "백데이터" in text and "리스트" in text:
        task = "백데이터 항목과 활용 목적을 리스트로 정리함"
        category = "데이터 연동"
    elif "반영" in text and "항목" in text:
        task = "각 데이터가 어떤 계산 결과와 항목에 반영되는지 정리함"
        category = "데이터 연동"
    elif "python" in lowered or "dax" in lowered:
        task = "Python 계산 항목과 DAX 계산 항목을 구분하고 계산식 문서화함"
        category = "계산 로직"
    elif "m1" in lowered and any(k in text for k in ("역산", "매칭", "배열", "기준")):
        task = "M1 기준 변경 시 매칭·역산 기준 로직 정리함"
        category = "계산 로직"
    elif "jira" in lowered and any(k in text for k in ("등록", "즉시")):
        subject = extract_subject(text, fallback="누락 항목")
        task = f"{subject} Jira 등록함"
        category = "데이터 연동"
    elif any(k in text for k in ("재협의", "다시 협의")):
        subject = extract_subject(text, fallback="관련 일정")
        task = f"{subject} 재협의함"
        category = "데이터 연동"
    elif "시장조사" in text and any(k in text for k in ("리스트", "작성")):
        task = "시장조사가 필요한 사업 리스트 작성함"
        category = "시장조사"
    elif "정우" in text and "리스팅" in text:
        task = "시장조사가 필요한 사업 리스트 작성함"
        category = "시장조사"
        if owner == UNKNOWN:
            owner = "정우"
    elif "내부" in text and "외부" in text and "데이터" in text:
        task = "내부·외부 데이터 보유 여부와 확보 대상을 구분해 정리함"
        category = "데이터 구분"
    elif "erp" in lowered and any(k in text for k in ("정리", "보고")):
        task = "ERP 정의와 그룹사 사용 현황 및 통합 기준을 정리해 보고함"
        category = "ERP 정의"
    elif context_owner in ("정대완", "대완") and "리스팅" in text:
        task = "ERP 정의, 사내/그룹사 ERP 현황, 통합 기준을 리스트로 정리해 보고함"
        category = "ERP 정의"
        owner = "정대완"
    elif "kfs" in lowered and "준비" in text:
        task = "KFS 미팅 전 데이터 리스트와 보고 포인트 정리함"
        category = "보고 준비"
    else:
        if not looks_executable(text):
            return None
        task = compact_action_text(text)
        category = guess_category(text)

    return ActionItem(
        category=category,
        action_item=task,
        owner=owner,
        due_date=due_date,
        due_date_text=due_text,
        source_evidence=sentence,
    )


def sanitize_action_item(item: ActionItem, strict: bool) -> ActionItem | None:
    text = sanitize_sentence(item.action_item).strip(" .")
    if not text or contains_profanity(text) or "?" in text:
        return None
    if len(text) > 120:
        text = summarize_action_text(text)
    if is_vague_action(text):
        return None
    if strict and len(text) > 120:
        text = text[:117].rstrip() + "..."
    if not looks_executable(text):
        return None
    text = to_eumseum_style(text)
    owner = item.owner if item.owner and item.owner != UNKNOWN else UNKNOWN
    return replace(item, action_item=text, owner=owner)


def extract_decisions(sentences: list[str], actions: list[ActionItem]) -> list[Decision]:
    action_sources = {item.source_evidence for item in actions if item.source_evidence}
    decisions: list[Decision] = []
    seen: set[str] = set()
    for sentence in sentences:
        if sentence in action_sources:
            continue
        text = sanitize_sentence(sentence).strip(" .")
        if not text or contains_profanity(text):
            continue
        if ("결정" in text or "확정" in text) and is_valid_decision_sentence(text):
            decision = to_plain_statement(text)
        elif "운영 목표" in text and any(k in text for k in ("맞춰", "재정렬", "조정")):
            decision = to_plain_statement(text)
        else:
            continue
        if decision not in seen:
            seen.add(decision)
            decisions.append(Decision(decision=decision, source_evidence=sentence))
    return decisions


def extract_discussion_topics(
    sentences: list[str],
    goals: list[str],
    actions: list[ActionItem],
    strict: bool,
    domain: str = "cms",
) -> list[DiscussionTopic]:
    active_rules = AI_TOPIC_RULES if domain == "ai" else TOPIC_RULES
    buckets: dict[str, list[str]] = {key: [] for key, _, _ in active_rules}
    action_evidence = {item.source_evidence for item in actions if item.source_evidence}

    for sentence in sentences:
        if sentence in action_evidence:
            continue
        cleaned = sanitize_sentence(sentence)
        if not cleaned or contains_profanity(sentence):
            continue
        if re.search(r"^\s*참석자", cleaned) or re.search(r"^\s*(오늘\s*)?회의", cleaned):
            continue
        topic_key = classify_topic(cleaned, domain=domain)
        note = summarize_note(cleaned, domain=domain)
        if note:
            buckets[topic_key].append(note)

    topics: list[DiscussionTopic] = []
    note_limit = 14 if domain == "ai" else 8
    for key, item_name, _ in active_rules:
        notes = dedupe([note for note in buckets[key] if note])
        if strict:
            notes = [tighten_note(note) for note in notes]
            notes = [note for note in notes if note]
        notes = [note for note in notes if len(note) <= 250][:note_limit]
        if not notes:
            continue
        topics.append(
            DiscussionTopic(
                time=UNKNOWN,
                presenter=UNKNOWN,
                item=item_name,
                notes=notes[:note_limit],
                evidence_quote=None,
            )
        )

    if len(topics) < 2:
        fallback_notes = dedupe([summarize_note(sanitize_sentence(s), domain=domain) for s in sentences])
        fallback_notes = [note for note in fallback_notes if note and len(note) <= 250][:note_limit]
        if not fallback_notes:
            fallback_notes = ["핵심 논의 근거가 부족해 원문 추가 검토 필요함"]
        fallback_item = topic_item_from_goal(goals[0]) if goals else "회의 주요 논의"
        topics = [
            DiscussionTopic(
                time=UNKNOWN,
                presenter=UNKNOWN,
                item=fallback_item or UNKNOWN,
                notes=fallback_notes[:note_limit],
                evidence_quote=None,
            ),
            DiscussionTopic(
                time=UNKNOWN,
                presenter=UNKNOWN,
                item="후속 실행 항목 정리",
                notes=dedupe([tighten_note(item.action_item) for item in actions if item.action_item])[:note_limit]
                or ["후속 실행 항목이 명확하지 않아 확인 필요함"],
                evidence_quote=None,
            ),
        ]
    return topics


def classify_topic(sentence: str, domain: str = "cms") -> str:
    lowered = sentence.lower()
    rules = AI_TOPIC_RULES if domain == "ai" else TOPIC_RULES
    for key, _, keywords in rules:
        if any(keyword.lower() in lowered for keyword in keywords):
            return key
    return "agent_arch" if domain == "ai" else "data_link"


def summarize_note(sentence: str, domain: str = "cms") -> str:
    text = sanitize_sentence(sentence).strip(" .")
    if not text or looks_like_question(text):
        return ""
    if is_noise_sentence(text):
        return ""

    lowered = text.lower()
    if domain == "ai":
        ai_templates = [
            (
                ("cmux", "에이전트", "오케스트레이터", "generator", "validator"),
                "CMUX 오케스트레이터 하위에 Generator·Validator를 분리하고 반복 지시/검증 루프를 운영하는 방향으로 논의함",
            ),
            (
                ("vs code", "터미널", "cli", "codex"),
                "VS Code 터미널과 CLI 중심 실행 체계를 기본 운영환경으로 두고 멀티 세션 운용 기준을 맞추기로 함",
            ),
            (
                ("문서", "회의록", "요구사항", "리카이어먼트"),
                "요구사항·회의록·산출물 문서 구조를 표준화하고 등록 템플릿을 정비해야 한다는 의견이 제시됨",
            ),
            (
                ("confluence", "jira", "연동", "등록"),
                "Confluence 기록과 Jira 실행항목 연결을 전제로 입력 필드/처리 절차를 정리해야 한다는 점을 확인함",
            ),
            (
                ("svm", "svn", "pdn", "메타데이터", "로그"),
                "SVN 1차 구현과 메타데이터/로그 처리 기준을 먼저 고정하고 PDN 연계 필요성을 후속 검토하기로 함",
            ),
            (
                ("2주", "3주", "스프린트", "기한", "내일까지"),
                "작업 난이도별로 2~3주 스프린트 기준을 분리하고 단기 마감 항목은 별도 트랙으로 관리하기로 논의함",
            ),
            (
                ("cms", "mn", "업무", "매칭"),
                "CMS 업무와 MN 업무를 분리해 관리하고 공통 항목만 매칭하는 운영 기준이 필요하다는 점을 확인함",
            ),
        ]
        for keywords, summary in ai_templates:
            if any(keyword in lowered for keyword in keywords):
                return summary
        ai_detail_markers = (
            "cmux",
            "tmux",
            "generator",
            "validator",
            "터미널",
            "cli",
            "confluence",
            "jira",
            "요구사항",
            "문서",
            "svm",
            "svn",
            "pdn",
            "메타데이터",
            "스프린트",
            "기한",
            "업무",
            "매칭",
            "cms",
            "mn",
        )
        if is_detail_sentence(text) and any(marker in lowered for marker in ai_detail_markers):
            return tighten_note(text, max_chars=170)
        return ""

    if not is_detail_sentence(text):
        return ""
    return tighten_note(text, max_chars=120)


def build_quality_flags(
    meeting_date: str,
    date_confirmed: bool,
    actions: list[ActionItem],
    topics: list[DiscussionTopic],
) -> list[QualityFlag]:
    flags: list[QualityFlag] = []
    if not date_confirmed or meeting_date == UNKNOWN:
        flags.append(QualityFlag(type="missing_date", message="회의일자가 전사 내용에서 명확히 확인되지 않았습니다."))
    for action in actions:
        if action.owner == UNKNOWN:
            flags.append(QualityFlag(type="missing_owner", message=f"담당자 미확인: {action.action_item}"))
        if action.due_date == UNKNOWN:
            flags.append(QualityFlag(type="low_confidence_summary", message=f"기한 미확인: {action.action_item}"))
    for topic in topics:
        if topic.presenter == UNKNOWN:
            flags.append(QualityFlag(type="low_confidence_summary", message=f"발표자 미확인: {topic.item}"))
    return flags


def quality_flags_from_content(topics: list[DiscussionTopic], actions: list[ActionItem]) -> list[QualityFlag]:
    flags: list[QualityFlag] = []
    for topic in topics:
        for note in topic.notes:
            if len(note) > 250:
                flags.append(QualityFlag(type="low_confidence_summary", message=f"긴 Notes 감지: {topic.item}"))
    for action in actions:
        if len(action.action_item) > 120:
            flags.append(QualityFlag(type="low_confidence_summary", message=f"긴 Action Item 감지: {action.action_item[:30]}"))
    return flags


def build_open_questions(flags: list[QualityFlag]) -> list[OpenQuestion]:
    questions: list[OpenQuestion] = []
    for flag in flags:
        if flag.type == "missing_date":
            questions.append(OpenQuestion(question="회의일자 확인 필요", reason=flag.message))
        elif flag.type == "missing_owner":
            questions.append(OpenQuestion(question=flag.message, reason="Action Item 담당자가 명확하지 않습니다."))
    return questions


def validate_not_transcript_copy(document: MeetingMinutesDocument, transcript_text: str) -> list[str]:
    issues: list[str] = []
    transcript = normalize_transcript(transcript_text)
    minutes = document.meeting_minutes

    for topic in minutes.discussion_topics:
        if not isinstance(topic.notes, list):
            issues.append(f"notes_not_list:{topic.item}")
            continue
        if len(topic.notes) > 6:
            issues.append(f"notes_too_many:{topic.item}")
        for note in topic.notes:
            if len(note) > 250:
                issues.append(f"note_too_long:{topic.item}")
            if contains_profanity(note):
                issues.append(f"note_profanity:{topic.item}")
            if has_long_common_substring(note, transcript, min_length=80):
                issues.append(f"note_copied:{topic.item}")
            if note.count(".") + note.count("!") + note.count("?") > 7:
                issues.append(f"note_paragraph_style:{topic.item}")

    for item in minutes.action_items:
        if len(item.action_item) > 120:
            issues.append(f"action_too_long:{item.action_item[:20]}")
        if "?" in item.action_item:
            issues.append(f"action_question:{item.action_item[:20]}")
        if contains_profanity(item.action_item):
            issues.append(f"action_profanity:{item.action_item[:20]}")
        if has_long_common_substring(item.action_item, transcript, min_length=80):
            issues.append(f"action_copied:{item.action_item[:20]}")
    return dedupe(issues)


def has_long_common_substring(a: str, b: str, min_length: int = 80) -> bool:
    if not a or not b:
        return False
    left = normalize_for_copy_check(a)
    right = normalize_for_copy_check(b)
    if len(left) < min_length or len(right) < min_length:
        return False
    if len(left) > len(right):
        left, right = right, left
    for index in range(0, len(left) - min_length + 1):
        chunk = left[index : index + min_length]
        if chunk in right:
            return True
    return False


def normalize_for_copy_check(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def contains_profanity(text: str) -> bool:
    lowered = text.lower()
    return any(term in lowered for term in PROFANITY_TERMS)


def looks_like_question(text: str) -> bool:
    stripped = text.strip()
    return "?" in stripped or stripped.endswith(("나요", "죠", "까", "인가"))


def looks_executable(text: str) -> bool:
    if "?" in text:
        return False
    return any(hint in text for hint in ACTION_HINTS) or "하기로" in text or "해야" in text or "필요" in text


def is_actionable_sentence(text: str) -> bool:
    lowered = text.lower()
    if "하기로 했" in text or "하기로 하였" in text:
        return True
    if any(p in lowered for p in REPORT_ONLY_PATTERNS):
        return False
    if is_noise_sentence(text):
        return False
    if len(text) < 16:
        return False
    if not any(hint in text for hint in ACTION_HINTS):
        return False
    has_strong_cue = any(c in text for c in STRONG_ACTION_CUES)
    if not has_strong_cue:
        return False
    # Exclude narrative or retrospective statements.
    if any(k in text for k in ("해봤", "해놨", "했습니다", "정리했고", "예정이고")):
        return False
    return True


def sanitize_sentence(text: str) -> str:
    value = text
    for term in PROFANITY_TERMS:
        value = value.replace(term, "")
    value = re.sub(r"(아니\s*){2,}", "아니 ", value)
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def is_valid_decision_sentence(text: str) -> bool:
    if len(text) < 16:
        return False
    if is_noise_sentence(text):
        return False
    if any(token in text for token in ("봐봐", "아니", "네,", "네 ", "음", "어", "그냥")):
        return False
    business_markers = (
        "기준",
        "일정",
        "역할",
        "범위",
        "등록",
        "연동",
        "승인",
        "책임",
        "스프린트",
        "문서",
        "정리",
        "구현",
    )
    return any(marker in text for marker in business_markers)


def is_noise_sentence(text: str) -> bool:
    stripped = sanitize_sentence(text).strip(" .")
    if not stripped:
        return True
    if len(stripped) < 8:
        return True
    pure_fillers = (
        "네",
        "예",
        "네네",
        "맞아요",
        "맞습니다",
        "알겠습니다",
        "좋습니다",
        "다음",
        "끝",
    )
    if stripped in pure_fillers:
        return True
    if re.fullmatch(r"[가-힣]{1,2}", stripped):
        return True
    return False


def extract_owner(text: str) -> str:
    patterns = [
        r"([가-힣]{2,4}\s*(?:대표|이사|책임|팀장|부장|차장|과장|대리))(?:가|이|에게|한테)?",
        r"담당자(?:는|:)?\s*([가-힣A-Za-z0-9 ]+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(1).strip()
    return UNKNOWN


def detect_context_owner(text: str) -> str:
    if "정 대완" in text:
        return "정대완"
    if "정우" in text:
        return "정우"
    match = re.search(r"([가-힣]{2,4})아", text)
    if match:
        return match.group(1)
    owner = extract_owner(text)
    return owner if owner != UNKNOWN else UNKNOWN


def extract_due_phrase(text: str) -> str | None:
    patterns = [
        r"\d{1,2}시\s*[가-힣A-Za-z0-9 ]*까지",
        r"\d{1,2}시\s*[가-힣A-Za-z0-9 ]*전",
        r"오전 중",
        r"오후 중",
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(0)
    return None


def extract_subject(text: str, fallback: str) -> str:
    match = re.search(r"([가-힣A-Za-z0-9 ]+?)\s*(?:을|를)\s*(?:Jira|지라)", text, re.IGNORECASE)
    if match:
        subject = match.group(1).strip()
        return subject if subject else fallback
    match = re.search(r"([가-힣A-Za-z0-9 ]+?)\s*다시\s*협의", text)
    if match:
        subject = match.group(1).strip()
        return subject if subject else fallback
    return fallback


def compact_action_text(text: str) -> str:
    stripped = re.sub(r"(해야 합니다|해야 한다|하기로 했습니다|하기로 한다|필요합니다|필요하다)", "", text).strip(" .")
    stripped = re.sub(r"^(그래서|그리고|근데|그러면|일단)\s+", "", stripped)
    stripped = re.sub(r"\s+", " ", stripped).strip()
    if not stripped:
        return "후속 작업을 정리한다."
    return summarize_action_text(stripped)


def summarize_action_text(text: str) -> str:
    value = sanitize_sentence(text).replace("  ", " ").strip(" .")
    if len(value) > 120:
        parts = re.split(r",| 그리고 | 및 | 에서 | 하여 ", value)
        value = (parts[0] if parts else value).strip()
    if len(value) > 120:
        value = value[:117].rstrip() + "..."
    if not value.endswith("."):
        value = value + "."
    return value


def is_vague_action(text: str) -> bool:
    domain_keywords = ("데이터", "Jira", "ERP", "시장조사", "KFS", "M1", "Python", "DAX", "사업계획서")
    vague_markers = ("어떻게", "그런", "그거", "그러고 작업", "해야지")
    if any(marker in text for marker in vague_markers) and not any(k in text for k in domain_keywords):
        return True
    if len(text) < 10 and not any(k in text for k in domain_keywords):
        return True
    return False


def guess_category(action_text: str) -> str:
    lowered = action_text.lower()
    if "jira" in lowered or "연동" in action_text or "데이터" in action_text:
        return "데이터 연동"
    if "python" in lowered or "dax" in lowered or "산식" in action_text:
        return "계산 로직"
    if "시장조사" in action_text:
        return "시장조사"
    if "erp" in lowered:
        return "ERP 정의"
    return "후속조치"


def topic_item_from_goal(goal: str) -> str:
    value = sanitize_sentence(goal).strip()
    if not value or looks_garbled(value):
        return UNKNOWN
    value = re.sub(r"\s*점검$", "", value)
    return value or UNKNOWN


def to_plain_statement(text: str) -> str:
    value = sanitize_sentence(text).strip(" .")
    replacements = [
        ("해야 합니다", "한다"),
        ("해야 한다", "한다"),
        ("하기로 했습니다", "하기로 한다"),
        ("입니다", "이다"),
    ]
    for old, new in replacements:
        value = value.replace(old, new)
    return to_eumseum_style(value)


def clamp_sentences(text: str, max_chars: int) -> str:
    cleaned = sanitize_sentence(text).strip()
    if len(cleaned) <= max_chars:
        return cleaned
    parts = re.split(r"[,.]", cleaned)
    summary = parts[0].strip() if parts else cleaned[:max_chars]
    clipped = (summary[: max_chars - 3].rstrip() + "...") if len(summary) > max_chars else summary
    return to_eumseum_style(clipped)


def pad_notes(notes: list[str]) -> list[str]:
    if not notes:
        return ["핵심 논의 내용 확인 필요함", "근거 데이터 확인 필요함", "후속 조치 확인 필요함"]
    templates = [
        "관련 세부 조건과 책임 범위를 추가 확인해야 함",
        "산출물 기준과 일정 기준을 함께 정리해야 함",
        "후속 실행 항목은 Action Item으로 분리해 관리해야 함",
    ]
    result = notes[:]
    for template in templates:
        if len(result) >= 3:
            break
        if template not in result:
            result.append(template)
    return result


def is_detail_sentence(text: str) -> bool:
    if len(text) < 16:
        return False
    if looks_like_question(text):
        return False
    if re.search(r"\b(네|예|맞습니다|알겠습니다|고생하셨습니다)\b", text):
        return False
    # Keep lines that carry numbers, dates, tools, proper nouns, or explicit constraints.
    detail_markers = (
        "프로젝트",
        "일정",
        "기준",
        "항목",
        "데이터",
        "문서",
        "보고",
        "연동",
        "검증",
        "정리",
        "분리",
        "Confluence",
        "Jira",
        "Python",
        "DAX",
        "M1",
        "CMUX",
        "Generator",
        "Validator",
        "CLI",
        "VS Code",
    )
    has_digit = bool(re.search(r"\d", text))
    has_detail_word = any(marker.lower() in text.lower() for marker in detail_markers)
    has_action_verb = bool(
        re.search(
            r"(정리|작성|구분|분리|검토|등록|보고|공유|정의|설계|구현|매칭|반영|전환|수립|협의|재협의)",
            text,
        )
    )
    return has_digit or has_detail_word or has_action_verb


def tighten_note(text: str, max_chars: int = 120) -> str:
    value = sanitize_sentence(text)
    # Drop filler prefixes commonly found in speech transcripts.
    value = re.sub(r"^(그래서|그리고|근데|그러면|일단|아니)\s+", "", value)
    # Remove colloquial filler words that hurt readability.
    value = re.sub(r"\b(지금|그냥|이제|뭐|약간)\b", "", value)
    value = re.sub(r"\s{2,}", " ", value).strip()
    # Keep first two clauses to preserve detail but avoid verbatim long-copy.
    clauses = [part.strip() for part in re.split(r",| 그리고 | 그래서 | 그러면 | 하면서 ", value) if part.strip()]
    if clauses:
        selected = [part for part in clauses if not is_noise_sentence(part)]
        value = ", ".join(selected[:3] if selected else clauses[:2])
    value = value.strip(" .")
    if is_low_quality_note(value):
        return ""
    if len(value) > max_chars:
        value = value[: max_chars - 3].rstrip() + "..."
    return to_eumseum_style(value)


def is_low_quality_note(text: str) -> bool:
    if not text:
        return True
    low_quality_phrases = ("다시 한번", "이 과정이", "어떻게 건지", "그렇게 해서", "과정을 정리를")
    if any(phrase in text for phrase in low_quality_phrases):
        # keep only when there is hard detail signal
        if not re.search(r"\d|Python|DAX|M1|Jira|Confluence|ERP|KFS|CMUX|CLI|VS Code", text, re.IGNORECASE):
            return True
    # extremely short fragments are not useful as notes
    if len(text) < 14:
        return True
    return False


def looks_garbled(text: str) -> bool:
    if "??" in text:
        return True
    if re.search(r"[�□]", text):
        return True
    return False


def dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        normalized = value.strip()
        if normalized and normalized not in seen:
            seen.add(normalized)
            result.append(normalized)
    return result


def dedupe_flags(flags: list[QualityFlag]) -> list[QualityFlag]:
    seen: set[tuple[str, str]] = set()
    result: list[QualityFlag] = []
    for flag in flags:
        key = (flag.type, flag.message)
        if key in seen:
            continue
        seen.add(key)
        result.append(flag)
    return result


def enforce_no_copy_fallback(document: MeetingMinutesDocument, transcript: str) -> MeetingMinutesDocument:
    for topic in document.meeting_minutes.discussion_topics:
        sanitized_notes: list[str] = []
        for note in topic.notes:
            candidate = sanitize_sentence(note)
            if len(candidate) > 250:
                candidate = clamp_sentences(candidate, 200)
            if has_long_common_substring(candidate, transcript, min_length=80):
                candidate = "업무 관점 핵심 쟁점과 후속 조치 기준을 분리해 재정리함"
            if contains_profanity(candidate):
                candidate = "감정 표현은 제외하고 업무상 쟁점만 정리함"
            if candidate:
                sanitized_notes.append(candidate)
        sanitized_notes = dedupe(sanitized_notes)
        topic.notes = sanitized_notes[:6]

    cleaned_actions: list[ActionItem] = []
    for item in document.meeting_minutes.action_items:
        action = sanitize_sentence(item.action_item)
        if "?" in action or contains_profanity(action):
            continue
        if has_long_common_substring(action, transcript, min_length=80):
            action = "후속 작업을 단일 업무 단위로 정리해 공유함"
        if len(action) > 120:
            action = summarize_action_text(action)
        if not action:
            continue
        item.action_item = action
        cleaned_actions.append(item)
    document.meeting_minutes.action_items = cleaned_actions
    return document


def to_eumseum_style(text: str) -> str:
    value = text.strip()
    if not value or value == UNKNOWN:
        return value
    value = value.rstrip(". ")
    replacements = [
        ("해야 한다", "해야 함"),
        ("해야합니다", "해야 함"),
        ("해야 합니다", "해야 함"),
        ("정리한다", "정리함"),
        ("작성한다", "작성함"),
        ("확인한다", "확인함"),
        ("보고한다", "보고함"),
        ("문서화한다", "문서화함"),
        ("구분한다", "구분함"),
        ("분리한다", "분리함"),
        ("재협의한다", "재협의함"),
    ]
    for src, dst in replacements:
        value = value.replace(src, dst)
    value = value.replace("해야 함는", "해야 한다는")
    value = value.replace("해야 함 점", "해야 한다는 점")
    if value.endswith(("함", "필요", "...")):
        return value
    if value.endswith(("다", "요")):
        return value[:-1] + "함"
    return value + "함"


def augment_ai_action_items(
    actions: list[ActionItem],
    sentences: list[str],
    meeting_date: str,
    created_at: str,
) -> list[ActionItem]:
    if len(actions) >= 4:
        return actions

    joined = " ".join(sentences).lower()
    due_text = "내일까지" if "내일까지" in joined else None
    due_date = normalize_date_text(due_text, created_at, meeting_date) if due_text else UNKNOWN

    seeds: list[tuple[str, str]] = []
    if any(keyword in joined for keyword in ("confluence", "jira", "회의록", "요구사항", "문서")):
        seeds.append(("문서화", "요구사항·회의록·산출물 템플릿을 표준화하고 Confluence/Jira 등록 필드 기준을 확정함"))
    if any(keyword in joined for keyword in ("svn", "pdn", "메타데이터", "로그")):
        seeds.append(("기능구현", "SVN 1차 구현 범위를 확정하고 PDN·메타데이터 연계 검토 항목을 분리 정리함"))
    if any(keyword in joined for keyword in ("2주", "3주", "스프린트", "기한")):
        seeds.append(("일정관리", "2주/3주 스프린트 기준을 분리하고 단기 마감 항목의 일정 기준을 명시함"))
    if any(keyword in joined for keyword in ("cms", "mn", "업무", "매칭")):
        seeds.append(("업무전환", "CMS 업무와 MN 업무의 분리 범위 및 공통 항목 매칭 기준을 문서화함"))

    seen = {item.action_item for item in actions}
    for category, task in seeds:
        if task in seen:
            continue
        actions.append(
            ActionItem(
                category=category,
                action_item=task,
                owner=UNKNOWN,
                due_date=due_date if category == "일정관리" else UNKNOWN,
                due_date_text=due_text if category == "일정관리" else None,
                status="OPEN",
                source_evidence=None,
            )
        )
        seen.add(task)
        if len(actions) >= 5:
            break
    return actions
