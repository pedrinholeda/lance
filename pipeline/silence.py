"""Cortar pausa de silencio e "e..." do clipe, sem cortar som do jogo.

Dentro de uma pausa entre falas, so sai o trecho em que o audio da live inteira
(streamer e jogo) esta baixo por pelo menos `min_quiet` segundos: tiro, explosao ou musica
no meio da pausa ficam. Cada trecho cortado deixa `keep` segundos, para nao ficar seco. Muleta solta no meio da pausa ("e", "hã", "uh") conta como
pausa.

O render recebe os trechos que ficam e emenda; `remap` leva um instante do clipe original
para o tempo do video novo (legenda, cartao, barra).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import numpy as np

FILLER = re.compile(r"^(e+|é+|eh+|hã+|ã+h*|ah+|uh+|um+|hum+|hmm+|tipo|ne|né)[.,!?…]*$", re.I)


def rms_series(source: Path, start_s: float, length_s: float, hop: float = 0.05) -> np.ndarray:
    """Volume (RMS) do audio do trecho a cada `hop` segundos. Vazio se nao der."""
    import subprocess

    from .util import find_exe

    rate = 8000
    try:
        proc = subprocess.run(
            [
                find_exe("ffmpeg"),
                "-hide_banner",
                "-loglevel",
                "error",
                "-ss",
                f"{start_s:.3f}",
                "-t",
                f"{length_s:.3f}",
                "-i",
                str(source),
                "-vn",
                "-ac",
                "1",
                "-ar",
                str(rate),
                "-f",
                "s16le",
                "-",
            ],
            capture_output=True,
            timeout=120,
        )
    except Exception:
        return np.array([])
    samples = np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    step = int(rate * hop)
    n = len(samples) // step
    if n == 0:
        return np.array([])
    frames = samples[: n * step].reshape(n, step)
    return np.sqrt((frames**2).mean(axis=1))


def _words(transcript: dict[str, Any] | None) -> list[dict[str, Any]]:
    words = []
    for seg in (transcript or {}).get("segments") or []:
        for w in seg.get("words") or []:
            text = (w.get("word") or "").strip()
            if text and not FILLER.match(text):
                words.append({"start": float(w["start"]), "end": float(w["end"])})
    words.sort(key=lambda w: w["start"])
    return words


def keep_segments(
    transcript: dict[str, Any] | None,
    rms: np.ndarray,
    clip_len: float,
    hop: float = 0.05,
    min_gap: float = 0.8,
    keep: float = 0.25,
    quiet_ratio: float = 0.35,
    min_quiet: float = 0.6,
) -> list[tuple[float, float]]:
    """Trechos do clipe que ficam. Sem pausa para cortar, [(0, clip_len)]."""
    words = _words(transcript)
    if len(words) < 2 or len(rms) == 0:
        return [(0.0, clip_len)]
    # referencia de "alto": o percentil 75, nao a mediana (clipe com muita pausa puxaria
    # a mediana para baixo e nada pareceria quieto)
    loud_ref = float(np.percentile(rms[rms > 0], 75)) if np.any(rms > 0) else 0.0
    if loud_ref <= 0:
        return [(0.0, clip_len)]

    cuts: list[tuple[float, float]] = []
    quiet_level = quiet_ratio * loud_ref
    run_min = max(min_quiet, keep + 0.15)
    for a, b in zip(words, words[1:]):
        gap0, gap1 = a["end"], b["start"]
        if gap1 - gap0 < min_gap:
            continue
        # dentro da pausa, so os trechos quietos saem: tiro, porta ou musica no meio
        # ficam, e o ar morto em volta deles vai embora
        i0, i1 = int(round(gap0 / hop)), int(round(gap1 / hop))
        quiet = rms[i0:i1] < quiet_level
        j = 0
        while j < len(quiet):
            if not quiet[j]:
                j += 1
                continue
            k = j
            while k < len(quiet) and quiet[k]:
                k += 1
            r0, r1 = gap0 + j * hop, min(gap1, gap0 + k * hop)
            if r1 - r0 >= run_min:
                cuts.append((round(r0 + keep / 2, 3), round(r1 - keep / 2, 3)))
            j = k

    if not cuts:
        return [(0.0, clip_len)]
    segments, t = [], 0.0
    for c0, c1 in cuts:
        if c0 > t:
            segments.append((round(t, 3), round(c0, 3)))
        t = c1
    if t < clip_len:
        segments.append((round(t, 3), round(clip_len, 3)))
    return segments


def remap(t: float, segments: list[tuple[float, float]], offset: float = 0.0) -> float | None:
    """Instante do clipe original no video emendado; None se caiu num trecho cortado."""
    out = offset
    for s, e in segments:
        if s <= t <= e:
            return round(out + (t - s), 3)
        out += e - s
    return None


def remap_transcript(
    transcript: dict[str, Any] | None, segments: list[tuple[float, float]], offset: float = 0.0
) -> dict[str, Any] | None:
    """Legenda no tempo do video emendado. Palavra em trecho cortado (muleta) sai."""
    if not transcript:
        return transcript
    segs = []
    for seg in transcript.get("segments") or []:
        words = []
        for w in seg.get("words") or []:
            s = remap(float(w.get("start") or 0), segments, offset)
            e = remap(float(w.get("end") or 0), segments, offset)
            if s is None or e is None:
                continue
            words.append({**w, "start": s, "end": max(s + 0.05, e)})
        s0 = remap(float(seg["start"]), segments, offset)
        e0 = remap(float(seg["end"]), segments, offset)
        if words:
            s0 = words[0]["start"] if s0 is None else s0
            e0 = words[-1]["end"] if e0 is None else e0
        if s0 is None or e0 is None:
            continue
        segs.append({**seg, "start": s0, "end": e0, "words": words})
    return {**transcript, "segments": segs}
