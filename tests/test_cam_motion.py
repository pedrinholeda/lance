"""Movimento na webcam separa reacao do streamer de som do jogo."""

from __future__ import annotations

import numpy as np

from pipeline.motion import motion_z


def test_streamer_se_mexendo_no_pico_da_z_alto():
    diffs = np.full(200, 2.0) + np.random.default_rng(0).normal(0, 0.3, 200)
    diffs[100:108] = 15.0  # se mexeu forte perto do pico (25s a 4 fps)
    assert motion_z(diffs, 4, 25.0) > 5


def test_camera_parada_no_pico_da_z_baixo():
    # fala do jogo alta, streamer parado: nada muda na cam
    diffs = np.full(200, 2.0) + np.random.default_rng(1).normal(0, 0.3, 200)
    diffs[20:28] = 15.0  # mexeu, mas longe do pico
    assert motion_z(diffs, 4, 25.0) < 3


def test_pouco_dado_nao_mede():
    assert motion_z(np.array([1.0, 2.0]), 4, 1.0) is None
