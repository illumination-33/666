# Version History

This file tracks major milestones for `C:\Transcription_tool`.

---

## v2026.05.20-transcription-only
- Status: `ACTIVE`
- Goal: Remove unverified meeting-minutes/Confluence automation and run transcription only.

### Key changes
- Removed meeting-minutes post-processing from the transcription runtime path.
- Blocked Confluence publishing path from transcription command execution.
- Kept model quality baseline (`medium`) and optimized runtime settings:
  - `compute_type=int8`
  - `beam_size=3`
  - `vad_filter=true`
- Added CLI controls:
  - `--compute-type`
  - `--beam-size`
  - `--vad-filter`
  - `--no-vad-filter`
- Kept legacy minutes/confluence flags as no-op with warning for compatibility.
- Added `processing_log.json` with:
  - timing (`transcription_sec`, `total_sec`)
  - transcription settings (`engine`, `model`, `compute_type`, `beam_size`, `vad_filter`, `language`)

### Changed files
- `app/pipeline.py`
- `app/cli.py`
- `app/config.py`
- `app/transcription/whisper_engine.py`
- `config.yaml`
- `config.freeze.yaml`
- `README.md`
- `README_Transcription_tool.md`
- `README_Meetingminutes_tool.md`
- `tests/test_cli_transcription_only.py`
- `tests/test_pipeline_transcription_only.py`
- `tests/test_whisper_engine_options.py`

---

## v2026.05.15-freeze
- Status: `FROZEN` (historical)
- Goal: Freeze the then-current end-to-end pipeline baseline.

### Notes
- Freeze artifacts were created:
  - `config.freeze.yaml`
  - `FREEZE_STATE.md`

---

## v2026.05.13-quality-patch
- Improved meeting-minutes quality logic (historical phase before transcription-only mode).

---

## v2026.05.12-minutes-confluence-mvp
- Added meeting-minutes module and Confluence integration (historical phase).

---

## v2026.05.11-transcription-mvp
- Initial Korean-first transcription MVP:
  - ffmpeg normalization
  - chunk split
  - faster-whisper engine
  - txt/json/srt/md outputs
  - CLI and base tests

