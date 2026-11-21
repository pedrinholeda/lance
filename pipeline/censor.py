"""Palavrao na legenda queimada vira p***: a plataforma nao limita o alcance do clipe.

So o texto da legenda muda; o audio fica como foi falado. Lista curta e direta em
portugues, ingles e espanhol (os idiomas das lives). Palavras exatas, e algumas raizes
que so aparecem em palavrao ("caralh", "fuck"), para pegar as variacoes.
"""

from __future__ import annotations

import re
import unicodedata

EXACT = {
    # portugues
    "porra",
    "caralho",
    "caralha",
    "merda",
    "puta",
    "puto",
    "putaria",
    "putinha",
    "foda",
    "fodase",
    "foder",
    "fodido",
    "fodida",
    "fudido",
    "fudeu",
    "cu",
    "buceta",
    "boceta",
    "piroca",
    "viado",
    "arrombado",
    "arrombada",
    "cacete",
    "bosta",
    "vagabunda",
    "vadia",
    "cuzao",
    "otario",
    "pqp",
    "fdp",
    "vsf",
    "tnc",
    # ingles
    "shit",
    "bitch",
    "bitches",
    "dick",
    "pussy",
    "cunt",
    "asshole",
    "bastard",
    "nigga",
    "nigger",
    "whore",
    "slut",
    "wtf",
    "stfu",
    # espanhol
    "mierda",
    "joder",
    "jodido",
    "cono",
    "cabron",
    "pendejo",
    "pendeja",
    "verga",
    "culero",
    "pinche",
    "chingada",
    "hijueputa",
    "malparido",
}
# raizes que so aparecem em palavrao: pegam variacao ("caralhoooo", "fucking")
ROOTS = ("caralh", "fuck", "porraa", "chinga", "motherf")

_TOKEN = re.compile(r"[^\W\d_]+", re.UNICODE)


def _plain(word: str) -> str:
    """Minusculo e sem acento: 'Caralho!' e 'cabrón' viram 'caralho' e 'cabron'."""
    nfkd = unicodedata.normalize("NFKD", word.lower())
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def is_bad(word: str) -> bool:
    w = _plain(word)
    if w in EXACT or any(w.startswith(r) for r in ROOTS):
        return True
    # plural: "putas", "merdas"
    return len(w) > 3 and w.endswith("s") and w[:-1] in EXACT


def _mask(token: str) -> str:
    return token[0] + "*" * (len(token) - 1) if len(token) > 1 else "*"


def censor(text: str) -> str:
    """Troca cada palavrao por primeira letra + asteriscos, mantendo pontuacao."""
    return _TOKEN.sub(lambda m: _mask(m.group(0)) if is_bad(m.group(0)) else m.group(0), text)
