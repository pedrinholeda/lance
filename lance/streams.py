"""Cadastro de lives: normaliza URL, descobre plataforma e gera slug."""

from __future__ import annotations

import re
from typing import Any

from .db import DB


def normalize_url(raw: str) -> str:
    """O que a pessoa cola vira um link: 'twitch.tv/canal', 'www.kick.com/x' e 'canal'.

    So o nome (letras, numeros e _) vira um canal da Twitch. Link sem https ganha https.
    """
    text = (raw or "").strip()
    if text.startswith(("http://", "https://")):
        return text
    if re.fullmatch(r"@?[A-Za-z0-9_]{3,25}", text):
        return f"https://www.twitch.tv/{text.lstrip('@').lower()}"
    if re.match(r"^(www\.)?[a-z0-9-]+\.[a-z]{2,}(/|$)", text, re.IGNORECASE):
        return "https://" + text
    return text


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

# duracao do clipe por live: o que muda em moments; "padrao" e o config como esta
LENGTHS: dict[str, dict[str, float]] = {
    "curto": {"min_clip_s": 15, "max_clip_s": 25, "context_pre_s": 20, "context_post_s": 20},
    "padrao": {},
    "longo": {"min_clip_s": 40, "max_clip_s": 75, "context_pre_s": 50, "context_post_s": 35},
}
LENGTH_LABELS = {"curto": "curto (15–25s)", "padrao": "padrão (20–45s)", "longo": "longo (40–75s)"}


def moments_for(moments: dict[str, float], clip_length: str | None) -> dict[str, float]:
    """moments do config com a duracao escolhida para a live por cima."""
    return {**moments, **LENGTHS.get(clip_length or "padrao", {})}


def options(
    spoken_lang: str | None = None,
    caption_lang: str | None = None,
    template: str | None = None,
    templates: list[str] | None = None,
    clip_length: str | None = None,
    note: str | None = None,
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
    clip_length = (clip_length or "").strip().lower() or None
    if clip_length is not None and clip_length not in LENGTHS:
        raise ValueError(f"duracao desconhecida: {clip_length} (use {', '.join(LENGTHS)})")
    out["clip_length"] = None if clip_length == "padrao" else clip_length
    note = " ".join(str(note or "").split()) or None
    if note is not None and len(note) > 200:
        raise ValueError("sobre o canal: no maximo 200 caracteres")
    out["note"] = note
    return out


def add(
    db: DB,
    url: str,
    platform: str | None = None,
    title: str = "",
    slug: str | None = None,
    opts: dict[str, str | None] | None = None,
) -> tuple[str, int]:
    url = normalize_url(url)
    if not url.startswith(("http://", "https://")):
        raise ValueError(
            "link invalido: cole o link da live (ex.: twitch.tv/canal) ou o nome do canal"
        )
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
