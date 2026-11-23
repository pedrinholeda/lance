"""Palavras e emotes de reacao no chat (usado pelo chat ao vivo: lance/twitch_irc.py)."""

from __future__ import annotations

import re

# palavras/emotes que marcam reacao na comunidade BR/global
HYPE = re.compile(
    r"\b(kkk+|rs+|lol|lmao|omg|wtf|caralho|puta|nossa|meu deus|insano|"
    r"nunca vi|clipa|clip|viral|monstro|gg|ez|pog|poggers|kekw|"
    r"jesus|cristo|impossivel|impossible|no way|holY|que isso)\b",
    re.IGNORECASE,
)
