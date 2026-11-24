"""Montagem do video: geometria do empilhado, escolha do layout e legenda na divisao.

O filtro em si roda no ffmpeg pelo selftest do CI; aqui fica o que e conta e decisao.
"""

from __future__ import annotations

import pytest

from pipeline.config import DEFAULTS
from pipeline.render import (
    _brand_placement,
    _caption_at_seam,
    _video_chain,
    cam_box,
    resolve_layout,
    stack_geometry,
)

CFG = dict(DEFAULTS["render"])
FACE = {"x": 980, "y": 20, "w": 280, "h": 280, "source_w": 1280, "source_h": 720}


def test_faixas_do_empilhado_somam_a_altura_do_video():
    top, border, bottom = stack_geometry(CFG)
    assert (top, border) == (768, 6)  # 40% de 1920, faixa de 6px
    assert top + border + bottom == CFG["height"]
    assert top % 2 == 0 and bottom % 2 == 0  # libx264 com yuv420p pede dimensao par


@pytest.mark.parametrize("split", [0.1, 0.9])
def test_divisao_fora_da_faixa_e_limitada(split):
    top, _, _ = stack_geometry({**CFG, "stack_split": split})
    assert int(CFG["height"] * 0.25) - 1 <= top <= int(CFG["height"] * 0.6)


def test_filtro_do_empilhado_monta_as_duas_faixas():
    chain = _video_chain(CFG, "stack", FACE)
    top, border, bottom = stack_geometry(CFG)
    assert f"crop=1080:{top}" in chain  # webcam preenchendo o topo
    assert f"crop=1080:{bottom}" in chain  # jogo preenchendo embaixo
    assert f"pad=1080:{top + border}" in chain  # faixa entre as duas
    assert "vstack=inputs=2" in chain
    assert chain.endswith("[v0]")


@pytest.mark.parametrize(
    ("chosen", "face", "cam_layout", "expected"),
    [
        ("pip", FACE, "stack", "stack"),  # jogo + reacao -> empilhado (padrao)
        ("pip", FACE, "pip", "pip"),  # template pediu janela no canto
        ("face", FACE, "stack", "face"),  # a reacao e o conteudo
        ("game", FACE, "stack", "game"),
        ("pip", None, "stack", "game"),  # sem facecam confirmada, sempre game
        ("qualquer", FACE, "stack", "game"),
    ],
)
def test_layout_final(chosen, face, cam_layout, expected):
    assert resolve_layout(chosen, face, {**CFG, "cam_layout": cam_layout}) == expected


def test_legenda_fica_centrada_na_divisao():
    out = _caption_at_seam(CFG)
    top, border, _ = stack_geometry(CFG)
    seam_from_bottom = CFG["height"] - (top + border / 2)
    # a margem de baixo do ASS deixa o meio da linha na divisao
    assert abs(out["karaoke_margin_v"] + CFG["karaoke_size"] * 0.55 - seam_from_bottom) < 1
    # desligado, a legenda fica onde estava; so a emenda vai para o gancho destaque
    assert _caption_at_seam({**CFG, "stack_caption_at_seam": False}) == {
        **CFG,
        "stack_caption_at_seam": False,
        "hook_seam_y": top + border,
    }


BOX_FACE = {**FACE, "box": {"x": 880.4, "y": 10.0, "w": 384.0, "h": 216.0}}


def test_empilhado_usa_a_caixa_inteira_da_webcam():
    # cam 16:9 detectada: o recorte e a caixa toda, nao o quadrado do rosto com zoom
    assert cam_box(BOX_FACE) == (880, 10, 384, 216)
    assert "crop=384:216:880:10" in _video_chain(CFG, "stack", BOX_FACE)


def test_caixa_que_passa_do_frame_e_cortada_e_fica_par():
    face = {**FACE, "box": {"x": 1000, "y": 600, "w": 400, "h": 200}}
    x, y, w, h = cam_box(face)
    assert x + w <= 1280 and y + h <= 720
    assert w % 2 == 0 and h % 2 == 0


def test_sem_caixa_usa_o_quadrado_do_rosto():
    x, y, w, h = cam_box(FACE)
    assert w == h


def test_marca_no_empilhado_vai_para_o_topo_depois_do_gancho():
    # gancho classico, no alto: a marca espera ele sair (o destaque fica no jogo e nao espera)
    classico = {**CFG, "hook_style": "classico"}
    assert _brand_placement(classico, "stack", FACE, "gancho", 30.0) == ("top", 3.2)
    assert _brand_placement(CFG, "stack", FACE, "", 30.0) == ("top", 0.0)
    assert _brand_placement(CFG, "game", FACE, "gancho", 30.0) == ("bottom", 0.0)
    off = {**CFG, "stack_brand_top": False}
    assert _brand_placement(off, "stack", FACE, "gancho", 30.0) == ("bottom", 0.0)
