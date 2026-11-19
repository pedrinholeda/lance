"""Config: defaults, merge com config.json e overrides LANCE_* por ambiente."""

from __future__ import annotations

import json

from pipeline.config import Config


def _load(tmp_path, data):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return Config.load(path)


def test_defaults_preenchem_o_que_falta(tmp_path):
    cfg = _load(tmp_path, {"moments": {"peak_z": 2.0}})
    assert cfg["moments"]["peak_z"] == 2.0
    # o resto da secao continua vindo dos defaults
    assert cfg["moments"]["min_sep_s"] == 45


def test_env_vence_o_arquivo_e_converte_o_tipo(tmp_path, monkeypatch):
    monkeypatch.setenv("LANCE_MOMENTS__PEAK_Z", "1.7")
    monkeypatch.setenv("LANCE_PUBLISH__AUTO", "sim")
    monkeypatch.setenv("LANCE_ASR__KEYTERMS", "GTA, Trevor ,Franklin")
    cfg = _load(tmp_path, {"moments": {"peak_z": 3.0}})
    assert cfg["moments"]["peak_z"] == 1.7
    assert cfg["publish"]["auto"] is True
    assert cfg["asr"]["keyterms"] == ["GTA", "Trevor", "Franklin"]


def test_prefixo_antigo_nao_tem_efeito(tmp_path, monkeypatch):
    monkeypatch.setenv("CORTAI_MOMENTS__PEAK_Z", "9")
    cfg = _load(tmp_path, {})
    assert cfg["moments"]["peak_z"] == 1.3
