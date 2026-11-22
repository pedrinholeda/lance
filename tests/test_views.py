"""Views do YouTube: atualizar, virar voto na calibracao e nunca passar por cima do voto a mao."""

from __future__ import annotations

import time

from lance import views
from lance.calibrate import votes_from_db

NOW = 2_000_000_000.0


def _pub(db, stream_id, vid, score, age_h, views_n=None, feedback=None):
    cid = db.add_clip(
        stream_id,
        score=score,
        path="a.mp4",
        published={"state": "done", "id": vid, "at": NOW - age_h * 3600},
    )
    if views_n is not None:
        db.conn().execute("UPDATE clips SET views=?, views_at=? WHERE id=?", (views_n, NOW, cid))
    if feedback is not None:
        db.set_feedback(cid, feedback)
    return cid


def test_atualiza_so_o_que_precisa(db, stream_id):
    _pub(db, stream_id, "v1", 8.0, 10)
    _pub(db, stream_id, "v2", 7.0, 10, views_n=50)  # lido agora: espera 6h
    _pub(db, stream_id, "velho", 7.0, 24 * 40)  # publicado ha 40 dias: fora
    asked = []

    def fetch(ids, account=None):
        asked.extend(ids)
        return {"v1": {"views": 1234, "likes": 9}}

    assert views.refresh(db, fetch, now=NOW) == 1
    assert asked == ["v1"]
    row = db.conn().execute("SELECT views FROM clips WHERE score=8.0").fetchone()
    assert row["views"] == 1234


def test_tercos_de_views_viram_voto(db, stream_id):
    for i, v in enumerate([10, 20, 30, 400, 500, 600]):
        _pub(db, stream_id, f"v{i}", 6.0 + i * 0.5, 72, views_n=v)
    out = sorted(views.votes(db, now=NOW))
    assert out == [(6.0, -1), (6.5, -1), (8.0, 1), (8.5, 1)]


def test_recente_e_pouco_clipe_nao_votam(db, stream_id):
    for i in range(6):
        _pub(db, stream_id, f"v{i}", 7.0, 10, views_n=i * 100)  # publicado ha 10h
    assert views.votes(db, now=NOW) == []
    assert views.votes(db, now=NOW + 3 * 86400)  # depois de 48h, vota


def test_voto_a_mao_vence_as_views(db, stream_id):
    for i, v in enumerate([10, 20, 30, 400, 500, 600]):
        _pub(db, stream_id, f"v{i}", 6.0 + i * 0.5, 72, views_n=v)
    _pub(db, stream_id, "mao", 9.0, 72, views_n=5, feedback=1)  # poucas views, mas 👍
    monkey_now = time.time
    try:
        time.time = lambda: NOW  # votes_from_db usa o relogio
        merged = votes_from_db(db)
    finally:
        time.time = monkey_now
    assert (9.0, 1) in merged and (9.0, -1) not in merged
