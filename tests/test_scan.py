"""Faixa analisada por ciclo: nenhum pico pode ficar sem avaliar quando o ciclo atrasa.

Antes, cada ciclo olhava so uma faixa fixa do fim da janela (o tamanho de um ciclo). Se
transcricao, LLM e render levassem mais que isso, o trecho entre um ciclo e outro nunca
era analisado, justamente nas lives mais movimentadas.
"""

from __future__ import annotations

import random

import pytest

from lance.worker import catchup_span, scan_range

WINDOW, CYCLE, CTX_PRE, CTX_POST, CAP, BUFFER = 60.0, 20.0, 12.0, 25.0, 180.0, 600.0


def old_range(secs):
    """O comportamento de antes, para comparar."""
    return max(0.0, secs - CTX_POST - CYCLE - 2), secs - CTX_POST


def run_cycle(now, until, use_new=True):
    """Um ciclo: devolve o intervalo coberto em tempo de parede e o novo 'until'."""
    span = catchup_span(WINDOW, until if use_new else None, now, CTX_PRE, CTX_POST, CAP, BUFFER)
    secs = span
    win_start = now - secs
    if use_new:
        lo, hi, _ = scan_range(secs, win_start, until, CTX_POST, CYCLE, CAP)
    else:
        lo, hi = old_range(secs)
    covered = (win_start + lo, win_start + hi)
    return covered, max(until or 0.0, win_start + hi)


def gaps(intervals):
    """Buracos entre intervalos consecutivos (em segundos)."""
    out = []
    for (_, a_end), (b_start, _) in zip(intervals, intervals[1:]):
        if b_start > a_end + 1e-6:
            out.append(b_start - a_end)
    return out


def test_primeiro_ciclo_usa_a_faixa_de_sempre():
    assert scan_range(72.0, 1000.0, None, CTX_POST, CYCLE, CAP) == (25.0, 47.0, 0.0)


def test_ciclo_atrasado_cobre_o_buraco():
    # ciclo anterior parou em 1047 (parede); este rodou 80s depois em vez de 20s
    until, now = 1047.0, 1152.0
    span = catchup_span(WINDOW, until, now, CTX_PRE, CTX_POST, CAP, BUFFER)
    assert span > WINDOW  # a janela cresceu para alcancar o buraco
    win_start = now - span
    lo, hi, skipped = scan_range(span, win_start, until, CTX_POST, CYCLE, CAP)
    assert skipped == 0
    assert win_start + lo <= until  # comeca onde o anterior parou (com sobreposicao)

    # o codigo antigo, com a janela fixa de 60s, comecaria bem depois: perderia ~60s
    old_lo, _ = old_range(WINDOW)
    assert (now - WINDOW) + old_lo - until > 50


def test_atraso_maior_que_o_teto_pula_o_mais_antigo():
    until, now = 1000.0, 1000.0 + 900  # 15 min parado
    span = catchup_span(WINDOW, until, now, CTX_PRE, CTX_POST, CAP, BUFFER)
    lo, hi, skipped = scan_range(span, now - span, until, CTX_POST, CYCLE, CAP)
    assert hi - lo == pytest.approx(CAP)
    assert skipped > 0


def test_janela_nunca_passa_do_buffer():
    assert catchup_span(WINDOW, 0.0, 10_000.0, CTX_PRE, CTX_POST, 5_000, 300.0) == 300.0


@pytest.mark.parametrize("seed", range(5))
def test_varios_ciclos_lentos_sem_buraco(seed):
    rng = random.Random(seed)
    now, until = 1000.0, None
    new_cov, old_cov = [], []
    old_now = now
    for _ in range(40):
        busy = rng.choice([0, 0, 5, 30, 70, 110])  # segundos de ASR+LLM+render
        cov, until = run_cycle(now, until)
        new_cov.append(cov)
        now += CYCLE + busy

        cov_old, _ = run_cycle(old_now, None, use_new=False)
        old_cov.append(cov_old)
        old_now += CYCLE + busy

    assert gaps(new_cov) == []
    assert sum(gaps(old_cov)) > 0  # o comportamento antigo deixava trechos de fora


def test_primeiro_ciclo_da_o_contexto_inteiro_antes_do_pico():
    # sem historico, o pico mais cedo que o ciclo avalia ainda tem context_pre_s antes dele
    from pipeline.config import DEFAULTS

    live, mom = DEFAULTS["live"], DEFAULTS["moments"]
    lo, hi, _ = scan_range(
        float(live["window_s"]), 1000.0, None, mom["context_post_s"], live["cycle_s"], CAP
    )
    assert lo >= mom["context_pre_s"]
    assert live["min_buffer_s"] >= live["window_s"]
