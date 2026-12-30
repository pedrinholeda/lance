"""Envio que caiu no meio: pode ou nao ter chegado ao YouTube, entao quem decide e o usuario.

Antes, `lance.py enviar` deixava o job preso para sempre, e abrir o lance mandava tudo de
novo sem perguntar: video repetido, publico na hora.
"""

from __future__ import annotations

import time

import pytest

from lance import publish
from lance.publish_report import report

CFG = {
    "publish": {
        "auto": True,
        "ahead": True,
        "privacy": "public",
        "schedule_hours": [12, 18],
        "daily_max": 6,
    }
}


@pytest.fixture
def envios(monkeypatch):
    sent = []

    def fake_upload(path, **kw):
        sent.append(path.name)
        return {"id": "v", "url": "https://youtu.be/x", "title": "t", "account": None}

    monkeypatch.setattr(publish.yt, "upload", fake_upload)
    return sent


@pytest.fixture
def preso(db, stream_id, tmp_path):
    """(clipe, job) que outro processo pegou agora e nunca terminou."""
    path = tmp_path / "c.mp4"
    path.write_bytes(b"x")
    clip = db.add_clip(
        stream_id, score=9.0, path=str(path), review="approved", title="NPC roubou o carro dele"
    )
    job = db.enqueue_publish(clip, "public", time.time() - 3600)
    assert db.claim_job(job)
    return clip, job


def _passam_horas(monkeypatch, horas):
    agora = time.time()
    monkeypatch.setattr(time, "time", lambda: agora + horas * 3600)


def _estado(db):
    return [(j["job"], j["state"]) for j in report(CFG, db)["queue"]]


def test_envio_recente_pode_ser_de_outro_processo(db, preso, envios):
    publish.send_once(db, CFG)
    assert _estado(db) == [(preso[1], "uploading")] and envios == []


def test_envio_interrompido_espera_a_decisao(db, preso, envios, monkeypatch):
    _passam_horas(monkeypatch, 24 * 10)
    # nem enviar, nem a fila automatica mandam de novo; e continua a vista depois de dias
    publish.send_once(db, CFG)
    publish.send_once(db, CFG)
    assert envios == []
    assert _estado(db) == [(preso[1], "interrupted")]


def test_tentar_de_novo_reenvia(db, preso, envios, monkeypatch):
    _passam_horas(monkeypatch, 3)
    publish.run_queue(db, CFG)
    assert db.retry_job(preso[1]) == preso[0]
    publish.run_queue(db, CFG)
    assert envios == ["c.mp4"]


def test_ja_subiu_vira_publicado_sem_enviar(db, preso, envios, monkeypatch):
    clip, job = preso
    assert db.confirm_sent(job) is None  # ainda enviando: nao ha o que confirmar
    _passam_horas(monkeypatch, 3)
    publish.run_queue(db, CFG)
    assert db.confirm_sent(job) == clip
    publish.send_once(db, CFG)
    out = report(CFG, db)
    assert envios == [] and out["queue"] == []
    assert [c["id"] for c in out["published"]] == [clip]


def test_clipe_interrompido_nao_e_trocado_por_repetido(db, stream_id, preso, monkeypatch):
    """O video pode estar no YouTube: um corte do mesmo momento, com nota maior, nao o apaga."""
    from lance.worker import _duplicate_of

    db.update_clip(preso[0], start_ts=1000.0, end_ts=1030.0)
    _passam_horas(monkeypatch, 3)
    publish.run_queue(db, CFG)
    assert _duplicate_of(db, stream_id, 1000.0, 1030.0, 9.9) == ("skip", preso[0])


def test_interrompido_segura_o_horario_dele(db, preso, monkeypatch):
    agora = time.time()
    db.reschedule_job(preso[1], agora + 10 * 3600)
    _passam_horas(monkeypatch, 3)
    publish.run_queue(db, CFG)
    assert publish.taken_slots(db, time.time()) == {agora + 10 * 3600}
