"""Chat ao vivo do Twitch por IRC anonimo (read-only).

Substitui o chat-downloader na live do Twitch: aquela lib pode bloquear sem
excecao e sem entregar mensagem, e o sinal de chat morria em silencio.
Aqui todo estado e visivel: conectado, mensagens recebidas, ultimo erro.
"""

from __future__ import annotations

import re
import socket
import ssl
import threading
import time
from collections import deque
from typing import Any

import numpy as np

from pipeline.chat import HYPE
from pipeline.util import log

HOST = "irc.chat.twitch.tv"
PORT = 6697
ANON = "justinfan12345"


def channel_from_url(url: str) -> str | None:
    m = re.search(r"twitch\.tv/([A-Za-z0-9_]{2,})", url or "")
    return m.group(1).lower() if m else None


WAVE_WINDOW_S = 6.0
WAVE_MIN = 8
WAVE_SHARE = 0.6
WAVE_WEIGHT = 0.3

# sorteio, propaganda e codigo: o chat lota sem momento nenhum (ideia do livecut-ai, MIT).
# Quando isso domina o chat, o sinal de chat fica fraco por GIVEAWAY_HOLD_S.
GIVEAWAY = re.compile(
    r"sorte(?:io|o|ar|ia|ando|ado|ados)\b|sortei|giveaway|ganhador|\bpix\b|cupo[mn]|cup[oó]n|"
    r"\bc[oó]digo\b|\bpromo\b|link na bio|inscrev|\bresgat",
    re.IGNORECASE,
)
GIVEAWAY_WINDOW_S = 20.0
GIVEAWAY_MIN = 3
GIVEAWAY_SHARE = 0.15
GIVEAWAY_HOLD_S = 90.0
GIVEAWAY_WEIGHT = 0.3


def _normalize(message: str) -> str:
    """'W W W', 'w' e 'W!!' viram 'w': para comparar mensagens de uma onda."""
    words = re.findall(r"\w+", message.lower())
    return " ".join(dict.fromkeys(words))  # tira repeticao dentro da mensagem


def _user_of(prefix: str) -> str | None:
    """':nick!nick@nick.tmi.twitch.tv' -> 'nick' (com tags IRCv3 na frente, tambem)."""
    head = prefix.rsplit(" ", 1)[-1]
    if not head.startswith(":") or "!" not in head:
        return None
    return head[1 : head.index("!")].lower() or None


class TwitchIRC(threading.Thread):
    def __init__(self, channel: str, stop: threading.Event, max_age_s: int = 3600):
        super().__init__(daemon=True, name=f"irc-{channel}")
        self.channel = channel
        self.stop = stop
        self.max_age_s = max_age_s
        self.buckets: dict[int, list[int]] = {}
        self.total = 0
        self.connected = False
        self.last_error: str | None = None
        self.connected_since: float | None = None
        self._sock: socket.socket | None = None
        self._lock = threading.Lock()
        # anti-flood: cada pessoa conta no maximo uma vez a cada user_gap_s segundos
        self.user_gap_s = 10.0
        self._last_by_user: dict[str, float] = {}
        self.flood_dropped = 0
        # onda: mensagem igual dominando o chat ("todo mundo manda W") vale menos
        self._recent: deque[tuple[float, str]] = deque()
        self.wave_messages = 0
        # sorteio: (instante, era mensagem de sorteio) dos ultimos GIVEAWAY_WINDOW_S
        self._chat20: deque[tuple[float, bool]] = deque()
        self.giveaway_until = 0.0
        self.giveaway_holds = 0
        self.commands_dropped = 0

    # -- rede ----------------------------------------------------------
    def _connect(self) -> None:
        raw = socket.create_connection((HOST, PORT), timeout=30)
        self._sock = ssl.create_default_context().wrap_socket(raw, server_hostname=HOST)
        self._sock.settimeout(60)
        self._send(f"PASS {ANON}")
        self._send(f"NICK {ANON}")
        self._send(f"JOIN #{self.channel}")
        self.connected = True
        self.connected_since = time.time()
        self.last_error = None
        log(f"[chat] irc conectado em #{self.channel}")

    def _send(self, line: str) -> None:
        if self._sock:
            try:
                self._sock.sendall((line + "\r\n").encode("utf-8"))
            except OSError:
                pass

    # -- loop ----------------------------------------------------------
    def run(self) -> None:
        backoff = 3.0
        while not self.stop.is_set():
            try:
                if not self.connected:
                    self._connect()
                    backoff = 3.0
                buf = b""
                while not self.stop.is_set():
                    chunk = self._sock.recv(8192) if self._sock else b""
                    if not chunk:
                        raise ConnectionError("conexao fechada pelo servidor")
                    buf += chunk
                    while b"\r\n" in buf:
                        line, buf = buf.split(b"\r\n", 1)
                        self._on_line(line.decode("utf-8", "replace"))
            except Exception as exc:
                self.connected = False
                self.last_error = f"{exc.__class__.__name__}: {exc}"
                log(f"[chat] caiu ({self.last_error}) -> retry em {backoff:.0f}s")
                try:
                    if self._sock:
                        self._sock.close()
                except OSError:
                    pass
                self._sock = None
                self.stop.wait(backoff)
                backoff = min(30.0, backoff * 1.8)

    def _on_line(self, line: str) -> None:
        if line.startswith("PING"):
            self._send("PONG :tmi.twitch.tv")
            return
        if " PRIVMSG " not in line:
            return
        prefix, _, body = line.partition(" PRIVMSG ")
        _, _, message = body.partition(" :")
        user = _user_of(prefix)
        stamp = time.time()
        now = int(stamp)
        hype = bool(HYPE.search(message))
        if message.lstrip().startswith("!"):
            # !comando de bot (!sorteio, !pix, !discord): nao e reacao a nada
            with self._lock:
                self.commands_dropped += 1
            return
        with self._lock:
            # o mesmo espectador mandando 20 vezes "KEKW" e uma reacao, nao vinte: o sinal
            # mede quantas pessoas reagiram, nao quem digita mais rapido
            if user:
                last = self._last_by_user.get(user)
                if last is not None and stamp - last < self.user_gap_s:
                    self.flood_dropped += 1
                    return
                self._last_by_user[user] = stamp
            weight = self._wave_weight(stamp, message)
            if weight < 1.0:
                self.wave_messages += 1
            weight *= self._giveaway_weight(stamp, message)
            bucket = self.buckets.setdefault(now, [0, 0])
            bucket[0] += weight
            if hype:
                bucket[1] += weight
            self.total += 1
            if self.total % 2000 == 0:
                cutoff = now - self.max_age_s
                for ts in [t for t in self.buckets if t < cutoff]:
                    del self.buckets[ts]
                for name in [u for u, t in self._last_by_user.items() if t < stamp - 60]:
                    del self._last_by_user[name]

    def _wave_weight(self, stamp: float, message: str) -> float:
        """Peso da mensagem: 1, ou WAVE_WEIGHT se ela faz parte de uma onda.

        Onda: nos ultimos WAVE_WINDOW_S, com pelo menos WAVE_MIN mensagens, a mesma
        mensagem (normalizada) e WAVE_SHARE delas. Pode ser o streamer pedindo "manda W"
        ou um copypasta; um momento de verdade traz reacoes variadas e continua forte.
        """
        key = _normalize(message)
        self._recent.append((stamp, key))
        while self._recent and self._recent[0][0] < stamp - WAVE_WINDOW_S:
            self._recent.popleft()
        if len(self._recent) < WAVE_MIN or not key:
            return 1.0
        same = sum(1 for _t, k in self._recent if k == key)
        return WAVE_WEIGHT if same / len(self._recent) >= WAVE_SHARE else 1.0

    def _giveaway_weight(self, stamp: float, message: str) -> float:
        """GIVEAWAY_WEIGHT durante um sorteio no chat, 1 fora dele.

        Sorteio: nos ultimos GIVEAWAY_WINDOW_S, pelo menos GIVEAWAY_MIN mensagens falando de
        sorteio/pix/cupom e GIVEAWAY_SHARE do chat. Aí o chat fica fraco por GIVEAWAY_HOLD_S;
        o audio continua valendo, entao um grito de verdade no meio ainda vira candidato.
        """
        is_giveaway = bool(GIVEAWAY.search(message))
        self._chat20.append((stamp, is_giveaway))
        while self._chat20 and self._chat20[0][0] < stamp - GIVEAWAY_WINDOW_S:
            self._chat20.popleft()
        hits = sum(1 for _t, g in self._chat20 if g)
        if hits >= GIVEAWAY_MIN and hits >= GIVEAWAY_SHARE * len(self._chat20):
            if stamp >= self.giveaway_until:
                self.giveaway_holds += 1
            self.giveaway_until = stamp + GIVEAWAY_HOLD_S
        return GIVEAWAY_WEIGHT if stamp < self.giveaway_until else 1.0

    # -- consulta ------------------------------------------------------
    def snapshot(self, start_wall: float, seconds: int) -> dict[str, Any] | None:
        with self._lock:
            if not self.buckets:
                return None
            start = int(start_wall)
            rate = np.zeros(seconds, dtype=np.float64)
            hype = np.zeros(seconds, dtype=np.float64)
            for i in range(seconds):
                b = self.buckets.get(start + i)
                if b:
                    rate[i] = b[0]
                    hype[i] = b[1]
            total = self.total
        if rate.sum() == 0 and hype.sum() == 0:
            return None
        return {"rate": rate, "hype": hype, "messages": int(total)}

    def status(self) -> dict[str, Any]:
        with self._lock:
            buckets = len(self.buckets)
        return {
            "connected": self.connected,
            "messages": self.total,
            "flood_dropped": self.flood_dropped,
            "wave_messages": self.wave_messages,
            "commands_dropped": self.commands_dropped,
            "giveaway_holds": self.giveaway_holds,
            "giveaway_active": time.time() < self.giveaway_until,
            "seconds_with_chat": buckets,
            "last_error": self.last_error,
            "uptime_s": round(time.time() - self.connected_since) if self.connected_since else 0,
        }
