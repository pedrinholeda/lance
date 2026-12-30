"""Fila de publicacao: retry com backoff, um job por clipe, e o publicar sozinho.

Publicar sozinho (publish.auto) e uma fila de aprovados: em cada horario de
publish.schedule_hours sai o aprovado de nota mais alta, ate publish.daily_max no dia.
Clipe novo nunca sai sem passar pela Revisao.
"""

from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pipeline.util import log

from . import publish_youtube as yt
from .db import DB

_lock = threading.Lock()


# -- utilidades -------------------------------------------------------
def _data(cfg: Any) -> dict[str, Any]:
    """Aceita Config ou dict — o resto do sistema passa os dois."""
    return getattr(cfg, "data", cfg) or {}


# publicar sozinho sem horario escolhido: 6 por dia, espalhados (cota padrao: ~6 envios)
DEFAULT_HOURS = [9, 12, 15, 18, 20, 22]
# o horario vale ate 1h depois: com o PC desligado as 12h, o das 12h nao sai as 17h
SLOT_WINDOW_S = 3600
# envio sem terminar depois disto: o processo caiu (um clipe sobe em minutos)
STALE_UPLOAD_S = 3600


def auto_hours(cfg: dict[str, Any]) -> list[int]:
    raw = (_data(cfg).get("publish") or {}).get("schedule_hours") or DEFAULT_HOURS
    return sorted({int(h) for h in raw if 0 <= int(h) <= 23})


def next_slot(cfg: dict[str, Any], now: float | None = None) -> float | None:
    """Proximo horario da publicacao automatica. None = desligada."""
    cfg = _data(cfg)
    if not (cfg.get("publish") or {}).get("auto"):
        return None
    hours = auto_hours(cfg)
    if not hours:
        return None
    now = now or time.time()
    base = datetime.fromtimestamp(now)
    for hour in hours:
        candidate = base.replace(hour=hour, minute=0, second=0, microsecond=0)
        ts = candidate.timestamp()
        if ts > now + 90:
            return ts
    # nenhum sobrou hoje: primeiro horario de amanha
    from datetime import timedelta

    tomorrow = (base + timedelta(days=1)).replace(hour=hours[0], minute=0, second=0, microsecond=0)
    return tomorrow.timestamp()


def upcoming_slots(cfg: dict[str, Any], sent: int, n: int, now: float | None = None) -> list[float]:
    """Os proximos `n` horarios em que o publicar sozinho manda um clipe.

    Pula os horarios que ja passaram e para no maximo do dia (`sent` = envios de hoje). E o
    que a tela Canal mostra ao lado de cada aprovado ("hoje 15:00"). Desligado: lista vazia.
    """
    from datetime import timedelta

    cfg = _data(cfg)
    pub = cfg.get("publish") or {}
    hours = auto_hours(cfg)
    if not pub.get("auto") or not hours or n <= 0:
        return []
    now = time.time() if now is None else now
    daily_max = int(pub.get("daily_max") or len(hours))
    base = datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0)
    out: list[float] = []
    for day in range(30):
        start = base + timedelta(days=day)
        room = daily_max - (sent if day == 0 else 0)
        for hour in hours:
            ts = start.replace(hour=hour).timestamp()
            if room <= 0 or len(out) >= n:
                break
            if ts > now + 90:
                out.append(ts)
                room -= 1
        if len(out) >= n:
            break
    return out


def build_metadata(cfg: dict[str, Any], row: Any) -> dict[str, Any]:
    cfg = _data(cfg)
    pub = cfg.get("publish") or {}
    footer = pub.get("description_footer") or ""
    handle = (cfg.get("branding") or {}).get("handle") or ""

    title = (row["title"] or "Corte").strip()
    if handle and handle.lower() not in title.lower():
        title = title[:90]

    caption = (row["caption"] or "").strip()
    tags_line = (row["hashtags"] or "").strip()
    parts = [p for p in (caption, tags_line, footer) if p]
    description = "\n\n".join(parts)

    tags = [t.lstrip("#") for t in tags_line.replace(",", " ").split() if t.startswith("#")]
    return {
        "title": title[:100],
        "description": description[:5000],
        "tags": tags,
        "privacy": str(pub.get("privacy") or "unlisted"),
        "category_id": str(pub.get("category_id") or "20"),
    }


def _mark(db: DB, clip_id: int, state: dict[str, Any], status: str | None = None) -> None:
    fields: dict[str, Any] = {"published": state}
    if status:
        fields["status"] = status
    db.update_clip(clip_id, **fields)


# -- fila -------------------------------------------------------------
def enqueue(
    db: DB, cfg: dict[str, Any], clip_id: int, privacy: str | None = None
) -> dict[str, Any]:
    row = db.clip(clip_id)
    if not row:
        raise ValueError("clipe nao existe")
    if not Path(row["path"] or "").exists():
        raise ValueError(f"arquivo do clipe sumiu: {row['path']}")

    pub = _data(cfg).get("publish") or {}
    # publicar a mao sai na hora; os horarios sao da fila automatica (auto_tick)
    at = None
    job_id = db.enqueue_publish(clip_id, privacy or pub.get("privacy"), at)
    state = {
        "state": "queued",
        "job": job_id,
        "scheduled_for": at,
        "at": time.time(),
    }
    _mark(db, clip_id, state)
    log(
        "[publish] clipe {} na fila{}".format(
            clip_id,
            f", agendado para {datetime.fromtimestamp(at):%d/%m %H:%M}" if at else "",
        )
    )
    return state


def _day_start(now: float) -> float:
    return (
        datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    )


def current_slot(cfg: dict[str, Any], now: float) -> float | None:
    """O horario da fila automatica que esta valendo agora (ate 1h depois dele)."""
    start = _day_start(now)
    for hour in reversed(auto_hours(cfg)):
        ts = start + hour * 3600
        if ts <= now < ts + SLOT_WINDOW_S:
            return ts
    return None


def sent_today(db: DB, now: float) -> int:
    """Envios do dia: publicados hoje + na fila ou enviando agora (contam na cota)."""
    start = _day_start(now)
    conn = db.conn()
    done = conn.execute(
        "SELECT COUNT(*) n FROM clips WHERE json_extract(published,'$.state')='done'"
        " AND json_extract(published,'$.at') >= ?",
        (start,),
    ).fetchone()["n"]
    pending = conn.execute(
        "SELECT COUNT(*) n FROM publish_queue WHERE state IN ('queued','uploading')"
    ).fetchone()["n"]
    return int(done or 0) + int(pending or 0)


# em que ordem os aprovados saem (publish.order; Ajustes > Publicacao)
QUEUE_ORDERS = {
    "nota": "COALESCE(c.score,0) DESC, c.created_at ASC",
    "novos": "c.created_at DESC",
    "antigos": "c.created_at ASC",
}


def queue_order(cfg: Any) -> str:
    """A ordem da fila no config; valor estranho ou ausente volta para a nota."""
    order = (_data(cfg).get("publish") or {}).get("order")
    return order if order in QUEUE_ORDERS else "nota"


def next_in_line(db: DB, limit: int = 1, order: str = "nota") -> list[Any]:
    """Os proximos da fila automatica: aprovados, ainda nao enviados, na ordem escolhida
    (nota mais alta, mais novos ou mais antigos antes).

    Pula clipe sem titulo de verdade ("Corte 200215", que o worker poe quando o juiz nao
    deu titulo): no YouTube ele sairia publico com esse nome. Fica nos prontos, para
    publicar a mao depois de dar um titulo.
    """
    from .post_suggest import needs_title

    rows = list(
        db.conn().execute(
            "SELECT c.*, s.slug FROM clips c LEFT JOIN streams s ON s.id = c.stream_id"
            " WHERE c.review='approved' AND c.path IS NOT NULL"
            " AND COALESCE(json_extract(c.published,'$.state'),'') NOT IN"
            " ('done','queued','uploading','interrupted')"
            " AND c.id NOT IN (SELECT clip_id FROM publish_queue"
            "                  WHERE state IN ('queued','uploading'))"
            " ORDER BY " + QUEUE_ORDERS.get(order, QUEUE_ORDERS["nota"])
        )
    )
    # titulo ruim (vazio, "Corte 200215", ":") fica fora: a mesma regra do painel
    return [r for r in rows if not needs_title(r["title"])][: int(limit)]


def auto_tick(db: DB, cfg: dict[str, Any], marker: Path, now: float | None = None) -> int | None:
    """Publicar sozinho: em cada horario, o aprovado de nota mais alta vai para a fila.

    So sai o que voce aprovou (o clipe novo continua indo para a Revisao). Um por horario,
    e nunca passa de publish.daily_max no dia. `marker` guarda o ultimo horario usado,
    para nao mandar dois no mesmo horario (nem depois de reiniciar). Devolve o clipe.
    """
    cfg = _data(cfg)
    pub = cfg.get("publish") or {}
    if not pub.get("auto"):
        return None
    now = time.time() if now is None else now
    slot = current_slot(cfg, now)
    if slot is None:
        return None
    try:
        last = float(json.loads(marker.read_text(encoding="utf-8")).get("slot") or 0)
    except (OSError, ValueError, AttributeError):
        last = 0.0
    if last >= slot:
        return None
    daily_max = int(pub.get("daily_max") or len(auto_hours(cfg)))
    if sent_today(db, now) >= daily_max:
        log(
            f"[publish] horario das {datetime.fromtimestamp(slot):%H}h: limite do dia ({daily_max})"
        )
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(json.dumps({"slot": slot}), encoding="utf-8")
        return None
    nxt = next_in_line(db, 1, queue_order(cfg))
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(json.dumps({"slot": slot}), encoding="utf-8")
    if not nxt:
        log("[publish] horario sem clipe aprovado na fila")
        return None
    clip_id = int(nxt[0]["id"])
    try:
        enqueue(db, cfg, clip_id)
    except ValueError as exc:
        log(f"[publish] clipe {clip_id} ficou fora: {exc}")
        return None
    log(
        f"[publish] horario das {datetime.fromtimestamp(slot):%H}h: clipe {clip_id} (nota {nxt[0]['score']})"
    )
    return clip_id


# -- agendar no YouTube (publicar com o PC desligado) ----------------------
# o horario precisa estar longe o bastante para o envio terminar antes dele
AHEAD_MIN_S = 20 * 60
AHEAD_DAYS = 3


def ahead_on(cfg: Any) -> bool:
    """Agendar no YouTube vale? So com o publicar sozinho ligado e privacidade publica: o
    YouTube publica o agendado como publico, entao nao listado ou privado sai na hora."""
    pub = _data(cfg).get("publish") or {}
    return bool(pub.get("auto") and pub.get("ahead", True) and pub.get("privacy") == "public")


def taken_slots(db: DB, now: float) -> set[float]:
    """Horarios futuros que ja tem clipe: na fila com horario ou enviado agendado."""
    conn = db.conn()
    queued = conn.execute(
        "SELECT publish_at FROM publish_queue WHERE state IN ('queued','uploading','interrupted')"
        " AND publish_at IS NOT NULL AND publish_at > ?",
        (now,),
    ).fetchall()
    done = conn.execute(
        "SELECT json_extract(published,'$.scheduled_for') s FROM clips"
        " WHERE json_extract(published,'$.state')='done'"
        " AND json_extract(published,'$.scheduled_for') > ?",
        (now,),
    ).fetchall()
    return {float(r[0]) for r in queued} | {float(r[0]) for r in done}


def _sent_now_today(db: DB, now: float) -> int:
    """Publicados hoje na hora (sem agendamento): contam no maximo de hoje."""
    return int(
        db.conn()
        .execute(
            "SELECT COUNT(*) n FROM clips WHERE json_extract(published,'$.state')='done'"
            " AND json_extract(published,'$.at') >= ?"
            " AND COALESCE(json_extract(published,'$.scheduled_for'),0) <= ?",
            (_day_start(now), now),
        )
        .fetchone()["n"]
        or 0
    )


def free_slots(db: DB, cfg: Any, n: int, now: float | None = None, days: int = 30) -> list[float]:
    """Os proximos `n` horarios livres, sem passar de publish.daily_max em nenhum dia."""
    from datetime import timedelta

    data = _data(cfg)
    hours = auto_hours(data)
    if not hours or n <= 0:
        return []
    now = time.time() if now is None else now
    daily_max = int((data.get("publish") or {}).get("daily_max") or len(hours))
    taken = taken_slots(db, now)
    base = datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0)
    out: list[float] = []
    for day in range(days):
        start = base + timedelta(days=day)
        stamps = [start.replace(hour=h).timestamp() for h in hours]
        room = daily_max - sum(1 for ts in stamps if ts in taken)
        if day == 0:
            room -= _sent_now_today(db, now)
        for ts in stamps:
            if room <= 0 or len(out) >= n:
                break
            if ts in taken or ts <= now + AHEAD_MIN_S:
                continue
            out.append(ts)
            room -= 1
        if len(out) >= n:
            break
    return out


def schedule_ahead(db: DB, cfg: Any, now: float | None = None) -> list[tuple[int, float]]:
    """Manda para a fila, ja com horario, os proximos aprovados: o YouTube publica sozinho.

    Assim o lance so precisa estar aberto para enviar, nao em cada horario. O limite de
    envios por dia (cota do Google) e publish.daily_max: abrir o lance uma vez por dia
    cobre os horarios do dia seguinte. Devolve (clipe, horario) do que entrou.
    """
    if not ahead_on(cfg):
        return []
    now = time.time() if now is None else now
    room = int((_data(cfg).get("publish") or {}).get("daily_max") or 6) - sent_today(db, now)
    if room <= 0:
        return []
    slots = free_slots(db, cfg, room, now, days=AHEAD_DAYS)
    clips = next_in_line(db, len(slots), queue_order(cfg))
    out = []
    for row, slot in zip(clips, slots):
        clip_id = int(row["id"])
        job = db.enqueue_publish(clip_id, "public", slot)
        _mark(db, clip_id, {"state": "queued", "job": job, "scheduled_for": slot, "at": now})
        out.append((clip_id, slot))
        log(f"[publish] clipe {clip_id} agendado para {datetime.fromtimestamp(slot):%d/%m %H:%M}")
    return out


def send_once(db: DB, cfg: Any) -> dict[str, int]:
    """Uma rodada so: agenda os proximos e envia tudo que esta vencido. Para `lance.py
    enviar`, que o Windows roda ao ligar o PC e termina sozinho.

    Cada job tenta uma vez: o que falhar fica na fila, com a espera do retry, para a
    proxima abertura (sem internet, nao fica tentando sem fim).
    """
    # antes de agendar: envio parado no meio ainda contava no limite do dia
    _flag_stale(db)
    scheduled = len(schedule_ahead(db, cfg))
    sent = failed = 0
    seen: set[int] = set()
    while True:
        jobs = [j for j in db.due_publish_jobs(50) if int(j["id"]) not in seen]
        if not jobs:
            break
        seen.update(int(j["id"]) for j in jobs)
        for res in run_queue(db, cfg, limit=len(jobs)):
            if res["ok"]:
                sent += 1
            else:
                failed += 1
    return {"scheduled": scheduled, "sent": sent, "failed": failed}


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _flag_stale(db: DB) -> None:
    n = db.interrupt_stale_uploads(time.time() - STALE_UPLOAD_S)
    if n:
        log(f"[publish] {n} envio(s) pararam no meio: confira na tela Canal")


def run_queue(db: DB, cfg: dict[str, Any], limit: int = 3) -> list[dict[str, Any]]:
    """Processa jobs vencidos. Chamado pelo supervisor e pelo CLI."""
    cfg = _data(cfg)
    pub = cfg.get("publish") or {}
    max_attempts = int(pub.get("max_attempts") or 5)
    retry_base = float(pub.get("retry_minutes") or 5)
    results: list[dict[str, Any]] = []

    _flag_stale(db)
    with _lock:
        jobs = db.due_publish_jobs(limit)

    for job in jobs:
        if not db.claim_job(job["id"]):
            continue
        row = db.clip(job["clip_id"])
        if not row:
            db.finish_job(job["id"], "failed", "clipe nao existe")
            continue

        path = Path(row["path"] or "")
        if not path.exists():
            db.finish_job(job["id"], "failed", "arquivo sumiu")
            _mark(db, row["id"], {"state": "error", "error": "arquivo sumiu"})
            continue

        meta = build_metadata(cfg, row)
        if job["privacy"]:
            meta["privacy"] = job["privacy"]

        publish_at = None
        slot = job["publish_at"]
        if slot and slot <= time.time() + 90 and meta["privacy"] == "public":
            # o horario passou (PC desligado, envio que falhou): vai para o proximo livre.
            # Sem isto os atrasados saiam todos publicos assim que o PC ligava
            slot = next(iter(free_slots(db, cfg, 1)), None)
            db.reschedule_job(job["id"], slot)
            meta["privacy"] = "private"
        if slot and slot > time.time() + 90:
            # YouTube exige private + publishAt agendado
            publish_at = _iso(slot)
            meta["privacy"] = "private"

        _mark(db, row["id"], {"state": "uploading", "at": time.time()})

        def progress(pct: float, clip_id: int = row["id"]) -> None:
            _mark(db, clip_id, {"state": "uploading", "progress": round(pct, 3), "at": time.time()})

        try:
            result = yt.upload(
                path,
                title=meta["title"],
                description=meta["description"],
                tags=meta["tags"],
                privacy=meta["privacy"],
                category_id=meta["category_id"],
                publish_at=publish_at,
                progress=progress,
                account=db.clip_account(row["id"]),
            )
        except Exception as exc:
            attempts = int(job["attempts"]) + 1
            msg = str(exc)
            if attempts >= max_attempts:
                db.finish_job(job["id"], "failed", msg)
                _mark(db, row["id"], {"state": "error", "error": msg, "at": time.time()})
                log(f"[publish] clipe {row['id']} desistiu apos {attempts} tentativas: {msg}")
            else:
                wait = retry_base * (2 ** (attempts - 1)) * 60
                db.finish_job(job["id"], "queued", msg, next_try=time.time() + wait)
                _mark(
                    db,
                    row["id"],
                    {
                        "state": "queued",
                        "error": msg,
                        "retry_in_min": round(wait / 60),
                        "attempts": attempts,
                        "at": time.time(),
                    },
                )
                log(f"[publish] clipe {row['id']} falhou, nova tentativa em {wait / 60:.0f} min")
            results.append({"clip": row["id"], "ok": False, "error": msg})
            continue

        db.finish_job(job["id"], "done")
        state = {"state": "done", "at": time.time(), "scheduled_for": slot, **result}
        _mark(db, row["id"], state, status="published")
        log(f"[publish] ok: {result['url']}")
        results.append({"clip": row["id"], "ok": True, "url": result["url"]})

    return results


# -- compatibilidade --------------------------------------------------
def publish_clip(
    db: DB,
    cfg: dict[str, Any],
    clip_id: int,
    privacy: str | None = None,
    background: bool = True,
) -> dict[str, Any]:
    """Enfileira; com background=False processa na hora (CLI)."""
    state = enqueue(db, cfg, clip_id, privacy)
    if not background:
        with _lock:
            pass
        run_queue(db, cfg, limit=1)
        row = db.clip(clip_id)
        if row and row["published"]:
            import json as _json

            try:
                return _json.loads(row["published"])
            except Exception:
                pass
    return state
