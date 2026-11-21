"""Caixa da webcam apertada nas bordas de verdade: o topo do empilhado e so a camera."""

from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("cv2")

from lance.facecam import refine_box  # noqa: E402

W, H = 640, 360
CAM = (40, 60, 200, 130)  # x, y, w, h da camera de verdade
FACE = {"x": 120.0, "y": 90.0, "w": 40.0, "h": 50.0}


def _frames(n=5, strip=True, wall=False, seed=0):
    rng = np.random.default_rng(seed)
    out = []
    x, y, w, h = CAM
    for _ in range(n):
        # o jogo muda a cada frame
        img = rng.integers(0, 255, (H, W)).astype(np.uint8)
        # a camera: fundo liso, rosto e ombros quase parados
        img[y : y + h, x : x + w] = 90
        img[90:140, 120:160] = 200
        if wall:
            img[y : y + h, x + 124 : x + 126] = 30  # quina da parede atras dele, a 62% da cam
        if strip:
            img[y + h : y + h + 22, x : x + w] = 230  # alerta de sub colado embaixo da cam
        out.append(img)
    return out


def test_corta_a_faixa_de_overlay_embaixo_da_camera():
    x, y, w, h = CAM
    jev_box = {"x": float(x), "y": float(y), "w": float(w), "h": float(h + 24)}
    out = refine_box(_frames(), jev_box, FACE)
    assert abs((out["y"] + out["h"]) - (y + h)) <= 2
    assert out["w"] == pytest.approx(w, abs=2)


def test_quina_da_parede_no_meio_da_camera_nao_corta():
    x, y, w, h = CAM
    jev_box = {"x": float(x), "y": float(y), "w": float(w), "h": float(h)}
    out = refine_box(_frames(strip=False, wall=True), jev_box, FACE)
    assert out["x"] == pytest.approx(x, abs=2)
    assert out["w"] == pytest.approx(w, abs=3)


def test_sem_borda_clara_a_caixa_fica_como_veio():
    rng = np.random.default_rng(1)
    noisy = [rng.integers(0, 255, (H, W)).astype(np.uint8) for _ in range(5)]
    box = {"x": 40.0, "y": 60.0, "w": 200.0, "h": 130.0}
    assert refine_box(noisy, box, FACE) == box


def test_nunca_alarga_a_caixa():
    x, y, w, h = CAM
    small = {"x": float(x + 10), "y": float(y + 5), "w": float(w - 20), "h": float(h - 10)}
    out = refine_box(_frames(), small, FACE)
    assert out["x"] >= small["x"] and out["y"] >= small["y"]
    assert out["x"] + out["w"] <= small["x"] + small["w"] + 0.01
    assert out["y"] + out["h"] <= small["y"] + small["h"] + 0.01


OLD = {"x": 1632.0, "y": 605.0, "w": 269.0, "h": 216.0}


def _rect(x, y, w=200.0, h=200.0, box=None):
    out = {"x": x, "y": y, "w": w, "h": h}
    if box:
        out["box"] = box
    return out


def test_mesma_camera_fica_com_a_mesma_caixa():
    from lance.facecam import keep_box

    # o Jev voltou mais estreito (cortando a cam): fica a caixa que ja tinhamos
    narrow = {"x": 1632.0, "y": 583.0, "w": 230.0, "h": 227.0}
    out = keep_box(_rect(1660, 610, box=narrow), {"box": OLD})
    assert out["box"] == OLD


def test_so_o_rosto_no_mesmo_lugar_ganha_a_caixa_da_camera():
    from lance.facecam import keep_box

    # deteccao por rosto (sem caixa) no meio da camera: nao vira zoom no rosto
    out = keep_box(_rect(1700, 640, 80, 80), {"box": OLD})
    assert out["box"] == OLD


def test_camera_que_mudou_de_lugar_ganha_a_caixa_nova():
    from lance.facecam import keep_box

    moved = {"x": 40.0, "y": 60.0, "w": 300.0, "h": 200.0}
    out = keep_box(_rect(120, 100, box=moved), {"box": OLD})
    assert out["box"] == moved
    assert keep_box(_rect(120, 100), None) == _rect(120, 100)


def test_variacao_de_poucos_pixels_nao_muda_o_enquadramento():
    from lance.facecam import keep_box

    jitter = {"x": 1634.0, "y": 606.0, "w": 268.0, "h": 214.0}
    assert keep_box(_rect(1660, 610, box=jitter), {"box": OLD}, min_iou=0.85)["box"] == OLD
    bigger = {"x": 1613.0, "y": 594.0, "w": 300.0, "h": 260.0}
    assert keep_box(_rect(1660, 610, box=bigger), {"box": OLD}, min_iou=0.85)["box"] == bigger


def test_uniao_e_iou():
    from lance.facecam import _iou, _union

    a = {"x": 0.0, "y": 0.0, "w": 10.0, "h": 10.0}
    b = {"x": 5.0, "y": 0.0, "w": 10.0, "h": 10.0}
    assert _union(a, b) == {"x": 0.0, "y": 0.0, "w": 15.0, "h": 10.0}
    assert abs(_iou(a, b) - 50 / 150) < 1e-9
