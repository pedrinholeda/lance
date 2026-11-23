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


def test_nome_do_canal_embaixo_da_imagem_e_sem_o_arroba(tmp_path):
    import struct
    import zlib

    # PNG minimo 200x100 so para o cabecalho ter o tamanho
    def chunk(kind, data):
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    png = tmp_path / "logo.png"
    png.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 200, 100, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"\x00" * (200 * 4 + 1) * 100))
        + chunk(b"IEND", b"")
    )
    marca = {
        "logo": str(png),
        "logo_width": 140,
        "logo_position": "tr",
        "logo_opacity": 0.6,
        "handle": "@zeroufoinada",
        "end_name": "Zerou Foi Nada",
        "handle_style": "logo",
        "end_card": False,
    }
    chain = _filtro(marca)
    assert "colorchannelmixer=aa=0.60" in chain
    assert "text='Zerou Foi Nada'" in chain and "y=40+78" in chain  # 140x70 + 8 de folga
    assert "@zeroufoinada" not in chain
    # no estilo faixa, segue como era: @ na faixa e imagem sem nome
    faixa = _filtro({**marca, "handle_style": "faixa"})
    assert "Zerou Foi Nada" not in faixa and "zeroufoinada" in faixa


def test_foto_e_nome_centralizados_embaixo_com_fonte_propria(tmp_path):
    import struct
    import zlib

    def chunk(kind, data):
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    png = tmp_path / "logo.png"
    png.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 100, 100, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"\x00" * (100 * 4 + 1) * 100))
        + chunk(b"IEND", b"")
    )
    chain = _filtro(
        {
            "logo": str(png),
            "logo_width": 140,
            "logo_position": "bc",
            "end_name": "Zerou Foi Nada",
            "handle_style": "logo",
            "logo_label_font": "Bebas Neue",
            "end_card": False,
        }
    )
    assert "overlay=(W-w)/2:" in chain  # imagem no centro
    from pipeline.fonts import font_file

    arquivo = font_file("Bebas Neue").replace("\\", "/").split("/")[-1]
    assert "(w-text_w)/2" in chain and arquivo in chain  # nome no centro, fonte dele


def test_tela_final_centrada_sem_arroba_e_com_fonte_propria():
    from pipeline.fonts import font_file

    marca = {
        "end_name": "Zerou Foi Nada",
        "handle": "@zeroufoinada",
        "end_card_text": "SEGUE NÓIS AÍ PFVZINHO",
        "end_card_font": "Bebas Neue",
        "end_card_size": 96,
        "end_card_handle": False,
        "logo_label_font": "Bangers",
    }
    _inputs, chain = build("v0", "vout", 1, marca, "bottom", end_card_at=20.0)
    fim = [f for f in chain.split(";") if "gte(t,20.00)" in f]
    assert fim and not any("zeroufoinada" in f for f in fim)  # o @ nao aparece no fim
    bebas = font_file("Bebas Neue").replace("\\", "/").split("/")[-1]
    bangers = font_file("Bangers").replace("\\", "/").split("/")[-1]
    frase = next(f for f in chain.split(";") if "PFVZINHO" in f)
    nome = next(f for f in chain.split(";") if "Zerou Foi Nada" in f)
    assert bebas in frase and "fontsize=96" in frase
    assert bangers in nome  # o nome na mesma fonte da marca
    # nome e frase no mesmo bloco centrado: (h/2) menos metade da altura do bloco
    assert "y=(h/2)-91+0" in nome and "y=(h/2)-91+86" in frase


def test_imagem_do_canto_some_na_tela_final(tmp_path):
    png = tmp_path / "logo.png"
    png.write_bytes(b"x")
    marca = {"logo": str(png), "logo_width": 120, "end_card_text": "FIM", "end_name": "Canal"}
    _inputs, chain = build("v0", "vout", 1, marca, "bottom", end_card_at=20.0)
    assert "overlay=" in chain and "enable='lt(t,20.00)'" in chain
