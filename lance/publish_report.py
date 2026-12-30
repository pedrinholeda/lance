"""O que a tela Publicacao mostra: conta, cota do dia, fila, prontos e publicados.

So le o banco e o status do token; nada aqui chama a API do YouTube.
"""

from __future__ import annotations

import json
import time
from datetime import datetime
from typing import Any

from . import publish_youtube as yt
from .accounts import summary as accounts_summary
from .db import DB
from .post_suggest import needs_title
from .publish import (
    QUEUE_ORDERS,
    _data,
    ahead_on,
    auto_hours,
    free_slots,
    next_in_line,
    next_slot,
    queue_order,
    sent_today,
    upcoming_slots,
)

# cota padrao de um projeto no Google Cloud: 10.000 unidades/dia, cada envio custa 1.600
DAILY_QUOTA_UNITS = 10_000
UPLOAD_UNITS = 1_600


def _start_of_day(now: float) -> float:
    return (
        datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    )


def _published(raw: str | None) -> dict[str, Any] | None:
    if not raw:
        return None
    try:
        out = json.loads(raw)
    except (TypeError, ValueError):
        return None
    return out if isinstance(out, dict) else None


def _clip(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "slug": row["slug"],
        "title": row["title"] or row["hook"] or f"clipe {row['id']}",
        "hook": row["hook"],
        "score": row["score"],
        "created_at": row["created_at"],
        "has_file": bool(row["path"]),
        # "Corte 200215": a fila automatica pula ate ganhar titulo
        "needs_title": needs_title(row["title"]),
    }


def _system() -> dict[str, Any]:
    from .desktop import autostart_enabled, autostart_mode, is_windows

    return {
        "windows": is_windows(),
        "autostart": autostart_enabled(),
        # "iniciar" (abre tudo), "enviar" (envia a fila e fecha) ou None
        "autostart_mode": autostart_mode(),
    }


def report(cfg: Any, db: DB, now: float | None = None) -> dict[str, Any]:
    now = now or time.time()
    data = _data(cfg)
    pub = data.get("publish") or {}
    conn = db.conn()
    today = _start_of_day(now)

    jobs = conn.execute(
        "SELECT q.*, c.title, c.hook, c.score, c.path, c.created_at AS clip_created, s.slug"
        " FROM publish_queue q JOIN clips c ON c.id = q.clip_id"
        " LEFT JOIN streams s ON s.id = c.stream_id"
        " WHERE q.state IN ('queued','uploading','interrupted')"
        " OR (q.state = 'failed' AND q.created_at >= ?)"
        " ORDER BY CASE q.state WHEN 'uploading' THEN 0 WHEN 'queued' THEN 1 ELSE 2 END,"
        " COALESCE(q.publish_at, q.next_try)",
        (now - 7 * 86400,),
    ).fetchall()
    queue = [
        {
            "job": j["id"],
            "clip": j["clip_id"],
            "slug": j["slug"],
            "title": j["title"] or j["hook"] or f"clipe {j['clip_id']}",
            "score": j["score"],
            "state": j["state"],
            "attempts": j["attempts"],
            "next_try": j["next_try"],
            "publish_at": j["publish_at"],
            "privacy": j["privacy"],
            "error": j["error"],
        }
        for j in jobs
    ]
    # o que falhou aparece so na fila, com "tentar de novo"; nao duplica nos prontos
    in_queue = {q["clip"] for q in queue}

    rows = conn.execute(
        "SELECT c.*, s.slug FROM clips c LEFT JOIN streams s ON s.id = c.stream_id"
        " WHERE c.review = 'approved' AND c.path IS NOT NULL"
        " ORDER BY " + QUEUE_ORDERS[queue_order(data)] + " LIMIT 200"
    ).fetchall()
    ready = []
    for r in rows:
        state = (_published(r["published"]) or {}).get("state")
        if r["id"] in in_queue or state in ("done", "queued", "uploading", "interrupted"):
            continue
        ready.append(_clip(r))

    # ate 200: o painel pagina (antes eram so os 30 ultimos e os mais velhos sumiam)
    done_rows = conn.execute(
        "SELECT c.*, s.slug FROM clips c LEFT JOIN streams s ON s.id = c.stream_id"
        " WHERE c.published IS NOT NULL AND json_extract(c.published,'$.state') = 'done'"
        " ORDER BY json_extract(c.published,'$.at') DESC LIMIT 200"
    ).fetchall()
    published = []
    used_today = 0
    for r in done_rows:
        p = _published(r["published"]) or {}
        at = float(p.get("at") or 0)
        if at >= today:
            used_today += 1
        published.append(
            {
                **_clip(r),
                "url": p.get("url"),
                "at": at,
                "scheduled_for": p.get("scheduled_for"),
                "views": r["views"] if "views" in r.keys() else None,
            }
        )

    hours = auto_hours(data)
    daily_max = int(pub.get("daily_max") or len(hours))
    # quantos dias a fila leva para sair: so conta quem tem titulo (os outros a fila pula)
    waiting = sum(1 for c in ready if not c["needs_title"])
    per_day = max(1, min(daily_max, len(hours) or daily_max))
    return {
        "account": yt.status() | {"token_path": None, "client_secret_path": None},
        "accounts": accounts_summary(cfg, db),
        "auto": {
            "on": bool(pub.get("auto")),
            "daily_max": daily_max,
            "waiting": waiting,
            "queue_days": -(-waiting // per_day),
            "privacy": str(pub.get("privacy") or "unlisted"),
            "hours": hours,
            "next_slot": next_slot(data, now),
            # a ordem em que os aprovados vao sair: nota, novos ou antigos (publish.order)
            "order": queue_order(data),
            "next_ids": [int(r["id"]) for r in next_in_line(db, 6, queue_order(data))],
            # agendando no YouTube: o lance so precisa abrir para enviar, nao em cada horario
            "ahead": ahead_on(data),
            # o horario de cada um de next_ids, na mesma ordem (agendando, pula os ocupados)
            "next_at": free_slots(db, data, 6, now)
            if ahead_on(data)
            else upcoming_slots(data, sent_today(db, now), 6, now),
        },
        "system": _system(),
        "quota": {
            "used_today": used_today,
            "limit": DAILY_QUOTA_UNITS // UPLOAD_UNITS,
        },
        "queue": queue,
        "ready": ready,
        "published": published,
    }
