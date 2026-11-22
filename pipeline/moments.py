"""Fusao dos sinais -> candidatos a corte."""

from __future__ import annotations

from typing import Any

import numpy as np

from .util import log


def _center_scale(x: np.ndarray) -> tuple[float, float]:
    """Mediana e escala robusta (MAD normalizado; desvio padrao se o MAD zera)."""
    x = np.asarray(x, dtype=np.float64)
    med = float(np.median(x))
    mad = float(np.median(np.abs(x - med)))
    scale = 1.4826 * mad if mad > 1e-9 else float(np.std(x) or 1.0)
    return med, scale


def _robust_z(
    x: np.ndarray, ref: tuple[float, float] | None = None, min_scale: float = 0.0
) -> np.ndarray:
    """z robusto contra a propria serie ou contra uma referencia (mediana, escala).

    min_scale e o piso da escala: sem ele, numa live calma meio dB de ruido vira z alto
    so porque o MAD e minusculo.
    """
    x = np.asarray(x, dtype=np.float64)
    if x.size == 0:
        return x
    med, scale = ref if ref else _center_scale(x)
    scale = max(scale, min_scale, 1e-9)
    return np.clip((x - med) / scale, -4.0, 8.0)


class Baseline:
    """Referencia longa por live: os ultimos N segundos de volume e fluxo.

    A janela de analise tem ~60s; comparar so com ela faz qualquer janela ter "picos".
    Guarda um valor por segundo de relogio, entao janelas sobrepostas nao contam duas
    vezes.
    """

    def __init__(self, seconds: int = 1200, min_seconds: int = 180):
        self.seconds = int(seconds)
        self.min_seconds = int(min_seconds)
        self._loud: dict[int, float] = {}
        self._flux: dict[int, float] = {}

    def __len__(self) -> int:
        return len(self._loud)

    def update(self, start_wall: float, audio: dict[str, Any]) -> None:
        base = int(round(start_wall))
        for i, (loud, flux) in enumerate(zip(audio["loud_db"], audio["flux"])):
            self._loud[base + i] = float(loud)
            self._flux[base + i] = float(flux)
        newest = max(self._loud)
        for key in [k for k in self._loud if k <= newest - self.seconds]:
            del self._loud[key]
            del self._flux[key]

    def refs(self) -> dict[str, tuple[float, float]] | None:
        """(mediana, escala) de volume e fluxo, ou None enquanto o historico e curto."""
        if len(self._loud) < self.min_seconds:
            return None
        return {
            "loud": _center_scale(np.fromiter(self._loud.values(), dtype=np.float64)),
            "flux": _center_scale(np.fromiter(self._flux.values(), dtype=np.float64)),
        }


def _smooth(x: np.ndarray, k: int = 3) -> np.ndarray:
    if k <= 1 or x.size < k:
        return x
    kernel = np.ones(k, dtype=np.float64) / k
    return np.convolve(x, kernel, mode="same")


def contrast_series(
    loud_z: np.ndarray, before: tuple[int, int] = (2, 8), quiet: float = 0.3
) -> np.ndarray:
    """Silencio -> explosao: o quanto cada segundo sobe acima dos segundos de antes.

    Para cada t, o volume (z) menos a media de t-8 a t-2, e so quando esse trecho de antes
    estava calmo (media abaixo de `quiet`). Um grito depois de uma pausa vale mais que o
    mesmo volume no meio de uma falacao continua (Clips Kitty).
    """
    loud_z = np.asarray(loud_z, dtype=np.float64)
    out = np.zeros_like(loud_z)
    lo, hi = before
    for t in range(hi, loud_z.size):
        prev = loud_z[t - hi : t - lo + 1]
        mean = float(prev.mean()) if prev.size else 0.0
        if mean < quiet:
            out[t] = max(0.0, loud_z[t] - max(mean, 0.0) - 1.0)
    return out


def score_series(
    audio: dict[str, Any],
    chat: dict[str, Any] | None,
    weights: dict[str, float],
    refs: dict[str, tuple[float, float]] | None = None,
    loud_min_scale_db: float = 1.5,
) -> dict[str, np.ndarray]:
    """refs: referencia longa da live (Baseline.refs); sem ela, a propria janela."""
    seconds = audio["seconds"]
    refs = refs or {}
    loud = _robust_z(audio["loud_db"], refs.get("loud"), loud_min_scale_db)
    flux_ref = refs.get("flux")
    flux_floor = 0.1 * abs(flux_ref[0] if flux_ref else float(np.median(audio["flux"])))
    flux = _robust_z(audio["flux"], flux_ref, flux_floor)

    total = weights.get("loudness", 1.0) * loud + weights.get("flux", 0.7) * flux
    contrast = contrast_series(loud)
    total = total + weights.get("contrast", 0.4) * contrast
    parts = {"loudness": loud, "flux": flux, "contrast": contrast}

    if chat:
        rate = _smooth(_robust_z(chat["rate"]), 3)
        hype = _smooth(_robust_z(chat["hype"]), 3)
        chat_z = np.maximum(rate * 0.5 + hype, 0)
        total = total + weights.get("chat", 1.2) * chat_z
        parts["chat"] = chat_z
    else:
        parts["chat"] = np.zeros(seconds)

    return {"score": _smooth(total, 3), **parts}


def pick_peaks(
    series: dict[str, np.ndarray],
    moments_cfg: dict[str, Any],
) -> list[dict[str, Any]]:
    score = series["score"]
    n = len(score)
    if n == 0:
        return []

    sep = int(moments_cfg["min_sep_s"])
    threshold = float(moments_cfg["peak_z"])
    half = max(1, sep // 2)

    candidates: list[dict[str, Any]] = []
    for i in range(n):
        v = score[i]
        if v < threshold:
            continue
        lo, hi = max(0, i - half), min(n, i + half + 1)
        if v < score[lo:hi].max():
            continue  # nao e o pico da vizinhanca
        candidates.append({"peak_s": float(i), "peak_score": float(v)})

    candidates.sort(key=lambda c: c["peak_score"], reverse=True)

    chosen: list[dict[str, Any]] = []
    for cand in candidates:
        if any(abs(cand["peak_s"] - c["peak_s"]) < sep for c in chosen):
            continue
        chosen.append(cand)
        if len(chosen) >= int(moments_cfg["top_n"]):
            break

    start_pad = float(moments_cfg["pre_roll_s"])
    end_pad = float(moments_cfg["post_roll_s"])
    out: list[dict[str, Any]] = []
    for c in chosen:
        p = c["peak_s"]
        start = max(0.0, p - start_pad)
        end = min(float(n), p + end_pad)
        out.append(
            {
                "peak_s": p,
                "start_s": start,
                "end_s": end,
                "energy_score": round(c["peak_score"], 3),
                "signals": {
                    k: round(float(series[k][int(p)]), 3)
                    for k in ("loudness", "flux", "chat", "contrast")
                    if k in series
                },
            }
        )

    out.sort(key=lambda c: c["peak_s"])
    for idx, c in enumerate(out):
        c["id"] = f"cand{idx + 1:02d}"
    log(f"[moments] {len(out)} candidatos (de {len(candidates)} picos)")
    return out
