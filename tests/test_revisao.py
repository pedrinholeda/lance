"""Revisao humana: aprovar ou rejeitar vira o voto que calibra a nota minima."""

from __future__ import annotations

import json


def test_revisao_vira_voto_e_conta_pendentes(db, stream_id):
    a = db.add_clip(stream_id, score=7.0, path="a.mp4")
    b = db.add_clip(stream_id, score=8.0, path="b.mp4")
    assert db.pending_review() == 2
    db.set_review(a, "approved")
    db.set_review(b, "rejected")
    assert db.pending_review() == 0
    assert (db.clip(a)["feedback"], db.clip(a)["review"]) == (1, "approved")
    assert (db.clip(b)["feedback"], db.clip(b)["review"]) == (-1, "rejected")
    db.set_review(b, "pending")
    assert db.clip(b)["review"] is None and db.pending_review() == 1


def test_voto_do_painel_antigo_tambem_decide_a_revisao(db, stream_id):
    a = db.add_clip(stream_id, score=7.0, path="a.mp4")
    db.set_feedback(a, -1)
    assert db.clip(a)["review"] == "rejected"


def test_status_invalido_e_recusado(db, stream_id):
    import pytest

    a = db.add_clip(stream_id, score=7.0, path="a.mp4")
    with pytest.raises(ValueError):
        db.set_review(a, "talvez")


def test_banco_antigo_herda_os_votos(tmp_path):
    import sqlite3

    from lance.db import DB

    path = tmp_path / "velho.db"
    DB(path)  # cria
    c = sqlite3.connect(path)
    c.execute("ALTER TABLE clips DROP COLUMN review")
    c.execute(
        "INSERT INTO clips (stream_id, status, score, feedback, created_at) VALUES (1,'r',7,1,0)"
    )
    c.commit()
    c.close()
    db = DB(path)
    assert db.conn().execute("SELECT review FROM clips").fetchone()["review"] == "approved"
    assert json.dumps(dict(db.conn().execute("SELECT review FROM clips").fetchone()))
