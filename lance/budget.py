"""Travas de gasto: antes de pagar a triagem de um candidato, ve se ainda pode gastar.

Duas travas, as duas desligadas com 0:

- `pricing.daily_budget_usd`: gasto do dia (desde a meia-noite local) passou disso, a
  triagem para ate o dia virar. O clipe que ja estava sendo feito termina.
- `pricing.max_candidates_per_hour`: quantos candidatos podem ser julgados na ultima
  hora, somando todas as lives. Segura uma live que dispara sem parar.

Os dois leem o banco, entao valem para todas as lives e sobrevivem a restart.
"""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any


def _start_of_day(now: float) -> float:
    day = datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0)
    return day.timestamp()


def limits(cfg: Any) -> tuple[float, int]:
    pricing = (getattr(cfg, "data", cfg) or {}).get("pricing") or {}
    budget = float(pricing.get("daily_budget_usd") or 0)
    per_hour = int(pricing.get("max_candidates_per_hour") or 0)
    return max(0.0, budget), max(0, per_hour)


def blocked(cfg: Any, db: Any, now: float | None = None) -> str | None:
    """Motivo para nao julgar mais nada agora, ou None se pode."""
    if db is None:
        return None
    budget, per_hour = limits(cfg)
    if not budget and not per_hour:
        return None
    now = now or time.time()
    conn = db.conn()
    if budget:
        spent = conn.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) s FROM usage WHERE ts >= ?", (_start_of_day(now),)
        ).fetchone()["s"]
        if spent >= budget:
            return f"orcamento do dia atingido (US$ {spent:.2f} de {budget:.2f})"
    if per_hour:
        n = conn.execute(
            "SELECT COUNT(*) n FROM candidates WHERE ts >= ?", (now - 3600,)
        ).fetchone()["n"]
        if n >= per_hour:
            return f"limite de {per_hour} candidatos por hora atingido"
    return None
