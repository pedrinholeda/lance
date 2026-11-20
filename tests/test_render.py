"""Montagem do video: geometria do empilhado, escolha do layout e legenda na divisao.

O filtro em si roda no ffmpeg pelo selftest do CI; aqui fica o que e conta e decisao.
"""

from __future__ import annotations

import pytest

from pipeline.config import DEFAULTS
from pipeline.render import _caption_at_seam, _video_chain, resolve_layout, stack_geometry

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
    assert _caption_at_seam({**CFG, "stack_caption_at_seam": False}) == {
        **CFG,
        "stack_caption_at_seam": False,
    }
