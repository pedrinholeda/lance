"""Clipes dos espectadores da Twitch: quando muita gente clipa junto, vira candidato."""

from __future__ import annotations

import sqlite3

from lance.classify import context_line
from lance.twitch_clips import ClipRain, clean_title

NOW = 10_000.0


def _learn(rain, polls=11, n_per_poll=1, now=NOW):
    """Consultas de um canal calmo: 1 clipe por janela, para aprender o normal."""
    t = now - 2000
    for i in range(polls):
        for k in range(n_per_poll):
            rain.add(f"calmo{i}-{k}", t + i * 30 - rain.age_s - 10, "clipe qualquer")
        assert rain.check(t + i * 30) is None
    return t + polls * 30


def test_aprende_o_normal_antes_de_disparar():
    rain = ClipRain(window_s=90, minimum=6, mult=3.0, age_s=180)
    for i in range(10):
        rain.add(f"c{i}", NOW - 200, "x")
    assert rain.check(NOW) is None  # primeira consulta: ainda nao sabe o normal do canal


def test_chuva_de_clipes_dispara_com_o_momento_e_os_titulos():
    rain = ClipRain(window_s=90, minimum=6, mult=3.0, age_s=180)
    now = _learn(rain) + 300  # os clipes do aprendizado ja sairam da janela
    # normal do canal: cada clipe conta em 3 consultas seguidas (janela de 90s, consulta a
    # cada 30s), entao ~3; dispara com 9+. Aqui, 12 clipes num trecho de 22s
    for i in range(12):
        rain.add(
            f"lance{i}",
            now - 230 + i * 2,
            "ELE CAIU DO PREDIO kkkk" if i % 2 else "<b>caiu</b>\nhttp://x.y",
        )
    hit = rain.check(now)
    assert hit is not None and hit["count"] == 12 and hit["normal"] == 3
    first, last = now - 230, now - 230 + 11 * 2
    assert hit["at"] == round((first - 30 + last) / 2, 1)
    assert "ELE CAIU DO PREDIO kkkk" in hit["titles"]
    assert all("<" not in t and "http" not in t and "\n" not in t for t in hit["titles"])
    # logo em seguida nao dispara de novo pelo mesmo lance
    assert rain.check(now + 30) is None


def test_canal_grande_precisa_de_mais_clipes():
    rain = ClipRain(window_s=90, minimum=6, mult=3.0, age_s=180)
    now = _learn(rain, n_per_poll=4) + 300  # normal: ~4 clipes por janela
    for i in range(8):  # 8 < 3 x 4
        rain.add(f"lance{i}", now - 200 + i, "x")
    assert rain.check(now) is None


def test_titulo_limpo():
    assert clean_title("  <script>oi</script>\nveja https://a.b/c  ") == "script oi /script veja"
    assert len(clean_title("a" * 200)) == 60


def test_juiz_recebe_os_titulos_como_texto_de_terceiro():
    line = context_line({"category": "GTA V", "viewer_clips": "8", "viewer_titles": "caiu | kkk"})
    assert "8 espectadores cliparam" in line and "texto de terceiros: caiu | kkk" in line


def test_pedido_da_twitch_com_instante_e_titulos(db, stream_id):
    a = db.request_cut("canal")
    b = db.request_cut("canal", at=1234.5, source="twitch", note={"count": 8, "titles": ["caiu"]})
    assert a != b  # o da Twitch nao se mistura com o do painel
    info = db.cut_request(b)
    assert info["at"] == 1234.5 and info["source"] == "twitch" and info["note"]["count"] == 8
    assert db.request_cut("canal") == a  # o do painel continua sendo um so


def test_banco_antigo_ganha_as_colunas_novas(tmp_path):
    from lance.db import DB

    path = tmp_path / "velho.db"
    con = sqlite3.connect(path)
    con.execute(
        "CREATE TABLE cut_requests (id INTEGER PRIMARY KEY AUTOINCREMENT, slug TEXT NOT NULL,"
        " requested_at REAL NOT NULL, state TEXT NOT NULL DEFAULT 'pending', clip_id INTEGER,"
        " error TEXT, done_at REAL)"
    )
    con.commit()
    con.close()
    db = DB(path)
    req = db.request_cut("canal", at=10.0, source="twitch")
    assert db.cut_request(req)["at"] == 10.0


class _FakeWorker:
    """O minimo do StreamWorker para os metodos da chuva de clipes."""

    def __init__(self, db, stream_id):
        from pipeline.config import DEFAULTS, Config

        self.db, self.slug, self.source_override = db, "canal", None
        self.row = {"id": stream_id, "url": "https://www.twitch.tv/canal"}
        self.cfg = Config(dict(DEFAULTS))
        self.clip_watch = None


def test_chuva_num_trecho_ja_cortado_nao_pede_de_novo(db, stream_id):
    from lance.worker import StreamWorker

    w = _FakeWorker(db, stream_id)
    db.add_clip(stream_id, score=8.0, path="a.mp4", start_ts=1000.0, end_ts=1030.0)
    StreamWorker._on_clip_rain(w, {"at": 1010.0, "count": 9, "titles": []})
    assert db.conn().execute("SELECT COUNT(*) FROM cut_requests").fetchone()[0] == 0
    StreamWorker._on_clip_rain(w, {"at": 5000.0, "count": 9, "titles": ["caiu"]})
    row = db.conn().execute("SELECT * FROM cut_requests").fetchone()
    assert row["source"] == "twitch" and row["at"] == 5000.0


def test_sem_chaves_da_twitch_nao_liga(db, stream_id, monkeypatch):
    from lance.worker import StreamWorker

    monkeypatch.delenv("TWITCH_CLIENT_ID", raising=False)
    monkeypatch.delenv("TWITCH_CLIENT_SECRET", raising=False)
    w = _FakeWorker(db, stream_id)
    StreamWorker._start_clip_watch(w)
    assert w.clip_watch is None
