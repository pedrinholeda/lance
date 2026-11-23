"""Painel na rede (iniciar/serve --host): nunca sobe sem senha fora do loopback."""

from __future__ import annotations

import json

from lance.auth import for_host
from lance.server import lan_ip
from pipeline.config import DEFAULTS, Config


def _cfg(tmp_path):
    data = json.loads(json.dumps(DEFAULTS))
    data["work_dir"] = str(tmp_path / "work")
    (tmp_path / "work").mkdir()
    return Config(data)


def test_na_rede_sem_senha_gera_uma(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("PANEL_PASSWORD", raising=False)
    auth = for_host(_cfg(tmp_path), "0.0.0.0")
    assert auth is not None and auth.enabled
    assert "SENHA:" in capsys.readouterr().out


def test_local_continua_sem_senha(tmp_path, monkeypatch):
    monkeypatch.delenv("PANEL_PASSWORD", raising=False)
    auth = for_host(_cfg(tmp_path), "127.0.0.1")
    assert auth is not None and not auth.enabled


def test_senha_ja_definida_nao_e_trocada(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("PANEL_PASSWORD", raising=False)
    cfg = _cfg(tmp_path)
    for_host(cfg, "127.0.0.1").set_password("minha-senha-123")
    auth = for_host(cfg, "0.0.0.0")
    assert auth.login("1.2.3.4", "minha-senha-123")[0]
    assert "SENHA:" not in capsys.readouterr().out


def test_panel_password_curta_recusa(tmp_path, monkeypatch):
    monkeypatch.setenv("PANEL_PASSWORD", "curta")
    assert for_host(_cfg(tmp_path), "0.0.0.0") is None


def test_ip_da_rede_e_um_ipv4():
    parts = lan_ip().split(".")
    assert len(parts) == 4 and all(p.isdigit() for p in parts)
