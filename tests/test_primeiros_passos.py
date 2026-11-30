"""Primeiros passos: o que falta, sem nunca devolver chave."""

from __future__ import annotations

import json

from lance.setup_status import status
from pipeline.config import DEFAULTS, Config


def _cfg(tmp_path, **pricing):
    data = json.loads(json.dumps(DEFAULTS))
    data["work_dir"] = str(tmp_path / "work")
    data["out_dir"] = str(tmp_path / "out")
    data["pricing"].update(pricing)
    return Config(data)


def test_falta_live_e_orcamento(tmp_path, db, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-segredo-de-teste")
    out = status(_cfg(tmp_path), db)
    steps = {s["id"]: s for s in out["steps"]}
    assert steps["llm"]["done"] is True
    assert steps["live"]["done"] is False and steps["budget"]["done"] is False
    assert out["ready"] is False
    # chave nunca aparece na resposta
    assert "segredo" not in json.dumps(out)


def test_com_live_e_orcamento_conta_os_passos(tmp_path, db, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "x")
    db.add_stream("canal", "https://www.twitch.tv/canal", "twitch")
    out = status(_cfg(tmp_path, daily_budget_usd=2.0), db)
    steps = {s["id"]: s for s in out["steps"]}
    assert steps["live"]["done"] and steps["budget"]["done"]
    # opcionais nao contam no total
    assert out["total"] == sum(1 for s in out["steps"] if not s.get("optional"))


def test_sem_chave_de_ia_avisa(tmp_path, db, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    out = status(_cfg(tmp_path), db)
    assert {s["id"]: s for s in out["steps"]}["llm"]["done"] is False


def test_orcamento_e_opcional_e_aponta_para_as_telas_de_hoje(tmp_path, db, monkeypatch):
    """Sem orcamento o lance corta igual (0 = sem limite); o Inicio dizia "Falta 1 passo"."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "x")
    out = status(_cfg(tmp_path), db)
    steps = {s["id"]: s for s in out["steps"]}
    assert steps["budget"].get("optional") is True
    hows = " ".join(s["how"] for s in out["steps"])
    assert "Configurações" not in hows and "tela Publicação" not in hows
