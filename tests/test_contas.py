"""Varias contas do YouTube: cada live publica pela sua."""

from __future__ import annotations

import json

import pytest

from lance import accounts
from lance import publish_youtube as yt


@pytest.fixture
def tokens(tmp_path, monkeypatch):
    monkeypatch.setattr(yt, "TOKEN_PATH", tmp_path / "youtube_token.json")
    monkeypatch.setattr(yt, "TOKEN_DIR", tmp_path / "youtube")
    return tmp_path


def _token(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"refresh_token": "x"}), encoding="utf-8")


def test_principal_usa_o_arquivo_de_sempre_e_as_outras_um_cada(tokens):
    assert yt.token_path(None) == tokens / "youtube_token.json"
    assert yt.token_path("cortes-dois") == tokens / "youtube" / "cortes-dois.json"
    with pytest.raises(ValueError):
        yt.token_path("../fora")
    _token(tokens / "youtube_token.json")
    _token(tokens / "youtube" / "cortes-dois.json")
    assert yt.connected_accounts() == ["principal", "cortes-dois"]
    assert yt.authorized("cortes-dois") and not yt.authorized("outra")
    assert yt.disconnect("cortes-dois") and not yt.authorized("cortes-dois")


def test_live_escolhe_a_conta_e_o_envio_usa_ela(db, stream_id, tmp_path, monkeypatch):
    from lance import publish

    assert db.set_account("canal", "cortes-dois")
    clip = tmp_path / "a.mp4"
    clip.write_bytes(b"x")
    cid = db.add_clip(stream_id, score=8.0, path=str(clip), title="t")
    assert db.clip_account(cid) == "cortes-dois"
    sent = {}

    def fake_upload(path, **kw):
        sent.update(kw)
        return {"id": "v1", "url": "https://youtu.be/v1", "title": "t", "account": kw["account"]}

    monkeypatch.setattr(publish.yt, "upload", fake_upload)
    db.enqueue_publish(cid)
    publish.run_queue(db, {"publish": {}})
    assert sent["account"] == "cortes-dois"
    assert json.loads(db.clip(cid)["published"])["account"] == "cortes-dois"


def test_resumo_lista_contas_e_as_lives_de_cada(db, stream_id, tokens):
    from pipeline.config import DEFAULTS

    db.add_stream("outra", "https://www.twitch.tv/outra", "twitch")
    db.set_account("outra", "cortes-dois")
    cfg = {**DEFAULTS, "accounts": {"cortes-dois": {"name": "Cortes Dois"}}}
    out = {a["id"]: a for a in accounts.summary(cfg, db)}
    assert out["principal"]["lives"] == ["canal"] and out["principal"]["connected"] is False
    assert out["cortes-dois"]["name"] == "Cortes Dois" and out["cortes-dois"]["lives"] == ["outra"]


def test_conectar_sem_client_secret_explica(tokens, monkeypatch):
    monkeypatch.setattr(yt, "client_secret_ok", lambda: False)
    with pytest.raises(ValueError, match="client_secret"):
        accounts.start_connect("principal")


def test_aba_do_google_fechada_nao_trava_o_conectar(db, stream_id, tokens, monkeypatch):
    """Fechar a aba sem autorizar deixava "autorize no navegador..." para sempre."""
    import threading

    from pipeline.config import DEFAULTS

    calls, release = [], threading.Event()

    def fake_authorize(account=None, timeout=None, on_url=None):
        calls.append(timeout)
        release.wait(5)
        raise RuntimeError("ninguem autorizou")

    monkeypatch.setattr(yt, "client_secret_ok", lambda: True)
    monkeypatch.setattr(yt, "authorize", fake_authorize)
    monkeypatch.setattr(accounts, "_connecting", {})
    now = [1000.0]
    monkeypatch.setattr(accounts, "_now", lambda: now[0])

    def state():
        return {a["id"]: a for a in accounts.summary(DEFAULTS, db)}["principal"]

    accounts.start_connect("principal")
    accounts.start_connect("principal")  # clique duplo enquanto espera: uma janela so
    assert state()["connecting"] is True
    now[0] += accounts.CONNECT_TIMEOUT + 1
    late = state()
    assert late["connecting"] is False and "de novo" in late["error"]
    accounts.start_connect("principal")  # o botao volta e abre outra autorizacao
    assert state()["connecting"] is True
    release.set()
    for t in threading.enumerate():
        if t.name.startswith("yt-auth-"):
            t.join(5)
    assert len(calls) == 2 and calls[0] == accounts.CONNECT_TIMEOUT
    assert state()["connecting"] is False  # a ultima tentativa terminou (com erro)


def test_abriu_no_navegador_errado_da_para_tentar_de_novo_na_hora(
    db, stream_id, tokens, monkeypatch
):
    """Esperar 5 min para tentar de novo nao faz sentido: o painel mostra o link e recomeca."""
    import threading

    from pipeline.config import DEFAULTS

    release = threading.Event()
    calls = []

    def fake_authorize(account=None, timeout=None, on_url=None):
        n = len(calls) + 1
        calls.append(n)
        on_url(f"https://accounts.google.com/o/oauth2/auth?try={n}")
        if n == 1:
            release.wait(5)
            raise RuntimeError("ninguem autorizou")
        _token(yt.token_path(account))  # a segunda tentativa autoriza

    monkeypatch.setattr(yt, "client_secret_ok", lambda: True)
    monkeypatch.setattr(yt, "authorize", fake_authorize)
    monkeypatch.setattr(accounts, "_connecting", {})

    def state():
        return {a["id"]: a for a in accounts.summary(DEFAULTS, db)}["principal"]

    def wait_threads():
        for t in threading.enumerate():
            if t.name.startswith("yt-auth-") and t is not threading.current_thread():
                t.join(0.2 if not release.is_set() else 5)

    accounts.start_connect("principal")
    wait_threads()
    first = state()
    assert first["connecting"] is True and first["auth_url"].endswith("try=1")
    after = []
    accounts.start_connect("principal", restart=True, after=lambda: after.append(1))
    wait_threads()
    assert after == [1]  # autorizou: busca as views na hora
    assert state()["connected"] is True and state()["connecting"] is False
    release.set()  # a primeira acaba depois, com erro: nao estraga a conta conectada
    wait_threads()
    assert len(calls) == 2
    done = state()
    assert done["connected"] and not done["connecting"] and not done["error"]
    assert not done["auth_url"]
