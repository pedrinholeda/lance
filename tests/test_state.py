"""Estado: banco, dedupe por tempo, cadastro de lives, sessão do painel e fila."""

from __future__ import annotations

import time

from lance.auth import Auth, hash_password, verify_password
from lance.publish import next_slot, should_auto_publish
from lance.ring import RingBuffer
from lance.streams import add, make_slug


def test_clipe_sobreposto_e_detectado(db, stream_id):
    db.add_clip(stream_id, start_ts=100.0, end_ts=130.0, score=8.0)
    assert db.overlapping_clip(stream_id, 105.0, 135.0) is not None
    assert db.overlapping_clip(stream_id, 200.0, 230.0) is None


def test_slug_vem_da_url():
    assert make_slug("https://www.twitch.tv/Gaules/", "twitch") == "gaules"
    assert make_slug("https://www.youtube.com/watch?v=abcdef123", "youtube") == "yt-abcdef123"


def test_cadastro_aceita_link_sem_http_e_recusa_texto(db):
    # antes recusava "twitch.tv/canal": a pessoa colava sem https e nao conseguia cadastrar
    slug, _ = add(db, "twitch.tv/canal")
    assert slug == "canal"
    try:
        add(db, "nao e link nenhum")
    except ValueError:
        return
    raise AssertionError("deveria recusar")


def test_senha_e_sessao(tmp_path):
    stored = hash_password("segredo-forte")
    assert verify_password("segredo-forte", stored)
    assert not verify_password("errada", stored)

    auth = Auth(tmp_path / "panel_auth.json")
    token = auth.issue()
    assert auth.validate(token)
    assert not auth.validate(token + "x")


def test_bloqueio_apos_tentativas(tmp_path):
    auth = Auth(tmp_path / "panel_auth.json")
    auth.set_password("segredo-forte")
    for _ in range(5):
        auth.login("1.2.3.4", "errada")
    ok, msg = auth.login("1.2.3.4", "segredo-forte")
    assert not ok and "tentativas" in msg


def test_auto_publicacao_respeita_a_nota():
    cfg = {"publish": {"auto": True, "auto_min_score": 7.5}}
    assert should_auto_publish(cfg, 8.0) == (True, 7.5)
    assert should_auto_publish(cfg, 7.0) == (False, 7.5)
    assert should_auto_publish({"publish": {"auto": False}}, 10) == (False, 0.0)


def test_proximo_horario_de_postagem():
    assert next_slot({"publish": {"schedule_hours": []}}) is None
    now = time.time()
    slot = next_slot({"publish": {"schedule_hours": [19]}}, now)
    assert now < slot <= now + 24 * 3600 + 90


def test_ring_mantem_so_os_ultimos_segmentos(tmp_path):
    ring = RingBuffer(tmp_path / "ring", keep_seconds=60, segment_seconds=6)
    for i in range(30):
        (ring.root / f"seg_{i:08d}.ts").write_bytes(b"x")
    ring.gc()
    segs = ring.segments()
    assert len(segs) == 14  # 60/6 + 4 de folga
    assert segs[-1].name == "seg_00000029.ts"


def test_envio_interrompido_volta_para_a_fila(db, stream_id):
    clip_id = db.add_clip(stream_id, path="x.mp4", score=8.0)
    job = db.enqueue_publish(clip_id, publish_at=None)
    assert db.claim_job(job)  # o processo pegou o job e caiu no meio do upload
    assert db.due_publish_jobs() == []  # preso: ninguem mais o pega

    assert db.requeue_stuck_uploads() == 1
    due = db.due_publish_jobs()
    assert [j["id"] for j in due] == [job]
    assert "caiu" in due[0]["error"]
