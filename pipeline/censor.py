"""Palavrao na legenda queimada vira p***, e no audio vira bipe (ou silencio).

O YouTube limita anuncio em video com palavrao, principalmente no comeco: a legenda e o
audio censurados deixam o clipe mais facil de monetizar (render.audio_censor). Lista curta e direta em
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


def bad_spans(transcript: dict | None, pad: float = 0.04) -> list[tuple[float, float]]:
    """Trechos (inicio, fim) das palavras proibidas na fala, ja juntando as coladas."""
    spans: list[tuple[float, float]] = []
    for seg in (transcript or {}).get("segments") or []:
        for w in seg.get("words") or []:
            if any(is_bad(tok) for tok in _TOKEN.findall(str(w.get("word") or ""))):
                a = max(0.0, float(w.get("start") or 0) - pad)
                b = float(w.get("end") or 0) + pad
                if b > a:
                    spans.append((a, b))
    spans.sort()
    merged: list[tuple[float, float]] = []
    for a, b in spans:
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


MODES = ("bipe", "mudo", "distorcao")


def audio_filter(spans: list[tuple[float, float]], mode: str) -> str:
    """Filtro de audio que cobre os trechos: bipe, silencio ou distorcao. Vazio = nada."""
    if not spans or mode not in MODES:
        return ""
    cond = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in spans)
    if mode == "mudo":
        return f"volume=volume=0:enable='{cond}'"
    if mode == "distorcao":
        # voz grossa, tremida, abafada e granulada so na palavra: some o palavrao sem o
        # grito do bipe. afreqshift desloca a voz 300 Hz para baixo, o que deixa a palavra
        # irreconhecivel (o tremolo sozinho, do #145, so mexia no volume e deixava entender).
        # Nao o vibrato: no ffmpeg ele solta NaN e valores enormes de vez em quando (9 em
        # 20 renders num clipe real, mesmo com guarda) e o encoder AAC para com
        # "Input contains (near) NaN"
        on = f":enable='{cond}'"
        return ",".join(
            (
                f"afreqshift=shift=-300{on}",
                f"tremolo=f=11:d=0.8{on}",
                f"acrusher=bits=6:samples=5:mix=0.7:mode=log:aa=1{on}",
                f"lowpass=f=1400{on}",
                f"volume=volume=0.85{on}",
            )
        )
    beep = "0.3*sin(2*PI*1000*t)"
    return (
        "aformat=channel_layouts=stereo,"
        f"aeval=exprs='if({cond},{beep},val(0))|if({cond},{beep},val(1))':c=same"
    )


def censor(text: str) -> str:
    """Troca cada palavrao por primeira letra + asteriscos, mantendo pontuacao."""
    return _TOKEN.sub(lambda m: _mask(m.group(0)) if is_bad(m.group(0)) else m.group(0), text)
