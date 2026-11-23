"""Palavrao na legenda queimada vira p***; o resto do texto nao muda."""

from __future__ import annotations

import pytest

from pipeline.censor import censor, is_bad


@pytest.mark.parametrize(
    ("raw", "out"),
    [
        ("Caralho, que isso!", "C******, que isso!"),
        ("essas putas brigam bem", "essas p**** brigam bem"),
        ("what the fuck bro", "what the f*** bro"),
        ("CARALHOOOO", "C*********"),
        ("qué mierda, cabrón", "qué m*****, c*****"),
    ],
)
def test_palavrao_vira_primeira_letra_e_asteriscos(raw, out):
    assert censor(raw) == out


@pytest.mark.parametrize(
    "word",
    ["cuidado", "porque", "computador", "picanha", "assistir", "passado", "rola", "pica", "Escudo"],
)
def test_palavra_comum_nao_e_censurada(word):
    assert not is_bad(word)
    assert censor(word) == word


def test_legenda_sai_censurada_e_pode_desligar():
    from pipeline.config import DEFAULTS
    from pipeline.render import build_ass

    words = [
        {"word": "que", "start": 1.0, "end": 1.2},
        {"word": "porra", "start": 1.3, "end": 1.7},
    ]
    transcript = {"segments": [{"start": 1.0, "end": 1.7, "text": "que porra", "words": words}]}
    cfg = dict(DEFAULTS["render"])
    on = build_ass(transcript, "", 5.0, cfg)
    assert "p****" in on and "porra" not in on
    off = build_ass(transcript, "", 5.0, {**cfg, "caption_censor": False})
    assert "porra" in off


def test_trechos_do_palavrao_na_fala_juntam_os_colados():
    from pipeline.censor import bad_spans

    t = {
        "segments": [
            {
                "words": [
                    {"word": "que", "start": 1.0, "end": 1.2},
                    {"word": "porra,", "start": 1.2, "end": 1.5},
                    {"word": "caralho!", "start": 1.52, "end": 1.9},
                    {"word": "mano", "start": 2.0, "end": 2.2},
                    {"word": "merda", "start": 5.0, "end": 5.3},
                ]
            }
        ]
    }
    spans = bad_spans(t)
    assert len(spans) == 2
    assert spans[0][0] < 1.2 and spans[0][1] > 1.9  # porra + caralho viram um bipe so
    assert spans[1][0] < 5.0 < 5.3 < spans[1][1]


def test_filtro_de_audio_bipe_mudo_e_desligado():
    from pipeline.censor import audio_filter

    spans = [(1.0, 1.5)]
    assert "aeval" in audio_filter(spans, "bipe") and "between(t,1.000,1.500)" in audio_filter(
        spans, "bipe"
    )
    assert audio_filter(spans, "mudo").startswith("volume=volume=0")
    assert audio_filter(spans, "off") == "" and audio_filter([], "bipe") == ""


def test_audio_do_clipe_leva_o_bipe():
    from pipeline.render import _audio_fade

    t = {"segments": [{"words": [{"word": "porra", "start": 2.0, "end": 2.3}]}]}
    assert _audio_fade({"audio_censor": "bipe"}, 10.0, None, t).startswith("aformat=")
    assert "aeval" not in _audio_fade({"audio_censor": "off"}, 10.0, None, t)


def test_bipe_vem_desligado():
    from pipeline.config import DEFAULTS
    from pipeline.render import _audio_fade

    t = {"segments": [{"words": [{"word": "porra", "start": 2.0, "end": 2.3}]}]}
    assert DEFAULTS["render"]["audio_censor"] == "off"
    assert "aeval" not in _audio_fade({}, 10.0, None, t)  # sem escolher, o audio fica como foi
