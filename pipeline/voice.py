"""Detector de voz leve (numpy): o fim do corte nao cai no meio de uma frase.

Sem modelo nem dependencia: uma janela de 30ms "parece voz" quando tem energia acima do
ruido de fundo, a maior parte dela na faixa da fala (300-3400 Hz) e um espectro com picos
(som tonal, como a voz), nao chiado. Erra com musica com voz e com fala de personagem do
jogo, e tudo bem: cortar uma frase no meio e ruim de qualquer jeito.
"""

from __future__ import annotations

import numpy as np

from .audio import SR

FRAME_S = 0.03


def voiced(samples: np.ndarray, start_s: float, end_s: float, floor: float) -> np.ndarray:
    """Uma marca por janela de 30ms entre start_s e end_s: True = parece voz."""
    frame = int(FRAME_S * SR)
    a, b = max(0, int(start_s * SR)), min(len(samples), int(end_s * SR))
    n = (b - a) // frame
    if n <= 0:
        return np.zeros(0, dtype=bool)
    fr = samples[a : a + n * frame].astype(np.float32).reshape(n, frame) / 32768.0
    rms = np.sqrt(np.mean(fr * fr, axis=1))
    mag = np.abs(np.fft.rfft(fr * np.hanning(frame).astype(np.float32), axis=1)) + 1e-9
    freqs = np.fft.rfftfreq(frame, 1 / SR)
    band = mag[:, (freqs >= 300) & (freqs <= 3400)].sum(axis=1) / mag.sum(axis=1)
    # planura espectral: perto de 1 e chiado (vento, motor, tiro), perto de 0 e tonal
    flat = np.exp(np.mean(np.log(mag), axis=1)) / np.mean(mag, axis=1)
    return (rms > floor * 2.0) & (band > 0.5) & (flat < 0.35)


def noise_floor(samples: np.ndarray, start_s: float, end_s: float) -> float:
    """Ruido de fundo do trecho: o percentil 20 da energia das janelas."""
    frame = int(FRAME_S * SR)
    a, b = max(0, int(start_s * SR)), min(len(samples), int(end_s * SR))
    n = (b - a) // frame
    if n <= 0:
        return 0.0
    fr = samples[a : a + n * frame].astype(np.float32).reshape(n, frame) / 32768.0
    return float(np.percentile(np.sqrt(np.mean(fr * fr, axis=1)), 20))


def speech_end(
    samples: np.ndarray,
    clip_start: float,
    end_s: float,
    max_extra: float = 2.5,
    gap_s: float = 0.3,
) -> float:
    """Empurra o fim enquanto ainda ha voz; para na primeira pausa de gap_s.

    So estende (nunca encurta) e no maximo max_extra segundos. 0 = desligado.
    """
    if max_extra <= 0:
        return end_s
    limit = min(end_s + max_extra, len(samples) / SR)
    if limit <= end_s:
        return end_s
    floor = noise_floor(samples, clip_start, end_s)
    marks = voiced(samples, end_s, limit, floor)
    if not len(marks) or not marks[0]:
        return end_s  # o fim ja cai fora da fala
    need = max(1, int(round(gap_s / FRAME_S)))
    quiet = 0
    for i, v in enumerate(marks):
        quiet = 0 if v else quiet + 1
        if quiet >= need:
            return round(end_s + (i - need + 1) * FRAME_S, 2)
    return round(limit, 2)
