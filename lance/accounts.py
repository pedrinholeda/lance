"""Contas do YouTube: cada live publica pela sua, e cada uma conecta pelo painel.

O token de cada conta fica em work/ (lance/publish_youtube.py); o nome que aparece no
painel fica no config.json, em "accounts". Conectar abre a autorizacao do Google no
navegador deste computador: so com o painel local.
"""

from __future__ import annotations

import re
import threading
import time
from pathlib import Path
from typing import Any

from pipeline.util import log

from . import publish_youtube as yt

_lock = threading.Lock()
_connecting: dict[str, dict[str, Any]] = {}

# quem fecha a aba do Google sem autorizar deixava o botao preso em "autorize no
# navegador..." ate reiniciar o lance: depois deste tempo a tentativa morre e o botao volta
CONNECT_TIMEOUT = 300
EXPIRED = "a autorizacao nao terminou no navegador; clique para conectar de novo"


def _now() -> float:
    return time.time()


def _waiting(conn: dict[str, Any]) -> bool:
    return conn.get("state") == "waiting" and _now() - conn.get("at", 0) < CONNECT_TIMEOUT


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
                "handle": info.get("handle") or "",
                "has_avatar": bool(identity(cfg, acc).get("end_avatar")),
                "connected": yt.authorized(acc),
                # conectada so com upload: publica, mas as views nao voltam
                "reads": yt.can_read(acc),
                "connecting": _waiting(conn),
                "auth_url": conn.get("auth_url") if _waiting(conn) else None,
                "error": EXPIRED
                if conn.get("state") == "waiting" and not _waiting(conn)
                else conn.get("error"),
                "lives": sorted(lives.get(acc, [])),
            }
        )
    return out


def clean_handle(raw: str) -> str:
    """'@Canal' ou 'canal' -> '@canal'; vazio continua vazio."""
    text = re.sub(r"[^\w.]", "", (raw or "").strip().lstrip("@"))[:30]
    return f"@{text}" if text else ""


def add(
    cfg_path: Any,
    current: dict[str, Any],
    account: str,
    name: str | None = None,
    handle: str | None = None,
) -> str:
    """Cria a conta ou muda o nome e o @ (o que vier; None nao mexe)."""
    from pipeline.config import save_config

    acc = yt.account_id(account)
    accounts = current.setdefault("accounts", {})
    info = accounts.setdefault(acc, {})
    if name is not None:
        info["name"] = " ".join(str(name).split())[:60]
    if handle is not None:
        info["handle"] = clean_handle(str(handle))
    save_config(current, cfg_path)
    return acc


def avatar_path(work_dir: Path, account: str) -> Path:
    return Path(work_dir) / "avatars" / f"{yt.account_id(account)}.png"


MAX_AVATAR_BYTES = 3 * 1024 * 1024


def save_avatar(work_dir: Path, account: str, data: bytes) -> Path:
    """Foto de perfil: so imagem de verdade, recortada em quadrado e regravada em PNG."""
    import cv2
    import numpy as np

    if len(data) > MAX_AVATAR_BYTES:
        raise ValueError("foto grande demais (ate 3 MB)")
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("arquivo nao e uma imagem (use JPG, PNG ou WebP)")
    h, w = img.shape[:2]
    side = min(h, w)
    y0, x0 = (h - side) // 2, (w - side) // 2
    square = cv2.resize(
        img[y0 : y0 + side, x0 : x0 + side], (512, 512), interpolation=cv2.INTER_AREA
    )
    ok, png = cv2.imencode(".png", square)
    if not ok:
        raise ValueError("nao deu para gravar a foto")
    out = avatar_path(work_dir, account)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(png.tobytes())
    return out


def identity(cfg: Any, account: str | None) -> dict[str, Any]:
    """O que a conta poe no clipe: @, nome e foto. Vazio = o branding do template vale."""
    acc = yt.account_id(account)
    info = (_data(cfg).get("accounts") or {}).get(acc) or {}
    out: dict[str, Any] = {}
    if info.get("handle"):
        out["handle"] = info["handle"]
    if info.get("name"):
        out["end_name"] = info["name"]
    work_dir = getattr(cfg, "work_dir", None) or _data(cfg).get("work_dir")
    if work_dir:
        pic = avatar_path(Path(work_dir), acc)
        if pic.exists():
            out["end_avatar"] = str(pic)
    return out


def start_connect(account: str, restart: bool = False, after: Any = None) -> str:
    """Abre a autorizacao do Google em segundo plano (o navegador deste computador).

    restart: abriu no navegador errado ou a aba fechou? Comeca outra na hora, sem esperar
    a anterior morrer. O link de cada tentativa fica no resumo, para abrir onde quiser.
    after: roda depois de autorizar (o painel busca as views na hora, sem esperar 6h).
    """
    acc = yt.account_id(account)
    if not yt.client_secret_ok():
        raise ValueError(
            "falta o client_secret.json do Google Cloud na raiz do lance (veja docs/YOUTUBE.md)"
        )
    attempt = object()
    with _lock:
        if not restart and _waiting(_connecting.get(acc) or {}):
            return acc
        _connecting[acc] = {"state": "waiting", "at": _now(), "attempt": attempt}

    def current() -> bool:
        return (_connecting.get(acc) or {}).get("attempt") is attempt

    def on_url(url: str) -> None:
        with _lock:
            if current():
                _connecting[acc]["auth_url"] = url

    def run() -> None:
        try:
            yt.authorize(account=acc, timeout=CONNECT_TIMEOUT, on_url=on_url)
            ok = True
            state: dict[str, Any] = {"state": "done"}
        except Exception as exc:
            ok = False
            timed_out = type(exc).__name__ == "WSGITimeoutError"
            state = {"state": "error", "error": EXPIRED if timed_out else str(exc)[:200]}
        with _lock:
            # uma tentativa velha que acaba tarde so conta se autorizou
            if ok or current():
                _connecting[acc] = state
        if ok and after:
            try:
                after()
            except Exception as exc:
                log(f"[youtube] depois de conectar {acc}: {exc}")

    threading.Thread(target=run, daemon=True, name=f"yt-auth-{acc}").start()
    return acc
