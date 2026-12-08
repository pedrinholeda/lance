"""Quanto o lance ocupa no disco, e botoes para liberar espaco.

Quatro tipos de arquivo crescem sem parar se ninguem limpar:

- VODs baixados: a live inteira que a importacao baixou (de 3 a 20 GB cada). Depois de
  analisada ela nao serve mais: cada clipe guarda o proprio trecho (.src.mp4).
- Clipes rejeitados: o video e a fonte de um clipe que voce descartou.
- Fontes de clipes publicados: o trecho guardado para editar; clipe publicado nao e editado.
- Capturas antigas das lives: pedacos do buffer de lives que nao estao mais no ar.

Nada aqui apaga clipe aprovado ou na revisao, nem arquivo de importacao que esta rodando.
"""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any

from pipeline.util import log

# capturas das lives: so o que nao e mexido ha 6h (o buffer de uma live no ar se renova)
CAPTURE_STALE_S = 6 * 3600
CAPTURE_EXT = {".ts", ".mp4", ".wav", ".m4a", ".mkv"}
# pastas de trabalho que nao sao captura de live
NOT_CAPTURE = {"vod", "_preview", "_selftest", "avatars", "_vod"}

LABELS = {
    "vods": ("VODs baixados", "a live inteira de cada importação; os clipes já têm o trecho deles"),
    "rejeitados": ("Clipes rejeitados", "vídeo e fonte dos clipes que você rejeitou"),
    "fontes": (
        "Fontes de clipes publicados",
        "o trecho guardado para editar; clipe publicado não é editado",
    ),
    "capturas": ("Capturas antigas das lives", "pedaços do buffer de lives paradas há mais de 6h"),
}


def _size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _busy_vod_files(work: Path) -> set[str]:
    """Arquivos de importacao que ainda estao baixando ou sendo analisados."""
    from .vod import jobs

    busy: set[str] = set()
    for job in jobs(work):
        if job.get("status") in ("na fila", "baixando", "analisando") and job.get("file_id"):
            busy.add(str(job["file_id"]))
    return busy


def _vod_files(work: Path) -> list[Path]:
    files = work / "vod" / "files"
    if not files.is_dir():
        return []
    busy = _busy_vod_files(work)
    return [
        f
        for f in files.iterdir()
        if f.is_file() and not any(f.name.startswith(b + ".") for b in busy)
    ]


def _published(raw: Any) -> bool:
    if not raw:
        return False
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
        return str(data.get("state") or "") == "done"
    except (ValueError, AttributeError):
        return False


def _rejected_ids(db: Any) -> list[int]:
    """Rejeitados que ainda tem o video no disco (a limpeza automatica tira o video e deixa
    o registro, que guarda o voto)."""
    return [
        int(r["id"])
        for r in db.clips_by("rejeitados", limit=100000)
        if r["path"] and Path(r["path"]).exists()
    ]


def _published_sources(db: Any) -> list[Path]:
    out = []
    for row in db.clips(limit=100000):
        if row["path"] and _published(row["published"]):
            src = Path(row["path"]).with_suffix(".src.mp4")
            if src.exists():
                out.append(src)
    return out


def _captures(work: Path, now: float | None = None) -> list[Path]:
    now = time.time() if now is None else now
    out = []
    for folder in work.iterdir() if work.is_dir() else []:
        if not folder.is_dir() or folder.name in NOT_CAPTURE or folder.name.startswith("_"):
            continue
        for f in folder.rglob("*"):
            if f.is_file() and f.suffix.lower() in CAPTURE_EXT:
                try:
                    if now - f.stat().st_mtime >= CAPTURE_STALE_S:
                        out.append(f)
                except OSError:
                    continue
    return out


def _clip_bytes(db: Any, ids: list[int]) -> int:
    from .maintenance import clip_files

    total = 0
    for cid in ids:
        row = db.clip(cid)
        if row is not None and row["path"]:
            total += sum(_size(f) for f in clip_files(Path(row["path"])) if f.exists())
    return total


def usage(cfg: Any, db: Any) -> dict[str, Any]:
    """Espaco livre no disco e quanto cada tipo de arquivo ocupa."""
    work = Path(cfg.work_dir)
    disk = shutil.disk_usage(work if work.exists() else Path.cwd())
    vods = _vod_files(work)
    rejected = _rejected_ids(db)
    sources = _published_sources(db)
    caps = _captures(work)
    sizes = {
        "vods": (sum(_size(f) for f in vods), len(vods)),
        "rejeitados": (_clip_bytes(db, rejected), len(rejected)),
        "fontes": (sum(_size(f) for f in sources), len(sources)),
        "capturas": (sum(_size(f) for f in caps), len(caps)),
    }
    return {
        "free": disk.free,
        "total": disk.total,
        "items": [
            {"key": k, "label": LABELS[k][0], "hint": LABELS[k][1], "bytes": b, "count": n}
            for k, (b, n) in sizes.items()
        ],
    }


def clean(cfg: Any, db: Any, key: str) -> dict[str, Any]:
    """Apaga um tipo de arquivo. Devolve quantos arquivos/clipes sairam e o espaco liberado."""
    if key not in LABELS:
        raise ValueError(f"o que limpar: {', '.join(LABELS)}")
    work = Path(cfg.work_dir)
    freed = removed = 0
    if key == "rejeitados":
        from .maintenance import delete_clip

        for cid in _rejected_ids(db):
            try:
                freed += delete_clip(db, cid)["bytes_freed"]
                removed += 1
            except ValueError as exc:
                log(f"[espaco] clipe #{cid} ficou: {exc}")
    else:
        files = {"vods": _vod_files, "capturas": _captures}.get(key)
        targets = files(work) if files else _published_sources(db)
        for f in targets:
            size = _size(f)
            try:
                f.unlink()
            except OSError as exc:
                log(f"[espaco] {f.name} ficou: {exc}")
                continue
            freed += size
            removed += 1
    log(f"[espaco] {LABELS[key][0]}: {removed} apagado(s), {freed / 1e9:.1f} GB")
    return {"key": key, "removed": removed, "bytes_freed": freed}
