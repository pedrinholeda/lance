"""Opcoes por live: idioma falado, idioma da legenda, template."""

from __future__ import annotations

import pytest

from lance.streams import options


def test_vazio_vira_padrao_e_maiuscula_e_aceita():
    assert options("EN", "", None) == {"spoken_lang": "en", "caption_lang": None, "template": None}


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
