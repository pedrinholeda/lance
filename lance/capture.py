"""Resolve a URL do stream (streamlink -> yt-dlp) e monta o comando ffmpeg de captura."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from pipeline.util import find_exe, log

from .ring import RingBuffer


def streamlink_cmd() -> list[str] | None:
    """Acha o streamlink mesmo com Scripts/ fora do PATH."""
    exe = shutil.which("streamlink")
    if exe:
        return [exe]
    try:
        import sysconfig

        # Scripts/ do ambiente atual e do usuario (pip install --user), para a versao de
        # Python que esta rodando; antes havia um caminho fixo de Python 3.15
        dirs = {sysconfig.get_path("scripts")}
        dirs.add(sysconfig.get_path("scripts", sysconfig.get_preferred_scheme("user")))
        for scripts in dirs:
            if not scripts:
                continue
            for name in ("streamlink.exe", "streamlink"):
                cand = Path(scripts) / name
                if cand.exists():
                    return [str(cand)]
    except Exception:
        pass
    try:
        import streamlink_cli  # noqa: F401

        return [sys.executable, "-m", "streamlink"]
    except Exception:
        return None


def stream_info(url: str) -> dict[str, str]:
    """Categoria (jogo) e titulo da live, pelo streamlink. Vazio se nao der.

    O juiz usa para saber o que esta julgando: um prompt de GTA julgando Rainbow Six ou
    Just Chatting errava o que e momento bom.
    """
    import json as _json

    sl = streamlink_cmd()
    if not sl or not url.startswith("http"):
        return {}
    try:
        proc = subprocess.run(
            [*sl, "--json", url], capture_output=True, text=True, encoding="utf-8", timeout=30
        )
        meta = (_json.loads(proc.stdout or "{}") or {}).get("metadata") or {}
    except Exception:
        return {}
    return {k: str(meta[k]) for k in ("category", "title") if meta.get(k)}


def resolve_stream_url(url: str, quality: str = "best") -> str:
    """Devolve a URL direta (m3u8/flv) que o ffmpeg consome."""
    sl = streamlink_cmd()
    if sl:
        proc = subprocess.run(
            [*sl, "--stream-url", url, quality],
            capture_output=True,
            text=True,
            timeout=90,
        )
        out = (proc.stdout or "").strip().splitlines()
        if proc.returncode == 0 and out:
            return out[-1]

    import yt_dlp

    with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True}) as ydl:
        info = ydl.extract_info(url, download=False)
        if info.get("_type") == "playlist":
            info = info["entries"][0]
        direct = info.get("url")
        if not direct:
            raise RuntimeError("nao foi possivel resolver URL do stream")
        return direct


def build_capture_cmd(
    ring: RingBuffer,
    url: str | None = None,
    source: str | None = None,
    headers: dict[str, str] | None = None,
    realtime: bool = True,
) -> list[str]:
    cmd = [find_exe("ffmpeg"), "-hide_banner", "-nostdin", "-loglevel", "warning"]

    if source:
        # override util para testes: arquivo local ou input lavfi
        if source.startswith(("lavfi:", "testsrc", "color=")):
            spec = source.split("lavfi:", 1)[-1]
            cmd += (["-re"] if realtime else []) + ["-f", "lavfi", "-i", spec]
        else:
            # arquivo toca uma vez (VOD baixado: o fim e o fim). "loop:arquivo" repete sem
            # parar, para simular uma live num teste; antes repetia sempre e um VOD
            # recomecava do zero, repetindo clipes e gasto de API.
            loop = source.startswith("loop:")
            path = source.split("loop:", 1)[-1]
            cmd += (["-re"] if realtime else []) + [
                *(["-stream_loop", "-1"] if loop else []),
                "-i",
                path,
            ]
    else:
        if not url:
            raise ValueError("capture sem url e sem source")
        if url.startswith("http") and headers:
            hdr = "".join(f"{k}: {v}\r\n" for k, v in headers.items())
            cmd += ["-headers", hdr]
        cmd += [
            "-reconnect",
            "1",
            "-reconnect_streamed",
            "1",
            "-reconnect_delay_max",
            "10",
            "-i",
            url,
        ]

    cmd += ring.sink_args()
    return cmd


def build_streamlink_cmd(streamlink: list[str], url: str, quality: str = "best") -> list[str]:
    """streamlink baixando a live e escrevendo o video no stdout, para o ffmpeg ler.

    Antes o streamlink so resolvia a URL (--stream-url) e o ffmpeg baixava direto: os
    blocos de anuncio da Twitch entravam no buffer (audio alto vira pico, gasta ASR e juiz)
    e o token da URL expirava no meio da live. O filtro de anuncio do streamlink so age
    quando ele mesmo baixa; baixando por ele, os anuncios ficam de fora e a playlist e
    renovada sozinha.

    --twitch-disable-ads: no streamlink 8 o filtro e sempre ligado e a flag e aceita e
    ignorada (oculta); nas versoes 6.x, que o requirements permite, ela liga o filtro.
    """
    cmd = [*streamlink, "--stdout", "--loglevel", "warning"]
    if "twitch.tv" in (url or "").lower():
        cmd += ["--twitch-disable-ads"]
    return [*cmd, url, quality]


def build_pipe_capture_cmd(ring: RingBuffer) -> list[str]:
    """ffmpeg lendo o que o streamlink escreve no stdin.

    -nostdin desliga os comandos de teclado (o ffmpeg ja faz isso sozinho com entrada
    pipe:, mas explicito evita que um byte do video seja lido como 'q' de sair).
    """
    return [
        find_exe("ffmpeg"),
        "-hide_banner",
        "-nostdin",
        "-loglevel",
        "warning",
        # pular anuncio deixa um salto no tempo: gera pts novos e descarta pacote quebrado
        "-fflags",
        "+genpts+discardcorrupt",
        "-i",
        "pipe:0",
        *ring.sink_args(),
    ]


class PipedCapture:
    """streamlink | ffmpeg como uma captura so, com a interface de Popen (poll, terminate).

    Se qualquer um dos dois morre, o outro e encerrado e poll() devolve o codigo de saida:
    o worker ve "captura caiu" e reinicia o par inteiro, como fazia com o ffmpeg sozinho.
    """

    def __init__(self, producer: subprocess.Popen, consumer: subprocess.Popen):
        self.producer = producer
        self.consumer = consumer

    def poll(self) -> int | None:
        rc_producer = self.producer.poll()
        rc_consumer = self.consumer.poll()
        if rc_producer is None and rc_consumer is None:
            return None
        self.terminate()
        if rc_consumer is not None:
            return rc_consumer
        return rc_producer

    def terminate(self) -> None:
        for proc in (self.producer, self.consumer):
            if proc.poll() is None:
                proc.terminate()
        for proc in (self.producer, self.consumer):
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


def start_piped_capture(
    producer_cmd: list[str], consumer_cmd: list[str], log_path: Path
) -> PipedCapture:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    fh = log_path.open("ab")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    producer = subprocess.Popen(
        producer_cmd,
        stdout=subprocess.PIPE,
        stderr=fh,
        stdin=subprocess.DEVNULL,
        creationflags=flags,
    )
    consumer = subprocess.Popen(
        consumer_cmd,
        stdin=producer.stdout,
        stdout=fh,
        stderr=fh,
        creationflags=flags,
    )
    # so o ffmpeg fica com a ponta de leitura: se ele morrer, o streamlink recebe erro de
    # escrita e sai, em vez de ficar baixando para ninguem
    if producer.stdout is not None:
        producer.stdout.close()
    log(f"[capture] streamlink | ffmpeg iniciados ({log_path.name})")
    return PipedCapture(producer, consumer)


def capture_process(cmd: list[str], log_path: Path) -> subprocess.Popen:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    fh = log_path.open("ab")
    log(f"[capture] ffmpeg iniciado ({log_path.name})")
    return subprocess.Popen(
        cmd,
        stdout=fh,
        stderr=fh,
        stdin=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
