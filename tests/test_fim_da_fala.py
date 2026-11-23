"""O fim do corte espera a frase acabar (pipeline/voice.py)."""

from __future__ import annotations

import numpy as np

from pipeline.audio import SR
from pipeline.voice import speech_end


def _voz(seconds: float) -> np.ndarray:
    # vogal sintetica: 140 Hz com harmonicos ate ~3 kHz, como uma voz sustentada
    t = np.arange(int(seconds * SR)) / SR
    wave = sum(np.sin(2 * np.pi * 140 * k * t) / k for k in range(3, 22))
    return (wave / np.abs(wave).max() * 9000).astype(np.int16)


def _ruido(seconds: float, level: float) -> np.ndarray:
    rng = np.random.default_rng(1)
    return (rng.standard_normal(int(seconds * SR)) * level).astype(np.int16)


def _clip(*parts: np.ndarray) -> np.ndarray:
    return np.concatenate(parts)


def test_frase_que_passa_do_fim_estende_ate_acabar():
    # 10s de base com fala, a fala vai ate 11,2s e depois silencio
    samples = _clip(_ruido(8, 200), _voz(3.2), _ruido(4, 200))
    end = speech_end(samples, 0.0, 10.0)
    assert 11.0 <= end <= 11.5


def test_fim_em_silencio_nao_mexe():
    samples = _clip(_ruido(8, 200), _voz(1.0), _ruido(6, 200))
    assert speech_end(samples, 0.0, 10.0) == 10.0


def test_chiado_alto_nao_conta_como_voz():
    # explosao ou motor: muita energia, sem tom
    samples = _clip(_ruido(8, 200), _ruido(6, 9000))
    assert speech_end(samples, 0.0, 10.0) == 10.0


def test_nunca_passa_do_limite_nem_quando_desligado():
    samples = _clip(_ruido(8, 200), _voz(10))
    assert speech_end(samples, 0.0, 10.0, max_extra=2.5) == 12.5
    assert speech_end(samples, 0.0, 10.0, max_extra=0) == 10.0
