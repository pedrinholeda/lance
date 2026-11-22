"""Compilado "melhores da live": quais clipes entram, em que ordem, e os capitulos."""

from __future__ import annotations

import time

import pytest

from lance import compilation


def _clip(db, stream_id, tmp_path, name, score, start, review=None):
    p = tmp_path / f"{name}.mp4"
    p.write_bytes(b"x")
    return db.add_clip(
        stream_id, score=score, path=str(p), title=name, start_ts=start, review=review
    )


@pytest.fixture
def dur(monkeypatch):
    # cada clipe "dura" 30s sem rodar ffprobe
    monkeypatch.setattr(compilation, "probe_duration", lambda p: 30.0)


def test_escolhe_pela_nota_sem_rejeitado_e_junta_em_ordem(db, stream_id, tmp_path, dur):
    _clip(db, stream_id, tmp_path, "c", 9.0, 300)
    _clip(db, stream_id, tmp_path, "a", 7.0, 100)
    _clip(db, stream_id, tmp_path, "rej", 9.9, 150, review="rejected")
    _clip(db, stream_id, tmp_path, "b", 6.0, 200, review="approved")
    _clip(db, stream_id, tmp_path, "fraco", 5.0, 50)
    day = time.strftime("%Y-%m-%d")
    out = compilation.pick(db, "canal", day, top=3)
    # aprovado primeiro, depois as maiores notas; rejeitado nunca; ordem do que aconteceu
    assert [c["title"] for c in out] == ["a", "b", "c"]


def test_respeita_o_tempo_maximo(db, stream_id, tmp_path, dur):
    for i in range(6):
        _clip(db, stream_id, tmp_path, f"c{i}", 9.0 - i, i * 100)
    out = compilation.pick(db, "canal", time.strftime("%Y-%m-%d"), top=10, max_s=95)
    assert len(out) == 3  # 3 x 30s cabem em 95s


def test_outro_dia_nao_entra(db, stream_id, tmp_path, dur):
    _clip(db, stream_id, tmp_path, "hoje", 9.0, 100)
    assert compilation.pick(db, "canal", "2001-01-01") == []


def test_capitulos():
    clips = [
        {"title": "um", "hook": None, "duration": 30.0},
        {"title": None, "hook": "DOIS", "duration": 45.5},
    ]
    assert compilation.chapters(clips) == ["0:00 um", "0:30 DOIS"]


def test_com_um_clipe_so_nao_monta(db, stream_id, tmp_path, dur):
    from pipeline.config import DEFAULTS, Config

    _clip(db, stream_id, tmp_path, "so", 9.0, 100)
    with pytest.raises(ValueError, match="2 clipes"):
        compilation.build(db, Config({**DEFAULTS, "out_dir": str(tmp_path)}), "canal")
