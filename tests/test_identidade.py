"""Identidade da conta na tela final: foto, nome e @."""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from lance import accounts
from lance.branding import build
from pipeline import cvio


def _png(w=300, h=200):
    ok, buf = cv2.imencode(".png", np.full((h, w, 3), 127, np.uint8))
    return buf.tobytes()


def test_arroba_limpo():
    assert accounts.clean_handle("Canal Legal!") == "@CanalLegal"
    assert accounts.clean_handle("@cortes.dois") == "@cortes.dois"
    assert accounts.clean_handle("") == ""


def test_foto_vira_png_quadrado(tmp_path):
    out = accounts.save_avatar(tmp_path, "principal", _png())
    img = cvio.imread(out)  # cv2.imread nao abre caminho com acento no Windows
    assert out.name == "principal.png" and img.shape[:2] == (512, 512)


def test_foto_que_nao_e_imagem_ou_grande_demais(tmp_path):
    with pytest.raises(ValueError, match="nao e uma imagem"):
        accounts.save_avatar(tmp_path, "principal", b"<script>oi</script>")
    with pytest.raises(ValueError, match="grande demais"):
        accounts.save_avatar(tmp_path, "principal", b"x" * (accounts.MAX_AVATAR_BYTES + 1))
    with pytest.raises(ValueError):
        accounts.save_avatar(tmp_path, "../fora", _png())


def test_identidade_da_conta(tmp_path):
    cfg = {
        "work_dir": str(tmp_path),
        "accounts": {"cortes": {"name": "Cortes", "handle": "@cortes"}},
    }
    assert accounts.identity(cfg, "cortes") == {"handle": "@cortes", "end_name": "Cortes"}
    accounts.save_avatar(tmp_path, "cortes", _png())
    assert accounts.identity(cfg, "cortes")["end_avatar"].endswith("cortes.png")
    assert accounts.identity(cfg, None) == {}  # principal sem nada: vale o template


def test_tela_final_com_foto_e_nome(tmp_path):
    pic = accounts.save_avatar(tmp_path, "cortes", _png())
    brand = {
        "cta": "segue",
        "end_card": True,
        "end_name": "Cortes",
        "end_avatar": str(pic),
        "handle": "@c",
    }
    inputs, filt = build("v1", "vb", 1, brand, end_card_at=5.0)
    assert ["-loop", "1", "-i", str(pic)] in inputs
    assert "[1:v]split" in filt and "overlay=(W-w)/2" in filt and "Cortes" in filt
    # sem tela final, a foto nao entra
    inputs, filt = build("v1", "vb", 1, brand, end_card_at=0.0)
    assert inputs == [] and "split" not in filt
