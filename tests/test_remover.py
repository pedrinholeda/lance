"""Tirar uma live da lista e apagar um clipe que nao ficou bom."""

from __future__ import annotations

import pytest

from lance.dashboard import snapshot
from lance.maintenance import clip_files, delete_clip


def _clip(db, stream_id, tmp_path, **fields):
    mp4 = tmp_path / "out" / "canal_120000_070.mp4"
    mp4.parent.mkdir(parents=True, exist_ok=True)
    for f in clip_files(mp4):
        f.write_bytes(b"x" * 10)
    return db.add_clip(stream_id, path=str(mp4), score=7.0, **fields), mp4


def test_apagar_clipe_tira_os_arquivos_e_o_registro(db, stream_id, tmp_path):
    cid, mp4 = _clip(db, stream_id, tmp_path)
    db.conn().execute(
        "INSERT INTO publish_queue (clip_id,state,attempts,next_try,created_at)"
        " VALUES (?,'queued',0,0,0)",
        (cid,),
    )
    out = delete_clip(db, cid)
    assert out["bytes_freed"] == 10 * len(clip_files(mp4))
    assert not any(f.exists() for f in clip_files(mp4))
    assert db.clip(cid) is None
    assert db.conn().execute("SELECT COUNT(*) FROM publish_queue").fetchone()[0] == 0


def test_nao_apaga_durante_o_envio_nem_clipe_que_nao_existe(db, stream_id, tmp_path):
    cid, mp4 = _clip(db, stream_id, tmp_path, published={"state": "uploading"})
    with pytest.raises(ValueError, match="enviado"):
        delete_clip(db, cid)
    assert mp4.exists()
    with pytest.raises(ValueError, match="nao existe"):
        delete_clip(db, 999)


def test_remover_live_tira_da_lista_e_mantem_os_clipes(db, stream_id, tmp_path):
    from pipeline.config import Config

    cid, _ = _clip(db, stream_id, tmp_path)
    db.remove_stream("canal")
    assert db.streams("active") == []
    assert db.clip(cid) is not None
    cfg = Config.load()
    assert all(s["slug"] != "canal" for s in snapshot(cfg, db)["streams"])
    # cadastrar de novo traz de volta
    db.add_stream("canal", "https://www.twitch.tv/canal", "twitch")
    assert [r["slug"] for r in db.streams("active")] == ["canal"]
