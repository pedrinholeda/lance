"""Tela Publicacao: o relatorio e cancelar/repetir um envio da fila."""

from __future__ import annotations

import json
import time

from lance.publish_report import report


def _cfg(**publish):
    return {"publish": {"auto": False, "privacy": "unlisted", **publish}}


def test_relatorio_separa_prontos_fila_e_publicados(db, stream_id):
    pronto = db.add_clip(stream_id, score=8.0, title="pronto", path="a.mp4", review="approved")
    na_fila = db.add_clip(stream_id, score=7.5, title="na fila", path="b.mp4", review="approved")
    db.add_clip(stream_id, score=6.0, title="pendente", path="c.mp4")
    feito = db.add_clip(
        stream_id,
        score=9.0,
        title="feito",
        path="d.mp4",
        review="approved",
        published={"state": "done", "at": time.time(), "url": "https://youtu.be/x"},
    )
    db.enqueue_publish(na_fila, "unlisted", None)

    out = report(_cfg(auto=True, schedule_hours=[21, 12, 99]), db)
    assert [c["id"] for c in out["ready"]] == [pronto]
    assert [q["clip"] for q in out["queue"]] == [na_fila]
    assert out["queue"][0]["slug"] == "canal"
    assert [p["id"] for p in out["published"]] == [feito]
    assert out["published"][0]["url"] == "https://youtu.be/x"
    assert out["quota"] == {"used_today": 1, "limit": 6}
    assert out["auto"]["hours"] == [12, 21]
    assert out["auto"]["next_slot"] is not None
    # o painel nao mostra caminho de arquivo local
    assert out["account"]["token_path"] is None and out["account"]["client_secret_path"] is None


def test_publicados_vem_todos_para_o_painel_paginar(db, stream_id):
    """So vinham os 30 ultimos: com 45 publicados, 15 sumiam da tela (o painel pagina)."""
    now = time.time()
    for i in range(45):
        db.add_clip(
            stream_id,
            score=8.0,
            title=f"clipe {i}",
            path=f"{i}.mp4",
            review="approved",
            published={"state": "done", "at": now - i * 3600},
        )
    out = report(_cfg(), db)
    assert len(out["published"]) == 45
    assert out["published"][0]["title"] == "clipe 0"  # o mais novo primeiro


def test_tirar_da_fila_volta_para_revisao_e_desfazer_devolve(db, stream_id):
    """Canal > Tirar da fila manda "pending"; o Desfazer manda "approve" de novo."""
    a = db.add_clip(stream_id, score=8.0, title="a", path="a.mp4", review="approved")
    b = db.add_clip(stream_id, score=7.0, title="b", path="b.mp4", review="approved")
    db.set_review(a, "pending")
    assert [c["id"] for c in report(_cfg(), db)["ready"]] == [b]
    assert db.clip(a)["review"] is None
    db.set_review(a, "approved")
    assert [c["id"] for c in report(_cfg(), db)["ready"]] == [a, b]


def test_fila_em_dias_conta_so_quem_pode_sair(db, stream_id):
    """Inicio mostra "fila de N dias": aprovados com titulo / quantos saem por dia."""
    for i in range(7):
        db.add_clip(
            stream_id,
            score=7.0,
            title=f"Moto vira sozinha no GTA parte {i}",
            path=f"{i}.mp4",
            review="approved",
        )
    db.add_clip(stream_id, score=9.0, title="Corte 200215", path="x.mp4", review="approved")
    out = report(_cfg(auto=True, daily_max=3, schedule_hours=[9, 12, 15, 18]), db)["auto"]
    assert (out["waiting"], out["queue_days"]) == (7, 3)  # 3 + 3 + 1
    # menos horarios que o maximo: o que limita e o numero de horarios
    out = report(_cfg(auto=True, daily_max=6, schedule_hours=[12, 18]), db)["auto"]
    assert out["queue_days"] == 4


def test_fila_vazia_e_zero_dias(db, stream_id):
    out = report(_cfg(auto=True, daily_max=6), db)["auto"]
    assert (out["waiting"], out["queue_days"]) == (0, 0)


def test_cancelar_so_envio_que_nao_comecou(db, stream_id):
    clip = db.add_clip(stream_id, score=8.0, path="a.mp4", review="approved")
    job = db.enqueue_publish(clip)
    db.update_clip(clip, published={"state": "queued", "job": job})

    assert db.cancel_job(job) == clip
    assert db.clip(clip)["published"] is None
    assert db.cancel_job(job) is None  # ja cancelado

    outro = db.enqueue_publish(clip)
    assert db.claim_job(outro)  # o supervisor comecou o envio
    assert db.cancel_job(outro) is None
    state = db.conn().execute("SELECT state FROM publish_queue WHERE id=?", (outro,)).fetchone()
    assert state["state"] == "uploading"


def test_repetir_envio_que_desistiu(db, stream_id):
    clip = db.add_clip(stream_id, score=8.0, path="a.mp4", review="approved")
    job = db.enqueue_publish(clip)
    assert db.retry_job(job) is None  # nao falhou
    db.claim_job(job)
    db.finish_job(job, "failed", "cota estourada")

    assert db.retry_job(job) == clip
    row = db.conn().execute("SELECT * FROM publish_queue WHERE id=?", (job,)).fetchone()
    assert row["state"] == "queued" and row["attempts"] == 0 and row["error"] is None
    assert json.loads(db.clip(clip)["published"])["state"] == "queued"
    assert [j["id"] for j in db.due_publish_jobs()] == [job]


def test_envio_que_falhou_nao_aparece_nos_prontos(db, stream_id):
    clip = db.add_clip(stream_id, score=8.0, title="x", path="a.mp4", review="approved")
    job = db.enqueue_publish(clip)
    db.claim_job(job)
    db.finish_job(job, "failed", "cota")
    out = report(_cfg(), db)
    assert [q["state"] for q in out["queue"]] == ["failed"]
    assert out["ready"] == []


def test_marca_de_mudanca_ve_a_fila(db, stream_id):
    clip = db.add_clip(stream_id, score=8.0, path="a.mp4")
    before = db.change_marks()
    db.enqueue_publish(clip)
    assert db.change_marks()["publish"] != before["publish"]
