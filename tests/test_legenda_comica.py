"""Fala ininteligivel vira legenda comica (arabe ou ???, alternando)."""

from __future__ import annotations

from pipeline import garbled
from pipeline.render import build_ass


def _t():
    return {
        "segments": [
            {
                "start": 0.0,
                "end": 2.0,
                "text": "olha isso aqui",
                "words": [{"word": "olha", "start": 0.0, "end": 0.5}],
            },
            {
                "start": 2.0,
                "end": 4.0,
                "text": "e e e mano",
                "words": [{"word": "e", "start": 2.0, "end": 2.3}],
            },
            {
                "start": 4.0,
                "end": 6.0,
                "text": "[inaudivel]",
                "words": [{"word": "[inaudivel]", "start": 4.0, "end": 6.0}],
            },
            {
                "start": 6.0,
                "end": 8.0,
                "text": "que porra e essa",
                "words": [{"word": "porra", "start": 6.2, "end": 6.6}],
            },
        ]
    }


def test_gagueira_e_inaudivel_sao_achados_localmente():
    assert garbled.local_spans(_t()) == [(2.0, 4.0), (4.0, 6.0)]


def test_trechos_do_juiz_validados():
    raw = [[1.0, 3.0], ["x", 2], [9.0, 30.0], [5.0, 5.1], [2, 4]]
    assert garbled.clean_spans(raw, 10.0) == [(1.0, 3.0), (9.0, 10.0), (2.0, 4.0)]


def test_frase_comica_alterna_e_cobre_o_trecho_inteiro():
    out = garbled.apply(_t(), [(2.0, 4.0), (4.0, 6.0)], seed=0)
    lines = [s["text"] for s in out["segments"]]
    assert lines[0] == "olha isso aqui" and lines[3] == "que porra e essa"
    assert lines[1] == garbled.POOL[0] and lines[2] == garbled.POOL[1]  # arabe, depois ???
    assert out["segments"][1]["words"] == [
        {"word": garbled.POOL[0], "start": 2.0, "end": 4.0, "comic": True}
    ]
    assert garbled.apply(_t(), [(2.0, 4.0)], seed=1)["segments"][1]["text"] == garbled.POOL[1]


def test_legenda_usa_fonte_com_arabe_e_nao_censura_a_piada():
    cfg = {"width": 1080, "height": 1920, "caption_censor": True}
    t = garbled.apply(_t(), [(2.0, 4.0)], seed=0)
    ass = build_ass(t, "", 8.0, cfg)
    assert "{\\fnArial}" + garbled.POOL[0] + "{\\fn}" in ass
    assert "p****" in ass  # o resto da legenda continua censurado
