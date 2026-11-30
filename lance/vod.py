"""Cortar uma live que ja passou (VOD da Twitch ou Kick) ou um video do YouTube.

Cola o link, o lance baixa o video (yt-dlp) e passa por ele em janelas, com um relogio
virtual que anda 2 minutos por ciclo: o mesmo ciclo da live (picos, juiz, transcricao,
montagem, marca), so que sem esperar o tempo real. Numa VOD da Twitch o chat gravado
entra como sinal, como na live.

Os horarios dos clipes contam a partir de quando a live comecou (o "timestamp" do
video): importar o mesmo link de novo nao repete clipe, o dedupe ja reconhece o momento.

Disco: baixa em ate vod.max_height (720p), confere antes se o video cabe deixando
vod.min_free_gb livres, faz uma importacao por vez e apaga o video no fim (cada clipe
ja guardou o proprio trecho). vod.keep_source = true guarda o video.
"""

from __future__ import annotations

import re
import shutil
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
# uma importacao por vez: dez lives de 20 GB baixando juntas enchem o disco
_RUN = threading.Lock()
GB = 1024**3


def vod_options(cfg: Any) -> dict[str, Any]:
    raw = (getattr(cfg, "data", None) or {}).get("vod") or {}
    return {
        "max_height": int(raw.get("max_height") or 720),
        "min_free_gb": float(raw.get("min_free_gb", 10)),
        "keep_source": bool(raw.get("keep_source", False)),
    }


def estimate_bytes(info: dict[str, Any]) -> int:
    """Tamanho do download: o que o site informa, ou duracao x taxa (720p ~ 3 Mbps)."""
    formats = info.get("requested_formats") or [info]
    total = sum(int(f.get("filesize") or f.get("filesize_approx") or 0) for f in formats)
    if total:
        return total
    duration = float(info.get("duration") or 0)
    kbps = float(info.get("tbr") or 0) or 3000.0
    return int(duration * kbps * 1000 / 8)


def check_space(dest: Path, need: int, min_free_gb: float) -> None:
    free = shutil.disk_usage(dest).free
    if free - need < min_free_gb * GB:
        raise RuntimeError(
            f"sem espaco no disco: o video tem ~{need / GB:.1f} GB e sobram {free / GB:.1f} GB "
            f"(o lance deixa {min_free_gb:.0f} GB livres). Libere espaco em Ajustes > Armazenamento"
        )


def remove_download(dest: Path, file_id: str) -> int:
    """Apaga o video baixado e as sobras do yt-dlp (.part, .temp, fragmentos)."""
    freed = 0
    if not file_id or not dest.is_dir():
        return 0
    for f in dest.glob(f"{file_id}.*"):
        try:
            size = f.stat().st_size
            f.unlink()
            freed += size
        except OSError:
            continue
    return freed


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


def download(
    url: str,
    dest: Path,
    progress: Callable[[float], None],
    max_height: int = 720,
    min_free_gb: float = 10.0,
    on_info: Callable[[dict[str, Any]], None] | None = None,
) -> tuple[Path, dict]:
    """Baixa o video (ate max_height, mp4) e devolve o arquivo e os dados do yt-dlp.

    Antes de baixar le o tamanho e recusa se o disco ficaria com menos de min_free_gb.
    """
    import yt_dlp

    dest.mkdir(parents=True, exist_ok=True)
    h = int(max_height)

    def hook(d: dict[str, Any]) -> None:
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            if total:
                progress(min(0.99, float(d.get("downloaded_bytes") or 0) / float(total)))

    opts = {
        "format": f"bv*[height<={h}]+ba/b[height<={h}]/wv*+ba/w",
        "merge_output_format": "mp4",
        "outtmpl": str(dest / "%(id)s.%(ext)s"),
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "progress_hooks": [hook],
        "ffmpeg_location": str(Path(find_exe("ffmpeg")).parent),
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
        if on_info:
            on_info(info)
        check_space(dest, estimate_bytes(info), min_free_gb)
        info = ydl.process_ie_result(info, download=True)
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


RUNNING = ("na fila", "baixando", "analisando")


def jobs(work_dir: Path) -> list[dict[str, Any]]:
    """Importacoes, da mais nova para a mais velha (as de antes de reiniciar tambem).

    A que estava rodando quando o lance fechou nao volta sozinha: aparece como falha
    ("parou quando o lance fechou"), com tentar de novo e remover.
    """
    seen = {}
    for f in sorted((work_dir / "vod").glob("*.json")):
        data = load_json(f, None)
        if isinstance(data, dict) and data.get("id"):
            seen[data["id"]] = data
    with _LOCK:
        live = dict(JOBS)
    for job_id, data in seen.items():
        if job_id not in live and data.get("status") in RUNNING:
            data.update(status="erro", error="parou quando o lance fechou")
    seen.update(live)
    return sorted(seen.values(), key=lambda j: j.get("created", 0), reverse=True)


def _find(work: Path, job_id: str) -> dict[str, Any]:
    job = next((j for j in jobs(work) if str(j.get("id")) == str(job_id)), None)
    if job is None:
        raise ValueError("importacao nao existe")
    if job.get("status") in RUNNING:
        raise ValueError("essa importacao ainda esta rodando")
    return job


def retry(cfg: Any, db_factory: Callable[[], Any], job_id: str) -> dict[str, Any]:
    """Tenta de novo uma importacao que falhou (ou ja terminou), com o mesmo link."""
    work = Path(cfg.work_dir)
    job = _find(work, job_id)
    job.update(status="na fila", progress=0.0, clips=0, error=None)
    _save(job, work)
    threading.Thread(
        target=lambda: run_import(cfg, db_factory(), job["url"], job), daemon=True, name="vod"
    ).start()
    return job


def remove(cfg: Any, job_id: str) -> dict[str, Any]:
    """Tira a importacao da lista e apaga o video baixado dela. Os clipes ficam."""
    work = Path(cfg.work_dir)
    job = _find(work, job_id)
    freed = remove_download(work / "vod" / "files", str(job.get("file_id") or ""))
    (work / "vod" / f"{job['id']}.json").unlink(missing_ok=True)
    with _LOCK:
        JOBS.pop(job["id"], None)
    return {"id": job["id"], "bytes_freed": freed}


def run_import(cfg: Any, db: Any, url: str, job: dict[str, Any] | None = None) -> dict:
    """Baixa e corta um VOD/video. Atualiza `job` (status, progresso, clipes) pelo caminho.

    Uma por vez: a proxima espera "na fila" ate esta terminar."""
    work = Path(cfg.work_dir)
    url = normalize_url(url)
    job = job or {"id": f"{int(time.time())}", "url": url, "created": time.time()}
    with _RUN:
        return _run_import(cfg, db, url, job, work)


def _run_import(cfg: Any, db: Any, url: str, job: dict[str, Any], work: Path) -> dict:
    from pipeline import moments as moments_mod
    from pipeline.ingest import probe_duration

    from .asr import ASR
    from .facecam import FacecamCache
    from .llm import router_from_config
    from .worker import process_cycle

    platform = detect_platform(url)
    vopts = vod_options(cfg)
    files = work / "vod" / "files"
    job.update(status="baixando", progress=0.0, clips=0, error=None)
    _save(job, work)

    def got_info(info: dict[str, Any]) -> None:
        job["file_id"] = str(info.get("id") or "")
        _save(job, work)

    def dl_progress(p: float) -> None:
        job["progress"] = round(p, 3)
        if int(p * 100) % 5 == 0:
            _save(job, work)

    try:
        video, info = download(
            url,
            files,
            dl_progress,
            max_height=vopts["max_height"],
            min_free_gb=vopts["min_free_gb"],
            on_info=got_info,
        )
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
        started = time.time()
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
        # o jogo (Twitch e Kick dizem em "categories"; no YouTube e generico, "Gaming") e
        # os seus votos, como no juiz da live
        cats = info.get("categories") or []
        game = str(cats[0] if platform in ("twitch", "kick") and cats else "").strip()
        if game:
            context["category"] = game[:80]
        from .taste import examples

        taste = examples(db, channel)
        if taste:
            context["taste"] = taste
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
        s = summary(db, stream_id, started, float(cfg["classify"].get("min_score", 7.0)))
        job.update(status="pronto", progress=1.0, finished=time.time(), **s)
        job["result"] = result_text({**s, "clips": total})
        log(f"[vod] {slug}: {total} clipe(s) de {duration / 60:.0f} min")
    except Exception as exc:
        job.update(status="erro", error=str(exc)[:300])
        log(f"[vod] falhou: {exc}")
    # o video nao serve mais: cada clipe guardou o proprio trecho (e o que falhou no meio
    # do download so ocupa espaco)
    if not vopts["keep_source"] or job.get("status") == "erro":
        freed = remove_download(files, str(job.get("file_id") or ""))
        if freed:
            job["freed_bytes"] = freed
            log(f"[vod] apagou o video baixado ({freed / GB:.1f} GB)")
    _save(job, work)
    return job


def summary(db: Any, stream_id: int, since: float, min_score: float) -> dict[str, Any]:
    """Quantos momentos o juiz viu nesta importacao e a melhor nota."""
    row = (
        db.conn()
        .execute(
            "SELECT COUNT(*) n, MAX(score) best FROM candidates WHERE stream_id=? AND ts>=?",
            (stream_id, since),
        )
        .fetchone()
    )
    best = row["best"]
    return {
        "judged": int(row["n"] or 0),
        "best": round(float(best), 1) if best is not None else None,
        "min_score": float(min_score),
    }


def result_text(s: dict[str, Any]) -> str:
    """A frase da lista de importacoes: por que saiu (ou nao saiu) clipe."""
    judged, clips = int(s.get("judged") or 0), int(s.get("clips") or 0)
    if judged == 0:
        return "nenhum momento chamou atenção no áudio"
    head = f"{judged} momento{'s' if judged != 1 else ''} julgado{'s' if judged != 1 else ''}"
    best = s.get("best")
    if clips == 0:
        return f"{head}, nenhum passou da nota mínima {float(s['min_score']):g}" + (
            f" (melhor: {float(best):.1f})" if best is not None else ""
        )
    return f"{head}, {clips} {'viraram' if clips != 1 else 'virou'} clipe" + (
        f" (melhor nota {float(best):.1f})" if best is not None else ""
    )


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
