"""Legenda comica quando a fala nao da para entender: o streamer embolou, engasgou ou a
transcricao saiu sem sentido. Em vez de legenda errada, a piada de "nem a legenda entendeu":
frase em arabe ou interrogacoes, alternando para nao virar sempre a mesma.

Os trechos vem do juiz (campo "garbled", na mesma chamada: sem custo a mais) e de uma
regra local (palavra repetida 3 vezes seguidas, marca de inaudivel da transcricao).
"""

from __future__ import annotations

import re
from typing import Any

# alterna arabe e interrogacao: o arabe e a piada de que ninguem entendeu nada
POOL = [
    "مش فاهم ولا كلمة",
    "???",
    "يا حبيبي شو صار؟",
    "?!?!",
    "ماذا قال؟",
    "??? ???",
]
_MARKERS = re.compile(r"inaud[ií]vel|inaudible|ininteleg|unintelligible|incompreens", re.I)
_WORD = re.compile(r"\w+", re.UNICODE)


def local_spans(transcript: dict[str, Any] | None) -> list[tuple[float, float]]:
    """Trechos que a propria transcricao entrega: marca de inaudivel ou gagueira (a a a)."""
    out = []
    for seg in (transcript or {}).get("segments") or []:
        text = str(seg.get("text") or "")
        words = [w.lower() for w in _WORD.findall(text)]
        stutter = any(words[i] == words[i + 1] == words[i + 2] for i in range(len(words) - 2))
        if _MARKERS.search(text) or stutter:
            out.append((float(seg["start"]), float(seg["end"])))
    return out


def clean_spans(raw: Any, length: float) -> list[tuple[float, float]]:
    """O que o juiz devolveu em "garbled", validado e no tempo do clipe."""
    out = []
    for item in raw if isinstance(raw, list) else []:
        try:
            a, b = float(item[0]), float(item[1])
        except (TypeError, ValueError, IndexError):
            continue
        a, b = max(0.0, a), min(length, b)
        if 0.3 <= b - a <= 8:
            out.append((round(a, 2), round(b, 2)))
    return out[:3]


def apply(
    transcript: dict[str, Any] | None, spans: list[tuple[float, float]], seed: int = 0
) -> dict[str, Any] | None:
    """Troca a fala dos trechos pela frase comica (uma por trecho, alternando)."""
    if not transcript or not spans:
        return transcript
    segs, used = [], 0
    for seg in transcript.get("segments") or []:
        a, b = float(seg.get("start") or 0), float(seg.get("end") or 0)
        hit = any(min(b, y) - max(a, x) > 0.25 * max(0.1, b - a) for x, y in spans)
        if not hit:
            segs.append(seg)
            continue
        line = POOL[(seed + used) % len(POOL)]
        used += 1
        segs.append(
            {
                **seg,
                "text": line,
                "words": [{"word": line, "start": a, "end": b, "comic": True}],
            }
        )
    return {**transcript, "segments": segs}
