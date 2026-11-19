"""Arquivo de config: um caminho para todos, escrita atomica, JSON quebrado nao passa calado."""

from __future__ import annotations

import json

import pytest

import pipeline.config as config_mod
from pipeline.config import Config, config_path, save_config


def test_caminho_padrao_e_o_da_raiz(monkeypatch):
    monkeypatch.delenv("LANCE_CONFIG", raising=False)
    assert config_path() == config_mod.ROOT / "config.json"


def test_lance_config_muda_o_caminho(tmp_path, monkeypatch):
    monkeypatch.setenv("LANCE_CONFIG", str(tmp_path / "pasta" / "config.json"))
    assert config_path() == tmp_path / "pasta" / "config.json"


def test_save_config_grava_inteiro_e_guarda_o_anterior(tmp_path):
    path = tmp_path / "config.json"
    save_config({"versao": 1}, path)
    save_config({"versao": 2}, path)
    assert json.loads(path.read_text(encoding="utf-8")) == {"versao": 2}
    assert json.loads((tmp_path / "config.json.bak").read_text(encoding="utf-8")) == {"versao": 1}
    assert not (tmp_path / "config.json.tmp").exists()


def test_json_quebrado_da_erro_em_vez_de_cair_nos_padroes(tmp_path):
    path = tmp_path / "config.json"
    path.write_text('{"moments": {"peak_z": 2.0', encoding="utf-8")  # cortado no meio
    with pytest.raises(ValueError, match="config invalida"):
        Config.load(path)


def test_pasta_vazia_recebe_o_config_do_projeto(tmp_path, monkeypatch):
    projeto = tmp_path / "projeto"
    projeto.mkdir()
    (projeto / "config.json").write_text('{"moments": {"peak_z": 1.9}}', encoding="utf-8")
    monkeypatch.setattr(config_mod, "ROOT", projeto)
    destino = tmp_path / "montado" / "config.json"
    cfg = Config.load(destino)
    assert destino.exists()
    assert cfg["moments"]["peak_z"] == 1.9


def test_variaveis_do_processo_nao_viram_chave_de_config(tmp_path, monkeypatch):
    monkeypatch.setenv("LANCE_CONFIG", str(tmp_path / "config.json"))
    monkeypatch.setenv("LANCE_PANEL_HOSTS", "painel.exemplo.com")
    cfg = Config.load()
    assert "config" not in cfg.data
    assert "panel_hosts" not in cfg.data
