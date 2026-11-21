"""Travas de gasto: orcamento do dia e candidatos por hora."""

from __future__ import annotations

import time

from lance.budget import blocked


def _cfg(budget=0, per_hour=0):
    return {"pricing": {"daily_budget_usd": budget, "max_candidates_per_hour": per_hour}}


def test_travas_desligadas_nao_seguram(db):
    db.add_usage("canal", "asr", 50.0)
    assert blocked(_cfg(), db) is None


def test_orcamento_do_dia_segura_a_triagem(db):
    db.add_usage("canal", "asr", 0.30)
    assert blocked(_cfg(budget=0.5), db) is None
    db.add_usage("canal", "llm", 0.25)
    assert "orcamento do dia" in blocked(_cfg(budget=0.5), db)


def test_gasto_de_ontem_nao_conta(db):
    db.conn().execute(
        "INSERT INTO usage (ts,slug,kind,cost_usd) VALUES (?,?,?,?)",
        (time.time() - 2 * 86400, "canal", "asr", 9.0),
    )
    assert blocked(_cfg(budget=0.5), db) is None


def test_limite_de_candidatos_por_hora(db):
    for _ in range(3):
        db.add_candidate(slug="canal", score=4.0, keep=False)
    assert blocked(_cfg(per_hour=4), db) is None
    db.add_candidate(slug="outra", score=4.0, keep=False)  # soma todas as lives
    assert "por hora" in blocked(_cfg(per_hour=4), db)


def test_candidato_de_mais_de_uma_hora_nao_conta(db):
    for _ in range(5):
        db.add_candidate(slug="canal", score=4.0, keep=False, ts=time.time() - 4000)
    assert blocked(_cfg(per_hour=4), db) is None


def test_custos_mostra_orcamento_atingido(db):
    from lance.costs_report import report
    from pipeline.config import Config

    cfg = Config({**Config.load().data})
    cfg.data["pricing"] = {**cfg.data["pricing"], "daily_budget_usd": 0.1}
    db.add_usage("canal", "asr", 0.2)
    out = report(cfg, db, 7)
    assert out["budget_usd"] == 0.1 and out["budget_hit"] is True
