"""Publicar sozinho de verdade: titulo pela IA, views do YouTube e o lance sempre aberto."""

from __future__ import annotations

import json
import subprocess
import sys
import time

import pytest

from lance import desktop, post_suggest, prompts, publish_youtube


class Router:
    def __init__(self, out):
        self.out = out
        self.calls = []

    def __bool__(self):
        return True

    def chat_json(self, system, user, temperature=0.3, max_tokens=900):
        self.calls.append(user)
        if isinstance(self.out, Exception):
            raise self.out
        return self.out


def test_titulo_provisorio_e_reconhecido():
    assert post_suggest.needs_title("Corte 200215")
    assert post_suggest.needs_title("  ")
    assert post_suggest.needs_title(None)
    assert not post_suggest.needs_title("Corte de cabelo do streamer")


def test_ia_escreve_o_post_e_so_passa_o_que_cabe_no_youtube():
    router = Router(
        {
            "title": "NPC roubou o carro dele  no GTA 6",
            "caption": "Ninguem esperava.",
            "hashtags": ["#gta6", "fail", "com espaco"],
        }
    )
    post = post_suggest.suggest(router, "olha o cara levando meu carro", "alanzoka")
    assert post["title"] == "NPC roubou o carro dele no GTA 6"
    assert post["caption"] == "Ninguem esperava."
    assert post["hashtags"] == []  # uma invalida derruba a lista; o post sai sem hashtag
    assert "alanzoka" in router.calls[0]


def test_ia_sem_titulo_ou_sem_fala_e_erro_claro():
    with pytest.raises(ValueError, match="titulo"):
        post_suggest.suggest(Router({"title": "Corte 101010"}), "fala")
    with pytest.raises(ValueError, match="transcricao"):
        post_suggest.suggest(Router({"title": "x"}), "   ")
    with pytest.raises(ValueError, match="IA"):
        post_suggest.suggest(None, "fala")


def _clip(
    db, stream_id, tmp_path, title, review="approved", transcript="o streamer caiu do predio"
):
    path = tmp_path / f"c{time.time_ns()}.mp4"
    path.write_bytes(b"x")
    path.with_suffix(".json").write_text(json.dumps({"edit": {"transcript": {"text": transcript}}}))
    return db.add_clip(stream_id, score=9.0, path=str(path), review=review, title=title)


def test_gerar_titulos_preenche_so_quem_precisa(db, stream_id, tmp_path):
    sem = _clip(db, stream_id, tmp_path, "Corte 200215")
    com = _clip(db, stream_id, tmp_path, "Titulo bom de verdade")
    rejeitado = _clip(db, stream_id, tmp_path, "Corte 111111", review="rejected")
    router = Router(
        {"title": "Caiu do predio e levantou rindo", "caption": "Classico.", "hashtags": ["#gta6"]}
    )
    out = post_suggest.fill_missing(db, router)
    assert [d["id"] for d in out["done"]] == [sem] and out["left"] == 0
    row = db.clip(sem)
    assert row["title"] == "Caiu do predio e levantou rindo" and row["caption"] == "Classico."
    assert row["hashtags"] == "#gta6"
    assert db.clip(com)["title"] == "Titulo bom de verdade"
    assert db.clip(rejeitado)["title"] == "Corte 111111"
    assert "caiu do predio" in router.calls[0]


def test_um_clipe_que_falha_nao_para_os_outros(db, stream_id, tmp_path):
    _clip(db, stream_id, tmp_path, "Corte 200215", transcript="")
    ok = _clip(db, stream_id, tmp_path, "Corte 200216")
    out = post_suggest.fill_missing(db, Router({"title": "Deu certo dessa vez"}))
    assert [d["id"] for d in out["done"]] == [ok] and len(out["failed"]) == 1


def test_token_so_de_upload_e_detectado(tmp_path, monkeypatch):
    token = tmp_path / "t.json"
    monkeypatch.setattr(publish_youtube, "token_path", lambda account=None: token)
    token.write_text(json.dumps({"scopes": ["https://www.googleapis.com/auth/youtube.upload"]}))
    assert not publish_youtube.can_read()
    token.write_text(json.dumps({"scopes": publish_youtube.SCOPES_AUTH}))
    assert publish_youtube.can_read()


def test_enviar_nao_tira_a_leitura_do_token(tmp_path, monkeypatch):
    """Antes, renovar o token para enviar pedia so upload e gravava assim: as views morriam."""
    token = tmp_path / "t.json"
    token.write_text(
        json.dumps(
            {
                "token": "a",
                "refresh_token": "r",
                "client_id": "c",
                "client_secret": "s",
                "scopes": publish_youtube.SCOPES_AUTH,
                "expiry": "2000-01-01T00:00:00Z",
            }
        )
    )
    monkeypatch.setattr(publish_youtube, "token_path", lambda account=None: token)
    seen = {}

    def fake_refresh(self, request):
        seen["scopes"] = list(self.scopes or [])
        self.token = "novo"
        self.expiry = None

    monkeypatch.setattr("google.oauth2.credentials.Credentials.refresh", fake_refresh)
    publish_youtube._credentials()
    assert publish_youtube.SCOPES_AUTH[-1] in seen["scopes"]
    assert publish_youtube.can_read()


def test_abrir_com_o_windows_liga_e_desliga(tmp_path):
    assert not desktop.autostart_enabled(tmp_path)
    assert desktop.set_autostart(True, tmp_path, root=tmp_path) is True
    script = (tmp_path / desktop.STARTUP_NAME).read_text(encoding="utf-8")
    assert "iniciar.bat" in script and "--no-browser" in script and "/min" in script
    assert desktop.autostart_enabled(tmp_path)
    assert desktop.set_autostart(False, tmp_path) is False
    assert not desktop.autostart_enabled(tmp_path)


def test_ao_ligar_o_pc_so_envia_e_fecha(tmp_path):
    """Sem deixar o lance aberto: o Windows roda `lance.py enviar`, que termina sozinho."""
    assert desktop.autostart_mode(tmp_path) is None
    desktop.set_autostart(True, tmp_path, root=tmp_path, mode="enviar")
    script = (tmp_path / desktop.STARTUP_NAME).read_text(encoding="utf-8")
    assert "lance.py enviar" in script and "iniciar" not in script
    assert "/min" in script and "chcp 65001" in script
    assert desktop.autostart_mode(tmp_path) == "enviar"
    desktop.set_autostart(True, tmp_path, root=tmp_path)  # o padrao continua abrindo tudo
    assert desktop.autostart_mode(tmp_path) == "iniciar"
    with pytest.raises(ValueError):
        desktop.set_autostart(True, tmp_path, root=tmp_path, mode="outro")


@pytest.mark.skipif(sys.platform != "win32", reason="so o cmd do Windows le o atalho")
def test_abrir_com_o_windows_acha_pasta_com_acento(tmp_path):
    """Em C:\\Users\\Usuário o cmd lia o atalho em cp850 e nao achava o iniciar.bat."""
    root = tmp_path / "Usuário"
    root.mkdir()
    # um iniciar.bat de mentira: so registra que rodou
    marca = root / "rodou.txt"
    (root / "iniciar.bat").write_bytes(f'@echo ok> "{marca}"\r\n'.encode())
    desktop.set_autostart(True, tmp_path, root=root)
    raw = (tmp_path / desktop.STARTUP_NAME).read_bytes()
    assert b"\r\r\n" not in raw
    teste = tmp_path / "sem_start.cmd"
    teste.write_bytes(raw.replace(b'start "lance" /min ', b""))
    subprocess.run(["cmd", "/c", str(teste)], check=False, timeout=30)
    assert marca.exists()


def test_titulo_lixo_da_ia_nao_passa():
    """A IA devolveu ":" para dois clipes e o #93 ficou 3o na fila com esse titulo."""
    for bad in (":", "...", "GTA 6", "ok ok", "#gta6 #fail"):
        assert post_suggest.needs_title(bad), bad
    assert not post_suggest.needs_title("Moto vira sozinha no GTA")
    router = Router({"title": ":"})
    with pytest.raises(ValueError, match="preste"):
        post_suggest.suggest(router, "fala do clipe")
    assert len(router.calls) == 2  # tentou de novo antes de desistir


def test_titulo_slogan_sem_o_que_aconteceu_nao_passa():
    """Frase que serve para qualquer clipe nao diz quem fez o que (issue #169)."""
    for bad in (
        "Você não vai acreditar!!",
        "OLHA ISSO",
        "Que momento épico",
        "Ninguém esperava isso...",
    ):
        assert post_suggest.needs_title(bad), bad
    assert not post_suggest.needs_title("Alanzoka não acreditou no que o NPC fez no GTA")
    assert not post_suggest.needs_title("Olha isso: moto vira sozinha no GTA")


def test_prompts_pedem_titulo_com_quem_fez_o_que():
    for name in ("classify_system", "post_suggest_system"):
        text = prompts.text(name)
        assert "quem fez o que" in text, name
        assert "frase mais forte" in text, name


def test_fila_pula_titulo_lixo(db, stream_id, tmp_path):
    from lance.publish import next_in_line

    _clip(db, stream_id, tmp_path, ":")
    ok = _clip(db, stream_id, tmp_path, "Moto vira sozinha no GTA")
    assert [r["id"] for r in next_in_line(db, 6)] == [ok]
