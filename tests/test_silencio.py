"""Pausa de silencio sai; som do jogo na pausa segura o corte."""

from __future__ import annotations

import numpy as np

from pipeline.silence import keep_segments, remap, remap_transcript

HOP = 0.05


def _words(*spans):
    return {
        "segments": [
            {
                "start": spans[0][1],
                "end": spans[-1][2],
                "text": "x",
                "words": [{"word": w, "start": s, "end": e} for w, s, e in spans],
            }
        ]
    }


def _rms(length, loud=0.3, quiet=None):
    r = np.full(int(length / HOP), loud)
    for a, b in quiet or []:
        r[int(a / HOP) : int(b / HOP)] = 0.01
    return r


def test_pausa_quieta_encurta_para_um_respiro():
    tr = _words(("olha", 0.0, 1.0), ("isso", 3.0, 4.0))
    segs = keep_segments(tr, _rms(5.0, quiet=[(1.0, 3.0)]), 5.0)
    assert segs == [(0.0, 1.125), (2.875, 5.0)]  # 2s de pausa viram 0,25s


def test_som_do_jogo_na_pausa_segura_o_corte():
    tr = _words(("olha", 0.0, 1.0), ("isso", 3.0, 4.0))
    rms = _rms(5.0)  # tiro/musica: a pausa nao e quieta
    assert keep_segments(tr, rms, 5.0) == [(0.0, 5.0)]


def test_muleta_no_meio_da_pausa_conta_como_pausa():
    tr = _words(("olha", 0.0, 1.0), ("é...", 1.9, 2.2), ("isso", 3.0, 4.0))
    segs = keep_segments(tr, _rms(5.0, quiet=[(1.0, 3.0)]), 5.0)
    assert len(segs) == 2


def test_pausa_curta_fica():
    tr = _words(("olha", 0.0, 1.0), ("isso", 1.5, 2.0))
    assert keep_segments(tr, _rms(3.0, quiet=[(1.0, 1.5)]), 3.0) == [(0.0, 3.0)]


def test_tempo_e_legenda_vao_para_o_video_emendado():
    segs = [(0.0, 1.125), (2.875, 5.0)]
    assert remap(0.5, segs) == 0.5
    assert remap(3.0, segs) == 1.25
    assert remap(2.0, segs) is None  # caiu no corte
    assert remap(3.0, segs, offset=2.5) == 3.75  # depois do teaser
    tr = remap_transcript(_words(("olha", 0.0, 1.0), ("é", 1.9, 2.2), ("isso", 3.0, 4.0)), segs)
    assert [w["word"] for w in tr["segments"][0]["words"]] == ["olha", "isso"]
    assert tr["segments"][0]["words"][1]["start"] == 1.25


def test_tiro_no_meio_da_pausa_fica_e_o_silencio_em_volta_sai():
    tr = _words(("olha", 0.0, 1.0), ("isso", 5.0, 6.0))
    rms = _rms(7.0, quiet=[(1.0, 2.8), (3.2, 5.0)])  # tiro entre 2.8 e 3.2
    segs = keep_segments(tr, rms, 7.0)
    assert len(segs) == 3
    kept = [(s, e) for s, e in segs]
    assert any(s <= 2.8 and e >= 3.2 for s, e in kept)  # o tiro continua no clipe
