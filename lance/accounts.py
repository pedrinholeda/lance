"""Contas do YouTube: cada live publica pela sua, e cada uma conecta pelo painel.

O token de cada conta fica em work/ (lance/publish_youtube.py); o nome que aparece no
painel fica no config.json, em "accounts". Conectar abre a autorizacao do Google no
navegador deste computador: so com o painel local.
"""

from __future__ import annotations

import threading
import time
from typing import Any

from . import publish_youtube as yt

_lock = threading.Lock()
_connecting: dict[str, dict[str, Any]] = {}


def _data(cfg: Any) -> dict[str, Any]:
    return getattr(cfg, "data", cfg) or {}


def listed(cfg: Any) -> list[str]:
    configured = list((_data(cfg).get("accounts") or {}).keys())
    out = [yt.DEFAULT_ACCOUNT] + configured + yt.connected_accounts()
    return list(dict.fromkeys(yt.account_id(a) for a in out))


def summary(cfg: Any, db: Any) -> list[dict[str, Any]]:
    meta = _data(cfg).get("accounts") or {}
    lives: dict[str, list[str]] = {}
    for row in db.streams("active"):
        acc = row["account"] if "account" in row.keys() and row["account"] else yt.DEFAULT_ACCOUNT
        lives.setdefault(acc, []).append(row["slug"])
    out = []
    for acc in listed(cfg):
        info = meta.get(acc) or {}
        with _lock:
            conn = dict(_connecting.get(acc) or {})
        out.append(
            {
                "id": acc,
                "name": info.get("name") or acc,
                "connected": yt.authorized(acc),
                "connecting": conn.get("state") == "waiting",
                "error": conn.get("error"),
                "lives": sorted(lives.get(acc, [])),
            }
        )
    return out


def add(cfg_path: Any, current: dict[str, Any], account: str, name: str = "") -> str:
    from pipeline.config import save_config

    acc = yt.account_id(account)
    accounts = current.setdefault("accounts", {})
    accounts.setdefault(acc, {})
    if name:
        accounts[acc]["name"] = " ".join(str(name).split())[:60]
    save_config(current, cfg_path)
    return acc


def start_connect(account: str) -> str:
    """Abre a autorizacao do Google em segundo plano (o navegador deste computador)."""
    acc = yt.account_id(account)
    if not yt.client_secret_ok():
        raise ValueError(
            "falta o client_secret.json do Google Cloud na raiz do lance (veja docs/YOUTUBE.md)"
        )
    with _lock:
        if (_connecting.get(acc) or {}).get("state") == "waiting":
            return acc
        _connecting[acc] = {"state": "waiting", "at": time.time()}

    def run() -> None:
        try:
            yt.authorize(account=acc)
            state = {"state": "done"}
        except Exception as exc:
            state = {"state": "error", "error": str(exc)[:200]}
        with _lock:
            _connecting[acc] = state

    threading.Thread(target=run, daemon=True, name=f"yt-auth-{acc}").start()
    return acc
