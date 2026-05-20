# Transcription Tool

이 저장소는 현재 **전사 전용**으로 운영합니다.

## 운영 원칙

- 기본 모델: `medium` (고정 운영)
- 전사 품질 유지: `small/base`로 자동 다운그레이드하지 않음
- 회의록 자동 생성: 비활성화
- Confluence 자동 게시: 비활성화

## 기본 실행

```bat
.\transcribe.cmd transcribe --input ".\inputs\회의.m4a" --lang ko --model medium --output-format all
```

## 속도 최적화 권장 실행

```bat
.\transcribe.cmd transcribe --input ".\inputs\회의.m4a" --lang ko --model medium --compute-type int8 --beam-size 3 --vad-filter --output-format all
```

## 생성 결과물

- 생성됨
  - `transcript.md`
  - `transcript.txt`
  - `transcript.json`
  - `transcript.srt` (`--output-format all`일 때)
  - `processing_log.json`

- 생성되지 않음
  - `meeting_minutes.html`
  - `meeting_minutes.json`
  - `meeting_minutes_confluence_payload.json`
  - `meeting_minutes_processing_log.json`

자세한 전사 사용법은 `README_Transcription_tool.md`를 참고하세요.

