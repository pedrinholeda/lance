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
