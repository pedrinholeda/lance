"""Relatorio de custos da tela Custos."""

from __future__ import annotations

import time

from lance.costs_report import report
from pipeline.config import Config


def test_por_etapa_live_dia_e_por_clipe_aprovado(db, stream_id):
    now = time.time()
    db.add_usage("canal", "asr", 0.02)
    db.add_usage("canal", "llm", 0.01)
    db.add_usage("outro", "jev", 0.005)
    a = db.add_clip(stream_id, score=7.0, path="a.mp4")
    db.add_clip(stream_id, score=7.0, path="b.mp4")
    db.set_review(a, "approved")
    out = report(Config.load(), db, days=7)
    assert out["today_usd"] == 0.035 and out["total_usd"] == 0.035
    assert [k["kind"] for k in out["by_kind"]] == ["asr", "llm", "jev"]
    assert {s["slug"]: s["usd"] for s in out["by_slug"]} == {"canal": 0.03, "outro": 0.005}
    assert len(out["by_day"]) == 7 and out["by_day"][-1]["usd"] == 0.035
    assert out["by_day"][-1]["clips"] == 2
    # 1 aprovado: custo por clipe aprovado
    assert out["per_clip_basis"] == "aprovado" and out["per_clip_usd"] == 0.035
    assert time.time() - now < 5


def test_aviso_de_gasto_diario(db):
    db.add_usage("canal", "asr", 0.5)
    cfg = Config.load()
    cfg.data["pricing"]["daily_alert_usd"] = 0.4
    out = report(cfg, db)
    assert out["alert"] is True and out["alert_usd"] == 0.4
    cfg.data["pricing"]["daily_alert_usd"] = 0
    assert report(cfg, db)["alert"] is False


def test_groq_custa_quatro_centavos_por_hora():
    # US$ 0,04/hora no whisper-large-v3-turbo; a tabela dizia 0,0004/min (US$ 0,024/hora)
    from lance.costs import asr_cost
    from pipeline.config import DEFAULTS

    hora = asr_cost(DEFAULTS["pricing"], "groq", 3600)
    assert abs(hora - 0.04) < 0.001


def test_groq_cobra_no_minimo_dez_segundos():
    from lance.costs import asr_cost
    from pipeline.config import DEFAULTS

    pricing = DEFAULTS["pricing"]
    assert asr_cost(pricing, "groq", 3) == asr_cost(pricing, "groq", 10)
    assert asr_cost(pricing, "openai", 3) < asr_cost(pricing, "openai", 10)
