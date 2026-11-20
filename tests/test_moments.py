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


def test_ruido_de_janela_calma_nao_vira_candidato():
    """Antes meio dB de ruido passava do peak_z: a escala vinha so do MAD da janela, que
    numa live calma e minusculo. O piso de escala do volume (1,5 dB) segura isso."""
    series = moments.score_series(_audio(_noisy(1)), None, {"loudness": 1.0, "flux": 0.7})
    assert moments.pick_peaks(series, CFG) == []


def test_sem_piso_o_ruido_calmo_ainda_dispara():
    # mostra que o piso e o que segura o teste acima
    series = moments.score_series(
        _audio(_noisy(1)), None, {"loudness": 1.0, "flux": 0.7}, loud_min_scale_db=0.0
    )
    assert moments.pick_peaks(series, CFG) != []


def _janela_animada(seed):
    # 20 min de live com variacao de verdade (fala, jogo): ~6 dB de desvio
    return np.full(60, -25.0) + np.random.default_rng(seed).normal(0, 6.0, 60)


def test_trecho_calmo_numa_live_animada_nao_vira_candidato():
    """A janela calma comparada so com ela mesma tem picos; comparada com os ultimos
    minutos da live, nao."""
    base = moments.Baseline(seconds=1200, min_seconds=180)
    for i in range(20):
        base.update(1000.0 + i * 60, _audio(_janela_animada(i)))
    # trecho calmo com uma subida leve (+5 dB por 3s): grande para a janela, pequena para
    # uma live que varia ~6 dB o tempo todo
    loud = np.full(60, -25.0) + np.random.default_rng(99).normal(0, 1.5, 60)
    loud[29:32] += 5.0
    calma = _audio(loud)
    w = {"loudness": 1.0, "flux": 0.7}
    assert moments.pick_peaks(moments.score_series(calma, None, w), CFG) != []
    refs = base.refs()
    assert moments.pick_peaks(moments.score_series(calma, None, w, refs=refs), CFG) == []


def test_pico_de_verdade_passa_com_a_referencia_longa():
    base = moments.Baseline(seconds=1200, min_seconds=180)
    for i in range(20):
        base.update(1000.0 + i * 60, _audio(_janela_animada(i)))
    loud = np.full(60, -25.0)
    loud[30] = 5.0  # grito: 30 dB acima da mediana da live
    series = moments.score_series(_audio(loud), None, {"loudness": 1.0}, refs=base.refs())
    assert abs(_strongest(moments.pick_peaks(series, CFG))["peak_s"] - 30) <= 1


def test_referencia_longa_so_vale_depois_do_minimo_e_nao_conta_sobreposicao_duas_vezes():
    base = moments.Baseline(seconds=300, min_seconds=180)
    base.update(0.0, _audio(np.zeros(60)))
    base.update(20.0, _audio(np.zeros(60)))  # janela seguinte, 40s sobrepostos
    assert len(base) == 80
    assert base.refs() is None
    for start in range(80, 1000, 60):
        base.update(float(start), _audio(np.zeros(60)))
    assert len(base) == 300  # so os ultimos 5 min
    assert base.refs() is not None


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
