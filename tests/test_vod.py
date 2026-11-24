"""Cortar VOD ou video do YouTube: canal, chat gravado, arquivo como buffer e o fluxo."""

from __future__ import annotations

import json
import subprocess

import pytest

from lance import vod


def test_canal_e_link_do_credito_por_plataforma():
    assert vod.channel_of({"uploader_id": "Cellbit"}, "twitch") == (
        "cellbit",
        "https://www.twitch.tv/cellbit",
    )
    assert vod.channel_of({"uploader_id": "facada"}, "kick")[1] == "https://kick.com/facada"
    yt = {"uploader_id": "@zeroufoinada", "uploader_url": "https://www.youtube.com/@zeroufoinada"}
    assert vod.channel_of(yt, "youtube") == (
        "zeroufoinada",
        "https://www.youtube.com/@zeroufoinada",
    )


def test_chat_gravado_vira_o_mesmo_sinal_da_live():
    chat = vod.VodChat()
    for t, msg in ((10.2, "KEKW"), (10.7, "oi"), (12.0, "KKKKKK")):
        chat.add(1000.0 + t, msg)
    snap = chat.snapshot(1010.0, 5)
    assert snap["rate"].tolist() == [2, 0, 1, 0, 0]
    assert snap["messages"] == 3


def _ffmpeg():
    try:
        from pipeline.util import find_exe

        return find_exe("ffmpeg")
    except FileNotFoundError:
        pytest.skip("sem ffmpeg (o job de testes Python do CI nao tem; o selftest tem)")


def test_arquivo_faz_papel_de_buffer_ate_a_posicao(tmp_path):
    ff = _ffmpeg()
    video = tmp_path / "v.mp4"
    subprocess.run(
        [
            ff,
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc=d=30:s=320x240:r=10",
            "-f",
            "lavfi",
            "-i",
            "sine=d=30",
            "-shortest",
            "-g",
            "10",
            "-y",
            str(video),
        ],
        check=True,
    )
    ring = vod.FileRing(video, 30.0)
    ring.pos = 1.0
    assert ring.materialize(20, tmp_path / "a.mp4") is None  # nada ainda
    ring.pos = 25.0
    assert ring.buffer_seconds() == 25.0
    out = ring.materialize(10, tmp_path / "b.mp4")
    from pipeline.ingest import probe_duration

    assert out and 9.0 <= probe_duration(out) <= 11.5


def test_importacao_anda_com_o_relogio_virtual_e_nao_repete(tmp_path, monkeypatch):
    """O fluxo inteiro sem rede nem API: o ciclo recebe o relogio da VOD, nao o de agora."""
    from pipeline.config import DEFAULTS, Config

    data = json.loads(json.dumps(DEFAULTS))
    data["work_dir"] = str(tmp_path / "work")
    cfg = Config(data)
    from lance.db import DB

    db = DB(tmp_path / "work" / "lance.db")
    db.add_stream("cellbit", "https://www.twitch.tv/cellbit", "twitch")
    db.set_template("cellbit", "palavra-grande")

    video = tmp_path / "vod.mp4"
    video.write_bytes(b"x")
    monkeypatch.setattr(
        vod,
        "download",
        lambda url, dest, progress, **kw: (
            video,
            {
                "id": "1",
                "title": "Live",
                "uploader_id": "cellbit",
                "duration": 300,
                "timestamp": 5000,
            },
        ),
    )
    monkeypatch.setattr(vod, "load_chat", lambda url, base: None)
    import lance.asr
    import lance.llm
    import lance.worker

    monkeypatch.setattr(lance.llm, "router_from_config", lambda c: None)
    monkeypatch.setattr(lance.asr, "ASR", lambda c: None)
    ciclos = []

    def fake_cycle(**kw):
        ciclos.append((kw["now"], kw["ring"].pos, kw["template"], kw["source_url"]))
        return []

    monkeypatch.setattr(lance.worker, "process_cycle", fake_cycle)
    job = vod.run_import(cfg, db, "https://www.twitch.tv/videos/1")

    assert job["status"] == "pronto" and job["slug"] == "vod-cellbit"
    assert [c[1] for c in ciclos] == [120.0, 240.0, 300.0]  # anda 2 min por ciclo ate o fim
    assert [c[0] for c in ciclos] == [5120.0, 5240.0, 5300.0]  # relogio = inicio da live + pos
    assert ciclos[0][2] == "palavra-grande"  # opcoes do canal cadastrado
    assert ciclos[0][3] == "https://www.twitch.tv/cellbit"  # credito do streamer
    # a VOD fica fora do supervisor
    assert [r["slug"] for r in db.streams("active")] == ["cellbit"]


def test_link_que_nao_e_link_e_recusado(tmp_path):
    from pipeline.config import DEFAULTS, Config

    data = json.loads(json.dumps(DEFAULTS))
    data["work_dir"] = str(tmp_path)
    with pytest.raises(ValueError):
        vod.start(Config(data), lambda: None, "isso nao e um link de video")
