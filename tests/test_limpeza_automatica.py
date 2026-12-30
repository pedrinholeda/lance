"""Limpeza automatica de rejeitados e capturas antigas.

Antes so saia sozinho o clipe publicado com mais de 30 dias: os rejeitados (186 clipes,
11,9 GB) e as capturas de lives paradas (14,3 GB) ficavam ate alguem clicar em
Armazenamento.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

from lance.maintenance import purge

DAY = 86400


class Cfg:
    def __init__(self, tmp: Path, **maint):
        self.work_dir = tmp / "work"
        self.out_dir = tmp / "out"
        self.work_dir.mkdir(exist_ok=True)
        self.out_dir.mkdir(exist_ok=True)
        self.data = {"maintenance": {"enabled": True, **maint}}


def _clip(db, stream_id, cfg, review, age_days):
    path = cfg.out_dir / f"c{review}{age_days}-{time.time_ns()}.mp4"
    path.write_bytes(b"m" * 100)
    path.with_suffix(".src.mp4").write_bytes(b"s" * 1000)
    cid = db.add_clip(stream_id, score=7.0, path=str(path), review=review, title=f"t {review}")
    db.conn().execute(
        "UPDATE clips SET created_at=? WHERE id=?", (time.time() - age_days * DAY, cid)
    )
    db.conn().commit()
    return cid, path


def test_rejeitado_velho_perde_o_video_mas_o_voto_fica(db, stream_id, tmp_path):
    cfg = Cfg(tmp_path)
    velho, p_velho = _clip(db, stream_id, cfg, "rejected", 8)
    novo, p_novo = _clip(db, stream_id, cfg, "rejected", 2)  # ainda da para desfazer
    aprovado, p_aprovado = _clip(db, stream_id, cfg, "approved", 40)
    report = purge(cfg, db)
    assert report["rejected_removed"] == 1 and report["bytes_freed"] >= 1100
    assert not p_velho.exists() and not p_velho.with_suffix(".src.mp4").exists()
    assert p_novo.exists() and p_aprovado.exists()
    # o registro e o voto ficam: o juiz aprende com o que voce rejeitou
    row = db.clip(velho)
    assert row is not None and row["review"] == "rejected" and row["status"] == "purged"


def test_prazo_dos_rejeitados_e_configuravel(db, stream_id, tmp_path):
    cfg = Cfg(tmp_path, rejected_days=0)  # 0 = nunca apaga rejeitado
    _, path = _clip(db, stream_id, cfg, "rejected", 100)
    assert purge(cfg, db)["rejected_removed"] == 0 and path.exists()


def test_captura_de_live_parada_sai_sozinha(db, tmp_path):
    cfg = Cfg(tmp_path)
    live = cfg.work_dir / "alanzoka"
    live.mkdir()
    old, new = live / "seg_old.ts", live / "seg_new.ts"
    old.write_bytes(b"c" * 400)
    new.write_bytes(b"c" * 400)
    t = time.time() - 7 * 3600
    os.utime(old, (t, t))
    report = purge(cfg, db)
    assert report["captures_removed"] == 1
    assert not old.exists() and new.exists()


def test_simulacao_nao_apaga_nada(db, stream_id, tmp_path):
    cfg = Cfg(tmp_path)
    _, path = _clip(db, stream_id, cfg, "rejected", 30)
    assert purge(cfg, db, dry_run=True)["rejected_removed"] == 1
    assert path.exists()


def test_clipe_guardado_nao_perde_capa_nem_dados_de_edicao(db, stream_id, tmp_path):
    """A capa e o .json do aprovado contavam como orfaos e saiam aos 30 dias; sem o .json
    nao da mais para editar o clipe."""
    cfg = Cfg(tmp_path)
    _, path = _clip(db, stream_id, cfg, "approved", 40)
    partes = [path.with_suffix(s) for s in (".jpg", ".json", ".txt", ".ass")]
    sobra = cfg.out_dir / "de-ninguem.json"
    velho = time.time() - 40 * DAY
    for f in [*partes, sobra]:
        f.write_bytes(b"x")
        os.utime(f, (velho, velho))
    report = purge(cfg, db)
    assert all(f.exists() for f in partes)
    # o que nao e de clipe nenhum continua saindo
    assert not sobra.exists() and report["orphans_removed"] == 1
