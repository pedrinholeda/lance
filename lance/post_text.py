"""Titulo, legenda e hashtags do post de um clipe, editados na Revisao.

Nao refaz o video: muda o banco (o que vai para o YouTube), o .txt ao lado do clipe e o
.json. Clipe ja publicado ou subindo nao muda: o que esta no YouTube nao acompanharia.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from pipeline.util import load_json, save_json

# limites do YouTube: titulo ate 100, descricao ate 5000 (rodape e hashtags juntos)
MAX_TITLE = 100
MAX_CAPTION = 2000
MAX_TAGS = 15
TAG = re.compile(r"^#?[\wÀ-ɏ]{1,40}$")


def _text(value: Any, field: str, limit: int, required: bool = False) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} precisa ser texto")
    out = value.strip() if field == "caption" else " ".join(value.split())
    if required and not out:
        raise ValueError(f"{field} nao pode ficar vazio")
    if len(out) > limit:
        raise ValueError(f"{field} passa de {limit} caracteres")
    return out


def hashtags(value: Any) -> list[str]:
    """'#gta6 #cortes', 'gta6, cortes' ou ['gta6'] -> ['#gta6', '#cortes']."""
    if isinstance(value, str):
        items = re.split(r"[\s,]+", value)
    elif isinstance(value, list):
        items = [str(v) for v in value]
    else:
        raise ValueError("hashtags precisa ser texto ou lista")
    out: list[str] = []
    for raw in items:
        raw = raw.strip()
        if not raw:
            continue
        if not TAG.match(raw):
            raise ValueError(f"hashtag invalida: {raw[:40]}")
        tag = "#" + raw.lstrip("#")
        if tag.lower() not in {t.lower() for t in out}:
            out.append(tag)
    if len(out) > MAX_TAGS:
        raise ValueError(f"no maximo {MAX_TAGS} hashtags")
    return out


def update_post(db: Any, clip_id: int, changes: dict[str, Any]) -> dict[str, Any]:
    row = db.clip(clip_id)
    if row is None:
        raise ValueError(f"clipe #{clip_id} nao existe")
    try:
        published = json.loads(row["published"]) if row["published"] else {}
    except ValueError:
        published = {}
    if (published or {}).get("state") in ("done", "uploading"):
        raise ValueError("clipe ja publicado: o post no YouTube nao mudaria")
    if not isinstance(changes, dict):
        raise ValueError("corpo precisa ser um objeto")

    title = row["title"] or ""
    caption = row["caption"] or ""
    tags = (row["hashtags"] or "").split()
    if "title" in changes:
        title = _text(changes["title"], "title", MAX_TITLE, required=True)
    if "caption" in changes:
        caption = _text(changes["caption"], "caption", MAX_CAPTION)
    if "hashtags" in changes:
        tags = hashtags(changes["hashtags"])

    db.update_clip(clip_id, title=title, caption=caption, hashtags=" ".join(tags))
    path = Path(row["path"] or "")
    if path.name:
        if path.with_suffix(".txt").exists() or path.exists():
            path.with_suffix(".txt").write_text(
                "\n".join([title, "", caption, "", " ".join(tags)]).strip(), encoding="utf-8"
            )
        record = load_json(path.with_suffix(".json"), None)
        if isinstance(record, dict):
            record.update(title=title, caption=caption, hashtags=tags)
            save_json(path.with_suffix(".json"), record)
    return {"id": clip_id, "title": title, "caption": caption, "hashtags": tags}
