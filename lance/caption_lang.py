"""Legenda num idioma so: traduz (ou tira) as falas que vieram em outro idioma.

O streamer fala portugues e o jogo fala ingles, ou a live inteira e em ingles e o corte sai
para quem fala portugues. A transcricao traz as duas coisas misturadas. Aqui um LLM barato
recebe as falas do clipe aprovado (uma chamada por clipe) e devolve todas no idioma alvo.

Fala que ja estava no idioma alvo fica com o tempo de cada palavra (o karaoke segue a voz).
Fala traduzida nao tem tempo por palavra, porque a ordem muda: as palavras novas sao
espalhadas pela duracao da fala, em proporcao ao tamanho de cada uma.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

LANGS = {"pt": "portugues do Brasil", "en": "ingles", "es": "espanhol"}

SYSTEM = (Path(__file__).parent / "prompts" / "caption_lang.txt").read_text(encoding="utf-8")

# palavras curtas e frequentes que quase so aparecem num idioma: bastam para desconfiar
_STOP = {
    "pt": {
        "que",
        "não",
        "nao",
        "uma",
        "isso",
        "pra",
        "mano",
        "você",
        "voce",
        "tá",
        "ta",
        "né",
        "ele",
        "ela",
        "meu",
        "aqui",
        "muito",
        "então",
        "entao",
        "cara",
        "vai",
        "tem",
        "porra",
    },
    "en": {
        "the",
        "you",
        "what",
        "this",
        "that",
        "is",
        "are",
        "i'm",
        "it's",
        "don't",
        "my",
        "bro",
        "oh",
        "yeah",
        "with",
        "and",
        "gonna",
        "get",
        "go",
        "we",
        "they",
        "your",
    },
    "es": {
        "qué",
        "pero",
        "esto",
        "eso",
        "muy",
        "está",
        "estoy",
        "hermano",
        "vamos",
        "porque",
        "tengo",
        "aquí",
        "mira",
        "señor",
        "nada",
        "también",
    },
}
_WORD = re.compile(r"[a-zà-ú']+")


def guess(text: str) -> str | None:
    """Idioma provavel de uma fala pelas palavras frequentes; None se nao der para dizer."""
    words = _WORD.findall((text or "").lower())
    if not words:
        return None
    hits = {lang: sum(w in stop for w in words) for lang, stop in _STOP.items()}
    best = max(hits, key=lambda k: hits[k])
    if hits[best] == 0:
        return None
    # empate nao decide: "ta" e "go" sozinhos nao bastam
    if sorted(hits.values())[-2] == hits[best]:
        return None
    return best


def needs_pass(transcript: dict[str, Any] | None, target: str, spoken: str | None) -> bool:
    """Vale gastar a chamada? Live em outro idioma sempre; mesma lingua so com fala estranha."""
    segs = (transcript or {}).get("segments") or []
    if not segs or target not in LANGS:
        return False
    if spoken and spoken != target:
        return True
    return any(guess(s.get("text") or "") not in (None, target) for s in segs)


def _same(a: str, b: str) -> bool:
    norm = lambda t: " ".join(_WORD.findall((t or "").lower()))  # noqa: E731
    return norm(a) == norm(b)


def _spread(text: str, start: float, end: float) -> list[dict[str, Any]]:
    """Palavras traduzidas espalhadas pela fala, em proporcao ao tamanho de cada uma."""
    words = text.split()
    if not words:
        return []
    total = sum(len(w) + 1 for w in words)
    span = max(0.2, end - start)
    out, t = [], start
    for w in words:
        d = span * (len(w) + 1) / total
        out.append({"word": w, "start": round(t, 3), "end": round(t + d, 3)})
        t += d
    return out


def apply(transcript: dict[str, Any], lines: dict[int, str]) -> dict[str, Any]:
    """Monta a transcricao nova. Fala sem resposta fica como estava."""
    segs = []
    for i, seg in enumerate(transcript.get("segments") or []):
        old = seg.get("text") or ""
        new = lines.get(i, old)
        new = " ".join(str(new).split())
        if not new:
            continue  # o modelo tirou: ruido ou fala do jogo sem importancia
        if _same(new, old):
            segs.append(seg)
            continue
        start, end = float(seg.get("start") or 0.0), float(seg.get("end") or 0.0)
        segs.append({**seg, "text": new, "words": _spread(new, start, end), "translated": True})
    return {**transcript, "segments": segs, "text": " ".join(s["text"] for s in segs)}


def unify(
    router: Any, transcript: dict[str, Any], target: str
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Uma chamada ao LLM; devolve (transcricao num idioma, resposta crua para o custo)."""
    segs = transcript.get("segments") or []
    numbered = "\n".join(f"{i}: {(s.get('text') or '').strip()}" for i, s in enumerate(segs))
    user = f"Idioma alvo: {LANGS[target]}\n\nFalas:\n{numbered}"
    raw = router.chat_json(SYSTEM, user, temperature=0.2, max_tokens=1500)
    return apply(transcript, _lines(raw.get("lines"), len(segs))), raw


def _lines(got: Any, n: int) -> dict[int, str]:
    """Resposta do modelo -> {numero da fala: texto}. Aceita as formas que ele inventa.

    Pedido: [{"i": 0, "text": "..."}]. Ja veio {"0": "..."} e ["...", "..."] (um texto por
    fala, em ordem; so vale com o mesmo numero de falas). Item quebrado e ignorado.
    """
    if isinstance(got, dict):
        got = [{"i": k, "text": v} for k, v in got.items()]
    if not isinstance(got, list):
        return {}
    if got and all(isinstance(x, str) for x in got):
        return dict(enumerate(got)) if len(got) == n else {}
    lines: dict[int, str] = {}
    for item in got:
        if not isinstance(item, dict):
            continue
        try:
            lines[int(item["i"])] = str(item.get("text") or "")
        except (KeyError, TypeError, ValueError):
            continue
    return lines
