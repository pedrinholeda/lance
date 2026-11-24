"""Andamento das tarefas demoradas: o painel ve a porcentagem enquanto o ffmpeg trabalha."""

from __future__ import annotations

import pytest

from pipeline import progress


def test_tarefa_aparece_enquanto_roda_e_some_no_fim():
    with progress.task("clip:7", "refazendo o clipe #7"):
        progress.report(0.4)
        (t,) = progress.snapshot()
        assert t["key"] == "clip:7" and t["pct"] == 0.4 and t["elapsed"] >= 0
    assert progress.snapshot() == []


def test_report_sem_tarefa_e_fora_da_faixa():
    progress.report(0.5)  # sem tarefa aberta: nao quebra
    with progress.task("x", "x"):
        progress.report(7)
        assert progress.snapshot()[0]["pct"] == 1.0


def test_ffmpeg_informa_o_andamento():
    from pipeline.util import find_exe, run_progress

    try:
        ffmpeg = find_exe("ffmpeg")
    except FileNotFoundError:
        pytest.skip("sem ffmpeg (o job de testes Python do CI nao tem; o selftest tem)")
    vistos = []
    run_progress(
        [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc=d=3:s=160x120:r=10",
            "-f",
            "null",
            "-",
        ],
        3.0,
        vistos.append,
    )
    assert vistos and vistos[-1] == 1.0
    assert all(0 <= v <= 1.05 for v in vistos)


def test_ffmpeg_que_falha_ainda_levanta_erro():
    from pipeline.util import find_exe, run_progress

    try:
        ffmpeg = find_exe("ffmpeg")
    except FileNotFoundError:
        pytest.skip("sem ffmpeg")
    with pytest.raises(RuntimeError):
        run_progress(
            [ffmpeg, "-v", "error", "-i", "nao-existe.mp4", "-f", "null", "-"], 3.0, lambda f: None
        )
