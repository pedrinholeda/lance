"""Sinal de cada live para o medidor do painel (Ao vivo).

O worker calcula a cada ciclo o score de cada segundo (audio + chat) e o limiar do gate.
Aqui ele vai para work/<live>/signal.json, so os ultimos minutos: o painel desenha o
medidor com a linha do gate por cima. Arquivo, nao banco: um ponto por segundo por live
encheria o banco sem motivo.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

KEEP_S = 600
FILE = "signal.json"


def update(work_dir: Path, start_wall: float, scores: Any, gate: float) -> None:
    """Junta a janela nova ao que ja havia (por segundo de parede) e guarda os ultimos KEEP_S."""
    work_dir.mkdir(parents=True, exist_ok=True)
    path = work_dir / FILE
    points: dict[int, float] = {}
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
        points = {int(t): float(v) for t, v in old.get("points", [])}
    except (OSError, ValueError):
        pass
    t0 = int(start_wall)
    for i, value in enumerate(scores):
        points[t0 + i] = round(float(value), 2)
    if not points:
        return
    newest = max(points)
    kept = sorted((t, v) for t, v in points.items() if t > newest - KEEP_S)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"gate": round(float(gate), 2), "points": kept}), encoding="utf-8")
    os.replace(tmp, path)


def read(work_dir: Path, seconds: int = 120) -> dict[str, Any] | None:
    """Ultimos `seconds` segundos: {"gate", "end", "values"} (um valor por segundo)."""
    try:
        data = json.loads((work_dir / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    points = data.get("points") or []
    if not points:
        return None
    end = int(points[-1][0])
    by_t = {int(t): float(v) for t, v in points}
    values = [by_t.get(t) for t in range(end - seconds + 1, end + 1)]
    return {"gate": data.get("gate"), "end": end, "values": values}


def mark(work_root: Path) -> str:
    """Muda quando algum sinal muda: o painel recarrega o medidor (eventos SSE)."""
    try:
        stamps = sorted(
            (p.parent.name, int(p.stat().st_mtime)) for p in work_root.glob(f"*/{FILE}")
        )
    except OSError:
        return ""
    return str(hash(tuple(stamps)))
