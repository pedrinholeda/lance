"""Editar as frases de um clipe pronto: gancho e chamada, com re-render.

O clipe sai com o gancho que o LLM escreveu e a chamada da marca. Para trocar depois, o
worker guarda ao lado do .mp4 a fonte limpa do trecho (.src.mp4, sem legenda nem marca) e
o que o render usou (transcricao, layout, facecam, marca) no .json. Daqui sai o mesmo
clipe com as frases novas.
"""

from __future__ import annotations

import json
import os
import re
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


MAX_FIXES = 20
MIN_CLIP_S = 5.0
LAYOUTS = {"stack", "pip", "face", "game"}


def cut_info(state: dict[str, Any]) -> dict[str, float]:
    """Onde o corte esta dentro da fonte limpa (s) e quanto da para mexer.

    A fonte guarda uma margem antes e depois (render.source_pad_s); clipe de antes dela
    tem margem zero e so da para apertar o corte.
    """
    orig = float(state.get("orig_len") or state.get("clip_len") or 0)
    offset = float(state.get("src_offset") or 0)
    src_len = float(state.get("src_len") or offset + orig)
    cut = state.get("cut") or [offset, offset + orig]
    return {
        "start": float(cut[0]),
        "end": float(cut[1]),
        "offset": offset,
        "src_len": src_len,
        "orig_len": orig,
    }


def _cut(state: dict[str, Any], d_start: Any, d_end: Any) -> list[float]:
    """Corte novo a partir do atual, movendo inicio e fim em segundos, dentro da fonte."""
    for value, name in ((d_start, "cut_start"), (d_end, "cut_end")):
        if not isinstance(value, (int, float)) or isinstance(value, bool) or abs(value) > 30:
            raise ValueError(f"{name} precisa ser um numero de segundos (ate 30)")
    info = cut_info(state)
    start = min(max(0.0, info["start"] + float(d_start)), info["src_len"] - MIN_CLIP_S)
    end = max(min(info["src_len"], info["end"] + float(d_end)), start + MIN_CLIP_S)
    return [round(start, 3), round(min(end, info["src_len"]), 3)]


def _layout(state: dict[str, Any], value: Any) -> str:
    current = str(state.get("layout") or "game")
    if value is None:
        return current
    if value not in LAYOUTS:
        raise ValueError(f"layout: use {', '.join(sorted(LAYOUTS))}")
    if value != "game" and not state.get("face"):
        raise ValueError("este clipe nao tem facecam: so o layout game")
    return str(value)


def _shift_words(transcript: dict[str, Any] | None, delta: float, length: float) -> Any:
    """Legenda no tempo do corte novo; o que caiu fora dele sai."""
    if not transcript:
        return transcript
    segs = []
    for seg in transcript.get("segments") or []:
        words = [
            {**w, "start": float(w["start"]) + delta, "end": float(w["end"]) + delta}
            for w in seg.get("words") or []
            if 0.05 < float(w["end"]) + delta and float(w["start"]) + delta < length
        ]
        start, end = float(seg["start"]) + delta, float(seg["end"]) + delta
        if end <= 0.05 or start >= length:
            continue
        segs.append({**seg, "start": max(0.0, start), "end": min(length, end), "words": words})
    return {**transcript, "segments": segs}


def _fixes(raw: Any) -> list[list[str]]:
    """[[errada, certa], ...] validado: uma palavra so de cada lado, curta."""
    if not isinstance(raw, list) or len(raw) > MAX_FIXES:
        raise ValueError(f"fixes precisa ser uma lista de ate {MAX_FIXES} pares")
    out = []
    for pair in raw:
        if not (isinstance(pair, (list, tuple)) and len(pair) == 2):
            raise ValueError("cada correcao e um par [errada, certa]")
        wrong, right = (" ".join(str(x).split()) for x in pair)
        if not wrong or not right or len(wrong) > 40 or len(right) > 40:
            raise ValueError("correcao vazia ou longa demais")
        out.append([wrong, right])
    return out


def _match_case(original: str, new: str) -> str:
    if original.isupper() and len(original) > 1:
        return new.upper()
    if original[:1].isupper():
        return new[:1].upper() + new[1:]
    return new


def apply_fixes(transcript: dict[str, Any] | None, fixes: list[list[str]]) -> dict[str, Any] | None:
    """Troca palavras erradas da legenda, mantendo tempo, pontuacao e maiusculas.

    O ASR erra nome proprio e giria ("Luca" no lugar de "Lucia"); aqui a palavra muda e o
    karaoke continua no mesmo tempo.
    """
    if not transcript or not fixes:
        return transcript
    rules = [(re.compile(rf"(?<!\w){re.escape(w)}(?!\w)", re.IGNORECASE), r) for w, r in fixes]

    def fix(text: str) -> str:
        for pattern, right in rules:
            text = pattern.sub(lambda m, r=right: _match_case(m.group(0), r), text)
        return text

    segs = []
    for seg in transcript.get("segments") or []:
        words = [{**w, "word": fix(w.get("word") or "")} for w in seg.get("words") or []]
        segs.append({**seg, "text": fix(seg.get("text") or ""), "words": words})
    return {**transcript, "segments": segs, "text": fix(transcript.get("text") or "")}


MAX_LINES = 200


def _lines(raw: Any) -> list[dict[str, Any]]:
    """[{"i": linha, "text": texto novo}] validado; texto vazio apaga a linha."""
    if raw is None:
        return []
    if not isinstance(raw, list) or len(raw) > MAX_LINES:
        raise ValueError(f"lines precisa ser uma lista de ate {MAX_LINES} linhas")
    out = []
    for item in raw:
        if not isinstance(item, dict) or not isinstance(item.get("i"), int):
            raise ValueError('cada linha precisa de "i" (numero) e "text"')
        text = " ".join(str(item.get("text") or "").split())
        if len(text) > 200:
            raise ValueError("linha da legenda com mais de 200 caracteres")
        out.append({"i": int(item["i"]), "text": text})
    return out


def apply_lines(
    transcript: dict[str, Any] | None, lines: list[dict[str, Any]]
) -> dict[str, Any] | None:
    """Troca o texto de linhas inteiras da legenda (ou apaga, com texto vazio).

    Com o mesmo numero de palavras, cada uma fica no tempo dela; com outro numero, o tempo
    da linha e dividido igual entre as palavras novas, e o karaoke segue a linha.
    """
    if not transcript or not lines:
        return transcript
    new = {item["i"]: item["text"] for item in lines}
    segs = []
    for i, seg in enumerate(transcript.get("segments") or []):
        if i not in new:
            segs.append(seg)
            continue
        text = new[i]
        if not text:
            continue  # linha apagada
        words_new = text.split()
        old = seg.get("words") or []
        if len(old) == len(words_new):
            words = [{**w, "word": nw} for w, nw in zip(old, words_new, strict=True)]
        else:
            start, end = float(seg["start"]), float(seg["end"])
            step = max(0.05, (end - start) / len(words_new))
            words = [
                {
                    "word": nw,
                    "start": round(start + k * step, 3),
                    "end": round(start + (k + 1) * step, 3),
                }
                for k, nw in enumerate(words_new)
            ]
        segs.append({**seg, "text": text, "words": words})
    return {**transcript, "segments": segs, "text": " ".join(s.get("text") or "" for s in segs)}


# estilo que da para trocar so no clipe aberto (o padrao dos novos fica na Montagem)
STYLE_CHOICES = {
    "hook_style": {"destaque", "classico"},
    "karaoke_style": {"contorno", "caixa"},
    "font": {"Arial Black", "Anton", "Archivo Black", "Bebas Neue", "Bangers"},
}


def _style(raw: Any) -> dict[str, str]:
    """{"hook_style": "destaque", "karaoke_style": "caixa", "font": "Anton"}, validado."""
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError("style precisa ser um objeto")
    out = {}
    for key, value in raw.items():
        allowed = STYLE_CHOICES.get(key)
        if allowed is None:
            raise ValueError(f"style: campo desconhecido {key}")
        if value not in allowed:
            raise ValueError(f"style.{key}: use {', '.join(sorted(allowed))}")
        out[key] = value
    return out


def current_style(render: dict[str, Any] | None) -> dict[str, str]:
    """O estilo com que o clipe esta feito (clipe antigo, sem a chave: gancho classico)."""
    render = render or {}
    return {
        "hook_style": "destaque" if render.get("hook_style") == "destaque" else "classico",
        "karaoke_style": "caixa" if render.get("karaoke_style") == "caixa" else "contorno",
        "font": str(render.get("font") or "Arial Black"),
    }


def plan_edit(state: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
    """Junta o estado salvo do clipe com o que o usuario pediu. Valida tudo antes do render.

    changes aceita: hook (texto), show_hook (bool), cta (texto), show_cta (bool),
    cta_position (auto, top, middle, bottom), end_text (texto do cartao final; vazio usa a
    chamada), show_end (bool, liga o cartao final), fixes (lista de [errada, certa] para
    corrigir palavras da legenda) e style (estilo do gancho, da legenda e a fonte, so neste
    clipe).
    """
    from .branding import POSITIONS_CTA

    known = {
        "hook",
        "show_hook",
        "cta",
        "show_cta",
        "cta_position",
        "end_text",
        "show_end",
        "fixes",
        "lines",
        "cut_start",
        "cut_end",
        "layout",
        "style",
    }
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
        "fixes": _fixes(changes.get("fixes", [])),
        "lines": _lines(changes.get("lines")),
        "cut": _cut(state, changes.get("cut_start", 0), changes.get("cut_end", 0)),
        "layout": _layout(state, changes.get("layout")),
        "style": _style(changes.get("style")),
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


def _switches_for(state: dict[str, Any], plan: dict[str, Any], delta: float, length: float) -> Any:
    """Trocas de camera no corte novo; com o layout trocado para jogo ou rosto, nenhuma."""
    from pipeline.camswitch import shift

    if plan["layout"] not in ("stack", "pip"):
        return None
    return shift(state.get("switches"), delta, length)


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
    from pipeline.progress import task

    # o painel acompanha pela chave clip:<id> (GET /api/progress)
    with task(f"clip:{clip_id}", f"refazendo o clipe #{clip_id}"):
        plan = rerender_file(Path(row["path"] or ""), changes)
    fields: dict[str, Any] = {"hook": plan["hook"]}
    if "start_ts" in plan:
        fields.update(start_ts=plan["start_ts"], end_ts=plan["end_ts"])
    db.update_clip(clip_id, **fields)
    return {"id": clip_id, **plan}


# preferencias que valem para todo clipe refeito, mesmo antigo: a censura de agora, nao a
# do dia em que o clipe saiu. O resto (fonte, cores, posicoes) fica como o clipe foi feito
CURRENT_RENDER = ("audio_censor", "caption_censor")


def _current_render(saved: dict[str, Any]) -> dict[str, Any]:
    try:
        from pipeline.config import Config

        now = Config.load()["render"]
    except Exception:
        return dict(saved)
    return {**saved, **{k: now[k] for k in CURRENT_RENDER if k in now}}


def rerender_file(clip_path: Path, changes: dict[str, Any]) -> dict[str, Any]:
    """Refaz o .mp4 a partir do .src.mp4 e atualiza miniatura e .json."""
    record = load_json(clip_path.with_suffix(".json"), {}) or {}
    state = record.get("edit")
    src = source_path(clip_path)
    if not state or not src.exists():
        raise ValueError("clipe sem fonte para editar (gerado antes desta versao)")

    plan = plan_edit(state, changes)
    # o estilo escolhido no clipe fica salvo nele: a proxima edicao parte dele
    state["render"] = {**state["render"], **plan["style"]}
    render_cfg = {**_current_render(state["render"]), "hook_caption": plan["show_hook"]}
    branding = {
        **(state.get("branding") or {}),
        "cta": plan["cta"] if plan["show_cta"] else "",
        "cta_position": plan["cta_position"],
        "end_card_text": plan["end_text"],
        "end_card": plan["show_end"],
    }

    transcript = apply_lines(apply_fixes(state.get("transcript"), plan["fixes"]), plan["lines"])
    # a transcricao e os tempos guardados contam a partir do corte original
    cut0, cut1 = plan["cut"]
    delta = cut_info(state)["offset"] - cut0
    teaser_at = state.get("teaser_at")
    tmp = clip_path.with_name(clip_path.stem + ".edit.mp4")
    render_clip(
        src,
        cut0,
        cut1,
        tmp,
        render_cfg,
        _shift_words(transcript, delta, cut1 - cut0),
        plan["hook"],
        branding=branding,
        layout=plan["layout"],
        face=state.get("face"),
        focus_x=state.get("focus_x"),
        teaser_at=(float(teaser_at) + delta) if teaser_at is not None else None,
        switches=_switches_for(state, plan, delta, cut1 - cut0),
    )
    os.replace(tmp, clip_path)
    if tmp.with_suffix(".ass").exists():
        os.replace(tmp.with_suffix(".ass"), clip_path.with_suffix(".ass"))
    make_thumb(clip_path)

    state.update(
        {
            "cut": plan["cut"],
            "layout": plan["layout"],
            "clip_len": round(cut1 - cut0, 3),
            "transcript": transcript,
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
    # tempos da live no corte novo (o original fica guardado para as proximas edicoes)
    if record.get("start_ts") is not None:
        orig = float(record.get("orig_start_ts", record["start_ts"]))
        record["orig_start_ts"] = orig
        plan["start_ts"] = round(orig + (cut0 - cut_info(state)["offset"]), 2)
        plan["end_ts"] = round(plan["start_ts"] + (cut1 - cut0), 2)
    save_json(clip_path.with_suffix(".json"), record)
    return plan


def current_branding(
    cfg: Any, live: dict[str, Any] | None, template: str | None = None
) -> dict[str, Any]:
    """A marca de agora para a live do clipe: template, conta (foto, nome, @) e credito.

    template escolhe outro estilo no lugar do da live (aplicar estilo na tela Clipes).
    """
    from .accounts import identity
    from .branding import credit_text
    from .templates import resolve

    live = live or {}
    _render, brand = resolve(cfg, template or live.get("template"))
    brand = {**brand, **identity(cfg, live.get("account"))}
    if brand.get("credit"):
        brand["credit_text"] = credit_text(live.get("url"))
    return brand


def apply_current_brand(
    db: Any, cfg: Any, clip_id: int, template: str | None = None
) -> dict[str, Any]:
    """Troca a marca guardada no clipe pela de agora e refaz o video (sem custo de API).

    Corte, gancho, layout e legenda ficam como estavam; muda so o que e marca: imagem e
    nome do canal, @, credito do streamer, chamada e frase do fim. Com template, aplica
    aquele estilo inteiro: a marca e o visual dele (fonte, legenda, cores, layout padrao).
    """
    row = db.clip(clip_id)
    if row is None:
        raise ValueError(f"clipe #{clip_id} nao existe")
    live = (
        db.conn()
        .execute("SELECT url, template, account FROM streams WHERE id=?", (row["stream_id"],))
        .fetchone()
    )
    clip_path = Path(row["path"] or "")
    record = load_json(clip_path.with_suffix(".json"), {}) or {}
    state = record.get("edit")
    if not state:
        raise ValueError("clipe sem fonte para editar (gerado antes desta versao)")
    live_d = dict(live) if live is not None else None
    state["branding"] = current_branding(cfg, live_d, template)
    if template:
        from .templates import resolve

        render, _brand = resolve(cfg, template)
        state["render"] = {**(state.get("render") or {}), **render}
    # chamada some do clipe quando a marca de agora nao tem chamada (so a frase do fim)
    state["show_cta"] = bool((state["branding"].get("cta") or "").strip())
    record["edit"] = state
    save_json(clip_path.with_suffix(".json"), record)
    return rerender(db, clip_id, {})


# refazer em lote os clipes da Revisao com a marca nova, um de cada vez, em segundo plano
REBRAND: dict[str, Any] = {
    "running": False,
    "done": 0,
    "total": 0,
    "failed": 0,
    "last": None,
    "current": None,
}


def restyle(db: Any, cfg: Any, ids: list[int], template: str | None = None) -> dict[str, Any]:
    """Refaz os clipes escolhidos com a marca de agora (ou com o estilo `template`).

    Em segundo plano, um por vez; o progresso fica em REBRAND. Um lote por vez.
    """
    import threading

    if REBRAND["running"]:
        raise ValueError("ja esta refazendo os clipes")
    if template is not None:
        from .templates import names

        if template not in names(cfg):
            raise ValueError(f"estilo desconhecido: {template}")
    REBRAND.update(running=True, done=0, total=len(ids), failed=0, last=None, current=None)

    def work() -> None:
        from pipeline.util import log

        for cid in ids:
            REBRAND["current"] = cid
            try:
                apply_current_brand(db, cfg, cid, template)
            except Exception as exc:
                REBRAND["failed"] += 1
                log(f"[marca] clipe #{cid}: {exc}")
            REBRAND["done"] += 1
            REBRAND["last"] = cid
        REBRAND["running"] = False
        REBRAND["current"] = None
        log(f"[marca] {REBRAND['done'] - REBRAND['failed']} clipe(s) refeitos com a marca nova")

    threading.Thread(target=work, daemon=True, name="rebrand").start()
    return dict(REBRAND)
