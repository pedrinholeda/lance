"""Limpeza automatica: clipes antigos, arquivos orfaos, log e custo.

Regra de ouro: clipe que nunca foi publicado NAO e apagado por padrao.
Arquivo e dado do usuario; apagar sem certeza e pior que gastar disco.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from pipeline.util import log

from .db import DB

DAY = 86400.0


def _age_days(ts: float | None) -> float:
    if not ts:
        return 0.0
    return (time.time() - float(ts)) / DAY


def _published_state(raw: Any) -> str:
    if not raw:
        return ""
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
        return str(data.get("state") or "")
    except Exception:
        return ""


def _size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _mtime(path: Path) -> float | None:
    try:
        return path.stat().st_mtime
    except OSError:
        return None


def clip_files(path: Path) -> list[Path]:
    """O .mp4 do clipe e tudo o que vive e morre com ele."""
    return [path] + [
        path.with_suffix(s) for s in (".jpg", ".json", ".txt", ".ass", ".src.mp4", ".faces.jpg")
    ]


def delete_clip(db: DB, clip_id: int) -> dict[str, Any]:
    """Apaga um clipe de vez: arquivos, fila de publicacao e registro.

    Clipe ja no YouTube continua la; aqui some so a copia local. Recusa durante o envio.
    """
    row = db.clip(clip_id)
    if row is None:
        raise ValueError(f"clipe #{clip_id} nao existe")
    if _published_state(row["published"]) == "uploading":
        raise ValueError("clipe sendo enviado agora: espere terminar")
    freed = 0
    path = Path(row["path"]) if row["path"] else None
    for file in clip_files(path) if path else []:
        if file.exists():
            freed += _size(file)
            try:
                file.unlink()
            except OSError as exc:
                raise ValueError(f"nao deu para apagar {file.name}: {exc}") from exc
    db.conn().execute("DELETE FROM publish_queue WHERE clip_id=?", (clip_id,))
    db.conn().execute("DELETE FROM clips WHERE id=?", (clip_id,))
    return {"id": clip_id, "bytes_freed": freed}


def purge(cfg: Any, db: DB, dry_run: bool = False) -> dict[str, Any]:
    """Aplica a retencao. Devolve relatorio do que saiu (ou sairia)."""
    m = cfg.data.get("maintenance") or {}
    if not m.get("enabled", True) and not dry_run:
        return {"skipped": True, "reason": "maintenance.enabled = false"}

    clip_days = float(m.get("clip_retention_days") or 30)
    keep_unpublished = float(m.get("keep_unpublished_days") or 0)
    db_days = float(m.get("db_retention_days") or 90)
    # rejeitado: o video sai depois deste prazo (da tempo de desfazer); 0 = nunca
    raw_rejected = m.get("rejected_days")
    rejected_days = float(7 if raw_rejected is None else raw_rejected)
    out_dir = Path(cfg.out_dir)

    report: dict[str, Any] = {
        "dry_run": dry_run,
        "clips_removed": 0,
        "clips_kept_unpublished": 0,
        "rejected_removed": 0,
        "captures_removed": 0,
        "orphans_removed": 0,
        "log_rows": 0,
        "usage_rows": 0,
        "bytes_freed": 0,
        "clip_retention_days": clip_days,
        "db_retention_days": db_days,
    }

    known: set[str] = set()
    for row in db.clips(limit=100000):
        path = Path(row["path"]) if row["path"] else None
        if path:
            # capa, dados de edicao e fonte vivem e morrem com o clipe: enquanto ele existe,
            # nenhum deles e orfao (sem o .json, lance/edit.py nao refaz o video)
            known.update(str(f.resolve()) for f in clip_files(path))

        state = _published_state(row["published"])
        if (
            rejected_days > 0
            and path
            and row["review"] == "rejected"
            and state not in ("done", "uploading", "queued")
            and _age_days(row["created_at"]) >= rejected_days
        ):
            # rejeitado: sai o video, fica o registro (o voto ensina o gosto do juiz)
            files = [f for f in clip_files(path) if f.exists()]
            if files:
                report["rejected_removed"] += 1
                report["bytes_freed"] += sum(_size(f) for f in files)
                if not dry_run:
                    for f in files:
                        try:
                            f.unlink()
                        except OSError:
                            pass
                    db.update_clip(row["id"], status="purged")
            continue
        old = _age_days(row["created_at"]) >= clip_days
        if not old or not path:
            continue

        if state != "done":
            # nao publicado: so sai se o usuario definiu um prazo
            if not keep_unpublished or _age_days(row["created_at"]) < keep_unpublished:
                report["clips_kept_unpublished"] += 1
                continue

        if not path.exists():
            continue

        report["clips_removed"] += 1
        report["bytes_freed"] += _size(path)
        for extra in clip_files(path)[1:]:
            report["bytes_freed"] += _size(extra)
            if not dry_run and extra.exists():
                try:
                    extra.unlink()
                except OSError:
                    pass
        if not dry_run:
            try:
                path.unlink()
            except OSError:
                pass
            db.update_clip(row["id"], status="purged")

    # arquivos em out/ que nao pertencem a nenhum registro
    if out_dir.exists():
        for file in out_dir.rglob("*"):
            if not file.is_file() or str(file.resolve()) in known:
                continue
            if file.suffix not in (".mp4", ".jpg", ".json", ".txt", ".ass"):
                continue
            if _age_days(file.stat().st_mtime) < max(clip_days, 1):
                continue
            report["orphans_removed"] += 1
            report["bytes_freed"] += _size(file)
            if not dry_run:
                try:
                    file.unlink()
                except OSError:
                    pass

    if db_days > 0:
        cutoff = time.time() - db_days * DAY
        rows = db.conn().execute("SELECT COUNT(*) n FROM log WHERE ts < ?", (cutoff,)).fetchone()
        report["log_rows"] = int(rows["n"] or 0)
        rows = db.conn().execute("SELECT COUNT(*) n FROM usage WHERE ts < ?", (cutoff,)).fetchone()
        report["usage_rows"] = int(rows["n"] or 0)
        if not dry_run:
            db.conn().execute("DELETE FROM log WHERE ts < ?", (cutoff,))
            db.conn().execute("DELETE FROM candidates WHERE ts < ?", (cutoff,))
            db.conn().execute("DELETE FROM usage WHERE ts < ?", (cutoff,))

    # sobra de importacao de VOD (download que caiu, video de antes da limpeza no fim):
    # ninguem usa um arquivo parado ha mais de 1 dia na pasta de downloads
    report["vod_files_removed"] = 0
    from .storage import _vod_files

    for f in _vod_files(Path(cfg.work_dir)):
        if _age_days(_mtime(f)) < 1:
            continue
        report["vod_files_removed"] += 1
        report["bytes_freed"] += _size(f)
        if not dry_run:
            try:
                f.unlink()
            except OSError:
                pass

    # capturas de lives paradas ha mais de 6h: o buffer de uma live no ar se renova sozinho
    from .storage import _captures

    for f in _captures(Path(cfg.work_dir)):
        report["captures_removed"] += 1
        report["bytes_freed"] += _size(f)
        if not dry_run:
            try:
                f.unlink()
            except OSError:
                pass

    if not dry_run:
        msg = (
            f"{report['clips_removed']} clipes, {report['rejected_removed']} rejeitados, "
            f"{report['captures_removed']} capturas, {report['orphans_removed']} orfaos, "
            f"{report['vod_files_removed']} arquivos de VOD, "
            f"{report['log_rows']} logs, {report['usage_rows']} custos, "
            f"{report['bytes_freed'] / 1e6:.1f} MB"
        )
        log(f"[purge] {msg}")
        if any(
            report[k]
            for k in (
                "clips_removed",
                "rejected_removed",
                "captures_removed",
                "orphans_removed",
                "vod_files_removed",
            )
        ):
            db.log(None, "info", f"limpeza: {msg}")

    return report
