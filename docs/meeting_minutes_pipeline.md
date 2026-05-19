# 회의록 자동작성 및 Confluence 연계 사용설명서

## 목적

전사 완료 후 `transcript.json`의 segment text를 입력으로 받아 회의록 JSON, Confluence HTML, Confluence API payload를 생성합니다.

회의록 구조는 `source/form_meeting_minutes.pdf` 양식 기준을 따릅니다.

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

## 생성 파일

전사 결과 폴더 안에 아래 파일이 추가됩니다.

```text
meeting_minutes.json
meeting_minutes.html
meeting_minutes_confluence_payload.json
meeting_minutes_processing_log.json
```

## 회의록만 생성

```bat
.\transcribe.cmd transcribe --input .\inputs\파일명.m4a --lang ko --model base --output-format all --minutes
```

회의명과 회의일자 힌트를 줄 수 있습니다.

```bat
.\transcribe.cmd transcribe --input .\inputs\파일명.m4a --lang ko --model base --output-format all --minutes --meeting-title "CMS 브릿지 구축 일정 점검" --meeting-date 2026-05-12
```

참석자 힌트는 반복 입력할 수 있습니다.

```bat
.\transcribe.cmd transcribe --input .\inputs\파일명.m4a --lang ko --model base --output-format all --minutes --participants-hint "조병규 대표" --participants-hint "신효철 이사"
```

## Confluence 게시

1. `.env.example`을 참고해 `.env` 파일을 만듭니다.
2. 아래 값을 채웁니다.

```env
CONFLUENCE_BASE_URL=https://your-domain.atlassian.net/wiki
CONFLUENCE_EMAIL=your-email@company.com
CONFLUENCE_API_TOKEN=your-token
CONFLUENCE_SPACE_KEY=CMS
CONFLUENCE_PARENT_PAGE_ID=123456789
```

3. 아래 명령을 실행합니다.

```bat
.\transcribe.cmd transcribe --input .\inputs\파일명.m4a --lang ko --model base --output-format all --minutes --publish-confluence
```

Space Key와 Parent Page ID는 명령행에서 덮어쓸 수 있습니다.

```bat
.\transcribe.cmd transcribe --input .\inputs\파일명.m4a --lang ko --model base --output-format all --minutes --publish-confluence --confluence-space-key CMS --confluence-parent-page-id 123456789
```

## 보안 원칙

```text
API Token은 코드에 하드코딩하지 않습니다.
.env는 git commit 대상에서 제외합니다.
meeting_minutes_confluence_payload.json에는 API Token을 저장하지 않습니다.
로그에도 API Token을 출력하지 않습니다.
```

## 완료 여부

아래 파일이 있으면 회의록 생성이 완료된 것입니다.

```text
meeting_minutes.json
meeting_minutes.html
meeting_minutes_processing_log.json
```

Confluence 게시까지 성공하면 `meeting_minutes_processing_log.json`의 `confluence.status`가 `published`로 기록됩니다.

## 실패 처리

```text
EMPTY_TRANSCRIPT
CONFLUENCE_AUTH_FAILED
CONFLUENCE_PARENT_NOT_FOUND
CONFLUENCE_CONFIG_MISSING
LLM_SCHEMA_VALIDATION_FAILED
MINUTES_SCHEMA_VALIDATION_FAILED
CONFLUENCE_REQUEST_FAILED
```

회의일자, 담당자, 기한이 명확하지 않은 경우 실패로 처리하지 않고 `quality_flags`에 남깁니다.
