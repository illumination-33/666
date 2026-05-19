"""End-to-end transcription pipeline."""

from __future__ import annotations

import hashlib
import re
import traceback
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterable

from app.audio.converter import normalize_audio
from app.audio.metadata import extract_audio_metadata, validate_input_file
from app.audio.splitter import AudioChunk, split_audio
from app.config import AppConfig
from app.errors import TranscriptionError
from app.logs.logger import close_job_logger, setup_job_logger
from app.meeting_minutes.pipeline import MeetingMinutesPipeline
from app.output.formatting import display_path
from app.output.writers import build_output_paths, write_outputs
from app.schemas.transcript_schema import TranscriptArtifact, TranscriptSegment
from app.transcription.base import TranscriptionEngine
from app.transcription.postprocess import normalize_segments, offset_segments
from app.transcription.whisper_engine import build_transcription_engine


class TranscriptionPipeline:
    def __init__(
        self,
        config: AppConfig,
        engine: TranscriptionEngine | None = None,
        progress: Callable[[str], None] | None = None,
    ) -> None:
        self.config = config
        self._engine = engine
        self._progress = progress

    def run(self, input_paths: Iterable[str | Path]) -> list[dict[str, object]]:
        return [self.process_one(path) for path in input_paths]

    def process_one(self, input_path: str | Path) -> dict[str, object]:
        source = Path(input_path).expanduser()
        job_id = stable_job_id(source)
        job_dir = self.config.output.output_dir / job_id
        output_paths = build_output_paths(job_dir, self.config.output.formats)
        logger = setup_job_logger(job_id, job_dir, self.config.logging.level)
        logger.info("job_started source=%s", source)
        self._emit(f"started: {source} -> {job_dir}")

        segments: list[TranscriptSegment] = []
        duration_sec: float | None = None
        audio_metadata: dict[str, object] = {}

        try:
            validated_source = validate_input_file(source, self.config.audio.supported_extensions)
            original_metadata = extract_audio_metadata(validated_source)
            duration_sec = original_metadata.duration_sec
            audio_metadata["source"] = original_metadata.to_dict()

            evidence_dir = job_dir / "evidence"
            normalized_path = normalize_audio(validated_source, evidence_dir / "normalized.wav", self.config.audio)
            normalized_metadata = extract_audio_metadata(normalized_path)
            audio_metadata["normalized"] = normalized_metadata.to_dict()

            chunks = split_audio(normalized_path, evidence_dir / "chunks", normalized_metadata.duration_sec, self.config.audio)
            logger.info("audio_prepared duration_sec=%s chunks=%s", normalized_metadata.duration_sec, len(chunks))
            self._emit(f"audio prepared: {normalized_metadata.duration_sec:.1f}s, chunks={len(chunks)}")

            for chunk in chunks:
                self._emit(f"transcribing chunk {chunk.index}/{len(chunks)} ({chunk.start_sec:.1f}s-{chunk.end_sec:.1f}s)")
                chunk_segments = self._transcribe_chunk_with_retry(chunk, logger)
                segments.extend(offset_segments(chunk_segments, chunk.start_sec, self.config.transcription.language))
                self._emit(f"chunk done: {chunk.index}/{len(chunks)}, segments={len(chunk_segments)}")

            segments = normalize_segments(segments)
            artifact = self._artifact(
                job_id=job_id,
                source=source,
                duration_sec=duration_sec,
                segments=segments,
                output_paths=output_paths,
                status="completed",
                errors=[],
                audio_metadata=audio_metadata,
            )
            payload = artifact.to_dict()
            write_outputs(payload, output_paths)
            minutes_result = self._run_meeting_minutes_hook(payload, job_dir)
            if minutes_result:
                payload["meeting_minutes"] = minutes_result
                write_outputs(payload, output_paths)
            logger.info("job_completed segments=%s", len(segments))
            self._emit(f"completed: {job_id}, segments={len(segments)}")
            close_job_logger(logger)
            return payload

        except TranscriptionError as exc:
            logger.exception("job_failed code=%s message=%s", exc.code, exc.message)
            self._emit(f"failed: {job_id}, {exc.code} {exc.message}")
            payload = self._write_failed_artifact(
                job_id=job_id,
                source=source,
                duration_sec=duration_sec,
                segments=normalize_segments(segments),
                output_paths=output_paths,
                errors=[exc.to_dict()],
                audio_metadata=audio_metadata,
            )
            close_job_logger(logger)
            return payload
        except Exception as exc:  # pragma: no cover - defensive boundary
            logger.exception("job_failed_unknown")
            wrapped = TranscriptionError("E999", str(exc), {"traceback": traceback.format_exc()})
            self._emit(f"failed: {job_id}, E999 {exc}")
            payload = self._write_failed_artifact(
                job_id=job_id,
                source=source,
                duration_sec=duration_sec,
                segments=normalize_segments(segments),
                output_paths=output_paths,
                errors=[wrapped.to_dict()],
                audio_metadata=audio_metadata,
            )
            close_job_logger(logger)
            return payload

    def _transcribe_chunk_with_retry(self, chunk: AudioChunk, logger) -> list[TranscriptSegment]:
        attempts = self.config.audio.max_retry + 1
        last_error: TranscriptionError | None = None
        for attempt in range(1, attempts + 1):
            try:
                return self._get_engine().transcribe(chunk.path, self.config.transcription.language)
            except TranscriptionError as exc:
                last_error = exc
                logger.warning("chunk_transcription_failed chunk=%s attempt=%s code=%s", chunk.index, attempt, exc.code)
        assert last_error is not None
        raise TranscriptionError(
            "E005",
            "Chunk transcription failed after retries",
            {"chunk": str(chunk.path), "attempts": attempts, "last_error": last_error.to_dict()},
        )

    def _get_engine(self) -> TranscriptionEngine:
        if self._engine is None:
            self._emit(
                "loading model: "
                f"{self.config.transcription.engine}/{self.config.transcription.model_size} "
                "(first run may download model files)"
            )
            self._engine = build_transcription_engine(self.config.transcription)
        return self._engine

    def _emit(self, message: str) -> None:
        if self._progress is not None:
            self._progress(message)

    def _run_meeting_minutes_hook(self, payload: dict[str, object], job_dir: Path) -> dict[str, object] | None:
        config = self.config.meeting_minutes
        if not config.enabled:
            return None
        self._emit("meeting minutes: generating")
        result = MeetingMinutesPipeline(
            generator=config.generator,
            llm_model=config.llm_model,
            llm_api_key_env=config.llm_api_key_env,
            llm_timeout_sec=config.llm_timeout_sec,
            llm_fallback_to_rule_based=config.llm_fallback_to_rule_based,
            ollama_base_url=config.ollama_base_url,
            ollama_model=config.ollama_model,
            ollama_timeout_sec=config.ollama_timeout_sec,
            ollama_transcript_max_chars=config.ollama_transcript_max_chars,
            project=config.project,
            meeting_title=config.meeting_title,
            meeting_date=config.meeting_date,
            participants_hint=list(config.participants_hint),
            confluence_space_key=config.confluence_space_key,
            confluence_parent_page_id=config.confluence_parent_page_id,
            publish_to_confluence=config.publish_to_confluence,
            env_path=config.env_path,
            cms_reference_enabled=config.cms_reference_enabled,
            cms_reference_dir=config.cms_reference_dir,
        ).run_from_transcript_artifact(payload, job_dir)
        self._emit(f"meeting minutes: {result.get('status')}")
        return result

    def _write_failed_artifact(
        self,
        job_id: str,
        source: Path,
        duration_sec: float | None,
        segments: list[TranscriptSegment],
        output_paths: dict[str, str],
        errors: list[dict[str, object]],
        audio_metadata: dict[str, object],
    ) -> dict[str, object]:
        artifact = self._artifact(
            job_id=job_id,
            source=source,
            duration_sec=duration_sec,
            segments=segments,
            output_paths=output_paths,
            status="partial" if segments else "failed",
            errors=errors,
            audio_metadata=audio_metadata,
        )
        payload = artifact.to_dict()
        try:
            write_outputs(payload, output_paths)
        except TranscriptionError as write_error:
            payload["errors"].append(write_error.to_dict())
        return payload

    def _artifact(
        self,
        job_id: str,
        source: Path,
        duration_sec: float | None,
        segments: list[TranscriptSegment],
        output_paths: dict[str, str],
        status: str,
        errors: list[dict[str, object]],
        audio_metadata: dict[str, object],
    ) -> TranscriptArtifact:
        return TranscriptArtifact(
            job_id=job_id,
            source_file=source.name,
            source_path=str(source),
            language_primary=self.config.transcription.language,
            language_secondary=self.config.transcription.language_secondary,
            engine=self.config.transcription.engine,
            model=self.config.transcription.model_size,
            created_at=datetime.now().astimezone().isoformat(timespec="seconds"),
            duration_sec=duration_sec,
            segments=segments,
            outputs={fmt: display_path(path) for fmt, path in output_paths.items()},
            status=status,
            errors=errors,
            audio_metadata=audio_metadata,
        )


def stable_job_id(path: str | Path) -> str:
    source = Path(path)
    stem = _slugify(source.stem or "input")
    digest = _content_digest(source) if source.exists() and source.is_file() else _path_digest(source)
    return f"{stem}_{digest[:12]}"


def _content_digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def _path_digest(path: Path) -> str:
    return hashlib.sha256(str(path.resolve()).encode("utf-8")).hexdigest()


def _slugify(value: str) -> str:
    slug = re.sub(r"[^0-9A-Za-z가-힣._-]+", "_", value).strip("._-")
    return slug or "input"
