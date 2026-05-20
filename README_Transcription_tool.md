# README_Transcription_tool

## 1) 현재 운영 범위

이 프로그램은 현재 **전사(transcription) 전용**입니다.

- 회의록 자동 생성: 비활성화
- Confluence 자동 게시: 비활성화
- 기본 모델: `medium`

## 2) 기본 실행

```bat
cd C:\Transcription_tool
.\transcribe.cmd transcribe --input ".\inputs\회의.m4a" --lang ko --model medium --output-format all
```

## 3) 속도 최적화 권장 실행

```bat
.\transcribe.cmd transcribe --input ".\inputs\회의.m4a" --lang ko --model medium --compute-type int8 --beam-size 3 --vad-filter --output-format all
```

### 전사 기본값

- `model = medium`
- `compute_type = int8`
- `beam_size = 3`
- `vad_filter = true`

### GPU 사용 시 선택값

- `compute_type = float16`
- `compute_type = int8_float16`

## 4) CLI 옵션

- `--compute-type`
- `--beam-size`
- `--vad-filter`
- `--no-vad-filter`

예시:

```bat
.\transcribe.cmd transcribe --input ".\inputs\회의.m4a" --lang ko --model medium --compute-type int8 --beam-size 3 --vad-filter --output-format all
```

## 5) 비활성화된 호환 옵션

아래 옵션은 하위 호환 때문에 파싱만 하며 실행에는 영향을 주지 않습니다.

- `--minutes`
- `--minutes-engine`
- `--minutes-model`
- `--publish-confluence`
- `--confluence-space-key`
- `--confluence-parent-page-id`

해당 옵션 사용 시 경고:

```text
[WARNING] Meeting minutes and Confluence publishing are disabled. This command now runs transcription only.
```

## 6) 결과물

출력 경로:

```text
outputs\<job_id>\
```

생성 파일:

- `transcript.md`
- `transcript.txt`
- `transcript.json`
- `transcript.srt` (`--output-format all`)
- `processing_log.json`
- `job.log`
- `evidence\...`

생성되지 않는 파일:

- `meeting_minutes.html`
- `meeting_minutes.json`
- `meeting_minutes_confluence_payload.json`
- `meeting_minutes_processing_log.json`

## 7) 처리 로그 항목

`processing_log.json`에는 아래 항목이 기록됩니다.

- `timing.transcription_sec`
- `timing.total_sec`
- `transcription_settings.engine`
- `transcription_settings.model`
- `transcription_settings.compute_type`
- `transcription_settings.beam_size`
- `transcription_settings.vad_filter`
- `transcription_settings.language`

