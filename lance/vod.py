"""Cortar uma live que ja passou (VOD da Twitch ou Kick) ou um video do YouTube.

Cola o link, o lance baixa o video (yt-dlp) e passa por ele em janelas, com um relogio
virtual que anda 2 minutos por ciclo: o mesmo ciclo da live (picos, juiz, transcricao,
montagem, marca), so que sem esperar o tempo real. Numa VOD da Twitch o chat gravado
entra como sinal, como na live.

Os horarios dos clipes contam a partir de quando a live comecou (o "timestamp" do
video): importar o mesmo link de novo nao repete clipe, o dedupe ja reconhece o momento.
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pipeline.util import find_exe, load_json, log, run, save_json

from .chatlive import LiveChat
from .streams import detect_platform, normalize_url

STEP_S = 120.0  # quanto o relogio virtual anda por ciclo (abaixo do max_catchup de 180s)
JOBS: dict[str, dict[str, Any]] = {}
_LOCK = threading.Lock()


class FileRing:
    """Faz um arquivo de video parecer o buffer da live, ate a posicao `pos`."""

    def __init__(self, video: Path, duration: float):
        self.video = video
        self.duration = duration
        self.pos = 0.0

    def buffer_seconds(self) -> float:
        return self.pos

    def materialize(self, span_s: float, out_path: Path) -> Path | None:
        start = max(0.0, self.pos - span_s)
        length = self.pos - start
        if length < 2:
            return None
        out_path.parent.mkdir(parents=True, exist_ok=True)
        run(
            [
                find_exe("ffmpeg"),
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-ss",
                f"{start:.2f}",
                "-t",
                f"{length:.2f}",
                "-i",
                str(self.video),
                "-c",
                "copy",
                str(out_path),
            ]
        )
        return out_path if out_path.exists() and out_path.stat().st_size > 0 else None


class VodChat:
    """Chat gravado da VOD, por segundo do relogio virtual (mesmo formato do LiveChat)."""

    snapshot = LiveChat.snapshot

    def __init__(self) -> None:
        self.buckets: dict[int, list[int]] = {}
        self.total = 0

    def add(self, wall: float, message: str) -> None:
        from pipeline.chat import HYPE

        bucket = self.buckets.setdefault(int(wall), [0, 0])
        bucket[0] += 1
        if HYPE.search(message or ""):
            bucket[1] += 1
        self.total += 1


def load_chat(url: str, base: float, limit: int = 200_000) -> VodChat | None:
    """Chat gravado (Twitch). Sem chat-downloader, ou sem chat, o corte segue so com audio."""
    try:
        from chat_downloader import ChatDownloader
    except Exception:
        return None
    chat = VodChat()
    try:
        for msg in ChatDownloader().get_chat(url, message_groups=["messages"]):
            t = msg.get("time_in_seconds")
            if t is None:
                continue
            chat.add(base + float(t), str(msg.get("message") or ""))
            if chat.total >= limit:
                break
    except Exception as exc:
        log(f"[vod] chat gravado indisponivel ({exc.__class__.__name__}) -> so audio")
    return chat if chat.total else None


def channel_of(info: dict[str, Any], platform: str) -> tuple[str, str]:
    """(nome do canal para o slug, link do canal para o credito)."""
    name = str(info.get("uploader_id") or info.get("channel") or info.get("uploader") or "video")
    clean = re.sub(r"[^\w.-]+", "-", name.lstrip("@")).strip("-").lower() or "video"
    if platform == "twitch":
        return clean, f"https://www.twitch.tv/{clean}"
    if platform == "kick":
        return clean, f"https://kick.com/{clean}"
    url = str(info.get("uploader_url") or info.get("channel_url") or "")
    return clean, url


def download(url: str, dest: Path, progress: Callable[[float], None]) -> tuple[Path, dict]:
    """Baixa o video (ate 1080p, mp4) e devolve o arquivo e os dados do yt-dlp."""
    import yt_dlp

    dest.mkdir(parents=True, exist_ok=True)

    def hook(d: dict[str, Any]) -> None:
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            if total:
                progress(min(0.99, float(d.get("downloaded_bytes") or 0) / float(total)))

    opts = {
        "format": "bv*[height<=1080]+ba/b[height<=1080]/b",
        "merge_output_format": "mp4",
        "outtmpl": str(dest / "%(id)s.%(ext)s"),
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "progress_hooks": [hook],
        "ffmpeg_location": str(Path(find_exe("ffmpeg")).parent),
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        path = Path(ydl.prepare_filename(info)).with_suffix(".mp4")
    if not path.exists():
        found = sorted(dest.glob(f"{info.get('id')}.*"))
        if not found:
            raise RuntimeError("download terminou sem arquivo de video")
        path = found[0]
    return path, info


def _save(job: dict[str, Any], work: Path) -> None:
    with _LOCK:
        JOBS[job["id"]] = job
    save_json(work / "vod" / f"{job['id']}.json", job)


def jobs(work_dir: Path) -> list[dict[str, Any]]:
    """Importacoes, da mais nova para a mais velha (as de antes de reiniciar tambem)."""
    seen = {}
    for f in sorted((work_dir / "vod").glob("*.json")):
        data = load_json(f, None)
        if isinstance(data, dict) and data.get("id"):
            seen[data["id"]] = data
    with _LOCK:
        seen.update(JOBS)
    return sorted(seen.values(), key=lambda j: j.get("created", 0), reverse=True)


def run_import(cfg: Any, db: Any, url: str, job: dict[str, Any] | None = None) -> dict:
    """Baixa e corta um VOD/video. Atualiza `job` (status, progresso, clipes) pelo caminho."""
    from pipeline import moments as moments_mod
    from pipeline.ingest import probe_duration

    from .asr import ASR
    from .facecam import FacecamCache
    from .llm import router_from_config
    from .worker import process_cycle

    work = Path(cfg.work_dir)
    url = normalize_url(url)
    platform = detect_platform(url)
    job = job or {"id": f"{int(time.time())}", "url": url, "created": time.time()}
    job.update(status="baixando", progress=0.0, clips=0, error=None)
    _save(job, work)

    def dl_progress(p: float) -> None:
        job["progress"] = round(p, 3)
        if int(p * 100) % 5 == 0:
            _save(job, work)

    try:
        video, info = download(url, work / "vod" / "files", dl_progress)
        duration = float(info.get("duration") or 0) or probe_duration(video)
        channel, channel_url = channel_of(info, platform)
        base = float(info.get("timestamp") or (time.time() - duration))
        slug = f"vod-{channel}"[:40]
        job.update(
            title=str(info.get("title") or "")[:120],
            channel=channel,
            slug=slug,
            duration=round(duration, 1),
            status="analisando",
            progress=0.0,
        )
        _save(job, work)

        # a "live" da VOD: fora do supervisor (status vod), mas com as opcoes do canal
        live = next((r for r in db.streams(None) if r["slug"] == channel), None)
        stream_id = db.add_stream(slug, channel_url or url, platform, job["title"], "vod")
        opts = {k: (live[k] if live is not None else None) for k in _OPTION_KEYS}

        chat = load_chat(url, base) if platform == "twitch" else None
        job["chat"] = bool(chat)
        router = router_from_config(cfg["llm"])
        asr = ASR(cfg["asr"])
        mcfg = cfg["moments"]
        baseline = moments_mod.Baseline(
            int(mcfg.get("baseline_s", 1200)), int(mcfg.get("baseline_min_s", 180))
        )
        vwork = work / slug
        face_cache = FacecamCache(vwork, cfg["facecam"])
        ring = FileRing(video, duration)
        scan: dict[str, Any] = {"until": base}
        recent: list[float] = []
        context = {"title": job["title"]}
        if opts.get("note"):
            context["note"] = opts["note"]
        total = 0
        t = min(STEP_S, duration)
        while True:
            ring.pos = t
            clips = process_cycle(
                ring=ring,  # type: ignore[arg-type]
                work_dir=vwork,
                cfg=cfg,
                router=router,
                asr=asr,
                chat=chat,  # type: ignore[arg-type]
                db=db,
                stream_id=stream_id,
                slug=slug,
                recent=recent,
                baseline=baseline,
                face_cache=face_cache,
                template=opts.get("template"),
                scan=scan,
                spoken_lang=opts.get("spoken_lang"),
                caption_lang=opts.get("caption_lang"),
                clip_length=opts.get("clip_length"),
                account=opts.get("account"),
                context=context,
                source_url=channel_url or url,
                now=base + t,
            )
            total += len(clips or [])
            job.update(progress=round(t / duration, 3) if duration else 1.0, clips=total)
            _save(job, work)
            if t >= duration:
                break
            t = min(t + STEP_S, duration)
        job.update(status="pronto", progress=1.0, finished=time.time())
        log(f"[vod] {slug}: {total} clipe(s) de {duration / 60:.0f} min")
    except Exception as exc:
        job.update(status="erro", error=str(exc)[:300])
        log(f"[vod] falhou: {exc}")
    _save(job, work)
    return job


_OPTION_KEYS = ("template", "spoken_lang", "caption_lang", "clip_length", "note", "account")


def start(cfg: Any, db_factory: Callable[[], Any], url: str) -> dict[str, Any]:
    """Comeca a importacao em segundo plano (o painel acompanha pelo job)."""
    url = normalize_url(url)
    if not url.startswith(("http://", "https://")):
        raise ValueError("cole o link da VOD ou do video")
    job = {"id": f"{int(time.time() * 1000)}", "url": url, "created": time.time()}
    job.update(status="na fila", progress=0.0, clips=0, error=None)
    _save(job, Path(cfg.work_dir))
    threading.Thread(
        target=lambda: run_import(cfg, db_factory(), url, job), daemon=True, name="vod"
    ).start()
    return job
