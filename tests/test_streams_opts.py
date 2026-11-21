"""Opcoes por live: idioma falado, idioma da legenda, template."""

from __future__ import annotations

import pytest

from lance.streams import options


def test_vazio_vira_padrao_e_maiuscula_e_aceita():
    assert options("EN", "", None) == {
        "spoken_lang": "en",
        "caption_lang": None,
        "template": None,
        "clip_length": None,
        "note": None,
    }


@pytest.mark.parametrize("bad", [("xx", None, None), (None, "fr", None)])
def test_idioma_desconhecido_e_recusado(bad):
    with pytest.raises(ValueError):
        options(*bad)


def test_template_precisa_existir_quando_ha_lista():
    assert options(template="vertical", templates=["default", "vertical"])["template"] == "vertical"
    with pytest.raises(ValueError):
        options(template="outro", templates=["default"])


def test_banco_guarda_e_limpa_as_opcoes(db):
    db.add_stream("canal", "https://www.twitch.tv/canal", "twitch")
    db.set_stream_options("canal", spoken_lang="en", caption_lang="pt")
    row = db.conn().execute("SELECT * FROM streams WHERE slug='canal'").fetchone()
    assert (row["spoken_lang"], row["caption_lang"]) == ("en", "pt")
    db.set_stream_options("canal", caption_lang=None)
    row = db.conn().execute("SELECT * FROM streams WHERE slug='canal'").fetchone()
    assert row["caption_lang"] is None
    with pytest.raises(ValueError):
        db.set_stream_options("canal", url="x")


def test_duracao_por_live():
    from lance.streams import moments_for

    assert options(clip_length="LONGO")["clip_length"] == "longo"
    assert options(clip_length="padrao")["clip_length"] is None  # padrao = o config
    with pytest.raises(ValueError):
        options(clip_length="enorme")
    base = {"min_clip_s": 20, "max_clip_s": 45, "context_pre_s": 35, "peak_z": 1.3}
    longo = moments_for(base, "longo")
    assert (longo["min_clip_s"], longo["max_clip_s"], longo["context_pre_s"]) == (40, 75, 50)
    assert longo["peak_z"] == 1.3  # o resto do config fica
    assert moments_for(base, None) == base


def test_juiz_recebe_a_duracao_alvo_do_canal():
    from lance.classify import classify

    seen = {}

    class Router:
        def __bool__(self):
            return True

        def chat_json(self, system, user):
            seen["user"] = user
            return {"score": 8, "keep": True, "layout": "game"}

    classify(
        Router(), None, {"loudness": 1.0}, 10.0, 60.0, gate_cfg={"mode": "llm"}, length=(40, 75)
    )
    assert "Duracao alvo deste canal: 40-75s" in seen["user"]


def test_nota_do_canal():
    assert options(note="  streamer   grita  no clutch ")["note"] == "streamer grita no clutch"
    with pytest.raises(ValueError):
        options(note="x" * 201)


def test_juiz_recebe_o_jogo_e_a_nota():
    from lance.classify import _jev_state, context_line

    ctx = {"category": "Rainbow Six Siege", "title": "rank push", "note": "foco em clutch"}
    line = context_line(ctx)
    assert "Jogo/categoria: Rainbow Six Siege." in line and "Sobre o canal: foco em clutch." in line
    head = _jev_state(None, {}, 30.0, None, ctx)[0]
    assert "(Rainbow Six Siege)" in head and "GTA" not in head
    assert context_line(None) == ""
