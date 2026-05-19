# Freeze State (2026-05-15)

현재 전사 + 회의록 자동생성 + Confluence 게시 동작 버전을 동결함.

## 1) 동결 설정 파일

- `config.freeze.yaml`
  - `config.yaml`의 현재 동작 설정을 그대로 복사한 동결본

실행 시 동결 설정을 사용하려면:

```bat
.\transcribe.cmd transcribe --config .\config.freeze.yaml --input .\inputs\파일명.m4a --lang ko --model medium --output-format all --minutes --publish-confluence
```

## 2) 동결 기준 파일 해시 (SHA256)

- `config.yaml`  
  `64546509615924531C64D1DAEF8323A33C281FD796A9FDB2EBCA0A2FC45C86AA`
- `app/meeting_minutes/llm.py`  
  `8B46C47218F740CFAE82BEF83F5263445D2D513384EA4C641BA4D22B503463C3`
- `app/meeting_minutes/renderer.py`  
  `CE5AC7657D97F5BFB48907779291CFB43DADA7012AB591019E178FEA4085BA8E`
- `app/meeting_minutes/models.py`  
  `66844CF8837965704350FC44E98D4837C88CFAF1203F7938CB36F7B325AC6D54`

## 3) 동결 동작 요약

- 전사 완료 후 회의록 자동 생성 수행
- 회의록 생성 후 Confluence 자동 게시 수행
- 회의록 생성 엔진:
  - 1차: `ollama` (`qwen2.5:0.5b`)
  - 실패 시: `rule_based` 자동 폴백

