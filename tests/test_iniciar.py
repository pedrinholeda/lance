"""lance.py iniciar: o supervisor espera a live entrar pelo painel em vez de sair."""

from __future__ import annotations

import json

import lance.supervisor as sup
from pipeline.config import DEFAULTS, Config


def _cfg(tmp_path):
    data = json.loads(json.dumps(DEFAULTS))
    data["work_dir"] = str(tmp_path / "work")
    data["out_dir"] = str(tmp_path / "out")
    data["maintenance"]["enabled"] = False
    return Config(data)


def _quick(monkeypatch):
    # sem LLM, ASR, fila de publicacao nem espera de 5s por volta
    monkeypatch.setattr(sup, "router_from_config", lambda _c: None)
    monkeypatch.setattr(sup, "ASR", lambda _c: None)
    monkeypatch.setattr(sup.time, "sleep", lambda _s: None)
    import lance.publish as pub

    monkeypatch.setattr(pub, "run_queue", lambda db, cfg: [])


def test_sem_live_o_run_comum_sai(tmp_path, db, monkeypatch):
    _quick(monkeypatch)
    assert sup.run(_cfg(tmp_path), db) == 1


def test_iniciar_espera_e_pega_a_live_que_entra_pelo_painel(tmp_path, db, monkeypatch):
    _quick(monkeypatch)
    spawned = []

    class FakeWorker:
        def __init__(self, row, *a, **k):
            self.row = row

        def start(self):
            spawned.append(self.row["slug"])

        def is_alive(self):
            return True

        def join(self, timeout=None):
            pass

    monkeypatch.setattr(sup, "StreamWorker", FakeWorker)
    rounds = {"n": 0}
    real_active = db.streams

    def streams(status=None):
        # na terceira volta alguem cadastra uma live no painel
        rounds["n"] += 1
        if rounds["n"] == 3:
            db.add_stream("canal", "https://www.twitch.tv/canal", "twitch")
        if rounds["n"] > 6:
            raise KeyboardInterrupt
        return real_active(status)

    monkeypatch.setattr(db, "streams", streams)
    assert sup.run(_cfg(tmp_path), db, wait=True) == 0
    assert spawned == ["canal"]
