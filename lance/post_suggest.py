"""Titulo, legenda e hashtags sugeridos pela IA a partir da transcricao do clipe.

Quando o juiz falha ("llm falhou"), o clipe nasce com o titulo provisorio "Corte 200215"
e sem legenda. A fila automatica pula esses (lance/publish.py). Aqui a IA escreve o post
de novo, so com a fala do clipe: no botao "Sugerir com IA" do clipe, em "Gerar titulos"
na tela Canal e no proprio worker, logo depois do juiz falhar.
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any

from pipeline.util import load_json, log

from . import prompts
from .post_text import MAX_CAPTION, hashtags, update_post

PLACEHOLDER = re.compile(r"^\s*Corte \d{6}\b")
LANG = {"pt": "portugues do Brasil", "en": "ingles", "es": "espanhol"}

# frase que serve para qualquer clipe: nao diz quem fez o que (o titulo inteiro, sem
# acento e pontuacao). "Olha isso: moto vira sozinha" passa, porque diz o que aconteceu.
SLOGANS = {
    "voce nao vai acreditar",
    "voce precisa ver isso",
    "olha isso",
    "olha o que aconteceu",
    "que momento epico",
    "momento epico",
    "melhor momento",
    "ninguem esperava isso",
    "nao acredito",
    "nunca vi isso",
    "isso foi insano",
    "isso e surreal",
    "que isso",
    "incrivel",
}


def _plain(text: str) -> str:
    """Minusculo, sem acento e sem pontuacao: 'Você não vai acreditar!!' -> 'voce nao vai acreditar'."""
    raw = unicodedata.normalize("NFKD", text.lower())
    raw = "".join(ch for ch in raw if not unicodedata.combining(ch))
    return " ".join(re.sub(r"[^\w\s]", " ", raw).split())


def needs_title(title: str | None) -> bool:
    """Titulo que nao pode ir para o YouTube: vazio, o provisorio "Corte 200215" ou lixo.

    Lixo: menos de 3 palavras com letra ou menos de 10 letras (a IA ja devolveu ":"), ou
    um slogan que serve para qualquer clipe ("Você não vai acreditar!!").
    """
    text = (title or "").strip()
    if not text or PLACEHOLDER.match(text) or _plain(text) in SLOGANS:
        return True
    words = [w for w in text.split() if any(ch.isalpha() for ch in w)]
    return len(words) < 3 or sum(ch.isalpha() for ch in text) < 10


def clip_text(row: Any) -> str:
    """A fala do clipe: a transcricao guardada no .json ao lado do video."""
    path = Path(row["path"] or "")
    data = load_json(path.with_suffix(".json"), {}) if row["path"] else {}
    tr = ((data or {}).get("edit") or {}).get("transcript")
    text = tr.get("text") if isinstance(tr, dict) else None
    text = text or (data or {}).get("text") or row["hook"] or ""
    return " ".join(str(text).split())[:3000]


def suggest(router: Any, text: str, channel: str = "", lang: str = "pt") -> dict[str, Any]:
    """Pede o post a IA e devolve so o que passa nas regras do YouTube."""
    if not router:
        raise ValueError("nenhuma IA configurada (chave do OpenRouter no .env)")
    if not text.strip():
        raise ValueError("o clipe nao tem transcricao para a IA ler")
    user = (
        f"Canal: {channel or 'desconhecido'}. Idioma do post: {LANG.get(lang, lang)}.\n"
        f"Transcricao do corte:\n{text}"
    )
    title, out = "", {}
    for _ in range(2):  # a IA as vezes devolve titulo vazio ou ":"; uma segunda chance
        out = router.chat_json(prompts.text("post_suggest_system"), user, 0.5, 400) or {}
        title = " ".join(str(out.get("title") or "").split())[:100]
        if not needs_title(title):
            break
    if needs_title(title):
        raise ValueError(f"a IA nao devolveu um titulo que preste ({title[:30]!r})")
    try:
        tags = hashtags(out.get("hashtags") or [])[:6]
    except ValueError:
        tags = []
    caption = str(out.get("caption") or "").strip()[:MAX_CAPTION]
    return {"title": title, "caption": caption, "hashtags": tags}


def _slug(db: Any, row: Any) -> str:
    try:
        s = db.conn().execute("SELECT slug FROM streams WHERE id=?", (row["stream_id"],)).fetchone()
        return str(s["slug"]) if s else ""
    except Exception:
        return ""


def suggest_for_clip(db: Any, router: Any, clip_id: int, lang: str = "pt") -> dict[str, Any]:
    row = db.clip(clip_id)
    if row is None:
        raise ValueError(f"clipe #{clip_id} nao existe")
    return suggest(router, clip_text(row), _slug(db, row), lang)


def untitled(db: Any) -> list[Any]:
    """Clipes aprovados ou na Revisao, ainda nao publicados, sem titulo de verdade."""
    rows = (
        db.conn()
        .execute(
            "SELECT * FROM clips WHERE path IS NOT NULL"
            " AND (review IS NULL OR review='approved')"
            " AND COALESCE(json_extract(published,'$.state'),'') NOT IN ('done','uploading')"
        )
        .fetchall()
    )
    return [r for r in rows if needs_title(r["title"])]


def fill_missing(db: Any, router: Any, lang: str = "pt", limit: int = 60) -> dict[str, Any]:
    """Da titulo (e legenda, se faltar) a todos os clipes sem titulo. Salva no banco."""
    done, failed = [], []
    for row in untitled(db)[:limit]:
        try:
            post = suggest(router, clip_text(row), _slug(db, row), lang)
            changes: dict[str, Any] = {"title": post["title"]}
            if not (row["caption"] or "").strip() and post["caption"]:
                changes["caption"] = post["caption"]
            if not (row["hashtags"] or "").strip() and post["hashtags"]:
                changes["hashtags"] = post["hashtags"]
            update_post(db, int(row["id"]), changes)
            done.append({"id": int(row["id"]), "title": post["title"]})
        except Exception as exc:  # um clipe ruim nao para os outros
            failed.append({"id": int(row["id"]), "error": str(exc)[:160]})
    if done or failed:
        log(f"[titulos] {len(done)} clipe(s) com titulo novo, {len(failed)} falha(s)")
    return {"done": done, "failed": failed, "left": len(untitled(db))}


def dumps(data: Any) -> bytes:
    return json.dumps(data, ensure_ascii=False).encode("utf-8")
