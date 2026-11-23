"""Andamento das tarefas demoradas (refazer clipe, aplicar estilo, compilado), para o painel.

Uma tarefa abre com `task(chave, rotulo)` e o que roda dentro dela (o ffmpeg do render)
informa a porcentagem com `report`. O painel le `snapshot()` e desenha a barra.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

_LOCK = threading.Lock()
_TASKS: dict[str, dict[str, Any]] = {}
_local = threading.local()


@contextmanager
def task(key: str, label: str) -> Iterator[None]:
    """Marca o comeco e o fim de uma tarefa; o que roda dentro informa com report()."""
    with _LOCK:
        _TASKS[key] = {"key": key, "label": label, "pct": 0.0, "started": time.time()}
    previous = getattr(_local, "key", None)
    _local.key = key
    try:
        yield
    finally:
        _local.key = previous
        with _LOCK:
            _TASKS.pop(key, None)


def report(fraction: float) -> None:
    """Porcentagem (0 a 1) da tarefa aberta nesta thread. Sem tarefa, nao faz nada."""
    key = getattr(_local, "key", None)
    if not key:
        return
    with _LOCK:
        if key in _TASKS:
            _TASKS[key]["pct"] = round(max(0.0, min(1.0, float(fraction))), 3)


def snapshot() -> list[dict[str, Any]]:
    """As tarefas em andamento, com a porcentagem e ha quantos segundos rodam."""
    now = time.time()
    with _LOCK:
        return [{**t, "elapsed": round(now - t["started"], 1)} for t in _TASKS.values()]
