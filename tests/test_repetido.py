"""O mesmo momento nao vira dois clipes: fica o de maior nota."""

from __future__ import annotations

from lance.worker import _duplicate_of


def test_clipe_curto_dentro_da_janela_e_o_mesmo_momento(db, stream_id):
    # clipe de 25s; a janela do candidato tem 60s e contem ele inteiro
    db.add_clip(stream_id, score=7.0, start_ts=1010.0, end_ts=1035.0)
    assert db.overlapping_clip(stream_id, 1000.0, 1060.0) is not None
    # momento 2 min depois: outro
    assert db.overlapping_clip(stream_id, 1150.0, 1210.0) is None


def test_fica_o_de_maior_nota(db, stream_id):
    old = db.add_clip(stream_id, score=7.5, start_ts=1010.0, end_ts=1035.0)
    assert _duplicate_of(db, stream_id, 1012.0, 1040.0, 7.0) == ("skip", old)
    assert _duplicate_of(db, stream_id, 1012.0, 1040.0, 7.5) == ("skip", old)
    assert _duplicate_of(db, stream_id, 1012.0, 1040.0, 8.0) == ("replace", old)
    assert _duplicate_of(db, stream_id, 2000.0, 2030.0, 8.0) is None


def test_clipe_publicado_nunca_e_trocado(db, stream_id):
    old = db.add_clip(
        stream_id, score=7.0, start_ts=1010.0, end_ts=1035.0, published={"state": "done"}
    )
    assert _duplicate_of(db, stream_id, 1012.0, 1040.0, 9.0) == ("skip", old)
