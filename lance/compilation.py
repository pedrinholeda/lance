"""Compilado "melhores da live": os melhores clipes do dia de uma live num video so.

Escolhe pela nota (aprovado na Revisao vem antes; rejeitado nunca entra), ate `top` clipes
e `max_s` segundos, e junta na ordem em que aconteceram. Sai ao lado dos clipes do dia,
com um .txt de capitulos pronto para a descricao do YouTube. Nao gasta API: so ffmpeg.
Ideia do Clips Kitty.
"""

from __future__ import annotations

import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from pipeline.ingest import probe_duration
from pipeline.util import find_exe, log

_lock = threading.Lock()

# tema que o juiz da a cada clipe (campo "tema"): o compilado pode juntar so um tema
THEMES = {
    "bug": "bugs e glitches",
    "acidente": "acidentes e batidas",
    "susto": "sustos",
    "raiva": "raiva",
    "risada": "risadas",
    "jogada": "jogadas",
}


def clean_theme(raw: Any) -> str | None:
    text = str(raw or "").strip().lower()
    return text if text in THEMES else None


def _day_bounds(day: str) -> tuple[float, float]:
    start = datetime.strptime(day, "%Y-%m-%d").timestamp()
    return start, start + 86400


def pick(
    db: Any,
    slug: str,
    day: str,
    top: int = 5,
    max_s: float = 180.0,
    theme: str | None = None,
    days: int = 1,
) -> list[dict[str, Any]]:
    """Os clipes do compilado, ja na ordem em que aconteceram.

    theme junta so um tema (bugs, acidentes...); days olha mais dias para tras (um
    compilado de bugs da semana). slug "todas" pega todas as lives.
    """
    start, end = _day_bounds(day)
    start -= 86400 * (max(1, min(31, days)) - 1)
    sql = (
        "SELECT c.id, c.title, c.hook, c.score, c.path, c.review, c.start_ts, c.created_at"
        " FROM clips c JOIN streams s ON s.id = c.stream_id"
        " WHERE c.created_at >= ? AND c.created_at < ?"
        " AND COALESCE(c.review, '') != 'rejected' AND c.path IS NOT NULL"
    )
    args: list[Any] = [start, end]
    if slug != "todas":
        sql += " AND s.slug=?"
        args.append(slug)
    if theme:
        sql += " AND json_extract(c.meta, '$.theme') = ?"
        args.append(theme)
    rows = db.conn().execute(sql, args).fetchall()
    ranked = sorted(
        (dict(r) for r in rows if Path(r["path"]).exists()),
        key=lambda r: (r["review"] == "approved", float(r["score"] or 0)),
        reverse=True,
    )
    chosen: list[dict[str, Any]] = []
    total = 0.0
    for r in ranked:
        if len(chosen) >= top:
            break
        dur = probe_duration(Path(r["path"]))
        if dur <= 0 or (chosen and total + dur > max_s):
            continue
        chosen.append({**r, "duration": round(dur, 2)})
        total += dur
    return sorted(chosen, key=lambda r: float(r["start_ts"] or r["created_at"] or 0))


def pick_ids(db: Any, ids: list[int], max_s: float = 600.0) -> list[dict[str, Any]]:
    """Os clipes escolhidos a dedo (tela Clipes), na ordem em que aconteceram."""
    if not ids:
        return []
    marks = ",".join("?" * len(ids))
    rows = (
        db.conn()
        .execute(
            "SELECT id, title, hook, score, path, review, start_ts, created_at FROM clips"
            f" WHERE id IN ({marks}) AND path IS NOT NULL",
            [int(i) for i in ids],
        )
        .fetchall()
    )
    chosen, total = [], 0.0
    for r in sorted(rows, key=lambda r: float(r["start_ts"] or r["created_at"] or 0)):
        if not Path(r["path"]).exists():
            continue
        dur = probe_duration(Path(r["path"]))
        if dur <= 0 or total + dur > max_s:
            continue
        chosen.append({**dict(r), "duration": round(dur, 2)})
        total += dur
    return chosen


def chapters(clips: list[dict[str, Any]]) -> list[str]:
    """'0:00 titulo' por clipe, para a descricao do YouTube."""
    out, t = [], 0.0
    for c in clips:
        out.append(f"{int(t // 60)}:{int(t % 60):02d} {c['title'] or c['hook'] or 'momento'}")
        t += float(c["duration"])
    return out


def output_path(out_dir: Path, slug: str, day: str, theme: str | None = None) -> Path:
    suffix = f"_{theme}" if theme else ""
    return Path(out_dir) / day / slug / f"compilado_{slug}_{day}{suffix}.mp4"


def build(
    db: Any,
    cfg: Any,
    slug: str,
    day: str | None = None,
    top: int = 5,
    max_s: float = 180.0,
    theme: str | None = None,
    days: int = 1,
    ids: list[int] | None = None,
) -> dict[str, Any]:
    """Compilado do dia (top por nota) ou, com ids, dos clipes escolhidos a dedo."""
    day = day or time.strftime("%Y-%m-%d")
    _day_bounds(day)  # valida a data
    if theme is not None and clean_theme(theme) is None:
        raise ValueError(f"tema desconhecido: use {', '.join(THEMES)}")
    if ids:
        # nome unico por montagem: dois compilados escolhidos no mesmo dia nao se sobrescrevem
        slug = f"selecao-{time.strftime('%H%M%S')}"
        clips = pick_ids(db, ids)
    else:
        clips = pick(db, slug, day, top, max_s, theme=theme, days=days)
    if len(clips) < 2:
        what = f"de {THEMES[theme]} " if theme else ""
        raise ValueError(f"precisa de pelo menos 2 clipes {what}no periodo para um compilado")
    out = output_path(cfg.out_dir, slug, day, theme)
    out.parent.mkdir(parents=True, exist_ok=True)
    render = cfg["render"]
    w, h, fps = int(render["width"]), int(render["height"]), int(render.get("fps") or 30)
    # cada clipe termina com a frase grande do fim ("SEGUE PRA MAIS"): no meio do compilado
    # ela atrapalha, entao sai de todos menos do ultimo
    brand = cfg["branding"]
    end_s = float(brand.get("end_card_s") or 0) if brand.get("end_card", True) else 0.0
    # mesmo tamanho, fps e audio para todos antes de juntar (clipe antigo pode diferir)
    parts = []
    for i, c in enumerate(clips):
        keep = float(c["duration"])
        if i < len(clips) - 1 and end_s and keep - end_s > 3:
            keep -= end_s
            c["duration"] = round(keep, 2)
        parts.append(
            f"[{i}:v]trim=0:{keep:.3f},setpts=PTS-STARTPTS,"
            f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,fps={fps},setsar=1,format=yuv420p[v{i}];"
            f"[{i}:a]atrim=0:{keep:.3f},asetpts=PTS-STARTPTS,"
            f"aresample=48000,aformat=channel_layouts=stereo[a{i}]"
        )
    joined = "".join(f"[v{i}][a{i}]" for i in range(len(clips)))
    graph = ";".join(parts) + f";{joined}concat=n={len(clips)}:v=1:a=1[v][a]"
    tmp = out.with_suffix(".tmp.mp4")
    cmd = [find_exe("ffmpeg"), "-y", "-hide_banner", "-loglevel", "error"]
    for c in clips:
        cmd += ["-i", str(c["path"])]
    cmd += [
        "-filter_complex",
        graph,
        "-map",
        "[v]",
        "-map",
        "[a]",
        "-c:v",
        "libx264",
        "-preset",
        str(render.get("preset") or "veryfast"),
        "-crf",
        str(render.get("crf") or 20),
        "-c:a",
        "aac",
        "-b:a",
        "160k",
        "-movflags",
        "+faststart",
        str(tmp),
    ]
    if not _lock.acquire(blocking=False):
        raise ValueError("ja tem um compilado sendo montado: espere terminar")
    try:
        from pipeline.progress import report, task
        from pipeline.util import run_progress

        with task("compilado", "montando o compilado"):
            run_progress(cmd, sum(float(c["duration"]) for c in clips), report)
        tmp.replace(out)
    finally:
        _lock.release()
        tmp.unlink(missing_ok=True)
    marks = chapters(clips)
    out.with_suffix(".txt").write_text(
        f"{THEMES[theme].capitalize() if theme else 'Melhores'} da live de {slug} ({day})\n\n"
        + "\n".join(marks)
        + "\n",
        encoding="utf-8",
    )
    dur = probe_duration(out)
    log(f"[compilado] {out.name}: {len(clips)} clipes, {dur:.0f}s")
    return {
        "slug": slug,
        "day": day,
        "theme": theme,
        "path": str(out),
        "duration": round(dur, 1),
        "clips": [c["id"] for c in clips],
        "chapters": marks,
    }
