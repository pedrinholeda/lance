"""Posicao do @ e da chamada: no empilhado sobem para o alto, longe da legenda do jogo."""

from __future__ import annotations

from lance import branding
from lance.jev import box_full, box_to_pixels

BRAND = {"handle": "@canal", "cta": "segue pra mais"}


def test_rodape_e_o_padrao():
    assert branding.text_positions(BRAND) == ("h-210", "h-150")


def test_topo_empilha_o_handle_e_a_chamada():
    assert branding.text_positions(BRAND, "top") == ("56", "130")
    assert branding.text_positions({"cta": "x"}, "top") == (None, "56")


def test_show_after_liga_o_enable(monkeypatch):
    monkeypatch.setattr(branding, "_font", lambda _b: "C:/fonte.ttf")
    _, filt = branding.build("v1", "vout", 1, BRAND, placement="top", show_after=6.2)
    assert filt.count("enable='gte(t,6.20)'") == 2
    _, filt = branding.build("v1", "vout", 1, BRAND)
    assert "enable" not in filt


def test_caixa_da_cam_mantem_a_proporcao_e_o_quadrado_fica_no_meio():
    box = {"left": 0.7, "right": 1.0, "top": 0.0, "bottom": 0.3}
    full = box_full(box, 1280, 720)
    assert (full["w"], full["h"]) == (384.0, 216.0)
    sq = box_to_pixels(box, 1280, 720)
    assert sq["w"] == sq["h"] == 216.0
    assert sq["x"] == full["x"] + (384 - 216) / 2  # centralizado, nao preso a esquerda


def test_arroba_como_marca_dagua():
    brand = {
        **BRAND,
        "handle": "@canal",
        "handle_style": "marca",
        "watermark_position": "canto",
        "watermark_opacity": 0.3,
    }
    _inputs, filt = branding.build("v1", "vout", 1, brand, placement="bottom", show_after=6.2)
    assert "fontcolor=white@0.30" in filt and "x=w-text_w-40" in filt
    # translucido o clipe todo: sem tarja e sem esperar o gancho
    wm = next(part for part in filt.split(";") if "@canal" in part)
    assert "box=1" not in wm and "enable" not in wm
