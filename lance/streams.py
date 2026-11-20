"""Cadastro de lives: normaliza URL, descobre plataforma e gera slug."""

from __future__ import annotations

import re
from typing import Any

from .db import DB


def detect_platform(url: str) -> str:
    u = (url or "").lower()
    if "twitch.tv" in u:
        return "twitch"
    if "youtube.com" in u or "youtu.be" in u:
        return "youtube"
    if "kick.com" in u:
        return "kick"
    if "tiktok.com" in u:
        return "tiktok"
    return "other"


def make_slug(url: str, platform: str) -> str:
    if platform == "youtube":
        m = re.search(r"[?&]v=([\w-]{6,})", url)
        if m:
            return f"yt-{m.group(1)}"[:40]
        m = re.search(r"/(?:channel|c|@)([\w.-]+)", url)
        if m:
            return f"yt-{m.group(1).lower()}"[:40]
    tail = url.rstrip("/").split("/")[-1].split("?")[0]
    slug = re.sub(r"[^\w.-]+", "-", tail).strip("-").lower() or "live"
    return slug[:40]


# idiomas que a live pode falar e em que a legenda pode sair
LANGS = {"pt": "português", "en": "inglês", "es": "espanhol"}


def options(
    spoken_lang: str | None = None,
    caption_lang: str | None = None,
    template: str | None = None,
    templates: list[str] | None = None,
) -> dict[str, str | None]:
    """Valida as opcoes de uma live. Vazio = padrao do config (sem traducao)."""
    out: dict[str, str | None] = {}
    for key, value in (("spoken_lang", spoken_lang), ("caption_lang", caption_lang)):
        value = (value or "").strip().lower() or None
        if value is not None and value not in LANGS:
            raise ValueError(f"{key}: idioma desconhecido '{value}' (use {', '.join(LANGS)})")
        out[key] = value
    template = (template or "").strip() or None
    if template is not None and templates is not None and template not in templates:
        raise ValueError(f"template desconhecido: {template}")
    out["template"] = template
    return out


def add(
    db: DB,
    url: str,
    platform: str | None = None,
    title: str = "",
    slug: str | None = None,
    opts: dict[str, str | None] | None = None,
) -> tuple[str, int]:
    url = (url or "").strip()
    if not url.startswith(("http://", "https://")):
        raise ValueError("url invalida: comece com https://")
    plat = platform or detect_platform(url)
    final_slug = slug or make_slug(url, plat)
    sid = db.add_stream(final_slug, url, plat, title)
    if opts:
        db.set_stream_options(final_slug, **opts)
    return final_slug, sid


def list_all(db: DB) -> list[dict[str, Any]]:
    return [
        {
            "slug": r["slug"],
            "url": r["url"],
            "platform": r["platform"],
            "title": r["title"],
            "status": r["status"],
        }
        for r in db.streams(None)
    ]
