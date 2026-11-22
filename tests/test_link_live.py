"""Cadastrar live com o que a pessoa cola: link sem https, nome do canal ou @nome."""

from __future__ import annotations

import pytest

from lance.streams import add, normalize_url


@pytest.mark.parametrize(
    "raw, url",
    [
        ("https://www.twitch.tv/cellbit", "https://www.twitch.tv/cellbit"),
        ("twitch.tv/cellbit", "https://twitch.tv/cellbit"),
        ("  www.kick.com/mrcurrys6 ", "https://www.kick.com/mrcurrys6"),
        ("Cellbit", "https://www.twitch.tv/cellbit"),
        ("@cellbit", "https://www.twitch.tv/cellbit"),
    ],
)
def test_vira_link(raw, url):
    assert normalize_url(raw) == url


def test_mesmo_canal_em_formatos_diferentes_e_a_mesma_live(db):
    a, ida = add(db, "twitch.tv/Cellbit")
    b, idb = add(db, "cellbit")
    assert a == b == "cellbit" and ida == idb


def test_texto_que_nao_e_link_explica(db):
    with pytest.raises(ValueError, match="cole o link"):
        add(db, "isso nao e um link")
