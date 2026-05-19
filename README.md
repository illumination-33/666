# Transcription Tool Documentation Index

## Default Runtime Policy (Fixed)

- Running `transcribe` now triggers full pipeline by default:
  1. transcription
  2. meeting minutes generation
  3. Confluence publish
- No extra flags are required for minutes/publish.
- Base command:

```bat
.\transcribe.cmd transcribe --input .\inputs\your_file.m4a --lang ko --model medium --output-format all
```

문서를 기능별로 분리했습니다.

## 1. 녹음파일 전사 프로그램

전사 프로그램 사용법은 아래 문서를 확인하세요.

```text
README_Transcription_tool.md
```

주요 내용:

```text
녹음파일을 inputs 폴더에 넣는 방법
transcribe.cmd 실행 방법
base / medium 모델 선택 기준
전사 결과 transcript.md / json / srt / txt 확인 방법
전사 완료 여부 확인 방법
```

## 2. 회의록 자동 작성 및 Confluence 연계

회의록 자동 작성 기능은 아래 문서를 확인하세요.

```text
README_Meetingminutes_tool.md
```

주요 내용:

```text
전사 결과 기반 회의록 생성
meeting_minutes.json / html / payload 생성
Confluence .env 설정
Confluence 게시 명령
Action Item / Decision / Quality Flag 처리 기준
```

## 3. 빠른 명령어

전사만 실행:

```bat
.\transcribe.cmd transcribe --input .\inputs\파일명.m4a --lang ko --model base --output-format all
```

전사 후 회의록 생성:

```bat
.\transcribe.cmd transcribe --input .\inputs\파일명.m4a --lang ko --model base --output-format all --minutes
```

전사 후 회의록 생성 및 Confluence 게시:

```bat
.\transcribe.cmd transcribe --input .\inputs\파일명.m4a --lang ko --model base --output-format all --minutes --publish-confluence
```
