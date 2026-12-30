"""Publicar com o PC desligado: a fila sobe antes, ja agendada no YouTube (publishAt).

Antes, cada clipe so era enviado na hora do horario, entao o lance precisava estar aberto
em todos os horarios do dia.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta

from lance import publish


def _at(hour: int, minute: int = 5, days: int = 0) -> float:
    base = datetime.now().replace(hour=hour, minute=minute, second=0, microsecond=0)
    return (base + timedelta(days=days)).timestamp()


def _cfg(**pub):
    return {
        "publish": {
            "auto": True,
            "ahead": True,
            "privacy": "public",
            "schedule_hours": [12, 18],
            "daily_max": 6,
            **pub,
        }
    }


def _clip(db, stream_id, tmp_path, score):
    path = tmp_path / f"c{score}-{time.time_ns()}.mp4"
    path.write_bytes(b"x")
    return db.add_clip(
        stream_id, score=score, path=str(path), review="approved", title=f"Clipe com nota {score}"
    )


def _jobs(db):
    rows = db.conn().execute("SELECT clip_id, publish_at, privacy FROM publish_queue").fetchall()
    return sorted((r["publish_at"], r["clip_id"], r["privacy"]) for r in rows)


def test_agenda_os_proximos_horarios_de_uma_vez(db, stream_id, tmp_path):
    medio = _clip(db, stream_id, tmp_path, 8.0)
    melhor = _clip(db, stream_id, tmp_path, 9.0)
    pior = _clip(db, stream_id, tmp_path, 7.0)
    out = publish.schedule_ahead(db, _cfg(), now=_at(10))
    assert [c for c, _ in out] == [melhor, medio, pior]
    # hoje 12h e 18h, amanha 12h; tudo publico na hora marcada
    assert _jobs(db) == [
        (_at(12, 0), melhor, "public"),
        (_at(18, 0), medio, "public"),
        (_at(12, 0, days=1), pior, "public"),
    ]
    # rodar de novo nao agenda o mesmo horario duas vezes
    assert publish.schedule_ahead(db, _cfg(), now=_at(10, 30)) == []
    assert len(_jobs(db)) == 3


def _uploaded(db, at):
    """O que o run_queue faz depois de subir: job feito, clipe publicado e agendado."""
    for job in db.conn().execute("SELECT * FROM publish_queue WHERE state='queued'").fetchall():
        db.finish_job(job["id"], "done")
        state = {"state": "done", "at": at, "scheduled_for": job["publish_at"]}
        db.update_clip(job["clip_id"], published=state)


def test_respeita_a_cota_de_envios_do_dia(db, stream_id, tmp_path):
    for score in (9.0, 8.5, 8.0, 7.5, 7.0):
        _clip(db, stream_id, tmp_path, score)
    assert len(publish.schedule_ahead(db, _cfg(daily_max=2), now=_at(10))) == 2
    _uploaded(db, _at(10))
    # a cota e de envios: os dois de hoje ja gastaram, amanha cabem mais
    assert publish.schedule_ahead(db, _cfg(daily_max=2), now=_at(11)) == []
    assert len(publish.schedule_ahead(db, _cfg(daily_max=2), now=_at(10, days=1))) == 2


def test_nao_agenda_horario_em_cima_da_hora(db, stream_id, tmp_path):
    _clip(db, stream_id, tmp_path, 9.0)
    ((_, slot),) = publish.schedule_ahead(db, _cfg(), now=_at(11, 50))
    assert slot == _at(18, 0)  # o das 12h esta a 10 minutos: nao da tempo de subir


def test_sem_publico_ou_desligado_fica_no_jeito_antigo(db, stream_id, tmp_path):
    """O YouTube publica o agendado como publico; nao listado ou privado sai na hora."""
    _clip(db, stream_id, tmp_path, 9.0)
    assert publish.schedule_ahead(db, _cfg(privacy="unlisted"), now=_at(10)) == []
    assert publish.schedule_ahead(db, _cfg(ahead=False), now=_at(10)) == []
    assert publish.schedule_ahead(db, _cfg(auto=False), now=_at(10)) == []
    assert publish.ahead_on(_cfg()) and not publish.ahead_on(_cfg(privacy="unlisted"))
    assert _jobs(db) == []


def test_envio_agendado_sobe_privado_com_publish_at(db, stream_id, tmp_path, monkeypatch):
    clip = _clip(db, stream_id, tmp_path, 9.0)
    sent = {}

    def fake_upload(path, **kw):
        sent.update(kw)
        return {"id": "v1", "url": "https://youtu.be/v1", "title": "t", "account": None}

    monkeypatch.setattr(publish.yt, "upload", fake_upload)
    now = time.time()
    slot = now + 6 * 3600
    db.enqueue_publish(clip, "public", slot)
    publish.run_queue(db, _cfg())
    assert sent["privacy"] == "private" and sent["publish_at"] == publish._iso(slot)
    # enviado e agendado: o horario fica ocupado e nao entra outro nele
    assert slot in publish.taken_slots(db, now)


def test_enviar_uma_vez_agenda_sobe_tudo_e_termina(db, stream_id, tmp_path, monkeypatch):
    """Ligar o PC: o lance abre, envia o que tiver ja agendado e fecha."""
    for score in (9.0, 8.0):
        _clip(db, stream_id, tmp_path, score)
    sent = []

    def fake_upload(path, **kw):
        sent.append(kw["publish_at"])
        return {"id": f"v{len(sent)}", "url": "https://youtu.be/x", "title": "t", "account": None}

    monkeypatch.setattr(publish.yt, "upload", fake_upload)
    out = publish.send_once(db, _cfg())
    assert out == {"scheduled": 2, "sent": 2, "failed": 0}
    assert all(sent)  # os dois subiram agendados
    left = db.conn().execute("SELECT COUNT(*) n FROM publish_queue WHERE state='queued'")
    assert left.fetchone()["n"] == 0


def test_enviar_uma_vez_para_quando_o_envio_falha(db, stream_id, tmp_path, monkeypatch):
    _clip(db, stream_id, tmp_path, 9.0)

    def broken(path, **kw):
        raise RuntimeError("sem internet")

    monkeypatch.setattr(publish.yt, "upload", broken)
    out = publish.send_once(db, _cfg())
    # falhou uma vez: fica na fila para a proxima abertura, sem ficar tentando sem fim
    assert out == {"scheduled": 1, "sent": 0, "failed": 1}


def test_canal_mostra_os_horarios_livres_quando_agenda(db, stream_id, tmp_path):
    _clip(db, stream_id, tmp_path, 9.0)
    publish.schedule_ahead(db, _cfg(daily_max=1), now=_at(10))
    # 12h hoje ja ocupado; hoje so cabia 1, entao o proximo livre e amanha
    assert publish.free_slots(db, _cfg(daily_max=1), 2, now=_at(10)) == [
        _at(12, 0, days=1),
        _at(12, 0, days=2),
    ]


def test_horario_perdido_vai_para_o_proximo_livre(db, stream_id, tmp_path, monkeypatch):
    """PC desligado por dias: os atrasados saiam todos publicos de uma vez, ao ligar."""
    sent = []

    def fake_upload(path, **kw):
        sent.append((kw["privacy"], kw["publish_at"]))
        return {"id": f"v{len(sent)}", "url": "https://youtu.be/x", "title": "t", "account": None}

    monkeypatch.setattr(publish.yt, "upload", fake_upload)
    now = time.time()
    for days in (1, 2, 3):
        clip = _clip(db, stream_id, tmp_path, 9.0)
        db.enqueue_publish(clip, "public", now - days * 86400)
    publish.run_queue(db, _cfg())
    assert [p for p, _ in sent] == ["private"] * 3
    horarios = [at for _, at in sent]
    assert len(set(horarios)) == 3 and min(horarios) > publish._iso(now)


def test_publicar_a_mao_continua_saindo_na_hora(db, stream_id, tmp_path, monkeypatch):
    sent = []

    def fake_upload(path, **kw):
        sent.append((kw["privacy"], kw["publish_at"]))
        return {"id": "v", "url": "https://youtu.be/x", "title": "t", "account": None}

    monkeypatch.setattr(publish.yt, "upload", fake_upload)
    publish.enqueue(db, _cfg(), _clip(db, stream_id, tmp_path, 9.0))
    publish.run_queue(db, _cfg())
    assert sent == [("public", None)]
