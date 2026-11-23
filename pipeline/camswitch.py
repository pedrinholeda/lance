"""Troca de camera no meio do clipe: reacao forte vai para a webcam em tela cheia, lance
do jogo vai para o jogo em tela cheia (zoom). O clipe deixa de ser o mesmo quadro do
comeco ao fim.

Tudo local: o movimento da webcam (frames pequenos pelo ffmpeg) e o volume/fluxo do audio
que o worker ja mediu. Poucas trocas e curtas: no maximo 2 de reacao e 1 de jogo, longe do
gancho e da tela final.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import numpy as np

from .util import find_exe


def cam_motion_series(
    video: Path, box: dict[str, float], start_s: float, dur_s: float
) -> np.ndarray | None:
    """z do movimento da webcam por segundo do trecho (mediana/MAD do proprio trecho)."""
    fps, width = 4, 48
    x, y = int(max(0, box["x"])), int(max(0, box["y"]))
    w, h = int(box["w"]) // 2 * 2, int(box["h"]) // 2 * 2
    if w < 16 or h < 16 or dur_s < 3:
        return None
    height = max(2, int(round(width * h / w / 2)) * 2)
    try:
        proc = subprocess.run(
            [
                find_exe("ffmpeg"),
                "-hide_banner",
                "-loglevel",
                "error",
                "-ss",
                f"{max(0.0, start_s):.3f}",
                "-t",
                f"{dur_s:.3f}",
                "-i",
                str(video),
                "-vf",
                f"fps={fps},crop={w}:{h}:{x}:{y},scale={width}:{height},format=gray",
                "-f",
                "rawvideo",
                "-",
            ],
            capture_output=True,
            timeout=90,
        )
    except Exception:
        return None
    frame = width * height
    n = len(proc.stdout) // frame
    if n < 8:
        return None
    frames = np.frombuffer(proc.stdout[: n * frame], dtype=np.uint8).reshape(n, frame)
    diffs = np.abs(np.diff(frames.astype(np.int16), axis=0)).mean(axis=1)
    per_s = np.array([diffs[i : i + fps].max() for i in range(0, len(diffs), fps)])
    med = float(np.median(per_s))
    scale = max(float(np.median(np.abs(per_s - med))) * 1.4826, 0.5)
    return (per_s - med) / scale


def pick(
    cam: np.ndarray | None,
    loud: np.ndarray,
    flux: np.ndarray,
    clip_len: float,
    hook_s: float = 3.0,
    tail_s: float = 3.0,
    max_face: int = 2,
    max_zoom: int = 1,
) -> list[tuple[float, float, str]]:
    """Trechos (inicio, fim, "face"|"zoom") no tempo do clipe."""
    if cam is None or not len(cam):
        return []
    n = int(min(len(cam), len(loud), len(flux), clip_len))
    lo, hi = hook_s + 0.5, clip_len - tail_s
    taken: list[tuple[float, float, str]] = []

    def free(a: float, b: float) -> bool:
        return a >= lo and b <= hi and all(b + 4 <= x or a >= y + 4 for x, y, _k in taken)

    face_rank = sorted(
        (float(cam[t]) * max(float(loud[t]), 0.1), t)
        for t in range(n)
        if cam[t] >= 2.5 and loud[t] >= 1.0
    )
    for _score, t in reversed(face_rank):
        a, b = t - 0.3, min(t + 2.2, t + 3.0)
        if sum(1 for *_x, k in taken if k == "face") < max_face and free(a, b):
            taken.append((round(a, 2), round(b, 2), "face"))
    zoom_rank = sorted((float(flux[t]), t) for t in range(n) if flux[t] >= 2.0 and cam[t] < 1.0)
    for _score, t in reversed(zoom_rank):
        a, b = t - 0.5, t + 1.8
        if sum(1 for *_x, k in taken if k == "zoom") < max_zoom and free(a, b):
            taken.append((round(a, 2), round(b, 2), "zoom"))
    return sorted(taken)


def shift(
    switches: list[Any] | None, delta: float, length: float
) -> list[tuple[float, float, str]]:
    """Trechos no tempo de um corte novo (editor): o que sair do clipe some."""
    out = []
    for a, b, kind in switches or []:
        a, b = float(a) + delta, float(b) + delta
        if a >= 0.5 and b <= length - 1:
            out.append((round(a, 2), round(b, 2), str(kind)))
    return out
