"""A Revisao mostra todo clipe esperando, nao so os 40 mais novos."""

from __future__ import annotations

from lance.dashboard import snapshot
from pipeline.config import Config


def test_fila_da_revisao_tem_os_antigos(db, stream_id, tmp_path):
    mp4 = tmp_path / "c.mp4"
    mp4.write_bytes(b"x")
    for i in range(45):
        db.add_clip(stream_id, path=str(mp4), score=7.0, created_at=1000.0 + i)
    revisado = db.add_clip(stream_id, path=str(mp4), score=7.0, created_at=2000.0)
    db.set_review(revisado, "approved")

    out = snapshot(Config.load(), db)
    assert len(out["clips"]) == 40
    fila = out["review_queue"]
    assert len(fila) == 45 == out["review_pending"]
    assert revisado not in {c["id"] for c in fila}
