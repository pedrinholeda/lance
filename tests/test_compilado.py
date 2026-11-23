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


def _themed(db, stream_id, tmp_path, name, score, start, theme, created=None):
    p = tmp_path / f"{name}.mp4"
    p.write_bytes(b"x")
    fields = {"created_at": created} if created else {}
    return db.add_clip(
        stream_id,
        score=score,
        path=str(p),
        title=name,
        start_ts=start,
        meta={"theme": theme},
        **fields,
    )


def test_compilado_so_de_um_tema_e_de_varios_dias(db, stream_id, tmp_path, dur):
    day = time.strftime("%Y-%m-%d")
    _themed(db, stream_id, tmp_path, "bug1", 7.0, 100, "bug")
    _themed(db, stream_id, tmp_path, "susto", 9.0, 200, "susto")
    _themed(db, stream_id, tmp_path, "bug-velho", 8.0, 50, "bug", created=time.time() - 3 * 86400)
    assert [c["title"] for c in compilation.pick(db, "canal", day, theme="bug")] == ["bug1"]
    semana = compilation.pick(db, "canal", day, theme="bug", days=7)
    assert [c["title"] for c in semana] == ["bug-velho", "bug1"]


def test_todas_as_lives(db, stream_id, tmp_path, dur):
    outra = db.add_stream("outra", "https://www.twitch.tv/outra", "twitch")
    _themed(db, stream_id, tmp_path, "a", 7.0, 100, "bug")
    _themed(db, outra, tmp_path, "b", 8.0, 200, "bug")
    day = time.strftime("%Y-%m-%d")
    assert len(compilation.pick(db, "todas", day, theme="bug")) == 2


def test_tema_validado_e_nome_do_arquivo(db, stream_id, tmp_path, dur):
    from pipeline.config import DEFAULTS, Config

    assert compilation.clean_theme("BUG") == "bug" and compilation.clean_theme("politica") is None
    path = compilation.output_path(tmp_path, "canal", "2026-11-23", "bug")
    assert path.name == "compilado_canal_2026-11-23_bug.mp4"
    with pytest.raises(ValueError, match="tema desconhecido"):
        compilation.build(db, Config({**DEFAULTS, "out_dir": str(tmp_path)}), "canal", theme="x")
    with pytest.raises(ValueError, match="bugs e glitches"):
        compilation.build(db, Config({**DEFAULTS, "out_dir": str(tmp_path)}), "canal", theme="bug")
