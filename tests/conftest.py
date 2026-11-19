"""Fixtures comuns. Nada aqui precisa de ffmpeg, rede ou chave de API."""

from __future__ import annotations

import pytest

from lance.db import DB


@pytest.fixture
def db(tmp_path):
    return DB(tmp_path / "lance.db")


@pytest.fixture
def stream_id(db):
    return db.add_stream("canal", "https://www.twitch.tv/canal", "twitch")
