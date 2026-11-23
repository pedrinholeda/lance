"""Credito do streamer no clipe: o texto sai do link da live e so aparece se ligado."""

from __future__ import annotations

import pytest

from lance.branding import build, credit_text


@pytest.mark.parametrize(
    ("url", "texto"),
    [
        ("https://www.twitch.tv/Cellbit", "twitch.tv/cellbit"),
        ("twitch.tv/tioorochitwitch?referrer=raid", "twitch.tv/tioorochitwitch"),
        ("https://kick.com/facada/videos", "kick.com/facada"),
        ("https://www.youtube.com/@zeroufoinada/live", "youtube.com/@zeroufoinada"),
        ("https://youtube.com/channel/UC123", "youtube.com/channel/UC123"),
        ("https://www.youtube.com/watch?v=abc", ""),
        ("", ""),
        (None, ""),
    ],
)
def test_texto_do_credito(url, texto):
    assert credit_text(url) == texto


def _filtro(branding):
    _inputs, chain = build("v0", "vout", 1, branding, "bottom")
    return chain


def test_credito_entra_embaixo_no_centro_so_quando_ligado():
    base = {"credit_text": "twitch.tv/cellbit", "end_card": False}
    ligado = _filtro({**base, "credit": True})
    assert "text='twitch.tv/cellbit'" in ligado and "x=(w-text_w)/2" in ligado
    assert "twitch.tv/cellbit" not in _filtro({**base, "credit": False})
