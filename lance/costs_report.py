"""Relatorio de custos para a tela Custos do painel novo.

Tudo sai da tabela usage (cada chamada paga grava quanto custou). Hoje, 7 dias, total,
por clipe aprovado, por etapa (transcricao, juiz, LLM), por live e por dia, e o aviso de
gasto diario (pricing.daily_alert_usd; 0 desliga).
"""

from __future__ import annotations

import time
from typing import Any

KINDS = {"asr": "transcrição", "jev": "juiz", "llm": "gancho e título (LLM)"}


def _start_of_day(ts: float | None = None) -> float:
    lt = time.localtime(ts or time.time())
    return time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))


def _sum(db: Any, since: float) -> float:
    row = (
        db.conn()
        .execute("SELECT COALESCE(SUM(cost_usd), 0) s FROM usage WHERE ts >= ?", (since,))
        .fetchone()
    )
    return float(row["s"] or 0)


def report(cfg: Any, db: Any, days: int = 14) -> dict[str, Any]:
    days = max(1, min(90, int(days)))
    brl_rate = float(cfg["pricing"].get("brl_per_usd", 5.4))
    today0 = _start_of_day()
    since = today0 - (days - 1) * 86400
    conn = db.conn()

    by_kind = [
        {"kind": r["kind"], "label": KINDS.get(r["kind"], r["kind"]), "usd": round(r["s"], 4)}
        for r in conn.execute(
            "SELECT kind, SUM(cost_usd) s FROM usage WHERE ts >= ? GROUP BY kind ORDER BY s DESC",
            (since,),
        )
    ]
    by_slug = [
        {"slug": r["slug"] or "—", "usd": round(r["s"], 4)}
        for r in conn.execute(
            "SELECT slug, SUM(cost_usd) s FROM usage WHERE ts >= ? GROUP BY slug ORDER BY s DESC",
            (since,),
        )
    ]
    # por dia, com os dias sem gasto em zero (o grafico nao pula dia)
    spent: dict[str, float] = {}
    for r in conn.execute("SELECT ts, cost_usd FROM usage WHERE ts >= ?", (since,)):
        day = time.strftime("%Y-%m-%d", time.localtime(r["ts"]))
        spent[day] = spent.get(day, 0.0) + float(r["cost_usd"] or 0)
    made: dict[str, int] = {}
    for r in conn.execute("SELECT created_at FROM clips WHERE created_at >= ?", (since,)):
        day = time.strftime("%Y-%m-%d", time.localtime(r["created_at"]))
        made[day] = made.get(day, 0) + 1
    by_day = []
    for i in range(days):
        day = time.strftime("%Y-%m-%d", time.localtime(since + i * 86400 + 3600))
        by_day.append({"day": day, "usd": round(spent.get(day, 0.0), 4), "clips": made.get(day, 0)})

    period = sum(d["usd"] for d in by_day)
    approved = conn.execute(
        "SELECT COUNT(*) n FROM clips WHERE created_at >= ? AND review='approved'", (since,)
    ).fetchone()["n"]
    clips = sum(d["clips"] for d in by_day)
    today = _sum(db, today0)
    alert = float(cfg["pricing"].get("daily_alert_usd") or 0)
    return {
        "days": days,
        "brl_per_usd": brl_rate,
        "today_usd": round(today, 4),
        "week_usd": round(_sum(db, today0 - 6 * 86400), 4),
        "total_usd": round(_sum(db, 0.0), 4),
        "period_usd": round(period, 4),
        "clips": clips,
        "approved": int(approved or 0),
        # por clipe aprovado na revisao; sem nenhum aprovado ainda, por clipe gerado
        "per_clip_usd": round(period / (approved or clips), 4) if (approved or clips) else 0.0,
        "per_clip_basis": "aprovado" if approved else "gerado",
        "by_kind": by_kind,
        "by_slug": by_slug,
        "by_day": by_day,
        "alert_usd": alert,
        "alert": bool(alert and today >= alert),
        # trava de verdade (lance/budget.py): passou, a triagem pausa ate o dia virar
        "budget_usd": float(cfg["pricing"].get("daily_budget_usd") or 0),
        "budget_hit": bool(
            cfg["pricing"].get("daily_budget_usd")
            and today >= float(cfg["pricing"]["daily_budget_usd"])
        ),
    }
