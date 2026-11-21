"""Editar as frases de um clipe pronto: gancho e chamada, com re-render.

O clipe sai com o gancho que o LLM escreveu e a chamada da marca. Para trocar depois, o
worker guarda ao lado do .mp4 a fonte limpa do trecho (.src.mp4, sem legenda nem marca) e
o que o render usou (transcricao, layout, facecam, marca) no .json. Daqui sai o mesmo
clipe com as frases novas.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from pipeline.render import make_thumb, render_clip
from pipeline.util import find_exe, load_json, run, save_json

MAX_TEXT = 120


def source_path(clip_path: Path) -> Path:
    return clip_path.with_suffix(".src.mp4")


def save_source(window: Path, start_s: float, length_s: float, clip_path: Path) -> Path:
    """Trecho do clipe sem nada queimado, para re-render. Corte exato (reencoda)."""
    out = source_path(clip_path)
    run(
        [
            find_exe("ffmpeg"),
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{start_s:.3f}",
            "-i",
            str(window),
            "-t",
            f"{length_s:.3f}",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "16",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            str(out),
        ]
    )
    return out


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} precisa ser texto")
    value = " ".join(value.split())
    if len(value) > MAX_TEXT:
        raise ValueError(f"{field} passa de {MAX_TEXT} caracteres")
    return value


def plan_edit(state: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
    """Junta o estado salvo do clipe com o que o usuario pediu. Valida tudo antes do render.

    changes aceita: hook (texto), show_hook (bool), cta (texto), show_cta (bool),
    cta_position (auto, top, middle, bottom), end_text (texto do cartao final; vazio usa a
    chamada) e show_end (bool, liga o cartao final).
    """
    from .branding import POSITIONS_CTA

    known = {"hook", "show_hook", "cta", "show_cta", "cta_position", "end_text", "show_end"}
    extra = set(changes) - known
    if extra:
        raise ValueError(f"campo desconhecido: {', '.join(sorted(extra))}")
    brand = state.get("branding") or {}
    out = {
        "hook": state.get("hook") or "",
        "show_hook": bool(state.get("show_hook", True)),
        "cta": brand.get("cta") or "",
        "show_cta": bool(state.get("show_cta", True)),
        "cta_position": str(brand.get("cta_position") or "auto"),
        "end_text": brand.get("end_card_text") or "",
        "show_end": bool(brand.get("end_card", True)),
    }
    for key in ("hook", "cta", "end_text"):
        if key in changes:
            out[key] = _text(changes[key], key)
    if "cta_position" in changes:
        if changes["cta_position"] not in POSITIONS_CTA:
            raise ValueError(f"cta_position: use {', '.join(sorted(POSITIONS_CTA))}")
        out["cta_position"] = changes["cta_position"]
    for key in ("show_hook", "show_cta", "show_end"):
        if key in changes:
            if not isinstance(changes[key], bool):
                raise ValueError(f"{key} precisa ser true ou false")
            out[key] = changes[key]
    return out


def rerender(db: Any, clip_id: int, changes: dict[str, Any]) -> dict[str, Any]:
    """Refaz o clipe do banco com as frases novas. Recusa clipe ja publicado."""
    row = db.clip(clip_id)
    if row is None:
        raise ValueError(f"clipe #{clip_id} nao existe")
    try:
        published = json.loads(row["published"]) if row["published"] else {}
    except ValueError:
        published = {}
    if (published or {}).get("state") in ("done", "uploading"):
        raise ValueError("clipe ja publicado: edite antes de publicar")
    plan = rerender_file(Path(row["path"] or ""), changes)
    db.update_clip(clip_id, hook=plan["hook"])
    return {"id": clip_id, **plan}


def rerender_file(clip_path: Path, changes: dict[str, Any]) -> dict[str, Any]:
    """Refaz o .mp4 a partir do .src.mp4 e atualiza miniatura e .json."""
    record = load_json(clip_path.with_suffix(".json"), {}) or {}
    state = record.get("edit")
    src = source_path(clip_path)
    if not state or not src.exists():
        raise ValueError("clipe sem fonte para editar (gerado antes desta versao)")

    plan = plan_edit(state, changes)
    render_cfg = {**state["render"], "hook_caption": plan["show_hook"]}
    branding = {
        **(state.get("branding") or {}),
        "cta": plan["cta"] if plan["show_cta"] else "",
        "cta_position": plan["cta_position"],
        "end_card_text": plan["end_text"],
        "end_card": plan["show_end"],
    }

    tmp = clip_path.with_name(clip_path.stem + ".edit.mp4")
    render_clip(
        src,
        0.0,
        float(state["clip_len"]),
        tmp,
        render_cfg,
        state.get("transcript"),
        plan["hook"],
        branding=branding,
        layout=state.get("layout") or "game",
        face=state.get("face"),
        focus_x=state.get("focus_x"),
    )
    os.replace(tmp, clip_path)
    if tmp.with_suffix(".ass").exists():
        os.replace(tmp.with_suffix(".ass"), clip_path.with_suffix(".ass"))
    make_thumb(clip_path)

    state.update(
        {
            "hook": plan["hook"],
            "show_hook": plan["show_hook"],
            "show_cta": plan["show_cta"],
            "branding": {
                **(state.get("branding") or {}),
                "cta": plan["cta"],
                "cta_position": plan["cta_position"],
                "end_card_text": plan["end_text"],
                "end_card": plan["show_end"],
            },
        }
    )
    record["edit"] = state
    record["hook"] = plan["hook"]
    save_json(clip_path.with_suffix(".json"), record)
    return plan
