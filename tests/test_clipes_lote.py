"""Tela Clipes: abas por situacao e acoes em varios clipes de uma vez."""

from __future__ import annotations

import json

import pytest

from tests.test_server import JSON, panel  # noqa: F401  (fixture do painel)


def _clips(db, stream_id, tmp_path, n):
    ids = []
    for i in range(n):
        mp4 = tmp_path / f"c{i}.mp4"
        mp4.write_bytes(b"x")
        ids.append(db.add_clip(stream_id, path=str(mp4), score=6.0 + i, created_at=1000.0 + i))
    return ids


def test_abas_separam_revisar_aprovados_publicados_e_rejeitados(db, stream_id, tmp_path):
    a, b, c, d = _clips(db, stream_id, tmp_path, 4)
    db.set_review(b, "approved")
    db.set_review(c, "approved")
    db.update_clip(c, published=json.dumps({"state": "done"}))
    db.set_review(d, "rejected")
    assert [r["id"] for r in db.clips_by("revisar")] == [a]
    assert [r["id"] for r in db.clips_by("aprovados")] == [b]
    assert [r["id"] for r in db.clips_by("publicados")] == [c]
    assert [r["id"] for r in db.clips_by("rejeitados")] == [d]
    assert db.clip_counts() == {"revisar": 1, "aprovados": 1, "publicados": 1, "rejeitados": 1}
    assert db.clips_by("aprovados", slug="outra") == []
    with pytest.raises(ValueError):
        db.clips_by("tudo")


def test_ordem_por_nota(db, stream_id, tmp_path):
    ids = _clips(db, stream_id, tmp_path, 3)
    assert [r["id"] for r in db.clips_by("revisar", order="nota")] == ids[::-1]


def test_aprovar_e_apagar_varios_pelo_painel(panel, db, stream_id, tmp_path):  # noqa: F811
    a, b, c = _clips(db, stream_id, tmp_path, 3)
    status, body, _ = panel["request"](
        "POST", "/api/clips/bulk", {"ids": [a, b], "action": "approve"}, JSON
    )
    assert status == 200 and json.loads(body)["done"] == 2
    status, body, _ = panel["request"]("GET", "/api/clips?tab=aprovados")
    data = json.loads(body)
    assert {x["id"] for x in data["clips"]} == {a, b} and data["counts"]["revisar"] == 1
    status, body, _ = panel["request"](
        "POST", "/api/clips/bulk", {"ids": [c], "action": "delete"}, JSON
    )
    assert status == 200 and db.clip(c) is None


def test_lote_recusa_acao_e_estilo_desconhecidos(panel, db, stream_id, tmp_path):  # noqa: F811
    (a,) = _clips(db, stream_id, tmp_path, 1)
    status, _, _ = panel["request"]("POST", "/api/clips/bulk", {"ids": [a], "action": "voar"}, JSON)
    assert status == 400
    status, body, _ = panel["request"](
        "POST", "/api/clips/bulk", {"ids": [a], "action": "style", "template": "nao-existe"}, JSON
    )
    assert status == 400 and "estilo" in json.loads(body)["error"]
    status, _, _ = panel["request"](
        "POST", "/api/clips/bulk", {"ids": [], "action": "approve"}, JSON
    )
    assert status == 400


def test_compilado_dos_escolhidos_segue_a_ordem_da_live(db, stream_id, tmp_path, monkeypatch):
    from lance import compilation

    monkeypatch.setattr(compilation, "probe_duration", lambda p: 20.0)
    a, b, c = _clips(db, stream_id, tmp_path, 3)
    escolhidos = compilation.pick_ids(db, [c, a])
    assert [x["id"] for x in escolhidos] == [a, c]  # na ordem em que aconteceram
    assert all(x["duration"] == 20.0 for x in escolhidos)


def test_favoritar_varios_e_filtrar_so_favoritos(panel, db, stream_id, tmp_path):  # noqa: F811
    a, b, c = _clips(db, stream_id, tmp_path, 3)
    status, body, _ = panel["request"](
        "POST", "/api/clips/bulk", {"ids": [a, c], "action": "favorite"}, JSON
    )
    assert status == 200 and json.loads(body)["done"] == 2
    status, body, _ = panel["request"]("GET", "/api/clips?tab=revisar&fav=1")
    data = json.loads(body)
    assert {x["id"] for x in data["clips"]} == {a, c}
    assert all(x["favorite"] for x in data["clips"])
    panel["request"]("POST", "/api/clips/bulk", {"ids": [a], "action": "unfavorite"}, JSON)
    assert [r["id"] for r in db.clips_by("revisar", favorites=True)] == [c]
    # favoritar nao muda a revisao
    assert {r["id"] for r in db.clips_by("revisar")} == {a, b, c}
