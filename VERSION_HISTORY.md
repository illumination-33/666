# Version History

본 문서는 `C:\Transcription_tool`의 변경 이력을 **최초 구축 시점부터** 관리함.  
기준: 실제 코드/문서 파일 수정 시각, 산출물 로그, 운영 확인 내역.

---

## v2026.05.15-freeze (현재 동결본)
- 상태: `FROZEN`
- 목적: 전사 + 회의록 자동생성 + Confluence 게시 파이프라인 동결

### 주요 확정 사항
- `transcribe.cmd` 실행 시 전체 파이프라인 동작 유지
  - 전사
  - 회의록 생성
  - Confluence 게시
- 회의록 엔진 동작 정책 확정
  - 1차: `ollama` (`qwen2.5:0.5b`)
  - 실패 시: `rule_based` 자동 폴백
- 빈 회의록 JSON(내용 없는 응답) 성공 처리 방지 로직 반영
- Confluence용 회의록 렌더링(3열 폭 구성) 고정

### 동결 기준 파일
- `config.freeze.yaml`
- `FREEZE_STATE.md`

### 해시 기준 (SHA256)
- `config.yaml`  
  `64546509615924531C64D1DAEF8323A33C281FD796A9FDB2EBCA0A2FC45C86AA`
- `app/meeting_minutes/llm.py`  
  `8B46C47218F740CFAE82BEF83F5263445D2D513384EA4C641BA4D22B503463C3`
- `app/meeting_minutes/renderer.py`  
  `CE5AC7657D97F5BFB48907779291CFB43DADA7012AB591019E178FEA4085BA8E`
- `app/meeting_minutes/models.py`  
  `66844CF8837965704350FC44E98D4837C88CFAF1203F7938CB36F7B325AC6D54`

---

## v2026.05.13-quality-patch
- 회의록 품질 개선 패치 적용

### 변경 요약
- Discussion notes의 원문 장문 복붙 방지 강화
- Action item 실행 단위화(질문/감정표현/반복발화 제외)
- 욕설/불필요 구어체 필터 강화
- Notes/Action item 길이 제한 및 검증 강화
- 회의록 품질 검증 실패 시 재시도/보정 경로 정비

### 관련 파일
- `app/meeting_minutes/extractor.py`
- `tests/test_minutes_extractor.py`

---

## v2026.05.12-minutes-confluence-mvp
- 회의록 자동생성/게시 모듈 1차 도입

### 변경 요약
- `meeting_minutes` 패키지 신규 구성
  - `models.py`
  - `extractor.py`
  - `renderer.py`
  - `confluence_client.py`
  - `pipeline.py`
  - `schema.py`
  - `errors.py`
  - `date_utils.py`
  - `cms_reference.py`
- 전사 완료 후 후처리 훅 연결
  - `app/pipeline.py`에서 회의록 파이프라인 호출
- CLI 옵션 확장
  - `--minutes`
  - `--publish-confluence`
  - `--minutes-engine`
  - `--minutes-model`
  - `--meeting-title`
  - `--meeting-date`
  - `--participants-hint`
  - `--confluence-space-key`
  - `--confluence-parent-page-id`
- Confluence 연계 추가
  - `.env` 기반 인증/설정 로딩
  - 개인 스페이스 자동 해석 경로 지원
- 회의록 결과 산출물 확정
  - `meeting_minutes.json`
  - `meeting_minutes.html`
  - `meeting_minutes_confluence_payload.json`
  - `meeting_minutes_processing_log.json`

### 관련 문서
- `README_Meetingminutes_tool.md`
- `docs/meeting_minutes_pipeline.md`

---

## v2026.05.11-transcription-mvp
- 한국어 우선 전사 파이프라인 MVP 초기 구축

### 변경 요약
- 프로젝트 기본 구조 생성
- ffmpeg 기반 전처리 구현
  - 포맷 변환
  - 샘플레이트/채널 정규화
- chunk 분할 처리 구현
- faster-whisper 기반 전사 엔진 구현
- 출력 포맷 구현
  - `txt`, `json`, `srt`, `md`
- job/evidence/log 구조 확정
- CLI 엔트리포인트 구현
  - `python -m app.cli transcribe ...`
  - `transcribe.cmd` 실행 래퍼
- 테스트 베이스 구축
  - metadata/converter/splitter/schema/pipeline/output/minutes 계열 테스트

### 관련 문서
- `README_Transcription_tool.md`
- `README.md`

---

## 운영 메모
- 이력은 항상 최신 항목을 상단에 추가함.
- Freeze 이후 변경은 새 버전 섹션(`vYYYY.MM.DD-*`)으로만 기록함.
- 동결본 실행 기준:

```bat
.\transcribe.cmd transcribe --config .\config.freeze.yaml --input .\inputs\파일명.m4a --lang ko --model medium --output-format all --minutes --publish-confluence
```

