"""Command line interface for the transcription pipeline."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.config import load_config
from app.output.writers import normalize_formats
from app.pipeline import TranscriptionPipeline


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "transcribe":
        return _run_transcribe(args)
    parser.print_help()
    return 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="Korean-first audio transcription tool")
    subparsers = parser.add_subparsers(dest="command")

    transcribe = subparsers.add_parser("transcribe", help="Transcribe one or more audio files")
    transcribe.add_argument("--input", "-i", action="append", nargs="+", required=True, help="Input audio file path(s)")
    transcribe.add_argument("--config", default="config.yaml", help="Path to config.yaml")
    transcribe.add_argument("--lang", default=None, help="Primary transcription language, e.g. ko")
    transcribe.add_argument("--engine", default=None, help="Transcription engine name")
    transcribe.add_argument("--model", default=None, help="Model size/name")
    transcribe.add_argument("--output-format", action="append", default=None, help="txt, json, srt, md, or all")
    transcribe.add_argument("--output-dir", default=None, help="Output directory")
    transcribe.add_argument("--chunk-length", type=int, default=None, help="Chunk length in seconds")
    transcribe.add_argument("--overlap", type=int, default=None, help="Chunk overlap in seconds")
    transcribe.add_argument("--loudness-normalize", action="store_true", help="Enable FFmpeg loudness normalization")
    transcribe.add_argument("--silence-trim", action="store_true", help="Enable leading silence trim")
    transcribe.add_argument("--minutes", action="store_true", help="Generate meeting minutes after transcription")
    transcribe.add_argument("--publish-confluence", action="store_true", help="Publish generated meeting minutes to Confluence")
    transcribe.add_argument("--minutes-engine", choices=["rule_based", "chatgpt", "ollama"], default=None, help="Meeting minutes generator engine")
    transcribe.add_argument("--minutes-model", default=None, help="LLM model when --minutes-engine chatgpt")
    transcribe.add_argument("--meeting-title", default=None, help="Meeting title hint for minutes generation")
    transcribe.add_argument("--meeting-date", default=None, help="Meeting date hint, YYYY-MM-DD")
    transcribe.add_argument("--participants-hint", action="append", default=None, help="Participant hint. Repeatable.")
    transcribe.add_argument("--confluence-space-key", default=None, help="Confluence space key override")
    transcribe.add_argument("--confluence-parent-page-id", default=None, help="Confluence parent page id override")
    return parser


def _run_transcribe(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    _apply_overrides(config, args)
    input_paths = [item for group in args.input for item in group]

    pipeline = TranscriptionPipeline(config, progress=print)
    results = pipeline.run(input_paths)

    exit_code = 0
    for result in results:
        status = result.get("status")
        job_id = result.get("job_id")
        json_path = result.get("outputs", {}).get("json")
        print(f"{status}: {job_id} -> {json_path}")
        if status != "completed":
            exit_code = 1
    return exit_code


def _apply_overrides(config, args: argparse.Namespace) -> None:
    if args.lang:
        config.transcription.language = args.lang
    if args.engine:
        config.transcription.engine = args.engine
    if args.model:
        config.transcription.model_size = args.model
    if args.output_format:
        config.output.formats = normalize_formats(tuple(args.output_format))
    if args.output_dir:
        config.output.output_dir = Path(args.output_dir)
    if args.chunk_length is not None:
        config.audio.chunk_length_sec = args.chunk_length
    if args.overlap is not None:
        config.audio.overlap_sec = args.overlap
    if args.loudness_normalize:
        config.audio.normalize_loudness = True
    if args.silence_trim:
        config.audio.silence_trim = True
    if args.minutes:
        config.meeting_minutes.enabled = True
    if args.publish_confluence:
        config.meeting_minutes.enabled = True
        config.meeting_minutes.publish_to_confluence = True
    if args.minutes_engine:
        config.meeting_minutes.enabled = True
        config.meeting_minutes.generator = args.minutes_engine
    if args.minutes_model:
        config.meeting_minutes.enabled = True
        config.meeting_minutes.llm_model = args.minutes_model
    if args.meeting_title:
        config.meeting_minutes.meeting_title = args.meeting_title
    if args.meeting_date:
        config.meeting_minutes.meeting_date = args.meeting_date
    if args.participants_hint:
        config.meeting_minutes.participants_hint = tuple(args.participants_hint)
    if args.confluence_space_key:
        config.meeting_minutes.confluence_space_key = args.confluence_space_key
    if args.confluence_parent_page_id:
        config.meeting_minutes.confluence_parent_page_id = args.confluence_parent_page_id


if __name__ == "__main__":
    raise SystemExit(main())
