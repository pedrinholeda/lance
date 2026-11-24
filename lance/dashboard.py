"""Estado do sistema para o painel web: lido de arquivos + SQLite, sem tocar nos workers."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from . import publish_youtube as yt
from .db import DB
from .ring import SEGMENT_SECONDS


def _ring_info(work: Path) -> dict[str, Any]:
    ring = work / "ring"
    if not ring.is_dir():
        return {"buffer_s": 0.0, "files": 0, "age_s": None, "live": False, "newest": None}
    segs = sorted(ring.glob("seg_*.ts"), key=lambda p: p.name)
    if not segs:
        return {"buffer_s": 0.0, "files": 0, "age_s": None, "live": False, "newest": None}
    newest = segs[-1].stat().st_mtime
    age = time.time() - newest
    return {
        "buffer_s": round(len(segs) * SEGMENT_SECONDS, 1),
        "files": len(segs),
        "age_s": round(age, 1),
        "live": age < 45,
        "newest": round(newest, 1),
    }


def _facecam(work: Path) -> dict[str, Any] | None:
    p = work / "facecam.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def _chat_state(work: Path) -> dict[str, Any] | None:
    p = work / "chat.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def _clip_row(row: Any, db: DB) -> dict[str, Any]:
    meta: dict[str, Any] = {}
    try:
        meta = json.loads(row["meta"]) if row["meta"] else {}
    except Exception:
        pass
    published: dict[str, Any] | None = None
    try:
        published = json.loads(row["published"]) if row["published"] else None
    except Exception:
        published = None
    path = Path(row["path"]) if row["path"] else None
    has_file = bool(path and path.exists())
    # muda quando o clipe e refeito: miniatura e video novos, nao os do cache do navegador
    rev = int(path.stat().st_mtime) if has_file else 0
    return {
        "id": row["id"],
        "score": row["score"],
        "title": row["title"],
        "hook": row["hook"],
        "caption": row["caption"],
        "hashtags": row["hashtags"],
        # para a Revisao: por que o modelo aprovou, quanto dura e de qual live veio
        "why": row["why"],
        "duration": (
            round(float(row["end_ts"]) - float(row["start_ts"]), 1)
            if row["end_ts"] and row["start_ts"]
            else None
        ),
        "slug": _slug_of(db, row["stream_id"]),
        "layout": meta.get("layout") or "game",
        "parts": meta.get("parts") or {},
        "created_at": row["created_at"],
        "when": time.strftime("%H:%M:%S", time.localtime(row["created_at"])),
        "video_url": f"/media/{row['id']}.mp4?v={rev}" if has_file else None,
        "thumb_url": f"/media/{row['id']}.jpg?v={rev}",
        "has_thumb": bool(path and path.with_suffix(".jpg").exists()),
        "size_mb": round(path.stat().st_size / 1e6, 1) if has_file else 0,
        "feedback": row["feedback"],
        # revisao humana: pending (vazio), approved, rejected
        "review": row["review"] or "pending",
        "favorite": bool(row["favorite"]) if "favorite" in row.keys() else False,
        "published": published,
        # da para trocar gancho e chamada (lance/edit.py): ha fonte limpa ao lado
        "editable": bool(path and path.with_suffix(".src.mp4").exists()),
        **clip_phrases(path),
    }


def _slug_of(db: DB, stream_id: Any) -> str | None:
    try:
        row = db.conn().execute("SELECT slug FROM streams WHERE id=?", (stream_id,)).fetchone()
        return row["slug"] if row else None
    except Exception:
        return None


def clip_phrases(path: Path | None) -> dict[str, Any]:
    """Chamada guardada e o que esta ligado, para o editor do painel.

    A chamada desligada continua guardada: ligar de novo nao obriga a digitar outra vez.
    """
    out: dict[str, Any] = {
        "cta": "",
        "show_cta": True,
        "show_hook": True,
        "cta_position": "auto",
        "end_text": "",
        "show_end": True,
    }
    if not path:
        return out
    try:
        record = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return out
    edit = record.get("edit") or {}
    out["cta"] = str((edit.get("branding") or {}).get("cta") or "")
    out["show_cta"] = bool(edit.get("show_cta", True))
    out["show_hook"] = bool(edit.get("show_hook", True))
    brand = edit.get("branding") or {}
    out["cta_position"] = str(brand.get("cta_position") or "auto")
    out["end_text"] = str(brand.get("end_card_text") or "")
    out["show_end"] = bool(brand.get("end_card", True))
    if edit:
        from .edit import cut_info

        info = cut_info(edit)
        # quanto o corte ja andou em relacao ao original e quanto ainda da para mexer
        out["cut"] = {
            "start_delta": round(info["start"] - info["offset"], 2),
            "end_delta": round(info["end"] - info["offset"] - info["orig_len"], 2),
            "min_start_delta": round(-info["offset"], 2),
            "max_end_delta": round(info["src_len"] - info["offset"] - info["orig_len"], 2),
            "length": round(info["end"] - info["start"], 2),
        }
        out["edit_layout"] = str(edit.get("layout") or "game")
        out["has_face"] = bool(edit.get("face"))
        from .edit import current_style

        out["style"] = current_style(edit.get("render"))
        # linhas da legenda, com o inicio no tempo do clipe como ele esta agora
        shift = info["start"] - info["offset"]
        out["captions"] = [
            {
                "i": i,
                "text": str(seg.get("text") or "").strip(),
                "start": round(max(0.0, float(seg.get("start") or 0) - shift), 1),
            }
            for i, seg in enumerate((edit.get("transcript") or {}).get("segments") or [])
        ]
    return out


def snapshot(cfg: Any, db: DB) -> dict[str, Any]:
    streams = []
    for row in db.streams(None):
        if row["status"] == "removed":
            continue
        work = cfg.work_dir / row["slug"]
        info = _ring_info(work)
        clip_rows = (
            db.conn()
            .execute("SELECT COUNT(*) AS n FROM clips WHERE stream_id=?", (row["id"],))
            .fetchone()
        )
        last = (
            db.conn()
            .execute(
                "SELECT score, created_at FROM clips WHERE stream_id=? "
                "ORDER BY created_at DESC LIMIT 1",
                (row["id"],),
            )
            .fetchone()
        )
        streams.append(
            {
                "slug": row["slug"],
                "platform": row["platform"],
                "title": row["title"],
                "status": row["status"],
                "url": row["url"],
                # vazio = padrao do config; o painel mostra e deixa trocar
                "spoken_lang": row["spoken_lang"],
                "caption_lang": row["caption_lang"],
                "template": row["template"],
                "clip_length": row["clip_length"],
                "note": row["note"],
                "account": row["account"] if "account" in row.keys() else None,
                **info,
                "buffer_pct": round(
                    min(100.0, info["buffer_s"] / max(1, cfg["live"]["buffer_seconds"]) * 100),
                    1,
                ),
                "facecam": _facecam(work),
                "signal": read_signal(work),
                "chat": _chat_state(work),
                "clips": int(clip_rows["n"]) if clip_rows else 0,
                "last_score": last["score"] if last else None,
                "last_clip_at": last["created_at"] if last else None,
                "preview_url": f"/preview/{row['slug']}.mp4",
                "preview_at": info["newest"],
            }
        )

    clips = [_clip_row(r, db) for r in db.clips(limit=40)]
    # a fila da Revisao vem a parte: os 40 recentes escondiam o que esperava ha mais tempo
    review_queue = [_clip_row(r, db) for r in db.review_queue()]

    logs = []
    for r in db.conn().execute("SELECT ts, slug, level, msg FROM log ORDER BY id DESC LIMIT 60"):
        logs.append(
            {
                "time": time.strftime("%H:%M:%S", time.localtime(r["ts"])),
                "slug": r["slug"],
                "level": r["level"],
                "msg": r["msg"],
            }
        )

    # da tabela de candidatos; "msg" mantem o formato que o painel antigo le
    candidates = [
        {
            "time": time.strftime("%H:%M:%S", time.localtime(c["ts"])),
            "slug": c["slug"],
            "msg": (
                f"candidato @{time.strftime('%H:%M:%S', time.localtime(c['peak_ts'] or c['ts']))} "
                f"score={c['score']} keep={c['keep']} layout={c['layout']} — {c['why'] or ''}"
            ),
            **c,
        }
        for c in db.candidates(limit=40)
    ]

    return {
        "now": time.time(),
        "streams": streams,
        "clips": clips,
        "review_queue": review_queue,
        "logs": logs,
        "candidates": candidates,
        "options": _stream_options(cfg),
        "feedback": db.feedback_stats(),
        "review_pending": db.pending_review(),
        "calibration": _calibration(cfg, db),
        "publish": yt.status(),
        "auto_publish": _auto_publish(cfg),
        "published_today": _published_today(db),
        "cost": {
            "hoje": _cost(cfg, db, _start_of_day()),
            "total": _cost(cfg, db, 0.0),
            "brl": float(cfg["pricing"].get("brl_per_usd", 5.4)),
        },
        "totals": {
            "clips": len(clips),
            "streams_live": sum(1 for s in streams if s["live"]),
        },
    }


def _calibration(cfg: Any, db: DB) -> dict[str, Any]:
    """Sugestao de nota minima a partir dos votos (lance/calibrate.py)."""
    from .calibrate import suggest, votes_from_db

    try:
        current = float((cfg["classify"] or {}).get("min_score", 7.0))
        out = suggest(votes_from_db(db), current)
        out.pop("table", None)
        return {**out, "current": current}
    except Exception:
        return {}


def read_signal(work: Path) -> dict[str, Any] | None:
    from .signal import read

    return read(work, 120)


def _stream_options(cfg: Any) -> dict[str, Any]:
    """O que o painel oferece ao cadastrar uma live: idiomas e templates."""
    from .streams import LANGS, LENGTH_LABELS
    from .templates import names

    return {
        "lengths": LENGTH_LABELS,
        "langs": LANGS,
        "default_lang": str((cfg["asr"] or {}).get("language") or "pt"),
        "templates": names(cfg),
    }


def _auto_publish(cfg: Any) -> dict[str, Any]:
    pub = cfg.data.get("publish") or {}
    return {
        "enabled": bool(pub.get("auto")),
        "min_score": float(pub.get("auto_min_score") or 0.0),
        "privacy": str(pub.get("privacy") or "unlisted"),
    }


def _published_today(db: DB) -> int:
    try:
        row = (
            db.conn()
            .execute(
                "SELECT COUNT(*) AS c FROM clips WHERE published IS NOT NULL"
                " AND json_extract(published,'$.state')='done'"
                " AND json_extract(published,'$.at') >= ?",
                (_start_of_day(),),
            )
            .fetchone()
        )
        return int(row["c"] or 0)
    except Exception:
        return 0


def _start_of_day() -> float:
    t = time.localtime()
    return time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))


def _cost(cfg: Any, db: DB, since: float) -> dict[str, Any]:
    summary = db.cost_summary(since)
    usd = summary["usd"]
    clips = (
        db.conn()
        .execute("SELECT COUNT(*) c FROM clips WHERE created_at >= ?", (since,))
        .fetchone()["c"]
    )
    return {
        **summary,
        "brl": round(usd * float(cfg["pricing"].get("brl_per_usd", 5.4)), 2),
        "clips": int(clips or 0),
        "per_clip_usd": round(usd / clips, 3) if clips else 0.0,
    }
