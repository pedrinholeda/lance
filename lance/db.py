"""Estado compartilhado em SQLite. Um arquivo, WAL, seguro entre threads."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

SCHEMA = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS streams (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    slug        TEXT UNIQUE NOT NULL,
    url         TEXT NOT NULL,
    platform    TEXT NOT NULL,
    title       TEXT,
    status      TEXT NOT NULL DEFAULT 'active',
    created_at  REAL NOT NULL,
    last_seen   REAL
);

CREATE TABLE IF NOT EXISTS clips (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    stream_id   INTEGER NOT NULL REFERENCES streams(id),
    status      TEXT NOT NULL DEFAULT 'rendered',
    score       REAL,
    title       TEXT,
    hook        TEXT,
    caption     TEXT,
    hashtags    TEXT,
    why         TEXT,
    start_ts    REAL,
    end_ts      REAL,
    path        TEXT,
    thumb       TEXT,
    text        TEXT,
    meta        TEXT,
    published   TEXT,
    created_at  REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_clips_status ON clips(status, created_at);
CREATE INDEX IF NOT EXISTS idx_clips_stream ON clips(stream_id, start_ts);

CREATE TABLE IF NOT EXISTS log (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    ts      REAL NOT NULL,
    slug    TEXT,
    level   TEXT,
    msg     TEXT
);

-- todo candidato julgado, aprovado ou nao: o painel mostra o raciocinio do sistema
CREATE TABLE IF NOT EXISTS candidates (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    ts        REAL NOT NULL,
    stream_id INTEGER,
    slug      TEXT,
    peak_ts   REAL,
    score     REAL,
    keep      INTEGER,
    judge     TEXT,
    layout    TEXT,
    why       TEXT,
    signals   TEXT,
    parts     TEXT,
    clip_id   INTEGER,
    gate_score REAL
);
CREATE INDEX IF NOT EXISTS idx_candidates_ts ON candidates (ts);

CREATE TABLE IF NOT EXISTS usage (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          REAL NOT NULL,
    slug        TEXT,
    kind        TEXT NOT NULL,
    cost_usd    REAL NOT NULL,
    detail      TEXT
);

CREATE INDEX IF NOT EXISTS idx_usage_ts ON usage (ts);

CREATE TABLE IF NOT EXISTS publish_queue (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    clip_id     INTEGER NOT NULL REFERENCES clips(id),
    state       TEXT NOT NULL DEFAULT 'queued',
    attempts    INTEGER NOT NULL DEFAULT 0,
    next_try    REAL NOT NULL,
    publish_at  REAL,
    privacy     TEXT,
    error       TEXT,
    created_at  REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_queue_due ON publish_queue (state, next_try);

-- "cortar agora" no painel: o painel pede, o worker da live (outro processo) corta
CREATE TABLE IF NOT EXISTS cut_requests (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    slug        TEXT NOT NULL,
    requested_at REAL NOT NULL,
    state       TEXT NOT NULL DEFAULT 'pending',
    clip_id     INTEGER,
    error       TEXT,
    done_at     REAL,
    at          REAL,
    source      TEXT,
    note        TEXT
);
"""


class DB:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        with self.conn() as c:
            c.executescript(SCHEMA)
            cols = {r[1] for r in c.execute("PRAGMA table_info(clips)")}
            if "feedback" not in cols:
                c.execute("ALTER TABLE clips ADD COLUMN feedback INTEGER")
            for col, kind in (("views", "INTEGER"), ("views_at", "REAL")):
                # views do YouTube (lance/views.py): o que performa ensina a nota
                if col not in cols:
                    c.execute(f"ALTER TABLE clips ADD COLUMN {col} {kind}")
            if "favorite" not in cols:
                # estrela do usuario: "esse e dos bons", separado de aprovar
                c.execute("ALTER TABLE clips ADD COLUMN favorite INTEGER DEFAULT 0")
            if "review" not in cols:
                # revisao humana (painel novo): vazio = pendente. Voto antigo vira decisao
                c.execute("ALTER TABLE clips ADD COLUMN review TEXT")
                c.execute("UPDATE clips SET review='approved' WHERE feedback=1")
                c.execute("UPDATE clips SET review='rejected' WHERE feedback=-1")
            scols = {r[1] for r in c.execute("PRAGMA table_info(streams)")}
            if "template" not in scols:
                c.execute("ALTER TABLE streams ADD COLUMN template TEXT")
            # idioma falado na live e idioma da legenda; vazio = o do config
            for col in ("spoken_lang", "caption_lang", "clip_length", "note", "account"):
                if col not in scols:
                    c.execute(f"ALTER TABLE streams ADD COLUMN {col} TEXT")
            # nota do Jev (o filtro barato) mesmo quando o LLM decide: calibra o filtro
            kcols = {r[1] for r in c.execute("PRAGMA table_info(candidates)")}
            if "gate_score" not in kcols:
                c.execute("ALTER TABLE candidates ADD COLUMN gate_score REAL")
            # cortar num instante do passado (chuva de clipes da Twitch) e de onde veio o pedido
            ccols = {r[1] for r in c.execute("PRAGMA table_info(cut_requests)")}
            for col, kind in (("at", "REAL"), ("source", "TEXT"), ("note", "TEXT")):
                if col not in ccols:
                    c.execute(f"ALTER TABLE cut_requests ADD COLUMN {col} {kind}")

    def conn(self) -> sqlite3.Connection:
        c = getattr(self._local, "conn", None)
        if c is None:
            c = sqlite3.connect(self.path, timeout=30, isolation_level=None)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("PRAGMA busy_timeout=15000")
            self._local.conn = c
        return c

    # -- streams -------------------------------------------------------
    def add_stream(
        self, slug: str, url: str, platform: str, title: str = "", status: str = "active"
    ) -> int:
        """Cadastra (ou reativa) uma live. status 'vod': uma VOD importada, que o supervisor
        nao acompanha (ja nasce assim, sem passar por 'active')."""
        c = self.conn()
        now = time.time()
        c.execute(
            "INSERT INTO streams (slug,url,platform,title,status,created_at,last_seen)"
            " VALUES (?,?,?,?,?,?,?)"
            " ON CONFLICT(slug) DO UPDATE SET url=excluded.url,"
            " platform=excluded.platform, status=excluded.status, last_seen=excluded.last_seen",
            (slug, url, platform, title, status, now, now),
        )
        row = c.execute("SELECT id FROM streams WHERE slug=?", (slug,)).fetchone()
        return int(row["id"])

    def set_account(self, slug: str, account: str | None) -> bool:
        """Conta do YouTube que publica os clipes da live; vazio = a principal."""
        cur = self.conn().execute(
            "UPDATE streams SET account=? WHERE slug=?", ((account or None), slug)
        )
        return cur.rowcount > 0

    def clip_account(self, clip_id: int) -> str | None:
        row = (
            self.conn()
            .execute(
                "SELECT s.account FROM clips c JOIN streams s ON s.id = c.stream_id WHERE c.id=?",
                (clip_id,),
            )
            .fetchone()
        )
        return row["account"] if row else None

    def set_stream_options(self, slug: str, **opts: str | None) -> None:
        """Idioma falado, idioma da legenda e template de uma live. Vazio volta ao padrao."""
        allowed = {"spoken_lang", "caption_lang", "template", "clip_length", "note"}
        extra = set(opts) - allowed
        if extra:
            raise ValueError(f"opcao desconhecida: {', '.join(sorted(extra))}")
        for col, value in opts.items():
            self.conn().execute(f"UPDATE streams SET {col}=? WHERE slug=?", ((value or None), slug))

    def set_template(self, slug: str, template: str | None) -> None:
        self.conn().execute("UPDATE streams SET template=? WHERE slug=?", (template or None, slug))

    def remove_stream(self, slug: str) -> None:
        """Tira a live da lista. Os clipes dela ficam; cadastrar de novo traz de volta."""
        self.conn().execute("UPDATE streams SET status='removed' WHERE slug=?", (slug,))

    def set_stream_status(self, slug: str, status: str) -> None:
        self.conn().execute(
            "UPDATE streams SET status=?, last_seen=? WHERE slug=?",
            (status, time.time(), slug),
        )

    def streams(self, status: str | None = "active") -> list[sqlite3.Row]:
        if status:
            return list(
                self.conn().execute("SELECT * FROM streams WHERE status=? ORDER BY id", (status,))
            )
        return list(self.conn().execute("SELECT * FROM streams ORDER BY id"))

    # -- clips ---------------------------------------------------------
    def add_clip(self, stream_id: int, **fields: Any) -> int:
        c = self.conn()
        fields.setdefault("created_at", time.time())
        for key in ("meta", "published"):
            if isinstance(fields.get(key), (dict, list)):
                fields[key] = json.dumps(fields[key], ensure_ascii=False)
        cols = ",".join(["stream_id", *fields.keys()])
        marks = ",".join(["?"] * (len(fields) + 1))
        cur = c.execute(
            f"INSERT INTO clips ({cols}) VALUES ({marks})",
            (stream_id, *fields.values()),
        )
        return int(cur.lastrowid)

    def update_clip(self, clip_id: int, **fields: Any) -> None:
        for key in ("meta", "published"):
            if isinstance(fields.get(key), (dict, list)):
                fields[key] = json.dumps(fields[key], ensure_ascii=False)
        sets = ",".join(f"{k}=?" for k in fields)
        self.conn().execute(f"UPDATE clips SET {sets} WHERE id=?", (*fields.values(), clip_id))

    def clips(self, status: str | None = None, limit: int = 50) -> list[sqlite3.Row]:
        if status:
            return list(
                self.conn().execute(
                    "SELECT * FROM clips WHERE status=? ORDER BY created_at DESC LIMIT ?",
                    (status, limit),
                )
            )
        return list(
            self.conn().execute("SELECT * FROM clips ORDER BY created_at DESC LIMIT ?", (limit,))
        )

    def clip(self, clip_id: int) -> sqlite3.Row | None:
        return self.conn().execute("SELECT * FROM clips WHERE id=?", (clip_id,)).fetchone()

    # -- feedback ------------------------------------------------------
    def set_feedback(self, clip_id: int, vote: int) -> bool:
        """Voto 👍/👎; tambem decide a revisao (👍 aprovado, 👎 rejeitado, 0 pendente)."""
        if vote not in (-1, 0, 1):
            return False
        review = {1: "approved", -1: "rejected", 0: None}[vote]
        cur = self.conn().execute(
            "UPDATE clips SET feedback=?, review=? WHERE id=?", (vote, review, clip_id)
        )
        return cur.rowcount > 0

    def set_review(self, clip_id: int, status: str) -> bool:
        """Decisao da revisao. Vira o voto que calibra a nota minima (lance/calibrate.py)."""
        votes = {"approved": 1, "rejected": -1, "pending": 0}
        if status not in votes:
            raise ValueError("status: approved, rejected ou pending")
        return self.set_feedback(clip_id, votes[status])

    # situacoes da tela Clipes: o filtro SQL de cada aba
    CLIP_TABS = {
        "revisar": "c.review IS NULL",
        "aprovados": "c.review='approved' AND COALESCE(json_extract(c.published,'$.state'),'')!='done'",
        "publicados": "json_extract(c.published,'$.state')='done'",
        "rejeitados": "c.review='rejected'",
    }

    def clips_by(
        self,
        tab: str,
        slug: str | None = None,
        order: str = "novos",
        limit: int = 200,
        favorites: bool = False,
    ) -> list[sqlite3.Row]:
        """Clipes de uma aba da tela Clipes (com arquivo), de uma live ou de todas."""
        if tab not in self.CLIP_TABS:
            raise ValueError(f"aba: use {', '.join(self.CLIP_TABS)}")
        sql = (
            "SELECT c.* FROM clips c JOIN streams s ON s.id = c.stream_id"
            f" WHERE c.path IS NOT NULL AND {self.CLIP_TABS[tab]}"
        )
        args: list[Any] = []
        if slug:
            sql += " AND s.slug=?"
            args.append(slug)
        if favorites:
            sql += " AND COALESCE(c.favorite, 0)=1"
        sql += " ORDER BY " + (
            "c.score DESC, c.created_at DESC" if order == "nota" else "c.created_at DESC"
        )
        sql += " LIMIT ?"
        args.append(max(1, min(int(limit), 1000)))
        return list(self.conn().execute(sql, args))

    def clip_counts(self, slug: str | None = None) -> dict[str, int]:
        """Quantos clipes em cada aba."""
        out = {}
        for tab, where in self.CLIP_TABS.items():
            sql = (
                "SELECT COUNT(*) FROM clips c JOIN streams s ON s.id = c.stream_id"
                f" WHERE c.path IS NOT NULL AND {where}"
            )
            args = [slug] if slug else []
            if slug:
                sql += " AND s.slug=?"
            out[tab] = int(self.conn().execute(sql, args).fetchone()[0])
        return out

    def set_favorite(self, clip_id: int, on: bool) -> bool:
        """Marca ou desmarca o clipe como favorito."""
        cur = self.conn().execute(
            "UPDATE clips SET favorite=? WHERE id=?", (1 if on else 0, int(clip_id))
        )
        return cur.rowcount > 0

    def review_queue(self, limit: int = 200) -> list[sqlite3.Row]:
        """Clipes esperando revisao, do mais novo ao mais velho (a Revisao do painel)."""
        return list(
            self.conn().execute(
                "SELECT * FROM clips WHERE review IS NULL AND path IS NOT NULL"
                " ORDER BY created_at DESC LIMIT ?",
                (limit,),
            )
        )

    def pending_review(self) -> int:
        row = (
            self.conn()
            .execute("SELECT COUNT(*) n FROM clips WHERE review IS NULL AND path IS NOT NULL")
            .fetchone()
        )
        return int(row["n"] or 0)

    # -- fila de publicacao --------------------------------------------
    def enqueue_publish(
        self, clip_id: int, privacy: str | None = None, publish_at: float | None = None
    ) -> int:
        now = time.time()
        cur = self.conn().execute(
            "INSERT INTO publish_queue (clip_id,state,attempts,next_try,publish_at,privacy,created_at)"
            " VALUES (?,?,?,?,?,?,?)",
            (clip_id, "queued", 0, now, publish_at, privacy, now),
        )
        return int(cur.lastrowid)

    def due_publish_jobs(self, limit: int = 5) -> list[sqlite3.Row]:
        return list(
            self.conn().execute(
                "SELECT * FROM publish_queue WHERE state='queued' AND next_try <= ?"
                " ORDER BY next_try LIMIT ?",
                (time.time(), limit),
            )
        )

    def claim_job(self, job_id: int) -> bool:
        # next_try nao serve para nada durante o envio: guarda quando ele comecou, para
        # interrupt_stale_uploads saber o que parou no meio
        cur = self.conn().execute(
            "UPDATE publish_queue SET state='uploading', next_try=? WHERE id=? AND state='queued'",
            (time.time(), job_id),
        )
        return cur.rowcount > 0

    def reschedule_job(self, job_id: int, publish_at: float | None) -> None:
        self.conn().execute(
            "UPDATE publish_queue SET publish_at=? WHERE id=?", (publish_at, job_id)
        )

    def interrupt_stale_uploads(self, before: float) -> int:
        """Marca como 'interrupted' os envios comecados antes de `before` e nao terminados.

        O processo caiu no meio, e o video pode ou nao ter chegado ao YouTube: reenviar
        sozinho arriscava publicar repetido. Fica esperando o usuario (retry_job ou
        confirm_sent). O prazo existe porque o painel aberto e o `lance.py enviar` podem
        estar enviando ao mesmo tempo.
        """
        c = self.conn()
        msg = "o envio parou no meio: confira no YouTube Studio se o vídeo chegou"
        rows = c.execute(
            "SELECT id, clip_id FROM publish_queue WHERE state='uploading' AND next_try < ?",
            (before,),
        ).fetchall()
        for row in rows:
            c.execute(
                "UPDATE publish_queue SET state='interrupted', error=? WHERE id=?",
                (msg, row["id"]),
            )
            state = {"state": "interrupted", "job": row["id"], "error": msg}
            c.execute(
                "UPDATE clips SET published=? WHERE id=?", (json.dumps(state), row["clip_id"])
            )
        return len(rows)

    def confirm_sent(self, job_id: int) -> int | None:
        """O usuario conferiu: o envio interrompido chegou ao YouTube. Vira publicado (sem
        link, que so o envio completo devolve). Devolve o clipe, ou None."""
        c = self.conn()
        row = c.execute(
            "SELECT * FROM publish_queue WHERE id=? AND state='interrupted'", (job_id,)
        ).fetchone()
        if not row:
            return None
        c.execute("UPDATE publish_queue SET state='done', error=NULL WHERE id=?", (job_id,))
        state = {"state": "done", "at": row["next_try"], "scheduled_for": row["publish_at"]}
        c.execute(
            "UPDATE clips SET published=?, status='published' WHERE id=?",
            (json.dumps(state), row["clip_id"]),
        )
        return int(row["clip_id"])

    def finish_job(
        self, job_id: int, state: str, error: str | None = None, next_try: float | None = None
    ) -> None:
        if next_try is None:
            self.conn().execute(
                "UPDATE publish_queue SET state=?, error=? WHERE id=?", (state, error, job_id)
            )
        else:
            self.conn().execute(
                "UPDATE publish_queue SET state=?, error=?, attempts=attempts+1, next_try=?"
                " WHERE id=?",
                (state, error, next_try, job_id),
            )

    def cancel_job(self, job_id: int) -> int | None:
        """Tira da fila um envio que ainda nao comecou. Devolve o clipe, ou None.

        So 'queued': o supervisor marca 'uploading' com o mesmo guarda, entao um envio ja
        comecado nunca e cancelado pela metade.
        """
        c = self.conn()
        row = c.execute(
            "SELECT clip_id FROM publish_queue WHERE id=? AND state='queued'", (job_id,)
        ).fetchone()
        if not row:
            return None
        cur = c.execute(
            "UPDATE publish_queue SET state='canceled' WHERE id=? AND state='queued'", (job_id,)
        )
        if cur.rowcount == 0:
            return None
        c.execute("UPDATE clips SET published=NULL WHERE id=?", (row["clip_id"],))
        return int(row["clip_id"])

    def retry_job(self, job_id: int) -> int | None:
        """Devolve para a fila um envio que desistiu ou parou no meio, com as tentativas zeradas."""
        c = self.conn()
        row = c.execute(
            "SELECT clip_id FROM publish_queue WHERE id=? AND state IN ('failed','interrupted')",
            (job_id,),
        ).fetchone()
        if not row:
            return None
        c.execute(
            "UPDATE publish_queue SET state='queued', attempts=0, next_try=?, error=NULL"
            " WHERE id=? AND state IN ('failed','interrupted')",
            (time.time(), job_id),
        )
        state = {"state": "queued", "job": job_id, "at": time.time()}
        c.execute("UPDATE clips SET published=? WHERE id=?", (json.dumps(state), row["clip_id"]))
        return int(row["clip_id"])

    # -- cortar agora ---------------------------------------------------
    CUT_TTL_S = 300.0

    def request_cut(
        self,
        slug: str,
        at: float | None = None,
        source: str = "painel",
        note: dict[str, Any] | None = None,
    ) -> int:
        """Pede um corte. Sem `at`, do agora; com `at`, naquele instante do buffer.

        Do painel: se ja ha um pedido esperando para a live, devolve ele.
        """
        c = self.conn()
        if source == "painel":
            row = c.execute(
                "SELECT id FROM cut_requests WHERE slug=? AND state='pending'"
                " AND COALESCE(source, 'painel')='painel' AND requested_at >= ?",
                (slug, time.time() - self.CUT_TTL_S),
            ).fetchone()
            if row:
                return int(row["id"])
        cur = c.execute(
            "INSERT INTO cut_requests (slug, requested_at, at, source, note) VALUES (?,?,?,?,?)",
            (slug, time.time(), at, source, json.dumps(note, ensure_ascii=False) if note else None),
        )
        return int(cur.lastrowid)

    def take_cut(self, slug: str) -> int | None:
        """O worker pega o pedido da live (o mais antigo). Pedido velho demais expira."""
        c = self.conn()
        c.execute(
            "UPDATE cut_requests SET state='expired', done_at=? WHERE state='pending'"
            " AND requested_at < ?",
            (time.time(), time.time() - self.CUT_TTL_S),
        )
        row = c.execute(
            "SELECT id FROM cut_requests WHERE slug=? AND state='pending' ORDER BY id LIMIT 1",
            (slug,),
        ).fetchone()
        if not row:
            return None
        cur = c.execute(
            "UPDATE cut_requests SET state='cutting' WHERE id=? AND state='pending'", (row["id"],)
        )
        return int(row["id"]) if cur.rowcount else None

    def finish_cut(self, req_id: int, clip_id: int | None, error: str | None = None) -> None:
        state = "done" if clip_id else "failed"
        self.conn().execute(
            "UPDATE cut_requests SET state=?, clip_id=?, error=?, done_at=? WHERE id=?",
            (state, clip_id, error, time.time(), req_id),
        )

    def cut_request(self, req_id: int) -> dict[str, Any] | None:
        row = self.conn().execute("SELECT * FROM cut_requests WHERE id=?", (req_id,)).fetchone()
        if not row:
            return None
        out = dict(row)
        try:
            out["note"] = json.loads(out["note"]) if out.get("note") else None
        except ValueError:
            out["note"] = None
        return out

    # -- dedupe por tempo ----------------------------------------------
    def overlapping_clip(self, stream_id: int, start_ts: float, end_ts: float) -> int | None:
        """Id de um clipe existente que divide mais da metade do tempo com este intervalo.

        A metade e do MENOR dos dois: um clipe de 25s inteiro dentro da janela de 60s de
        um candidato e o mesmo momento. Antes a conta usava so a janela, e um clipe curto
        nunca cobria metade dela: o mesmo momento virava clipe de novo.
        """
        rows = (
            self.conn()
            .execute(
                "SELECT id, start_ts, end_ts FROM clips WHERE stream_id=?"
                " AND start_ts IS NOT NULL AND end_ts IS NOT NULL"
                " AND end_ts >= ? AND start_ts <= ?",
                (stream_id, start_ts, end_ts),
            )
            .fetchall()
        )
        span = max(1.0, end_ts - start_ts)
        for row in rows:
            overlap = min(row["end_ts"], end_ts) - max(row["start_ts"], start_ts)
            shorter = min(span, max(1.0, row["end_ts"] - row["start_ts"]))
            if overlap >= 0.5 * shorter:
                return int(row["id"])
        return None

    def feedback_stats(self) -> dict[str, Any]:
        rows = (
            self.conn()
            .execute(
                "SELECT feedback, COUNT(*) n FROM clips WHERE feedback IS NOT NULL "
                "GROUP BY feedback"
            )
            .fetchall()
        )
        counts = {int(r["feedback"]): int(r["n"]) for r in rows}
        good = counts.get(1, 0)
        bad = counts.get(-1, 0)
        rated = good + bad
        return {
            "good": good,
            "bad": bad,
            "rated": rated,
            "precision": round(good / rated, 3) if rated else None,
        }

    # -- log -----------------------------------------------------------
    # -- candidatos ----------------------------------------------------
    def add_candidate(self, **fields: Any) -> int:
        """Grava um candidato julgado. signals e parts viram JSON."""
        fields.setdefault("ts", time.time())
        for key in ("signals", "parts"):
            if isinstance(fields.get(key), dict):
                fields[key] = json.dumps(fields[key], ensure_ascii=False)
        if "keep" in fields:
            fields["keep"] = 1 if fields["keep"] else 0
        cols = ",".join(fields)
        marks = ",".join("?" * len(fields))
        cur = self.conn().execute(
            f"INSERT INTO candidates ({cols}) VALUES ({marks})", tuple(fields.values())
        )
        return int(cur.lastrowid)

    def link_candidate(self, candidate_id: int, clip_id: int) -> None:
        self.conn().execute("UPDATE candidates SET clip_id=? WHERE id=?", (clip_id, candidate_id))

    def candidates(self, slug: str | None = None, limit: int = 40) -> list[dict[str, Any]]:
        """Os mais recentes primeiro, com signals e parts ja como dict."""
        sql = "SELECT * FROM candidates"
        args: list[Any] = []
        if slug:
            sql += " WHERE slug=?"
            args.append(slug)
        sql += " ORDER BY id DESC LIMIT ?"
        args.append(max(1, min(500, int(limit))))
        out = []
        for row in self.conn().execute(sql, args):
            item = dict(row)
            item["keep"] = bool(item["keep"])
            for key in ("signals", "parts"):
                try:
                    item[key] = json.loads(item[key]) if item[key] else {}
                except ValueError:
                    item[key] = {}
            out.append(item)
        return out

    def change_marks(self) -> dict[str, str]:
        """Marcas baratas do que mudou: o painel (outro processo) ve o worker escrever.

        Uma marca por assunto; se ela muda, o painel recarrega so aquilo.
        """
        c = self.conn()
        cand = c.execute("SELECT COALESCE(MAX(id), 0) m FROM candidates").fetchone()["m"]
        clips = c.execute(
            "SELECT COUNT(*) n, COALESCE(MAX(id), 0) m, "
            "COALESCE(SUM(CASE WHEN review IS NULL THEN 1 ELSE 0 END), 0) p FROM clips"
        ).fetchone()
        recent = c.execute(
            "SELECT id, review, hook, start_ts, end_ts, published FROM clips "
            "ORDER BY id DESC LIMIT 60"
        ).fetchall()
        streams = c.execute(
            "SELECT slug, status, spoken_lang, caption_lang, template FROM streams ORDER BY id"
        ).fetchall()
        log = c.execute("SELECT COALESCE(MAX(id), 0) m FROM log").fetchone()["m"]
        jobs = c.execute(
            "SELECT id, state, attempts FROM publish_queue ORDER BY id DESC LIMIT 60"
        ).fetchall()
        return {
            "publish": str(hash(tuple(map(tuple, jobs)))),
            "candidates": str(cand),
            "clips": f"{clips['n']}:{clips['m']}:{clips['p']}:{hash(tuple(map(tuple, recent)))}",
            "streams": str(hash(tuple(map(tuple, streams)))),
            "log": str(log),
        }

    def log(self, slug: str | None, level: str, msg: str) -> None:
        self.conn().execute(
            "INSERT INTO log (ts,slug,level,msg) VALUES (?,?,?,?)",
            (time.time(), slug, level, msg[:2000]),
        )

    # -- custo ---------------------------------------------------------
    def add_usage(self, slug: str | None, kind: str, cost_usd: float, detail: Any = None) -> None:
        self.conn().execute(
            "INSERT INTO usage (ts,slug,kind,cost_usd,detail) VALUES (?,?,?,?,?)",
            (
                time.time(),
                slug,
                kind,
                float(cost_usd),
                json.dumps(detail, ensure_ascii=False) if detail else None,
            ),
        )

    def cost_summary(self, since: float = 0.0) -> dict[str, Any]:
        rows = (
            self.conn()
            .execute(
                "SELECT slug, kind, SUM(cost_usd) AS total, COUNT(*) AS n "
                "FROM usage WHERE ts >= ? GROUP BY slug, kind",
                (since,),
            )
            .fetchall()
        )
        total = 0.0
        by_kind: dict[str, float] = {}
        by_stream: dict[str, float] = {}
        calls = 0
        for r in rows:
            total += r["total"] or 0.0
            by_kind[r["kind"]] = by_kind.get(r["kind"], 0.0) + (r["total"] or 0.0)
            if r["slug"]:
                by_stream[r["slug"]] = by_stream.get(r["slug"], 0.0) + (r["total"] or 0.0)
            calls += r["n"] or 0
        return {
            "usd": round(total, 4),
            "calls": calls,
            "by_kind": {k: round(v, 4) for k, v in by_kind.items()},
            "by_stream": {k: round(v, 4) for k, v in by_stream.items()},
        }
