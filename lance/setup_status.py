"""Primeiros passos: o que ja esta pronto e o que falta para o lance cortar e publicar.

So diz se cada coisa existe. Chave de API nunca sai daqui: nem valor, nem pedaco.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from pipeline.util import find_exe


def _has(*names: str) -> bool:
    return any(os.environ.get(n, "").strip() for n in names)


def status(cfg: Any, db: Any) -> dict[str, Any]:
    from . import publish_youtube as yt
    from .asr import ASR
    from .capture import streamlink_cmd

    try:
        find_exe("ffmpeg")
        ffmpeg = True
    except FileNotFoundError:
        ffmpeg = False
    try:
        asr_ok = bool(ASR(cfg["asr"]))
    except Exception:
        asr_ok = False
    lives = len(db.streams("active"))
    pricing = cfg.data.get("pricing") or {}
    budget = float(pricing.get("daily_budget_usd") or 0)
    rostos = Path(cfg.work_dir) / "rostos"
    has_faces = rostos.is_dir() and any(p.is_dir() and any(p.iterdir()) for p in rostos.iterdir())

    steps = [
        {
            "id": "ffmpeg",
            "label": "ffmpeg instalado",
            "done": ffmpeg,
            "how": "No Windows: winget install Gyan.FFmpeg. Depois feche e abra o terminal.",
        },
        {
            "id": "streamlink",
            "label": "streamlink instalado",
            "done": streamlink_cmd() is not None,
            "how": "Já vem no requirements.txt: .venv\\Scripts\\pip install -r requirements.txt",
        },
        {
            "id": "llm",
            "label": "Chave de IA (OpenRouter)",
            "done": _has("OPENROUTER_API_KEY"),
            "how": "Crie em openrouter.ai e coloque em OPENROUTER_API_KEY no arquivo .env.",
        },
        {
            "id": "asr",
            "label": "Transcrição",
            "done": asr_ok,
            "how": "A chave do OpenRouter já basta. GROQ_API_KEY no .env deixa a triagem mais barata.",
        },
        {
            "id": "live",
            "label": "Primeira live cadastrada",
            "done": lives > 0,
            "how": "Em Lives, + Adicionar live, e cole o link do canal.",
        },
        {
            "id": "budget",
            "label": "Orçamento do dia",
            "done": budget > 0,
            "optional": True,
            "how": "Um teto de gasto com IA por dia, em Ajustes → Custos. Sem ele, não há limite.",
        },
        {
            "id": "youtube",
            "label": "YouTube conectado",
            "done": bool(yt.status().get("ready")),
            "optional": True,
            "how": "Só para publicar sozinho. Veja a tela Canal.",
        },
        {
            "id": "twitch",
            "label": "Clipes dos espectadores da Twitch",
            "done": _has("TWITCH_CLIENT_ID") and _has("TWITCH_CLIENT_SECRET"),
            "optional": True,
            "how": "App grátis em dev.twitch.tv: TWITCH_CLIENT_ID e TWITCH_CLIENT_SECRET no .env.",
        },
        {
            "id": "faces",
            "label": "Fotos do streamer para a câmera",
            "done": has_faces,
            "optional": True,
            "how": "Use 'Câmera errada?' na Revisão, ou ponha fotos em work/rostos/<live>/.",
        },
    ]
    required = [s for s in steps if not s.get("optional")]
    return {
        "steps": steps,
        "done": sum(1 for s in required if s["done"]),
        "total": len(required),
        "ready": all(s["done"] for s in required),
    }
