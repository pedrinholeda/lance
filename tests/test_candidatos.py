"""Candidatos em tabela propria: o painel novo le estruturado, o antigo continua igual."""

from __future__ import annotations

from lance.dashboard import snapshot
from pipeline.config import Config


def _cand(db, stream_id, **extra):
    base = dict(
        stream_id=stream_id,
        slug="canal",
        peak_ts=1000.0,
        score=7.5,
        keep=True,
        judge="llm",
        layout="pip",
        why="reacao forte",
        signals={"loudness": 2.1, "chat": 1.4, "cam": 3.2},
        parts={"gancho": 8.0},
    )
    return db.add_candidate(**{**base, **extra})


def test_grava_le_e_liga_ao_clipe(db, stream_id):
    cid = _cand(db, stream_id)
    _cand(db, stream_id, score=3.0, keep=False, why="fala generica")
    clip = db.add_clip(stream_id, score=7.5)
    db.link_candidate(cid, clip)
    rows = db.candidates()
    assert [r["score"] for r in rows] == [3.0, 7.5]  # mais recente primeiro
    assert rows[1]["keep"] is True and rows[1]["clip_id"] == clip
    assert rows[1]["signals"]["cam"] == 3.2 and rows[1]["parts"] == {"gancho": 8.0}
    assert db.candidates(slug="outro") == []


def test_painel_antigo_le_o_mesmo_formato(db, stream_id):
    _cand(db, stream_id)
    out = snapshot(Config.load(), db)["candidates"][0]
    assert "score=7.5 keep=True layout=pip" in out["msg"]
    assert out["why"] == "reacao forte" and out["judge"] == "llm"


def test_limpeza_tira_candidato_velho(db, stream_id):
    import time

    from lance.maintenance import purge

    _cand(db, stream_id, ts=time.time() - 400 * 86400)
    _cand(db, stream_id)
    cfg = Config.load()
    purge(cfg, db)
    assert len(db.candidates()) == 1
