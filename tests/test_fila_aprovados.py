"""Publicar sozinho como fila de aprovados.

Antes: o clipe novo com nota alta ia direto para o YouTube, sem passar pela Revisao; os
aprovados nunca saiam sozinhos; e com horario marcado todos pegavam o mesmo horario.
"""

from __future__ import annotations

import time
from datetime import datetime

from lance import publish


def _at(hour: int, minute: int = 5) -> float:
    return datetime.now().replace(hour=hour, minute=minute, second=0, microsecond=0).timestamp()


def _cfg(**pub):
    return {"publish": {"auto": True, "privacy": "public", "schedule_hours": [12, 18], **pub}}


def _clip(db, stream_id, tmp_path, score, review="approved", **kw):
    path = tmp_path / f"c{score}-{review}-{time.time_ns()}.mp4"
    path.write_bytes(b"x")
    kw.setdefault("title", f"Clipe com nota {score}")
    return db.add_clip(stream_id, score=score, path=str(path), review=review, **kw)


def test_no_horario_sai_o_aprovado_de_nota_mais_alta(db, stream_id, tmp_path):
    _clip(db, stream_id, tmp_path, 7.0)
    best = _clip(db, stream_id, tmp_path, 9.0)
    _clip(db, stream_id, tmp_path, 9.5, review=None)  # na Revisao: nao sai
    _clip(db, stream_id, tmp_path, 9.8, review="rejected")
    marker = tmp_path / "auto.json"

    assert publish.auto_tick(db, _cfg(), marker, now=_at(12)) == best
    (job,) = db.conn().execute("SELECT * FROM publish_queue").fetchall()
    assert job["clip_id"] == best and job["privacy"] == "public"
    # o mesmo horario nao manda outro, nem depois de reiniciar (marcador no disco)
    assert publish.auto_tick(db, _cfg(), marker, now=_at(12, 40)) is None
    # fora do horario (mais de 1h depois), nada
    assert publish.auto_tick(db, _cfg(), marker, now=_at(14)) is None


def test_um_por_horario_e_respeita_o_maximo_do_dia(db, stream_id, tmp_path):
    for score in (9.0, 8.5, 8.0):
        _clip(db, stream_id, tmp_path, score)
    marker = tmp_path / "auto.json"
    cfg = _cfg(daily_max=1)
    assert publish.auto_tick(db, cfg, marker, now=_at(12)) is not None
    # o das 18h ja passaria do maximo (1 na fila hoje)
    assert publish.auto_tick(db, cfg, marker, now=_at(18)) is None
    assert db.conn().execute("SELECT COUNT(*) n FROM publish_queue").fetchone()["n"] == 1


def test_desligado_ou_sem_aprovado_nao_faz_nada(db, stream_id, tmp_path):
    marker = tmp_path / "auto.json"
    _clip(db, stream_id, tmp_path, 9.0)
    assert publish.auto_tick(db, _cfg(auto=False), marker, now=_at(12)) is None
    db2_marker = tmp_path / "b.json"
    db.conn().execute("UPDATE clips SET review='rejected'")
    assert publish.auto_tick(db, _cfg(), db2_marker, now=_at(12)) is None


def test_sem_horario_marcado_usa_seis_por_dia_espalhados():
    assert publish.auto_hours({"publish": {"auto": True}}) == [9, 12, 15, 18, 20, 22]
    assert publish.auto_hours({"publish": {"schedule_hours": [21, 9, 99]}}) == [9, 21]


def test_publicar_a_mao_sai_na_hora_mesmo_com_horarios(db, stream_id, tmp_path):
    clip = _clip(db, stream_id, tmp_path, 8.0)
    state = publish.enqueue(db, _cfg(), clip)
    assert state["scheduled_for"] is None


def test_clipe_novo_nao_vai_sozinho_para_o_youtube():
    import inspect

    from lance import worker

    assert "publish_clip(" not in inspect.getsource(worker)


def test_pula_clipe_sem_titulo_de_verdade(db, stream_id, tmp_path):
    """O 1o da fila real era o #66, nota 9.7, titulo "Corte 200215": sairia publico assim."""
    _clip(db, stream_id, tmp_path, 9.7, title="Corte 200215")
    _clip(db, stream_id, tmp_path, 9.5, title="")
    ok = _clip(db, stream_id, tmp_path, 8.0, title="Corte de cabelo do streamer")
    assert [r["id"] for r in publish.next_in_line(db, 6)] == [ok]


def test_horario_de_cada_um_da_fila():
    """Canal mostra quando cada aprovado sai: pula o horario passado e respeita o maximo do dia."""
    cfg = _cfg(schedule_hours=[9, 12, 15, 18], daily_max=3)
    slots = publish.upcoming_slots(cfg, sent=1, n=4, now=_at(11))
    hours = [(datetime.fromtimestamp(s).day, datetime.fromtimestamp(s).hour) for s in slots]
    today = datetime.fromtimestamp(_at(11)).day
    # hoje ja saiu 1: sobram 2 (12h e 15h); amanha recomeca as 9h
    assert [h for _, h in hours] == [12, 15, 9, 12]
    assert [d == today for d, _ in hours] == [True, True, False, False]
    assert publish.upcoming_slots(_cfg(auto=False), sent=0, n=3, now=_at(11)) == []


def _three(db, stream_id, tmp_path):
    """Antigo de nota alta, do meio com nota baixa e novo com nota media."""
    antigo = _clip(db, stream_id, tmp_path, 9.0)
    meio = _clip(db, stream_id, tmp_path, 7.0)
    novo = _clip(db, stream_id, tmp_path, 8.0)
    for i, cid in enumerate((antigo, meio, novo)):
        db.conn().execute("UPDATE clips SET created_at=? WHERE id=?", (1000.0 + i, cid))
    db.conn().commit()
    return antigo, meio, novo


def test_ordem_da_fila_nota_novos_ou_antigos(db, stream_id, tmp_path):
    antigo, meio, novo = _three(db, stream_id, tmp_path)
    ids = lambda order: [r["id"] for r in publish.next_in_line(db, 3, order)]  # noqa: E731
    assert ids("nota") == [antigo, novo, meio]
    assert ids("novos") == [novo, meio, antigo]
    assert ids("antigos") == [antigo, meio, novo]
    # valor estranho no config: volta para a nota
    assert publish.queue_order({"publish": {"order": "xyz"}}) == "nota"
    assert publish.queue_order({"publish": {}}) == "nota"


def test_no_horario_sai_o_primeiro_da_ordem_escolhida(db, stream_id, tmp_path):
    _, _, novo = _three(db, stream_id, tmp_path)
    marker = tmp_path / "auto.json"
    assert publish.auto_tick(db, _cfg(order="novos"), marker, now=_at(12)) == novo
