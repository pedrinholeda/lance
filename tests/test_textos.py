"""Textos do clipe na Montagem: fonte, posicao do gancho, estilo e cores da legenda."""

from __future__ import annotations

import os

import pytest

from lance.branding import build
from pipeline.config import DEFAULTS
from pipeline.fonts import BUNDLED, FONTS_DIR, ascii_path, ass_color, font_file
from pipeline.render import build_ass


def _style(ass: str, name: str) -> list[str]:
    line = next(ln for ln in ass.splitlines() if ln.startswith(f"Style: {name},"))
    return line.split(",")


def test_cores_do_painel_viram_cor_do_ass():
    assert ass_color("#33FF66", "x") == "&H0066FF33"
    assert ass_color("&H0066FF00", "x") == "&H0066FF00"  # template antigo continua valendo
    assert ass_color("nada", "&H00FFFFFF") == "&H00FFFFFF"


def test_gancho_embaixo_com_cor_e_legenda_em_caixa():
    cfg = {
        **DEFAULTS["render"],
        "font": "Anton",
        "hook_position": "bottom",
        "hook_margin_v": 260,
        "hook_color": "#FFFFFF",
        "karaoke_style": "caixa",
        "karaoke_color": "#FFEE00",
    }
    ass = build_ass(None, "OLHA ISSO", 10.0, cfg)
    hook = _style(ass, "Hook")
    assert hook[1] == "Anton" and hook[3] == "&H00FFFFFF"
    assert hook[18] == "2" and hook[21] == "260"  # alinhamento embaixo, distancia
    kar = _style(ass, "Karaoke")
    assert kar[3] == "&H0000EEFF" and kar[15] == "3"  # cor do texto e tarja (BorderStyle 3)


def test_padrao_nao_muda():
    ass = build_ass(None, "OLHA ISSO", 10.0, DEFAULTS["render"])
    hook = _style(ass, "Hook")
    assert hook[1] == "Arial Black" and hook[18] == "8" and hook[21] == "140"
    assert _style(ass, "Karaoke")[15] == "1"


def test_fontes_que_vem_com_o_lance_existem():
    for name in BUNDLED.values():
        assert (FONTS_DIR / name).exists()
    assert font_file("Anton") and font_file("Arial Black") is None


def test_chamada_e_arroba_com_tamanho_e_fonte():
    brand = {
        "cta": "segue",
        "handle": "@c",
        "cta_size": 60,
        "handle_size": 50,
        "font_family": "Anton",
    }
    _inputs, filt = build("v1", "vb", 1, brand)
    assert ":fontsize=60:" in filt and ":fontsize=50:" in filt
    assert "Anton-Regular" in filt or "ANTON-" in filt.upper()


@pytest.mark.skipif(os.name != "nt", reason="nome curto 8.3 so existe no Windows")
def test_caminho_com_acento_vira_nome_curto(tmp_path):
    pasta = tmp_path / "Usuário"
    pasta.mkdir()
    (pasta / "f.ttf").write_bytes(b"x")
    assert ascii_path(pasta / "f.ttf").isascii()
