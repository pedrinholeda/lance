"""Clipes que os espectadores fazem na Twitch como sinal: muita gente clipando junto e
porque algo aconteceu.

API oficial (Helix "Get Clips"), com token de app. Precisa no .env:
    TWITCH_CLIENT_ID=...      TWITCH_CLIENT_SECRET=...
(app gratuito em https://dev.twitch.tv/console). Sem as chaves, fica desligado.

A Twitch mostra os clipes com atraso (mediana de ~8 min, medido pelo livecut-ai). Por
isso olhamos a janela de `window_s` que terminou `age_s` atras e comparamos com o que
vimos, na mesma idade, nas consultas anteriores (mediana dos ultimos 30 min): os dois
lados sofrem o mesmo atraso. Quando dispara, o worker pede um corte naquele instante (o
buffer guarda 10 min) e manda os titulos dos clipes ao juiz como contexto. Nao gasta nada
alem da triagem do candidato. Ideia do livecut-ai (MIT).
"""

from __future__ import annotations

import os
import re
import statistics
import threading
import time
from collections import deque
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any

from pipeline.util import log

HELIX = "https://api.twitch.tv/helix"
POLL_S = 30
HISTORY_S = 30 * 60
CLIP_LEN_S = 30  # um clipe de espectador cobre ~30s antes do instante em que foi criado


def configured() -> bool:
    return bool(
        os.environ.get("TWITCH_CLIENT_ID", "").strip()
        and os.environ.get("TWITCH_CLIENT_SECRET", "").strip()
    )


def clean_title(title: str, limit: int = 60) -> str:
    """Titulo de espectador e texto de terceiro: sem quebra, sem tag, curto."""
    text = re.sub(r"[<>\r\n\t]+", " ", title or "")
    text = re.sub(r"https?://\S+", "", text)
    return " ".join(text.split())[:limit]


class ClipRain:
    """Conta os clipes de um canal; `check(now)` devolve o disparo, ou None."""

    def __init__(self, window_s: int = 90, minimum: int = 6, mult: float = 3.0, age_s: int = 180):
        self.window_s, self.minimum, self.mult, self.age_s = window_s, minimum, mult, age_s
        self.clips: dict[str, tuple[float, str]] = {}
        self.seen: deque[int] = deque(maxlen=HISTORY_S // POLL_S)
        self.last_fire = 0.0

    def add(self, clip_id: str, created: float, title: str) -> None:
        self.clips.setdefault(clip_id, (created, title))

    def _window(self, now: float) -> list[tuple[float, str]]:
        end = now - self.age_s
        return sorted((t, ti) for t, ti in self.clips.values() if end - self.window_s <= t < end)

    def normal(self) -> float:
        return statistics.median(self.seen) if len(self.seen) >= 10 else 0.0

    def check(self, now: float) -> dict[str, Any] | None:
        for key in [k for k, (t, _) in self.clips.items() if t < now - HISTORY_S - 600]:
            del self.clips[key]
        win = self._window(now)
        n, normal = len(win), self.normal()
        self.seen.append(n)
        if len(self.seen) <= 10:  # ainda aprendendo o normal do canal (~5 min)
            return None
        need = max(self.minimum, self.mult * normal)
        if n < need or now - self.last_fire < self.window_s + 30:
            return None
        self.last_fire = now
        # titulos da janela e dos que chegaram depois (o mesmo lance ganha clipe atrasado)
        late = [ti for t, ti in self.clips.values() if t >= now - self.age_s]
        titles = [clean_title(ti) for _, ti in win] + [clean_title(ti) for ti in late]
        titles = list(dict.fromkeys(t for t in titles if t))[:8]
        first, last = win[0][0], win[-1][0]
        return {
            "count": n,
            "normal": round(normal, 1),
            # o lance fica entre o primeiro clipe menos ~30s e o ultimo clipe
            "at": round((first - CLIP_LEN_S + last) / 2, 1),
            "titles": titles,
        }


def _ts(value: str) -> float:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


class _Auth:
    """Token de app compartilhado por todas as lives; renova sozinho."""

    def __init__(self) -> None:
        self.cid = os.environ.get("TWITCH_CLIENT_ID", "").strip()
        self.secret = os.environ.get("TWITCH_CLIENT_SECRET", "").strip()
        self.token: str | None = None
        self.expires = 0.0
        self.lock = threading.Lock()

    def headers(self, force: bool = False) -> dict[str, str]:
        import requests

        with self.lock:
            if force or not self.token or time.time() > self.expires - 300:
                r = requests.post(
                    "https://id.twitch.tv/oauth2/token",
                    data={
                        "client_id": self.cid,
                        "client_secret": self.secret,
                        "grant_type": "client_credentials",
                    },
                    timeout=20,
                )
                r.raise_for_status()
                data = r.json()
                self.token = data["access_token"]
                self.expires = time.time() + float(data.get("expires_in", 3600))
        return {"Client-Id": self.cid, "Authorization": f"Bearer {self.token}"}


_auth: _Auth | None = None


class ClipWatch(threading.Thread):
    """Consulta os clipes de um canal a cada 30s e chama on_rain(disparo) na chuva."""

    def __init__(
        self,
        login: str,
        stop: threading.Event,
        on_rain: Callable[[dict[str, Any]], None],
        cfg: dict[str, Any] | None = None,
    ):
        super().__init__(daemon=True, name=f"clips-{login}")
        cfg = cfg or {}
        self.login = login
        self.stop = stop
        self.on_rain = on_rain
        self.rain = ClipRain(
            int(cfg.get("window_s", 90)),
            int(cfg.get("minimum", 6)),
            float(cfg.get("mult", 3.0)),
            int(cfg.get("age_s", 180)),
        )
        self.broadcaster: str | None = None
        self.last_error: str | None = None
        self.fired = 0

    def _poll(self) -> None:
        import requests

        global _auth
        _auth = _auth or _Auth()
        if not self.broadcaster:
            r = requests.get(
                f"{HELIX}/users", params={"login": self.login}, headers=_auth.headers(), timeout=20
            )
            r.raise_for_status()
            data = r.json().get("data") or []
            if not data:
                raise RuntimeError(f"canal {self.login} nao existe na Twitch")
            self.broadcaster = data[0]["id"]
        since = (datetime.now(timezone.utc) - timedelta(minutes=12)).strftime("%Y-%m-%dT%H:%M:%SZ")
        cursor = None
        for _page in range(10):  # ate 1000 clipes por consulta
            params = {"broadcaster_id": self.broadcaster, "started_at": since, "first": 100}
            if cursor:
                params["after"] = cursor
            r = requests.get(f"{HELIX}/clips", params=params, headers=_auth.headers(), timeout=20)
            if r.status_code == 401:
                _auth.headers(force=True)
                continue
            r.raise_for_status()
            body = r.json()
            for clip in body.get("data") or []:
                self.rain.add(clip["id"], _ts(clip["created_at"]), clip.get("title") or "")
            cursor = (body.get("pagination") or {}).get("cursor")
            if not cursor or not body.get("data"):
                break

    def run(self) -> None:
        log(f"[clipes] de olho nos clipes de #{self.login}")
        while not self.stop.is_set():
            try:
                self._poll()
                hit = self.rain.check(time.time())
                self.last_error = None
                if hit:
                    self.fired += 1
                    log(
                        f"[clipes] #{self.login}: {hit['count']} clipes em "
                        f"{self.rain.window_s}s (normal {hit['normal']})"
                    )
                    self.on_rain(hit)
            except Exception as exc:
                if self.last_error != str(exc):
                    log(f"[clipes] #{self.login}: {exc}")
                self.last_error = str(exc)
                self.broadcaster = None if "nao existe" not in str(exc) else self.broadcaster
                self.stop.wait(60)
                continue
            self.stop.wait(POLL_S)

    def status(self) -> dict[str, Any]:
        return {
            "recent": len(self.rain._window(time.time())),
            "normal": self.rain.normal(),
            "fired": self.fired,
            "last_error": self.last_error,
        }
