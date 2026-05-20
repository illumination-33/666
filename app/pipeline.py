"""End-to-end transcription pipeline."""

from __future__ import annotations

import hashlib
import json
import re
import traceback
from datetime import datetime
from pathlib import Path
from time import perf_counter
from typing import Callable, Iterable

from app.audio.converter import normalize_audio
from app.audio.metadata import extract_audio_metadata, validate_input_file
from app.audio.splitter import AudioChunk, split_audio
from app.config import AppConfig
from app.errors import TranscriptionError
from app.logs.logger import close_job_logger, setup_job_logger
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
        total_started_at = perf_counter()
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
        transcription_sec = 0.0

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

            transcription_started_at = perf_counter()
            for chunk in chunks:
                self._emit(f"transcribing chunk {chunk.index}/{len(chunks)} ({chunk.start_sec:.1f}s-{chunk.end_sec:.1f}s)")
                chunk_segments = self._transcribe_chunk_with_retry(chunk, logger)
                segments.extend(offset_segments(chunk_segments, chunk.start_sec, self.config.transcription.language))
                self._emit(f"chunk done: {chunk.index}/{len(chunks)}, segments={len(chunk_segments)}")
            transcription_sec = perf_counter() - transcription_started_at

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
            payload["timing"] = self._timing_payload(transcription_sec, perf_counter() - total_started_at)
            payload["transcription_settings"] = self._transcription_settings_payload()
            write_outputs(payload, output_paths)
            self._write_processing_log(job_dir, payload)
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
                transcription_sec=transcription_sec,
                total_sec=perf_counter() - total_started_at,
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
                transcription_sec=transcription_sec,
                total_sec=perf_counter() - total_started_at,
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

    def _write_failed_artifact(
        self,
        job_id: str,
        source: Path,
        duration_sec: float | None,
        segments: list[TranscriptSegment],
        output_paths: dict[str, str],
        errors: list[dict[str, object]],
        audio_metadata: dict[str, object],
        transcription_sec: float,
        total_sec: float,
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
        payload["timing"] = self._timing_payload(transcription_sec, total_sec)
        payload["transcription_settings"] = self._transcription_settings_payload()
        try:
            write_outputs(payload, output_paths)
            self._write_processing_log(Path(output_paths["json"]).parent, payload)
        except TranscriptionError as write_error:
            payload["errors"].append(write_error.to_dict())
        return payload

    def _write_processing_log(self, job_dir: Path, payload: dict[str, object]) -> None:
        log_payload = {
            "status": payload.get("status"),
            "input_file": payload.get("source_file"),
            "timing": payload.get("timing", {}),
            "transcription_settings": payload.get("transcription_settings", {}),
            "outputs": payload.get("outputs", {}),
            "errors": payload.get("errors", []),
        }
        processing_log_path = job_dir / "processing_log.json"
        payload.setdefault("outputs", {})
        payload["outputs"]["processing_log"] = display_path(str(processing_log_path))
        log_payload["outputs"] = payload.get("outputs", {})
        processing_log_path.write_text(json.dumps(log_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        json_output = payload.get("outputs", {}).get("json")
        if isinstance(json_output, str):
            json_output_path = Path(json_output)
            json_output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def _timing_payload(self, transcription_sec: float, total_sec: float) -> dict[str, float]:
        return {
            "transcription_sec": round(max(0.0, transcription_sec), 3),
            "total_sec": round(max(0.0, total_sec), 3),
        }

    def _transcription_settings_payload(self) -> dict[str, object]:
        return {
            "engine": self.config.transcription.engine,
            "model": self.config.transcription.model_size,
            "compute_type": self.config.transcription.compute_type,
            "beam_size": self.config.transcription.beam_size,
            "vad_filter": self.config.transcription.vad_filter,
            "language": self.config.transcription.language,
        }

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
