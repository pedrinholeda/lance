"""Disco: a importacao de VOD nao enche mais o disco, e o painel libera espaco.

Antes: dez VODs na fila baixavam juntos, em 1080p, e o video ficava para sempre (181 GB
numa noite, disco cheio e render parando).
"""

from __future__ import annotations

import json
import os
import time
from collections import namedtuple
from pathlib import Path

import pytest

from lance import storage, vod

Usage = namedtuple("Usage", "total used free")
GB = 1024**3


@pytest.fixture(autouse=True)
def _sem_importacoes_de_outros_testes():
    with vod._LOCK:
        vod.JOBS.clear()
    yield
    with vod._LOCK:
        vod.JOBS.clear()


class Cfg:
    def __init__(self, work: Path, data: dict | None = None):
        self.work_dir = work
        self.data = data or {}


def test_padrao_baixa_em_720p_e_apaga_o_video_no_fim():
    assert vod.vod_options(Cfg(Path("."))) == {
        "max_height": 720,
        "min_free_gb": 10.0,
        "keep_source": False,
    }
    got = vod.vod_options(Cfg(Path("."), {"vod": {"max_height": "1080", "keep_source": True}}))
    assert got["max_height"] == 1080 and got["keep_source"] is True


def test_tamanho_do_download_usa_o_que_o_site_informa_ou_a_duracao():
    info = {"requested_formats": [{"filesize": 3 * GB}, {"filesize_approx": GB // 2}]}
    assert vod.estimate_bytes(info) == 3 * GB + GB // 2
    # sem tamanho: 1h a 3 Mbps (~1,3 GB)
    assert vod.estimate_bytes({"duration": 3600}) == 3600 * 3000 * 1000 // 8
    assert vod.estimate_bytes({"duration": 100, "tbr": 8000}) == 100 * 8000 * 1000 // 8


def test_recusa_baixar_se_o_disco_ficaria_sem_folga(tmp_path, monkeypatch):
    monkeypatch.setattr(vod.shutil, "disk_usage", lambda p: Usage(100 * GB, 85 * GB, 15 * GB))
    vod.check_space(tmp_path, 4 * GB, 10)  # sobram 11 GB: passa
    with pytest.raises(RuntimeError, match="sem espaco"):
        vod.check_space(tmp_path, 6 * GB, 10)


def test_apaga_so_o_video_da_importacao_e_as_sobras_dele(tmp_path):
    for name in ("v123.mp4", "v123.mp4.part", "v123.temp.mp4", "v999.mp4"):
        (tmp_path / name).write_bytes(b"x" * 10)
    assert vod.remove_download(tmp_path, "v123") == 30
    assert [f.name for f in tmp_path.iterdir()] == ["v999.mp4"]
    assert vod.remove_download(tmp_path, "") == 0


def test_download_que_falha_nao_deixa_o_arquivo_parcial(tmp_path, monkeypatch):
    files = tmp_path / "vod" / "files"

    def fake_download(url, dest, progress, max_height, min_free_gb, on_info):
        assert max_height == 720
        dest.mkdir(parents=True, exist_ok=True)
        on_info({"id": "v42"})
        (dest / "v42.mp4.part").write_bytes(b"x" * 1000)
        raise RuntimeError("[Errno 28] No space left on device")

    monkeypatch.setattr(vod, "download", fake_download)
    job = vod.run_import(Cfg(tmp_path), db=None, url="https://www.twitch.tv/videos/42")
    assert job["status"] == "erro" and "No space" in job["error"]
    assert not list(files.iterdir())
    assert job["freed_bytes"] == 1000


def test_importacoes_rodam_uma_por_vez():
    assert vod._RUN.acquire(blocking=False)
    try:
        # com uma importacao rodando, a proxima espera na fila
        assert not vod._RUN.acquire(blocking=False)
    finally:
        vod._RUN.release()


class Row(dict):
    def __getitem__(self, k):
        return self.get(k)


class FakeDB:
    def __init__(self, rows):
        self.rows = {r["id"]: Row(r) for r in rows}
        self.deleted = []

    def clips_by(self, tab, limit=200):
        assert tab == "rejeitados"
        return [r for r in self.rows.values() if r["review"] == "rejected"]

    def clips(self, limit=50):
        return list(self.rows.values())

    def clip(self, cid):
        return self.rows.get(cid)


def _setup(tmp_path):
    work, out = tmp_path / "work", tmp_path / "out"
    (work / "vod" / "files").mkdir(parents=True)
    (work / "vod" / "files" / "v1.mp4").write_bytes(b"v" * 500)
    (work / "vod" / "files" / "v2.mp4.part").write_bytes(b"v" * 300)
    # importacao rodando: o arquivo dela fica
    (work / "vod" / "files" / "v3.mp4.part").write_bytes(b"v" * 200)
    running = {"id": "9", "status": "baixando", "file_id": "v3", "url": "u", "created": 1}
    (work / "vod" / "9.json").write_text(json.dumps(running))
    vod.JOBS["9"] = running  # rodando neste processo
    live = work / "alanzoka"
    live.mkdir()
    old, new = live / "seg_old.ts", live / "seg_new.ts"
    old.write_bytes(b"c" * 400)
    new.write_bytes(b"c" * 400)
    t = time.time() - 7 * 3600
    os.utime(old, (t, t))
    (live / "facecam.json").write_text("{}")
    out.mkdir()
    rows = []
    for cid, review, published in (
        (1, "rejected", None),
        (2, "approved", None),
        (3, "approved", '{"state": "done"}'),
    ):
        clip = out / f"c{cid}.mp4"
        clip.write_bytes(b"m" * 100)
        clip.with_suffix(".src.mp4").write_bytes(b"s" * 1000)
        rows.append({"id": cid, "path": str(clip), "review": review, "published": published})
    return Cfg(work), FakeDB(rows), out


def test_painel_mostra_quanto_cada_tipo_ocupa(tmp_path):
    cfg, db, _out = _setup(tmp_path)
    got = {i["key"]: (i["bytes"], i["count"]) for i in storage.usage(cfg, db)["items"]}
    assert got["vods"] == (800, 2)  # o da importacao rodando nao conta
    assert got["rejeitados"] == (1100, 1)
    assert got["fontes"] == (1000, 1)  # so a do clipe publicado
    assert got["capturas"] == (400, 1)  # so a captura parada ha mais de 6h


def test_liberar_apaga_so_aquele_tipo(tmp_path, monkeypatch):
    cfg, db, out = _setup(tmp_path)
    deleted = []

    def fake_delete(db_, cid):
        deleted.append(cid)
        return {"id": cid, "bytes_freed": 1100}

    monkeypatch.setattr("lance.maintenance.delete_clip", fake_delete)
    assert storage.clean(cfg, db, "vods")["bytes_freed"] == 800
    assert [f.name for f in (cfg.work_dir / "vod" / "files").iterdir()] == ["v3.mp4.part"]
    assert storage.clean(cfg, db, "rejeitados")["removed"] == 1 and deleted == [1]
    assert storage.clean(cfg, db, "fontes")["bytes_freed"] == 1000
    assert not (out / "c3.src.mp4").exists() and (out / "c2.src.mp4").exists()
    storage.clean(cfg, db, "capturas")
    live = cfg.work_dir / "alanzoka"
    assert sorted(f.name for f in live.iterdir()) == ["facecam.json", "seg_new.ts"]
    with pytest.raises(ValueError):
        storage.clean(cfg, db, "tudo")


def _job(work, job_id, status, file_id=""):
    (work / "vod").mkdir(parents=True, exist_ok=True)
    (work / "vod" / f"{job_id}.json").write_text(
        json.dumps(
            {
                "id": job_id,
                "url": "https://www.twitch.tv/videos/1",
                "status": status,
                "file_id": file_id,
                "created": 1,
            }
        )
    )


def test_importacao_que_parou_com_o_lance_fechado_vira_falha(tmp_path):
    _job(tmp_path, "1", "analisando")
    (job,) = vod.jobs(tmp_path)
    assert job["status"] == "erro" and "fechou" in job["error"]


def test_remover_tira_da_lista_e_apaga_o_video(tmp_path):
    _job(tmp_path, "1", "erro", file_id="v7")
    files = tmp_path / "vod" / "files"
    files.mkdir()
    (files / "v7.mp4.part").write_bytes(b"x" * 50)
    out = vod.remove(Cfg(tmp_path), "1")
    assert out["bytes_freed"] == 50 and vod.jobs(tmp_path) == []
    with pytest.raises(ValueError):
        vod.remove(Cfg(tmp_path), "1")


def test_tentar_de_novo_reusa_o_link_e_nao_mexe_na_que_roda(tmp_path, monkeypatch):
    _job(tmp_path, "1", "erro")
    chamadas = []
    monkeypatch.setattr(
        vod, "run_import", lambda cfg, db, url, job: chamadas.append((url, job["id"]))
    )
    job = vod.retry(Cfg(tmp_path), lambda: None, "1")
    assert job["status"] == "na fila" and job["error"] is None
    for _ in range(50):
        if chamadas:
            break
        time.sleep(0.02)
    assert chamadas == [("https://www.twitch.tv/videos/1", "1")]
    with vod._LOCK:
        vod.JOBS["1"]["status"] = "baixando"
    try:
        with pytest.raises(ValueError, match="rodando"):
            vod.retry(Cfg(tmp_path), lambda: None, "1")
    finally:
        with vod._LOCK:
            vod.JOBS.pop("1", None)
