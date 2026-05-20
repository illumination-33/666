from __future__ import annotations

import sys
from types import SimpleNamespace

from app.config import TranscriptionConfig
from app.transcription.whisper_engine import FasterWhisperEngine


def test_faster_whisper_receives_compute_beam_vad(monkeypatch) -> None:
    captured = {"init": None, "transcribe_kwargs": None}

    class DummyWhisperModel:
        def __init__(self, model_size, device, compute_type):
            captured["init"] = {
                "model_size": model_size,
                "device": device,
                "compute_type": compute_type,
            }

        def transcribe(self, _audio_path, **kwargs):
            captured["transcribe_kwargs"] = kwargs
            segment = SimpleNamespace(start=0.0, end=1.0, text="테스트", avg_logprob=None, no_speech_prob=None)
            info = SimpleNamespace(language="ko")
            return [segment], info

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=DummyWhisperModel))

    config = TranscriptionConfig(
        model_size="medium",
        device="cpu",
        compute_type="int8",
        beam_size=3,
        vad_filter=True,
    )
    engine = FasterWhisperEngine(config)
    segments = engine.transcribe("dummy.wav", "ko")

    assert captured["init"]["model_size"] == "medium"
    assert captured["init"]["compute_type"] == "int8"
    assert captured["transcribe_kwargs"]["beam_size"] == 3
    assert captured["transcribe_kwargs"]["vad_filter"] is True
    assert len(segments) == 1

