"""Silencio -> explosao como sinal de audio (moments.contrast_series)."""

from __future__ import annotations

import numpy as np

from pipeline.moments import contrast_series, score_series


def test_grito_depois_de_silencio_pontua():
    z = np.array([-1.0] * 12 + [4.0, 4.0] + [0.0] * 6)
    c = contrast_series(z)
    assert c[12] > 2.5  # 4 - 0 - 1
    assert c[:12].max() == 0


def test_mesmo_volume_no_meio_da_falacao_nao_pontua():
    z = np.array([2.0] * 12 + [4.0, 4.0] + [2.0] * 6)
    assert contrast_series(z).max() == 0


def test_explosao_conta_no_score_e_vai_nos_sinais():
    loud = np.array([-30.0] * 30 + [-6.0, -6.0] + [-30.0] * 10)
    talk = np.array([-12.0] * 30 + [-6.0, -6.0] + [-12.0] * 10)
    flux = np.ones(42)
    refs = {"loud": (-18.0, 4.0), "flux": (1.0, 0.5)}
    w = {"loudness": 1.0, "flux": 0.7, "chat": 1.3, "contrast": 0.4}
    a = score_series({"seconds": 42, "loud_db": loud, "flux": flux}, None, w, refs=refs)
    b = score_series({"seconds": 42, "loud_db": talk, "flux": flux}, None, w, refs=refs)
    assert a["contrast"][30] > 0 and b["contrast"][30] == 0
    # o peso do contraste soma no score do pico
    sem = score_series(
        {"seconds": 42, "loud_db": loud, "flux": flux}, None, {**w, "contrast": 0.0}, refs=refs
    )
    assert a["score"][30] > sem["score"][30]
