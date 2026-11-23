"""Troca de camera no meio do clipe: onde trocar e como o filtro fica."""

from __future__ import annotations

import numpy as np

from pipeline import camswitch
from pipeline.render import _prefix_labels, _switch_chain

FACE = {"x": 980, "y": 20, "w": 280, "h": 280, "source_w": 1280, "source_h": 720}
CFG = {"width": 1080, "height": 1920, "fps": 30}


def _sig(n, **peaks):
    out = {k: np.zeros(n) for k in ("cam", "loud", "flux")}
    for key, spots in peaks.items():
        for t, v in spots:
            out[key][t] = v
    return out


def test_reacao_vai_para_a_webcam_e_lance_do_jogo_para_o_zoom():
    s = _sig(30, cam=[(10, 6.0), (11, 4.0)], loud=[(10, 2.0), (11, 1.5)], flux=[(20, 3.0)])
    out = camswitch.pick(s["cam"], s["loud"], s["flux"], 30.0)
    assert [k for *_x, k in out] == ["face", "zoom"]
    assert out[0][0] < 10 < out[0][1] and out[1][0] < 20 < out[1][1]


def test_longe_do_gancho_e_do_fim_e_sem_trocas_coladas():
    s = _sig(
        30,
        cam=[(2, 9.0), (12, 6.0), (14, 6.0), (28, 9.0)],
        loud=[(2, 3.0), (12, 2.0), (14, 2.0), (28, 3.0)],
    )
    out = camswitch.pick(s["cam"], s["loud"], s["flux"], 30.0, hook_s=3.0, tail_s=3.0)
    assert (
        len(out) == 1 and out[0][0] > 3.5
    )  # 2s (gancho) e 28s (fim) ficam de fora; 14 colado no 12


def test_sem_sinal_da_webcam_nao_troca():
    assert camswitch.pick(None, np.ones(10), np.ones(10), 10.0) == []


def test_corte_novo_move_ou_tira_as_trocas():
    sw = [(5.0, 7.0, "face"), (20.0, 22.0, "zoom")]
    assert camswitch.shift(sw, -2.0, 15.0) == [(3.0, 5.0, "face")]


def test_filtro_com_rotulos_separados_e_enable():
    base = "[0:v]split=2[a][b];[a]null[x];[b][x]overlay[v0]"
    out = _switch_chain(base, CFG, FACE, [(4.0, 6.0, "face"), (8.0, 9.5, "zoom")])
    assert "[b_a]" in out and "[face_v0]" in out and "[zoom_v0]" in out
    assert "enable='between(t,4.00,6.00)'" in out and out.endswith("[sw_zoom]null[v0]")
    assert "[0:v]" in _prefix_labels("[0:v]null[a]", "z_") and "[z_a]" in _prefix_labels(
        "[0:v]null[a]", "z_"
    )
    # sem trocas ou sem webcam, a cadeia fica como estava
    assert _switch_chain(base, CFG, None, [(1, 2, "face")]) == base


def test_clipe_emendado_leva_as_trocas_para_o_tempo_final():
    from pipeline.render import switches_on_pieces

    # teaser 19,2-21,7 na frente: o clipe inteiro anda 2,5s
    out = switches_on_pieces(
        [(4.0, 6.0, "face"), (19.0, 22.0, "zoom")], [(19.2, 21.7), (0.0, 30.0)], 30.0
    )
    assert (6.5, 8.5, "face") in out
    assert (0.0, 2.5, "zoom") in out  # o teaser repete o lance, e a troca vem junto
    assert (21.5, 24.5, "zoom") in out
    # silencio cortado entre 5 e 7: a troca 4-8 vira 4-5 e 5-6
    out = switches_on_pieces([(4.0, 8.0, "face")], [(0.0, 5.0), (7.0, 30.0)], 30.0)
    assert out == [(4.0, 5.0, "face"), (5.0, 6.0, "face")]


def test_emendado_com_troca_monta_um_filtro_so():
    from pipeline.render import _with_segments, switches_on_pieces

    base = "[0:v]scale=1080:1920[v0]"
    timed = switches_on_pieces([(4.0, 6.0, "face")], [(19.2, 21.7), (0.0, 30.0)], 30.0)
    filt = _with_segments(_switch_chain(base, CFG, FACE, timed), [(19.2, 21.7), (0.0, 30.0)])
    assert "[0:v]" in filt.split(";")[0] and filt.count("[0:v]") == 1
    assert "between(t,6.50,8.50)" in filt
