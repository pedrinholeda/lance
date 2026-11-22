"""Cortar agora: o painel pede, o worker da live pega uma vez e responde."""

from __future__ import annotations

import time


def test_pedido_repetido_vira_o_mesmo(db, stream_id):
    a = db.request_cut("canal")
    b = db.request_cut("canal")
    assert a == b
    assert db.cut_request(a)["state"] == "pending"


def test_worker_pega_uma_vez_e_responde(db, stream_id):
    req = db.request_cut("canal")
    assert db.take_cut("outra") is None
    assert db.take_cut("canal") == req
    assert db.take_cut("canal") is None  # ja esta sendo cortado
    db.finish_cut(req, 42)
    out = db.cut_request(req)
    assert out["state"] == "done" and out["clip_id"] == 42
    # depois de atendido, um pedido novo e outro pedido
    assert db.request_cut("canal") != req


def test_sem_clipe_fica_como_falha_com_motivo(db, stream_id):
    req = db.request_cut("canal")
    db.take_cut("canal")
    db.finish_cut(req, None, "nao saiu clipe")
    out = db.cut_request(req)
    assert out["state"] == "failed" and out["error"] == "nao saiu clipe"


def test_pedido_velho_expira_em_vez_de_cortar_fora_de_hora(db, stream_id):
    db.conn().execute(
        "INSERT INTO cut_requests (slug, requested_at) VALUES (?, ?)",
        ("canal", time.time() - db.CUT_TTL_S - 10),
    )
    assert db.take_cut("canal") is None
    assert db.conn().execute("SELECT state FROM cut_requests").fetchone()["state"] == "expired"
