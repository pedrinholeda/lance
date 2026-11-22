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
