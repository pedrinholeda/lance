"""Titulo, legenda e hashtags do post editados na Revisao."""

from __future__ import annotations

import json

import pytest

from lance.post_text import hashtags, update_post


def _clip(db, stream_id, tmp_path, **fields):
    mp4 = tmp_path / "c.mp4"
    mp4.write_bytes(b"x")
    mp4.with_suffix(".json").write_text(
        json.dumps({"title": "velho", "edit": {}}), encoding="utf-8"
    )
    return db.add_clip(
        stream_id, score=8.0, path=str(mp4), title="velho", caption="c", hashtags="#a", **fields
    ), mp4


def test_muda_banco_txt_e_json(db, stream_id, tmp_path):
    cid, mp4 = _clip(db, stream_id, tmp_path)
    out = update_post(
        db,
        cid,
        {"title": "  O NPC   surtou ", "caption": "linha 1\nlinha 2", "hashtags": "gta6, #Cortes"},
    )
    assert out["title"] == "O NPC surtou"
    row = db.clip(cid)
    assert row["title"] == "O NPC surtou" and row["hashtags"] == "#gta6 #Cortes"
    assert row["caption"] == "linha 1\nlinha 2"
    assert mp4.with_suffix(".txt").read_text(encoding="utf-8").startswith("O NPC surtou\n\nlinha 1")
    rec = json.loads(mp4.with_suffix(".json").read_text(encoding="utf-8"))
    assert (
        rec["title"] == "O NPC surtou" and rec["hashtags"] == ["#gta6", "#Cortes"] and "edit" in rec
    )


def test_so_o_que_veio_muda(db, stream_id, tmp_path):
    cid, _ = _clip(db, stream_id, tmp_path)
    update_post(db, cid, {"caption": "nova"})
    row = db.clip(cid)
    assert row["title"] == "velho" and row["caption"] == "nova" and row["hashtags"] == "#a"


@pytest.mark.parametrize(
    "changes, msg",
    [
        ({"title": ""}, "vazio"),
        ({"title": "x" * 101}, "100"),
        ({"hashtags": "#ok #não-vale"}, "invalida"),
        ({"hashtags": " ".join(f"#t{i}" for i in range(16))}, "maximo"),
        ({"title": 5}, "texto"),
    ],
)
def test_recusa_o_que_o_youtube_nao_aceita(db, stream_id, tmp_path, changes, msg):
    cid, _ = _clip(db, stream_id, tmp_path)
    with pytest.raises(ValueError, match=msg):
        update_post(db, cid, changes)


def test_publicado_nao_muda(db, stream_id, tmp_path):
    cid, _ = _clip(db, stream_id, tmp_path, published={"state": "done"})
    with pytest.raises(ValueError, match="publicado"):
        update_post(db, cid, {"title": "novo"})


def test_hashtags_sem_repetir():
    assert hashtags("#GTA gta #cortes") == ["#GTA", "#cortes"]
    assert hashtags(["gta6"]) == ["#gta6"]
