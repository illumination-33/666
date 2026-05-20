"""Configuration loading and typed defaults."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


DEFAULT_SUPPORTED_EXTENSIONS = (".mp3", ".wav", ".m4a", ".mp4", ".aac")
DEFAULT_OUTPUT_FORMATS = ("txt", "json", "srt", "md")


@dataclass
class AudioConfig:
    supported_extensions: tuple[str, ...] = DEFAULT_SUPPORTED_EXTENSIONS
    sample_rate: int = 16000
    channels: int = 1
    normalize_loudness: bool = False
    silence_trim: bool = False
    chunk_length_sec: int = 600
    overlap_sec: int = 5
    max_retry: int = 2


@dataclass
class TranscriptionConfig:
    engine: str = "faster_whisper"
    language: str = "ko"
    language_secondary: str = "en"
    task: str = "transcribe"
    model_size: str = "medium"
    device: str = "auto"
    compute_type: str = "int8"
    beam_size: int = 3
    vad_filter: bool = True


@dataclass
class OutputConfig:
    output_dir: Path = Path("outputs")
    formats: tuple[str, ...] = DEFAULT_OUTPUT_FORMATS
    overwrite_existing: bool = True


@dataclass
class LoggingConfig:
    level: str = "INFO"


@dataclass
class MeetingMinutesConfig:
    enabled: bool = False
    publish_to_confluence: bool = False
    generator: str = "rule_based"
    llm_model: str = "gpt-4.1-mini"
    llm_api_key_env: str = "OPENAI_API_KEY"
    llm_timeout_sec: int = 120
    llm_fallback_to_rule_based: bool = True
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:14b"
    ollama_timeout_sec: int = 180
    ollama_transcript_max_chars: int = 24000
    project: str = "CMS"
    meeting_title: str | None = None
    meeting_date: str | None = None
    participants_hint: tuple[str, ...] = ()
    confluence_space_key: str | None = None
    confluence_parent_page_id: str | None = None
    env_path: Path = Path(".env")
    cms_reference_enabled: bool = True
    cms_reference_dir: Path = Path("source")


@dataclass
class AppConfig:
    audio: AudioConfig = field(default_factory=AudioConfig)
    transcription: TranscriptionConfig = field(default_factory=TranscriptionConfig)
    output: OutputConfig = field(default_factory=OutputConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    meeting_minutes: MeetingMinutesConfig = field(default_factory=MeetingMinutesConfig)


def load_config(path: str | Path = "config.yaml") -> AppConfig:
    """Load YAML configuration, falling back to dataclass defaults."""

    config_path = Path(path)
    raw: dict[str, Any] = {}
    if config_path.exists():
        try:
            import yaml
        except ImportError as exc:  # pragma: no cover - environment guidance
            raise RuntimeError("PyYAML is required to read config.yaml. Run: pip install -r requirements.txt") from exc
        loaded = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
        if not isinstance(loaded, dict):
            raise ValueError(f"Config file must contain a mapping: {config_path}")
        raw = loaded

    return AppConfig(
        audio=_audio_config(raw.get("audio", {})),
        transcription=_transcription_config(raw.get("transcription", {})),
        output=_output_config(raw.get("output", {})),
        logging=_logging_config(raw.get("logging", {})),
        meeting_minutes=_meeting_minutes_config(raw.get("meeting_minutes", {})),
    )


def _audio_config(raw: dict[str, Any]) -> AudioConfig:
    defaults = AudioConfig()
    return AudioConfig(
        supported_extensions=tuple(_normalize_extensions(raw.get("supported_extensions", defaults.supported_extensions))),
        sample_rate=int(raw.get("sample_rate", defaults.sample_rate)),
        channels=int(raw.get("channels", defaults.channels)),
        normalize_loudness=bool(raw.get("normalize_loudness", defaults.normalize_loudness)),
        silence_trim=bool(raw.get("silence_trim", defaults.silence_trim)),
        chunk_length_sec=int(raw.get("chunk_length_sec", defaults.chunk_length_sec)),
        overlap_sec=int(raw.get("overlap_sec", defaults.overlap_sec)),
        max_retry=int(raw.get("max_retry", defaults.max_retry)),
    )


def _transcription_config(raw: dict[str, Any]) -> TranscriptionConfig:
    defaults = TranscriptionConfig()
    return TranscriptionConfig(
        engine=str(raw.get("engine", defaults.engine)),
        language=str(raw.get("language", defaults.language)),
        language_secondary=str(raw.get("language_secondary", defaults.language_secondary)),
        task=str(raw.get("task", defaults.task)),
        model_size=str(raw.get("model_size", defaults.model_size)),
        device=str(raw.get("device", defaults.device)),
        compute_type=str(raw.get("compute_type", defaults.compute_type)),
        beam_size=int(raw.get("beam_size", defaults.beam_size)),
        vad_filter=bool(raw.get("vad_filter", defaults.vad_filter)),
    )


def _output_config(raw: dict[str, Any]) -> OutputConfig:
    defaults = OutputConfig()
    return OutputConfig(
        output_dir=Path(raw.get("output_dir", defaults.output_dir)),
        formats=tuple(raw.get("formats", defaults.formats)),
        overwrite_existing=bool(raw.get("overwrite_existing", defaults.overwrite_existing)),
    )


def _logging_config(raw: dict[str, Any]) -> LoggingConfig:
    defaults = LoggingConfig()
    return LoggingConfig(level=str(raw.get("level", defaults.level)).upper())


def _meeting_minutes_config(raw: dict[str, Any]) -> MeetingMinutesConfig:
    defaults = MeetingMinutesConfig()
    return MeetingMinutesConfig(
        enabled=bool(raw.get("enabled", defaults.enabled)),
        publish_to_confluence=bool(raw.get("publish_to_confluence", defaults.publish_to_confluence)),
        generator=str(raw.get("generator", defaults.generator)),
        llm_model=str(raw.get("llm_model", defaults.llm_model)),
        llm_api_key_env=str(raw.get("llm_api_key_env", defaults.llm_api_key_env)),
        llm_timeout_sec=int(raw.get("llm_timeout_sec", defaults.llm_timeout_sec)),
        llm_fallback_to_rule_based=bool(raw.get("llm_fallback_to_rule_based", defaults.llm_fallback_to_rule_based)),
        ollama_base_url=str(raw.get("ollama_base_url", defaults.ollama_base_url)),
        ollama_model=str(raw.get("ollama_model", defaults.ollama_model)),
        ollama_timeout_sec=int(raw.get("ollama_timeout_sec", defaults.ollama_timeout_sec)),
        ollama_transcript_max_chars=int(raw.get("ollama_transcript_max_chars", defaults.ollama_transcript_max_chars)),
        project=str(raw.get("project", defaults.project)),
        meeting_title=raw.get("meeting_title", defaults.meeting_title),
        meeting_date=raw.get("meeting_date", defaults.meeting_date),
        participants_hint=tuple(raw.get("participants_hint", defaults.participants_hint) or ()),
        confluence_space_key=raw.get("confluence_space_key", defaults.confluence_space_key),
        confluence_parent_page_id=raw.get("confluence_parent_page_id", defaults.confluence_parent_page_id),
        env_path=Path(raw.get("env_path", defaults.env_path)),
        cms_reference_enabled=bool(raw.get("cms_reference_enabled", defaults.cms_reference_enabled)),
        cms_reference_dir=Path(raw.get("cms_reference_dir", defaults.cms_reference_dir)),
    )


def _normalize_extensions(values: Any) -> list[str]:
    extensions = []
    for value in values:
        ext = str(value).lower().strip()
        extensions.append(ext if ext.startswith(".") else f".{ext}")
    return extensions
