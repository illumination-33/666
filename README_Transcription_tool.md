# README_Transcription_tool

한국어 녹음파일을 텍스트로 전사하는 프로그램 사용설명서입니다.

이 문서는 **전사 프로그램 전용**입니다. 회의록 자동 작성 및 Confluence 연계는 `README_Meetingminutes_tool.md`를 확인하세요.

---

## 1. 기본 흐름

```text
1. 녹음파일을 inputs 폴더에 넣는다.
2. transcribe.cmd 명령을 실행한다.
3. outputs 폴더에서 transcript 결과를 확인한다.
```

---

## 2. 녹음파일 넣는 곳

```text
C:\Transcription_tool\inputs
```

예시:

```text
C:\Transcription_tool\inputs\meeting_001.m4a
C:\Transcription_tool\inputs\interview_01.mp3
C:\Transcription_tool\inputs\260317101321.m4a
```

지원 형식:

```text
.mp3
.wav
.m4a
.mp4
.aac
```

---

## 3. 전사 실행

명령 프롬프트 또는 PowerShell에서:

```bat
cd C:\Transcription_tool
```

품질 우선:

```bat
.\transcribe.cmd transcribe --input .\inputs\파일명.m4a --lang ko --model medium --output-format all
```

속도 우선:

```bat
.\transcribe.cmd transcribe --input .\inputs\파일명.m4a --lang ko --model base --output-format all
```

예시:

```bat
.\transcribe.cmd transcribe --input .\inputs\260317101321.m4a --lang ko --model medium --output-format all
```

여러 파일 처리:

```bat
.\transcribe.cmd transcribe --input .\inputs\a.mp3 .\inputs\b.m4a --lang ko --model base --output-format all
```

---

## 4. 모델 선택 기준

```text
base    빠름, 초안 확인용
medium  느리지만 품질 우선, 회의 전사 권장
```

처음 실행할 때는 모델 파일을 인터넷에서 내려받기 때문에 시간이 걸릴 수 있습니다.

---

## 5. 실행 중 화면

정상 실행되면 다음과 비슷한 메시지가 나옵니다.

```text
started: inputs\파일명.m4a -> outputs\파일명_해시값
audio prepared: 1725.2s, chunks=3
loading model: faster_whisper/medium (first run may download model files)
transcribing chunk 1/3
chunk done: 1/3
transcribing chunk 2/3
chunk done: 2/3
transcribing chunk 3/3
chunk done: 3/3
completed: 파일명_해시값, segments=123
completed: 파일명_해시값 -> outputs/파일명_해시값/transcript.json
```

`medium` 모델은 CPU 환경에서 오래 걸릴 수 있습니다.

---

## 6. 결과물 위치

```text
C:\Transcription_tool\outputs
```

파일별 결과 폴더:

```text
C:\Transcription_tool\outputs\파일명_해시값
```

예시:

```text
C:\Transcription_tool\outputs\260317101321_17459d53512f
```

---

## 7. 전사 결과 파일

```text
transcript.md
transcript.txt
transcript.json
transcript.srt
job.log
evidence\
```

파일 의미:

```text
transcript.md    사람이 읽기 좋은 Markdown 전사 결과
transcript.txt   순수 텍스트 전사 결과
transcript.json  자동화/검증/회의록 생성용 원천 데이터
transcript.srt   자막 파일
job.log          처리 로그
evidence         변환된 오디오와 chunk 증적 파일
```

먼저 확인할 파일:

```text
C:\Transcription_tool\outputs\파일명_해시값\transcript.md
```

자동화 원천 데이터:

```text
C:\Transcription_tool\outputs\파일명_해시값\transcript.json
```

---

## 8. 완료 여부 확인

아래 파일들이 생기면 전사가 완료된 것입니다.

```text
transcript.md
transcript.txt
transcript.json
transcript.srt
```

아래만 있으면 아직 진행 중이거나 중간에 멈춘 상태입니다.

```text
evidence\
job.log
```

---

## 9. 테스트

```bat
cd C:\Transcription_tool
.\test.cmd
```

정상 예시:

```text
23 passed
```

---

## 10. 자주 쓰는 명령어

빠르게 전사:

```bat
.\transcribe.cmd transcribe --input .\inputs\파일명.m4a --lang ko --model base --output-format all
```

품질 우선 전사:

```bat
.\transcribe.cmd transcribe --input .\inputs\파일명.m4a --lang ko --model medium --output-format all
```

txt만 요청해도 `transcript.json`은 항상 같이 생성됩니다.

```bat
.\transcribe.cmd transcribe --input .\inputs\파일명.m4a --lang ko --model base --output-format txt
```

---

## 11. 문제 해결

### 너무 오래 걸릴 때

`medium` 대신 `base`로 다시 실행합니다.

```bat
.\transcribe.cmd transcribe --input .\inputs\파일명.m4a --lang ko --model base --output-format all
```

### 실행 중단

명령창에서:

```text
Ctrl + C
```

### E003 오류

FFmpeg를 찾지 못한 상태입니다. 새 명령창을 열고 다시 실행하세요.

---

## 12. 전사 운영 원칙

```text
영어 용어를 임의로 번역하지 않음
말하지 않은 내용을 추가하지 않음
회의록 형태로 자동 요약하지 않음
숫자, 일정, 금액, 담당자를 임의 보정하지 않음
JSON 원천 데이터를 항상 저장함
```
