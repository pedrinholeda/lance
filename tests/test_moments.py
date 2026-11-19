"""Gate barato: fusão dos sinais e escolha dos picos."""

from __future__ import annotations

import numpy as np

from pipeline import moments

CFG = {"min_sep_s": 10, "peak_z": 1.3, "top_n": 10, "pre_roll_s": 5, "post_roll_s": 5}


def _audio(loud):
    loud = np.asarray(loud, dtype=np.float64)
    return {"seconds": len(loud), "loud_db": loud, "flux": np.zeros(len(loud))}


def _noisy(seed):
    return np.full(60, -30.0) + np.random.default_rng(seed).normal(0, 0.5, 60)


def _strongest(peaks):
    return max(peaks, key=lambda p: p["energy_score"])


def test_pico_isolado_e_o_candidato_mais_forte():
    loud = _noisy(0)
    loud[30] = -5.0
    series = moments.score_series(_audio(loud), None, {"loudness": 1.0, "flux": 0.7})
    top = _strongest(moments.pick_peaks(series, CFG))
    assert abs(top["peak_s"] - 30.0) <= 1  # a suavizacao pode mover 1s
    assert top["end_s"] - top["start_s"] == 10.0


def test_candidatos_respeitam_a_separacao_minima():
    loud = _noisy(1)
    loud[20], loud[24] = -5.0, -8.0
    series = moments.score_series(_audio(loud), None, {"loudness": 1.0, "flux": 0.7})
    times = sorted(p["peak_s"] for p in moments.pick_peaks(series, CFG))
    assert all(b - a >= CFG["min_sep_s"] for a, b in zip(times, times[1:]))


def test_ruido_de_janela_calma_vira_candidato():
    """Limite conhecido (ROADMAP, fase 2): a referência é só a própria janela de ~60s,
    então ruído comum passa do peak_z numa live calma. Quando a média longa entrar,
    este teste deve ser invertido."""
    series = moments.score_series(_audio(_noisy(1)), None, {"loudness": 1.0, "flux": 0.7})
    assert moments.pick_peaks(series, CFG) != []


def test_silencio_constante_nao_gera_candidato():
    series = moments.score_series(_audio(np.full(60, -40.0)), None, {"loudness": 1.0})
    assert moments.pick_peaks(series, CFG) == []


def test_chat_entra_no_score():
    seconds = 60
    audio = _audio(np.full(seconds, -30.0))
    rate = np.ones(seconds)
    rate[40] = 30
    chat = {"rate": rate, "hype": np.zeros(seconds)}
    series = moments.score_series(audio, chat, {"loudness": 1.0, "flux": 0.7, "chat": 1.3})
    assert int(np.argmax(series["chat"])) in (39, 40, 41)
