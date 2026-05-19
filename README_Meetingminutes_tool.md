# README_Meetingminutes_tool

한국어 전사 결과를 기반으로 회의록을 자동 작성하고, 필요 시 Confluence에 게시하는 기능의 사용설명서입니다.

이 문서는 **회의록 자동 작성 및 Confluence 연계 전용**입니다. 녹음파일 전사는 `README_Transcription_tool.md`를 확인하세요.

---

## 1. 기능 목적

전사 완료 후 생성된 `transcript.json`을 기반으로 회의록을 자동 생성합니다.

회의록은 `source\form_meeting_minutes.pdf` 양식 구조를 기준으로 합니다.

```text
Date
Participants
Goals
Discussion topics
  - Time
  - Presenter
  - Item
  - Notes
Action items
  - 구분
  - Action Item
  - 담당자
  - 기한
Decisions
```

운영 원칙:

```text
데이터 원천/기준값: SAP
실행과제/일정/진척 관리: Jira
최종 합의사항/결과 정리: Confluence
```

현재 범위는 회의록 생성 및 Confluence 기록입니다. Jira 자동 등록은 제외되어 있습니다.

---

## 2. 입력 파일

회의록 생성은 전사 결과 폴더의 `transcript.json`을 사용합니다.

예시:

```text
C:\Transcription_tool\outputs\260317101321_17459d53512f\transcript.json
```

일반 사용자는 별도로 이 파일을 직접 지정하지 않아도 됩니다. 전사 명령에 `--minutes`를 붙이면 전사 완료 후 자동으로 회의록을 생성합니다.

---

## 3. 회의록만 생성하기

녹음파일 전사 후 회의록까지 생성:

```bat
cd C:\Transcription_tool
.\transcribe.cmd transcribe --input .\inputs\파일명.m4a --lang ko --model base --output-format all --minutes
```

예시:

```bat
.\transcribe.cmd transcribe --input .\inputs\260317101321.m4a --lang ko --model base --output-format all --minutes
```

회의명과 회의일자 힌트 추가:

```bat
.\transcribe.cmd transcribe --input .\inputs\파일명.m4a --lang ko --model base --output-format all --minutes --meeting-title "CMS 브릿지 구축 일정 점검" --meeting-date 2026-05-12
```

참석자 힌트 추가:

```bat
.\transcribe.cmd transcribe --input .\inputs\파일명.m4a --lang ko --model base --output-format all --minutes --participants-hint "조병규 대표" --participants-hint "신효철 이사"
```

---

## 4. 회의록 결과물 위치

전사 결과 폴더 안에 회의록 파일이 추가됩니다.

```text
C:\Transcription_tool\outputs\파일명_해시값
```

생성 파일:

```text
meeting_minutes.json
meeting_minutes.html
meeting_minutes_confluence_payload.json
meeting_minutes_processing_log.json
```

파일 의미:

```text
meeting_minutes.json
  회의록 원천 JSON입니다.
  Date, Participants, Goals, Discussion topics, Action items, Decisions가 구조화되어 있습니다.

meeting_minutes.html
  Confluence에 작성할 HTML 본문입니다.
  브라우저에서 열어 미리보기할 수 있습니다.

meeting_minutes_confluence_payload.json
  Confluence API 요청에 사용할 payload입니다.
  API Token은 포함하지 않습니다.

meeting_minutes_processing_log.json
  회의록 생성 및 Confluence 게시 처리 결과 로그입니다.
```

먼저 확인할 파일:

```text
C:\Transcription_tool\outputs\파일명_해시값\meeting_minutes.html
```

자동화 원천 데이터:

```text
C:\Transcription_tool\outputs\파일명_해시값\meeting_minutes.json
```

---

## 5. 완료 여부 확인

아래 파일들이 있으면 회의록 생성이 완료된 것입니다.

```text
meeting_minutes.json
meeting_minutes.html
meeting_minutes_confluence_payload.json
meeting_minutes_processing_log.json
```

`meeting_minutes_processing_log.json`에서 상태를 확인할 수 있습니다.

```json
{
  "status": "completed",
  "confluence": {
    "status": "skipped"
  }
}
```

Confluence 게시까지 성공하면:

```json
{
  "confluence": {
    "status": "published"
  }
}
```

---

## 6. Confluence 게시 준비

Confluence 게시를 하려면 프로젝트 루트에 `.env` 파일이 있어야 합니다.

위치:

```text
C:\Transcription_tool\.env
```

필수 값:

```env
CONFLUENCE_BASE_URL=https://your-domain.atlassian.net/wiki
CONFLUENCE_EMAIL=your-email@company.com
CONFLUENCE_API_TOKEN=your-token
CONFLUENCE_SPACE_KEY=CMS
CONFLUENCE_PARENT_PAGE_ID=123456789
```

Atlassian Cloud 환경에서는 인증값을 Jira 변수로 대체할 수 있습니다.

```env
JIRA_BASE_URL=https://your-domain.atlassian.net
JIRA_EMAIL=your-email@company.com
JIRA_API_TOKEN=your-token
CONFLUENCE_SPACE_KEY=CMS
CONFLUENCE_PARENT_PAGE_ID=123456789
```

동작 규칙:

```text
CONFLUENCE_BASE_URL가 없으면 JIRA_BASE_URL + /wiki 사용
CONFLUENCE_EMAIL이 없으면 JIRA_EMAIL 사용
CONFLUENCE_API_TOKEN이 없으면 JIRA_API_TOKEN 사용
SPACE_KEY와 PARENT_PAGE_ID는 반드시 필요
```

주의:

```text
CONFLUENCE_API_TOKEN은 코드에 쓰지 않습니다.
CONFLUENCE_API_TOKEN은 로그에 출력하지 않습니다.
.env는 git commit 대상에서 제외됩니다.
.env.example만 공유합니다.
```

현재 `.gitignore`에는 `.env`가 포함되어 있습니다.

---

## 7. Confluence 게시 실행

`.env` 설정이 완료된 뒤:

```bat
cd C:\Transcription_tool
.\transcribe.cmd transcribe --input .\inputs\파일명.m4a --lang ko --model base --output-format all --minutes --publish-confluence
```

회의명/회의일자와 함께 게시:

```bat
.\transcribe.cmd transcribe --input .\inputs\파일명.m4a --lang ko --model base --output-format all --minutes --publish-confluence --meeting-title "CMS 브릿지 구축 일정 점검" --meeting-date 2026-05-12
```

명령행에서 Space Key와 Parent Page ID를 덮어쓰기:

```bat
.\transcribe.cmd transcribe --input .\inputs\파일명.m4a --lang ko --model base --output-format all --minutes --publish-confluence --confluence-space-key CMS --confluence-parent-page-id 123456789
```

---

## 8. Confluence 페이지 제목 규칙

기본 제목:

```text
[회의록] YYYY-MM-DD 회의명
```

예시:

```text
[회의록] 2026-05-12 CMS 브릿지 구축 일정 점검
```

회의명이 없으면:

```text
[회의록] YYYY-MM-DD 전사 기반 회의록
```

회의일자가 전사에서 명확하지 않으면 생성일 기준 제목을 사용하고, 본문에 확인 필요 메시지를 남깁니다.

---

## 9. 회의록 추출 규칙

### 참석자

```text
전사에 "참석자는 ..." 형태가 있으면 추출합니다.
명령행의 --participants-hint 값도 함께 반영합니다.
전사에 없는 참석자는 임의로 만들지 않습니다.
```

### Goals

```text
"오늘 회의는 ..." 형태를 우선 사용합니다.
--meeting-title 값이 있으면 회의명 힌트로 사용합니다.
```

### Discussion topics

```text
안건의 배경
핵심 쟁점
숫자/일정/대상/조건
리스크
후속 조치
```

### Action items

Action Item은 아래 조건 중 하나 이상이 있을 때 추출합니다.

```text
누가 무엇을 하기로 함
특정 담당자에게 지시됨
후속 검토/확인/작성/공유/등록/보고가 요구됨
기한 또는 목표 시점이 언급됨
```

Action Item 필드:

```text
구분
Action Item
담당자
기한
```

담당자나 기한이 명확하지 않으면 `미확인`으로 둡니다.

### Decisions

결정사항은 Action Item과 분리합니다.

```text
확정된 방향
합의된 운영 기준
명시적으로 결정/확정된 내용
```

애매한 지시사항은 결정사항으로 확정하지 않습니다.

---

## 10. 품질 플래그

불확실한 항목은 실패 처리하지 않고 `quality_flags`에 기록합니다.

예시:

```text
missing_date
missing_owner
ambiguous_decision
low_confidence_summary
```

회의일자 미확인:

```json
{
  "type": "missing_date",
  "message": "회의일자가 전사 내용에서 명확히 확인되지 않았습니다."
}
```

담당자 미확인:

```json
{
  "type": "missing_owner",
  "message": "담당자 미확인: 누락 항목 Jira 등록"
}
```

---

## 11. 실패 코드

```text
EMPTY_TRANSCRIPT
CONFLUENCE_AUTH_FAILED
CONFLUENCE_PARENT_NOT_FOUND
CONFLUENCE_CONFIG_MISSING
LLM_SCHEMA_VALIDATION_FAILED
MINUTES_SCHEMA_VALIDATION_FAILED
CONFLUENCE_REQUEST_FAILED
```

자주 보는 오류:

```text
CONFLUENCE_CONFIG_MISSING
  .env에 Confluence 필수 값이 빠져 있습니다.

CONFLUENCE_AUTH_FAILED
  이메일 또는 API Token이 잘못됐거나 권한이 없습니다.

CONFLUENCE_PARENT_NOT_FOUND
  Parent Page ID가 없거나 접근 권한이 없습니다.
```

---

## 12. 이미 전사된 결과로 수동 실행하기 (회의록 생성 / Confluence 게시)

전사를 다시 돌리지 않고, 기존 `transcript.json`만으로 수동 처리할 수 있습니다.

### 12.1 회의록만 다시 생성 (Confluence 게시 안 함)

```bat
cd C:\Transcription_tool
.\.venv\Scripts\python.exe -c "import json; from pathlib import Path; from app.meeting_minutes.pipeline import MeetingMinutesPipeline; p=Path('outputs/260317101321_17459d53512f/transcript.json'); payload=json.loads(p.read_text(encoding='utf-8')); r=MeetingMinutesPipeline(meeting_title='전사 기반 회의록', meeting_date='2026-05-12', publish_to_confluence=False, env_path='.env').run_from_transcript_artifact(payload, p.parent); print(r['status']); print(r['outputs']['json']); print(r['outputs']['html'])"
```

### 12.2 회의록 생성 + Confluence 게시까지 수동 실행

```bat
cd C:\Transcription_tool
.\.venv\Scripts\python.exe -c "import json; from pathlib import Path; from app.meeting_minutes.pipeline import MeetingMinutesPipeline; p=Path('outputs/260317101321_17459d53512f/transcript.json'); payload=json.loads(p.read_text(encoding='utf-8')); r=MeetingMinutesPipeline(meeting_title='전사 기반 회의록', meeting_date='2026-05-12', publish_to_confluence=True, env_path='.env').run_from_transcript_artifact(payload, p.parent); print(r['status']); print(r.get('confluence'))"
```

### 12.3 결과 확인 파일

```text
outputs\<job_id>\meeting_minutes.json
outputs\<job_id>\meeting_minutes.html
outputs\<job_id>\meeting_minutes_processing_log.json
```

Confluence 게시 여부는 `meeting_minutes_processing_log.json`의 `confluence.status`로 확인합니다.

---

## 13. 테스트

```bat
cd C:\Transcription_tool
.\test.cmd
```

정상 예시:

```text
23 passed
```

---

## 14. 운영 주의사항

```text
전사 원문에 없는 내용을 임의 생성하지 않습니다.
담당자와 기한은 명확할 때만 기록합니다.
확실하지 않은 항목은 미확인 또는 quality_flags로 남깁니다.
Action Item과 Decision을 섞지 않습니다.
Confluence API Token은 코드, 로그, payload에 저장하지 않습니다.
```

---

## 15. CMS 기준문서 자동 반영 (고정)

CMS 프로젝트 회의록 생성 시, 아래 폴더의 PDF 문서를 자동으로 읽어 컨텍스트로 반영합니다.

```text
C:\Transcription_tool\source\*.pdf
```

적용 규칙:

```text
- meeting_minutes.project = CMS 인 경우 자동 적용
- source 폴더의 PDF를 전부 스캔해 용어/기준 컨텍스트를 로딩
- 전사 내용 우선 원칙은 유지 (문서에 없는 발화는 생성하지 않음)
```

기본 설정(`config.yaml`):

```yaml
meeting_minutes:
  cms_reference_enabled: true
  cms_reference_dir: source
```

비활성화가 필요하면:

```yaml
meeting_minutes:
  cms_reference_enabled: false
```

---

## 16. ChatGPT 회의록 생성 모드

이제 회의록 생성 엔진을 `chatgpt`로 선택할 수 있습니다.

기본 설정(`config.yaml`)은 아래와 같습니다.

```yaml
meeting_minutes:
  generator: chatgpt
  llm_model: gpt-4.1-mini
  llm_api_key_env: OPENAI_API_KEY
  llm_timeout_sec: 120
  llm_fallback_to_rule_based: true
```

`.env`에 아래 키가 있어야 ChatGPT 생성이 동작합니다.

```env
OPENAI_API_KEY=sk-...
```

실행 예시:

```bat
cd C:\Transcription_tool
.\transcribe.cmd transcribe --input .\inputs\회의.m4a --lang ko --model medium --output-format all --minutes
```

CLI에서 강제 지정:

```bat
.\transcribe.cmd transcribe --input .\inputs\회의.m4a --minutes --minutes-engine chatgpt --minutes-model gpt-4.1-mini
```

주의:

- API 한도 초과(429) 또는 LLM 오류 시 `llm_fallback_to_rule_based: true`이면 자동으로 rule-based로 전환됩니다.
- 어떤 엔진이 실제 사용됐는지는 `meeting_minutes_processing_log.json`의 `generator_used`로 확인할 수 있습니다.

---

## 17. Ollama 로컬 LLM 회의록 생성 모드 (비용 0)

API 과금 없이 품질을 높이려면 `ollama` 엔진을 사용합니다.

기본 설정(`config.yaml`):

```yaml
meeting_minutes:
  generator: ollama
  ollama_base_url: http://127.0.0.1:11434
  ollama_model: qwen2.5:14b
  ollama_timeout_sec: 180
  llm_fallback_to_rule_based: true
```

사전 준비:

```bat
ollama serve
ollama pull qwen2.5:14b
```

실행:

```bat
.\transcribe.cmd transcribe --input .\inputs\회의.m4a --minutes --minutes-engine ollama
```

주의:

- Ollama 서버가 꺼져 있거나 모델이 없으면 `llm_fallback_to_rule_based: true`일 때 rule-based로 자동 전환됩니다.
- `generator_used` 값으로 실제 사용 엔진(`ollama` / `rule_based`)을 확인할 수 있습니다.
