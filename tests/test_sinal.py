"""Sinal de cada live para o medidor do painel."""

from __future__ import annotations

import os

from lance import signal


def test_janelas_se_juntam_por_segundo_e_ficam_so_os_ultimos(tmp_path, monkeypatch):
    monkeypatch.setattr(signal, "KEEP_S", 10)
    signal.update(tmp_path, 1000.0, [0.1, 0.2, 0.3, 0.4, 0.5], 1.3)
    signal.update(tmp_path, 1003.0, [2.0, 2.5, 3.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7], 1.3)
    out = signal.read(tmp_path, 12)
    assert out["gate"] == 1.3 and out["end"] == 1012
    # a janela nova sobrescreve o que repetia; o que passou de 10s saiu (vira None)
    assert out["values"][-10:-7] == [2.0, 2.5, 3.0]
    assert out["values"][0] is None


def test_buraco_vira_none_e_sem_arquivo_e_none(tmp_path):
    signal.update(tmp_path, 1000.0, [1.0], 1.3)
    signal.update(tmp_path, 1003.0, [2.0], 1.3)
    assert signal.read(tmp_path, 4)["values"] == [1.0, None, None, 2.0]
    assert signal.read(tmp_path / "nada") is None


def test_marca_muda_quando_um_sinal_muda(tmp_path):
    (tmp_path / "canal").mkdir()
    before = signal.mark(tmp_path)
    signal.update(tmp_path / "canal", 1000.0, [1.0], 1.3)
    f = tmp_path / "canal" / signal.FILE
    os.utime(f, (2_000_000_000, 2_000_000_000))
    assert signal.mark(tmp_path) != before
