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
