"""Views do YouTube voltam para o lance: o que performa ensina a nota minima.

A cada 6 horas o supervisor le as estatisticas dos clipes publicados nos ultimos 30 dias
(videos.list, 1 unidade de cota por 50 videos) e guarda em clips.views. Clipe publicado
ha mais de 48h vira voto na calibracao (lance/calibrate.py): o terco com mais views conta
como 👍 e o terco com menos como 👎. Voto feito a mao na Revisao sempre vence.
"""

from __future__ import annotations

import json
import time
from typing import Any

from pipeline.util import log

REFRESH_S = 6 * 3600
WINDOW_S = 30 * 86400
MATURE_S = 48 * 3600
MIN_FOR_VOTES = 6


def _published(raw: str | None) -> dict[str, Any]:
    try:
        out = json.loads(raw) if raw else {}
    except ValueError:
        out = {}
    return out if isinstance(out, dict) else {}


def due(db: Any, now: float | None = None) -> list[tuple[int, str, str | None]]:
    """(clipe, id do video) publicados nos ultimos 30 dias com views velhas ou sem views."""
    now = now or time.time()
    rows = (
        db.conn()
        .execute(
            "SELECT c.id, c.published, c.views_at, s.account FROM clips c"
            " LEFT JOIN streams s ON s.id = c.stream_id WHERE c.published IS NOT NULL"
            " AND json_extract(published,'$.state')='done'"
        )
        .fetchall()
    )
    out = []
    for r in rows:
        pub = _published(r["published"])
        vid, at = pub.get("id"), float(pub.get("at") or 0)
        if not vid or now - at > WINDOW_S:
            continue
        if r["views_at"] and now - float(r["views_at"]) < REFRESH_S:
            continue
        # a conta que publicou (gravada no envio) ou, em clipe antigo, a da live
        out.append((int(r["id"]), str(vid), pub.get("account") or r["account"]))
    return out


def refresh(db: Any, fetch: Any = None, now: float | None = None) -> int:
    """Atualiza as views dos clipes que precisam. Devolve quantos mudaram."""
    from . import publish_youtube as yt

    fetch = fetch or yt.video_stats
    now = now or time.time()
    by_account: dict[str | None, list[tuple[int, str]]] = {}
    for cid, vid, account in due(db, now):
        by_account.setdefault(account, []).append((cid, vid))
    changed = 0
    batches = [
        (account, items[i : i + 50])
        for account, items in by_account.items()
        for i in range(0, len(items), 50)
    ]
    for account, batch in batches:
        try:
            stats = fetch([vid for _cid, vid in batch], account)
        except Exception as exc:
            log(f"[views] conta {account or 'principal'}: {exc}")
            continue
        for cid, vid in batch:
            st = stats.get(vid)
            if st is None:
                continue
            db.conn().execute(
                "UPDATE clips SET views=?, views_at=? WHERE id=?", (int(st["views"]), now, cid)
            )
            changed += 1
    if changed:
        log(f"[views] {changed} clipe(s) com views atualizadas")
    return changed


def votes(db: Any, now: float | None = None) -> list[tuple[float, int]]:
    """(nota, voto) dos clipes publicados ha 48h+ sem voto feito a mao, pelas views."""
    now = now or time.time()
    rows = (
        db.conn()
        .execute(
            "SELECT score, views, published FROM clips WHERE views IS NOT NULL AND score IS NOT NULL"
            " AND (feedback IS NULL OR feedback = 0)"
        )
        .fetchall()
    )
    mature = [
        (float(r["score"]), int(r["views"]))
        for r in rows
        if now - float(_published(r["published"]).get("at") or now) >= MATURE_S
    ]
    if len(mature) < MIN_FOR_VOTES:
        return []
    ranked = sorted(v for _s, v in mature)
    third = len(ranked) // 3
    low, high = ranked[third - 1], ranked[-third]
    out = []
    for score, v in mature:
        if v >= high and v > low:
            out.append((score, 1))
        elif v <= low and v < high:
            out.append((score, -1))
    return out
