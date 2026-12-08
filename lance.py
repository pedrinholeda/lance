#!/usr/bin/env python
"""CLI do sistema de cortes para lives.

python lance.py add --url https://www.twitch.tv/canal
python lance.py run
python lance.py clips
python lance.py doctor
python lance.py selftest
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
import time
from pathlib import Path

from lance.db import DB
from pipeline.config import Config
from pipeline.util import ROOT, find_exe, load_dotenv, log


def db_for(cfg: Config) -> DB:
    path = cfg.work_dir / "lance.db"
    # migra o banco dos nomes antigos (cortai, e antes dele lives) sem perder historico
    for legacy_name in ("cortai.db", "lives.db"):
        legacy = cfg.work_dir / legacy_name
        if legacy.exists() and not path.exists():
            for suffix in ("", "-wal", "-shm"):
                src = Path(str(legacy) + suffix)
                if src.exists():
                    src.replace(Path(str(path) + suffix))
            print(f"banco migrado: {legacy_name} -> lance.db")
            break
    return DB(path)


def detect_platform(url: str) -> str:
    if "twitch.tv" in url:
        return "twitch"
    if "youtube.com" in url or "youtu.be" in url:
        return "youtube"
    if "kick.com" in url:
        return "kick"
    return "other"


def make_slug(url: str, platform: str) -> str:
    if platform == "youtube":
        m = re.search(r"[?&]v=([\w-]{6,})", url)
        if m:
            return f"yt-{m.group(1)}"
        m = re.search(r"/(?:channel|@)([\w.-]+)", url)
        if m:
            return f"yt-{m.group(1).lower()}"
    tail = url.rstrip("/").split("/")[-1]
    slug = re.sub(r"[^\w.-]+", "-", tail).strip("-").lower() or "live"
    return slug[:40]


def cmd_add(cfg: Config, args: argparse.Namespace) -> int:
    from lance.streams import add, options
    from lance.templates import names

    db = db_for(cfg)
    try:
        opts = options(
            args.idioma,
            args.legenda,
            args.template,
            templates=names(cfg),
            clip_length=args.duracao,
            note=args.sobre,
        )
        slug, sid = add(db, args.url, args.platform, args.title or "", args.slug, opts=opts)
    except ValueError as exc:
        print(f"erro: {exc}")
        return 1
    spoken = opts["spoken_lang"] or str(cfg["asr"].get("language") or "pt")
    caption = opts["caption_lang"] or spoken
    platform = args.platform or detect_platform(args.url)
    print(f"live cadastrada: {slug} (id {sid}, {platform}) fala {spoken}, legenda {caption}")
    return 0


def cmd_rm(cfg: Config, args: argparse.Namespace) -> int:
    db = db_for(cfg)
    db.set_stream_status(args.slug, "stopped")
    print(f"{args.slug} parada")
    return 0


def cmd_remover(cfg: Config, args: argparse.Namespace) -> int:
    db = db_for(cfg)
    db.remove_stream(args.slug)
    print(f"{args.slug} removida da lista (os clipes ficam; add de novo traz de volta)")
    return 0


def cmd_apagar(cfg: Config, args: argparse.Namespace) -> int:
    from lance.maintenance import delete_clip

    try:
        out = delete_clip(db_for(cfg), args.clip)
    except ValueError as exc:
        print(f"erro: {exc}")
        return 1
    print(f"clipe #{args.clip} apagado ({out['bytes_freed'] / 1e6:.1f} MB)")
    return 0


def cmd_list(cfg: Config, args: argparse.Namespace) -> int:
    from lance.supervisor import status

    status(cfg, db_for(cfg))
    return 0


def cmd_run(cfg: Config, args: argparse.Namespace) -> int:
    from lance.supervisor import run

    return run(
        cfg,
        db_for(cfg),
        only=args.only,
        source=args.source,
        once=args.once,
        minutes=args.minutes,
        wait=args.esperar,
    )


def cmd_clips(cfg: Config, args: argparse.Namespace) -> int:
    db = db_for(cfg)
    rows = db.clips(limit=args.limit)
    if not rows:
        print("nenhum clipe ainda")
        return 0
    for r in rows:
        ts = time.strftime("%d/%m %H:%M:%S", time.localtime(r["created_at"]))
        print(f"[{r['id']:>3}] {ts}  score {r['score'] or 0:>4}  {r['title'] or '-'}")
        print(f"      {r['path']}")
    return 0


def cmd_doctor(cfg: Config, args: argparse.Namespace) -> int:
    ok = True

    def check(label: str, good: bool, hint: str = "") -> None:
        nonlocal ok
        mark = "OK " if good else "FAIL"
        if not good:
            ok = False
        print(f"  [{mark}] {label}" + (f"  -> {hint}" if not good and hint else ""))

    print("binarios:")
    for exe in ("ffmpeg", "ffprobe"):
        try:
            path = find_exe(exe)
            check(exe, True)
            print(f"         {path}")
        except FileNotFoundError as exc:
            check(exe, False, str(exc))

    check(
        "streamlink (opcional, mas melhor p/ twitch)",
        __import__("lance.capture", fromlist=["streamlink_cmd"]).streamlink_cmd() is not None,
        "pip install streamlink",
    )
    try:
        import yt_dlp  # noqa: F401

        check("yt-dlp", True)
    except Exception:
        check("yt-dlp", False, "pip install yt-dlp")
    try:
        import chat_downloader  # noqa: F401

        check("chat-downloader (sinal de chat)", True)
    except Exception:
        check("chat-downloader", False, "pip install chat-downloader")
    try:
        import cv2  # noqa: F401

        from lance.facecam import ensure_model

        model = ensure_model()
        check(
            f"facecam: opencv {cv2.__version__} + YuNet",
            bool(model),
            "sem modelo a deteccao de facecam fica desligada",
        )
    except Exception:
        check("facecam: opencv-python-headless", False, "pip install opencv-python-headless")

    print("chaves:")
    check("OPENROUTER_API_KEY (juiz)", bool(os.environ.get("OPENROUTER_API_KEY")))
    # a mesma regra do ASR de verdade: a chave do OpenRouter ja basta (antes so contava
    # Groq/OpenAI e acusava FAIL com a transcricao funcionando)
    from lance.asr import ASR

    asr = ASR(cfg["asr"])
    asr_chain = asr.chain
    check(
        f"transcricao: {' -> '.join(asr_chain) or 'nenhuma'}",
        bool(asr),
        "sem chave de transcricao (OpenRouter, Groq ou OpenAI) -> clipes sem legenda",
    )
    if asr.two_tier:
        print(f"  [OK ] triagem barata: {' -> '.join(asr.triage_chain)}")
    else:
        print(
            "  [ --] triagem barata desligada: a cadeia final le todo candidato (GROQ_API_KEY liga)"
        )

    print("config:")
    providers = cfg["llm"].get("providers") or []
    check(f"providers configurados ({len(providers)})", bool(providers))
    for p in providers:
        key = bool(os.environ.get(p.get("key_env", "")))
        print(f"         {p['name']}: {p['model']} [{p['key_env']} {'ok' if key else 'vazio'}]")
    check("branding/logo.png (opcional)", True)
    free = shutil.disk_usage(ROOT).free / 1e9
    # ~4 Mbps por live = 0,5 MB/s; buffer_seconds em s -> MB -> GB (antes dividia por 60
    # e saia ~25 GB para 5 lives, quando o certo e ~1,5 GB)
    streams = int(cfg["live"].get("max_streams", 5))
    need = float(cfg["live"]["buffer_seconds"]) * 0.5 / 1024 * streams
    check(f"disco livre {free:.0f} GB", free > 5, "buffer de varias lives enche rapido")
    print(f"  [info] buffer ~{need:.1f} GB estimado para {streams} lives")

    print("\npronto" if ok else "\nresolva os FAIL acima")
    return 0 if ok else 1


def cmd_selftest(cfg: Config, args: argparse.Namespace) -> int:
    """E2E sem internet: gera video sintetico, segmenta, detecta e corta."""
    from lance import capture as cap
    from lance.ring import RingBuffer
    from lance.worker import process_cycle

    base = cfg.work_dir / "_selftest"
    if base.exists():
        shutil.rmtree(base)
    base.mkdir(parents=True)

    src = base / "source.mp4"
    log("[selftest] gerando video sintetico (40s, 2 explosioes de audio)")
    from pipeline.util import run as run_cmd

    run_cmd(
        [
            find_exe("ffmpeg"),
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=1280x720:rate=30",
            "-f",
            "lavfi",
            "-i",
            "aevalsrc='0.02*random(0)+(0.9*random(0)+0.6*sin(2*PI*300*t))*"
            "(between(t,14,19)+between(t,28,34))':s=48000:d=40",
            "-t",
            "40",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-g",
            "60",
            "-keyint_min",
            "60",
            "-sc_threshold",
            "0",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(src),
        ]
    )

    ring = RingBuffer(base / "ring", keep_seconds=120, segment_seconds=4)
    log("[selftest] segmentando (buffer circular)")
    proc = cap.capture_process(
        cap.build_capture_cmd(ring, source=str(src), realtime=False),
        base / "capture.log",
    )
    proc.wait(timeout=180)
    segs = ring.segments()
    log(f"[selftest] {len(segs)} segmentos, {ring.buffer_seconds():.0f}s no buffer")
    if len(segs) < 4:
        print("FAIL: buffer nao gerou segmentos suficientes")
        return 1

    test_cfg = Config(
        {
            **cfg.data,
            "live": {**cfg["live"], "window_s": 32, "cycle_s": 8, "min_buffer_s": 20},
            "moments": {
                **cfg["moments"],
                "pre_roll_s": 6,
                "post_roll_s": 8,
                "min_clip_s": 8,
                "max_clip_s": 30,
                "min_sep_s": 10,
                "peak_z": 0.9,
            },
            "branding": {**cfg["branding"], "logo": "", "handle": "@canal_teste"},
        }
    )

    log("[selftest] rodando um ciclo (sem LLM: heuristica; ASR falso em dois niveis)")
    stub = {
        "text": "cara olha isso nao e possivel que aconteceu de novo eu nao acredito",
        "segments": [
            {"start": 0.4, "end": 3.2, "text": "cara olha isso nao e possivel", "words": []},
            {"start": 3.3, "end": 6.8, "text": "que aconteceu de novo", "words": []},
            {"start": 7.0, "end": 10.4, "text": "eu nao acredito nisso", "words": []},
        ],
        "language": "pt",
    }
    # ASR falso em dois niveis: a triagem devolve o texto sintetico; o final grava a
    # duracao do audio que recebeu, que tem de ser so o trecho do clipe, nao a janela
    from lance.asr import _wav_duration

    class TwoTierStub:
        two_tier = True
        final_s: list[float] = []

        def __bool__(self) -> bool:
            return True

        def triage(self, wav: Path, language: str | None = None) -> dict:
            return {**stub, "backend": "triagem-falsa", "tier": "triage"}

        def transcribe(self, wav: Path, language: str | None = None) -> dict:
            self.final_s.append(_wav_duration(wav))
            return {**stub, "backend": "final-falso", "tier": "final"}

    fake_asr = TwoTierStub()
    scan: dict = {"until": None}
    clips = process_cycle(
        ring=ring,
        work_dir=base / "cycle",
        cfg=test_cfg,
        router=None,
        asr=fake_asr,  # type: ignore[arg-type]
        out_dir=base / "out",
        slug="selftest",
        force_keep=True,
        min_score=0.0,
        transcript_stub=stub,
        scan=scan,
    )

    if not clips:
        print("FAIL: nenhum clipe gerado")
        return 1
    if not scan.get("until"):
        print("FAIL: o ciclo nao registrou ate onde varreu o buffer")
        return 1
    if len(fake_asr.final_s) != len(clips):
        print(f"FAIL: ASR final rodou {len(fake_asr.final_s)}x para {len(clips)} clipe(s)")
        return 1
    max_clip = float(test_cfg["moments"]["max_clip_s"])
    if any(not 0 < d <= max_clip + 0.5 for d in fake_asr.final_s):
        print(f"FAIL: ASR final recebeu audio fora do trecho do clipe: {fake_asr.final_s}")
        return 1
    print(
        f"OK ASR em dois niveis: final so no clipe ({', '.join(f'{d:.1f}s' for d in fake_asr.final_s)})"
    )

    for c in clips:
        p = Path(c["path"])
        size_mb = p.stat().st_size / 1e6 if p.exists() else 0
        print(f"OK clipe: {p.name}  {size_mb:.1f} MB  score {c['score']}")
        print(f"   {p}")

    # trava de gasto: com o orcamento do dia estourado, o mesmo buffer nao paga triagem
    from lance.db import DB

    budget_db = DB(base / "budget.db")
    budget_db.add_usage("selftest", "asr", 1.0)
    budget_cfg = Config({**test_cfg.data, "pricing": {**cfg["pricing"], "daily_budget_usd": 0.5}})

    class CountingASR(TwoTierStub):
        calls = 0

        def triage(self, wav: Path, language: str | None = None) -> dict:
            CountingASR.calls += 1
            return super().triage(wav, language)

    blocked_clips = process_cycle(
        ring=ring,
        work_dir=base / "cycle_budget",
        cfg=budget_cfg,
        router=None,
        asr=CountingASR(),  # type: ignore[arg-type]
        db=budget_db,
        out_dir=base / "out_budget",
        slug="selftest",
        min_score=0.0,
        transcript_stub=stub,
        scan={"until": None},
    )
    paused = budget_db.conn().execute("SELECT msg FROM log WHERE msg LIKE '%orcamento%'").fetchone()
    if blocked_clips or CountingASR.calls or not paused:
        print(
            f"FAIL: trava de gasto deixou passar ({CountingASR.calls} triagem, {len(blocked_clips)} clipe)"
        )
        return 1
    print("OK trava de gasto: orcamento estourado, triagem pausada sem chamar o ASR")

    # cortar agora: sem esperar pico, um clipe que termina no fim do buffer, mesmo com o
    # mesmo momento ja cortado antes (o pedido e de quem esta vendo a live)
    manual_db = DB(base / "manual.db")
    sid = manual_db.add_stream("selftest", "https://www.twitch.tv/selftest", "twitch")
    manual = process_cycle(
        ring=ring,
        work_dir=base / "cycle_manual",
        cfg=test_cfg,
        router=None,
        asr=fake_asr,  # type: ignore[arg-type]
        db=manual_db,
        stream_id=sid,
        out_dir=base / "out_manual",
        slug="selftest",
        force_keep=True,
        manual=True,
        transcript_stub=stub,
        scan=None,
    )
    if len(manual) != 1 or not manual[0].get("id"):
        print(f"FAIL: cortar agora deveria dar 1 clipe, deu {len(manual)}")
        return 1
    print(f"OK cortar agora: clipe #{manual[0]['id']} no fim do buffer")

    # chuva de clipes da Twitch: corte centrado num instante do passado, dentro do buffer
    at = time.time() - 22
    past = process_cycle(
        ring=ring,
        work_dir=base / "cycle_past",
        cfg=test_cfg,
        router=None,
        asr=fake_asr,  # type: ignore[arg-type]
        db=manual_db,
        stream_id=sid,
        out_dir=base / "out_past",
        slug="selftest",
        force_keep=True,
        manual=True,
        manual_at=at,
        transcript_stub=stub,
        scan=None,
    )
    if len(past) != 1 or not past[0]["start_ts"] - 1 <= at <= past[0]["end_ts"] + 1:
        print(f"FAIL: corte no instante pedido nao cobriu o momento ({past})")
        return 1
    print("OK corte no passado: o clipe cobre o instante pedido")

    # editar as frases de um clipe pronto: refaz a partir da fonte limpa
    from lance.edit import rerender_file, source_path

    first = Path(clips[0]["path"])
    if not source_path(first).exists():
        print("FAIL: o clipe nao guardou a fonte para edicao (.src.mp4)")
        return 1
    before = first.stat().st_mtime_ns
    plan = rerender_file(first, {"hook": "GANCHO EDITADO", "cta": "segue ai", "show_cta": True})
    ass = first.with_suffix(".ass")
    if first.stat().st_mtime_ns == before or plan["hook"] != "GANCHO EDITADO":
        print("FAIL: editar as frases nao refez o clipe")
        return 1
    print(f"OK edicao: gancho {plan['hook']!r}, chamada {plan['cta']!r} ({ass.name} refeito)")

    # empilhado com uma facecam falsa (canto superior direito do video sintetico): o
    # filtro so e exercitado de verdade aqui, com o ffmpeg rodando
    from pipeline.render import probe_size, render_clip

    stacked = base / "out" / "empilhado.mp4"
    fake_face = {
        "x": 980,
        "y": 20,
        "w": 280,
        "h": 280,
        "source_w": 1280,
        "source_h": 720,
        "box": {"x": 896, "y": 0, "w": 384, "h": 216},  # cam 16:9 inteira
    }
    render_clip(
        src,
        14.0,
        22.0,
        stacked,
        test_cfg["render"],
        stub,
        "TESTE EMPILHADO",
        branding=test_cfg["branding"],
        layout="stack",
        face=fake_face,
    )
    size = probe_size(stacked) if stacked.exists() else None
    if size != (int(test_cfg["render"]["width"]), int(test_cfg["render"]["height"])):
        print(f"FAIL: empilhado saiu com tamanho {size}")
        return 1
    print(f"OK empilhado: {stacked.name}  {size[0]}x{size[1]}")

    # troca de camera no meio do clipe: webcam em tela cheia e zoom no jogo por trechos
    switched = base / "out" / "troca.mp4"
    render_clip(
        src,
        14.0,
        24.0,
        switched,
        test_cfg["render"],
        stub,
        "TESTE TROCA",
        branding=test_cfg["branding"],
        layout="stack",
        face=fake_face,
        switches=[(4.0, 5.5, "face"), (6.5, 8.0, "zoom")],
    )
    size = probe_size(switched) if switched.exists() else None
    if size != (int(test_cfg["render"]["width"]), int(test_cfg["render"]["height"])):
        print(f"FAIL: troca de camera saiu com tamanho {size}")
        return 1
    print(f"OK troca de camera: {switched.name}  {size[0]}x{size[1]}")
    print("selftest passou")
    return 0


def cmd_serve(cfg: Config, args: argparse.Namespace) -> int:
    """Painel web local (ou na VPS, com senha)."""

    from lance.auth import for_host
    from lance.server import serve

    auth = for_host(cfg, args.host, args.secure_cookie)
    if auth is None:
        return 1
    serve(
        cfg,
        db_for(cfg),
        port=args.port,
        open_browser=not args.no_browser,
        host=args.host,
        auth=auth,
        cookie_secure=args.secure_cookie,
    )
    return 0


def cmd_iniciar(cfg: Config, args: argparse.Namespace) -> int:
    """Painel e supervisor num comando so: abre o painel e espera as lives.

    E o que o iniciar.bat roda. Live cadastrada no painel comeca sozinha; ctrl+c fecha
    os dois. Com --host 0.0.0.0 o painel abre na rede (celular), sempre com senha.
    """
    import threading

    from lance.auth import LOOPBACK, for_host
    from lance.server import WEB_DIST, lan_ip, serve
    from lance.supervisor import run

    auth = for_host(cfg, args.host, args.secure_cookie)
    if auth is None:
        return 1
    if args.host not in LOOPBACK:
        ip = lan_ip() if args.host in ("0.0.0.0", "::") else args.host
        print(f"no celular (mesma rede): http://{ip}:{args.port}/app/", flush=True)
    db = db_for(cfg)
    built = (WEB_DIST / "index.html").exists()
    if not built:
        print("painel nao compilado: rode uma vez  cd web && npm ci && npm run build")
    panel = threading.Thread(
        target=serve,
        kwargs={
            "cfg": cfg,
            "db": db,
            "port": args.port,
            "open_browser": not args.no_browser,
            "open_path": "/app/",
            "host": args.host,
            "auth": auth,
            "cookie_secure": args.secure_cookie,
        },
        daemon=True,
        name="painel",
    )
    panel.start()
    # publicar sozinho precisa do lance acordado nos horarios
    if (cfg.data.get("system") or {}).get("keep_awake", True):
        from lance.desktop import keep_awake

        if keep_awake(True):
            print("o PC nao suspende enquanto o lance estiver aberto", flush=True)
    return run(cfg, db, wait=True)


def cmd_vod(cfg: Config, args: argparse.Namespace) -> int:
    """Corta uma live que ja passou (VOD da Twitch/Kick) ou um video do YouTube."""
    from lance.vod import run_import

    job = run_import(cfg, db_for(cfg), args.url)
    if job.get("status") != "pronto":
        print(f"falhou: {job.get('error')}")
        return 1
    print(f"{job['slug']}: {job['clips']} clipe(s) de {job['duration'] / 60:.0f} min")
    return 0


def cmd_compilado(cfg: Config, args: argparse.Namespace) -> int:
    """Compilado "melhores da live" com os clipes do dia."""
    from lance.compilation import build

    try:
        out = build(
            db_for(cfg), cfg, args.live, args.dia, top=args.top, theme=args.tema, days=args.dias
        )
    except ValueError as exc:
        print(exc)
        return 1
    print(f"{out['path']}  ({out['duration']:.0f}s, {len(out['clips'])} clipes)")
    for line in out["chapters"]:
        print(f"  {line}")
    return 0


def cmd_youtube(cfg: Config, args: argparse.Namespace) -> int:
    """Configura a publicacao no YouTube (OAuth2)."""
    import json as _json

    from lance import publish_youtube as yt

    if args.action == "status":
        print(_json.dumps(yt.status(args.conta), indent=2, ensure_ascii=False))
        return 0
    try:
        result = yt.authorize(port=args.port, account=args.conta)
    except Exception as exc:
        print(f"erro: {exc}")
        return 1
    print(f"conta {result['account']} autorizada")
    print("para usar no servidor, copie esse arquivo para o mesmo caminho la.")
    return 0


def cmd_enviar(cfg: Config, args: argparse.Namespace) -> int:
    """Agenda e envia a fila no YouTube uma vez e termina (o que roda ao ligar o PC)."""
    import socket
    import time as _t

    from lance.publish import send_once

    # logo depois de ligar o PC a rede ainda nao subiu: espera ate 2 min pela internet
    for _ in range(24):
        try:
            socket.create_connection(("www.googleapis.com", 443), timeout=5).close()
            break
        except OSError:
            _t.sleep(5)
    db = db_for(cfg)
    out = send_once(db, cfg)
    print(
        f"{out['scheduled']} agendado(s), {out['sent']} enviado(s), {out['failed']} com erro"
        " (tenta de novo na proxima vez)"
        if out["failed"]
        else f"{out['scheduled']} agendado(s), {out['sent']} enviado(s)"
    )
    try:  # as views tambem voltam, ja que a conexao esta aberta
        from lance import publish_youtube as yt
        from lance.views import refresh

        if yt.authorized():
            refresh(db)
    except Exception as exc:
        print(f"views do YouTube: {exc}")
    try:  # com o lance quase sempre fechado, a limpeza de disco roda aqui tambem
        from lance.maintenance import purge

        purge(cfg, db)
    except Exception as exc:
        print(f"limpeza: {exc}")
    return 1 if out["failed"] and not out["sent"] else 0


def cmd_queue(cfg: Config, args: argparse.Namespace) -> int:
    """Mostra/processa a fila de publicacao."""
    import json as _json

    from lance.publish import run_queue

    db = db_for(cfg)
    if args.drain:
        results = run_queue(db, cfg, limit=args.limit)
        print(_json.dumps(results, indent=2, ensure_ascii=False))
        return 0
    rows = (
        db.conn()
        .execute(
            "SELECT id, clip_id, state, attempts, next_try, publish_at, error"
            " FROM publish_queue ORDER BY id DESC LIMIT 20"
        )
        .fetchall()
    )
    if not rows:
        print("fila vazia")
        return 0
    import time as _t

    for r in rows:
        when = _t.strftime("%d/%m %H:%M", _t.localtime(r["next_try"]))
        print(
            f"#{r['id']} clipe {r['clip_id']} {r['state']:<10} tent {r['attempts']} prox {when}"
            + (f" | {r['error'][:50]}" if r["error"] else "")
        )
    return 0


def cmd_purge(cfg: Config, args: argparse.Namespace) -> int:
    """Aplica a retencao: apaga clipes antigos, orfaos, log e custo."""
    import json as _json

    from lance.maintenance import purge

    report = purge(cfg, db_for(cfg), dry_run=args.dry_run)
    print(_json.dumps(report, indent=2, ensure_ascii=False))
    if args.dry_run:
        print("\n(simulacao: nada foi apagado; rode sem --dry-run para aplicar)")
    return 0


def cmd_publish(cfg: Config, args: argparse.Namespace) -> int:
    from lance.publish import publish_clip

    db = db_for(cfg)
    try:
        state = publish_clip(db, cfg.data, args.clip, privacy=args.privacy, background=False)
    except Exception as exc:
        print(f"erro: {exc}")
        return 1
    print(f"publicado: {state.get('url')}")
    return 0


def cmd_edit(cfg: Config, args: argparse.Namespace) -> int:
    from lance.edit import rerender

    changes: dict = {}
    if args.gancho is not None:
        changes["hook"] = args.gancho
    if args.sem_gancho:
        changes["show_hook"] = False
    if args.com_gancho:
        changes["show_hook"] = True
    if args.chamada is not None:
        changes["cta"] = args.chamada
        changes["show_cta"] = True
    if args.sem_chamada:
        changes["show_cta"] = False
    if args.posicao is not None:
        changes["cta_position"] = args.posicao
    if args.frase_final is not None:
        changes["end_text"] = args.frase_final
        changes["show_end"] = True
    if args.sem_frase_final:
        changes["show_end"] = False
    if args.corrigir:
        pairs = [item.split("=", 1) for item in args.corrigir]
        if any(len(pair) != 2 for pair in pairs):
            print('erro: use --corrigir "errada=certa"')
            return 2
        changes["fixes"] = pairs
    if not changes:
        print(
            "nada para mudar: use --gancho, --chamada, --posicao, --frase-final, --corrigir "
            "(ou --sem-gancho, --sem-chamada, --sem-frase-final)"
        )
        return 2
    try:
        out = rerender(db_for(cfg), args.clip, changes)
    except Exception as exc:
        print(f"erro: {exc}")
        return 1
    gancho = out["hook"] if out["show_hook"] else "(sem gancho)"
    chamada = out["cta"] if out["show_cta"] and out["cta"] else "(sem chamada)"
    print(f"clipe #{out['id']} refeito: gancho {gancho!r}, chamada {chamada!r}")
    return 0


def cmd_calibrar(cfg: Config, args: argparse.Namespace) -> int:
    """Mostra o acerto por nota minima com os votos e sugere a nota."""
    from lance.calibrate import suggest, table, votes_from_db
    from pipeline.config import config_path, save_config

    votes = votes_from_db(db_for(cfg))
    current = float(cfg["classify"].get("min_score", 7.0))
    print(f"{len(votes)} clipes votados; nota minima atual {current:g}\n")
    print(f"{'nota >=':>8} {'👍':>4} {'👎':>4} {'acerto':>7} {'bons que ficam':>15}")
    for r in table(votes):
        print(
            f"{r['min_score']:>8g} {r['up']:>4} {r['down']:>4} {r['precision']:>7.0%} "
            f"{r['kept_good']:>15.0%}"
        )
    out = suggest(votes, current)
    print(f"\n{out['why']}")
    print("(so da para ver se vale subir: candidato reprovado nao tem voto)")

    from lance.calibrate import JEV_MIN, jev_table

    jcur = float((cfg["classify"].get("jev") or {}).get("min_score", 5.5))
    jrows = jev_table(db_for(cfg), jcur)
    judged = jrows[0]["llm_calls"] if jrows else 0
    print()
    print(f"Jev (filtro barato): nota minima atual {jcur:g}, {judged} candidatos passaram ao LLM")
    if judged < JEV_MIN:
        print(f"  poucos dados ainda (precisa de {JEV_MIN}); a nota do Jev e gravada desde a 0.16")
    else:
        print(f"{'jev >=':>8} {'LLM':>5} {'poupa':>6} {'aprovados perdidos':>19}")
        for r in jrows:
            print(
                f"{r['min_score']:>8g} {r['llm_calls']:>5} {r['llm_saved']:>6} "
                f"{r['clips_lost']:>10} de {r['clips_lost'] + r['clips_kept']}"
            )
        print("  suba classify.jev.min_score ate onde os aprovados perdidos ainda forem poucos")
    if args.aplicar and out["min_score"]:
        data = dict(cfg.data)
        data["classify"] = {**data.get("classify", {}), "min_score": out["min_score"]}
        save_config(data, config_path())
        print(f"classify.min_score = {out['min_score']:g} gravado")
    return 0


def cmd_passwd(cfg: Config, args: argparse.Namespace) -> int:
    import getpass

    from lance.auth import Auth, config_path

    auth = Auth(config_path(cfg))
    pw = getpass.getpass("nova senha do painel: ")
    if len(pw) < 8:
        print("senha curta: minimo 8 caracteres")
        return 1
    if pw != getpass.getpass("repita: "):
        print("nao confere")
        return 1
    auth.set_password(pw)
    print(f"senha definida ({auth.path})")
    return 0


def cmd_facecam(cfg: Config, args: argparse.Namespace) -> int:
    """Detecta (ou redetecta) a facecam de uma live, para conferir o enquadramento."""
    from lance.facecam import FacecamCache, detect
    from lance.ring import RingBuffer

    if args.file:
        window = Path(args.file).expanduser().resolve()
        if not window.exists():
            print(f"arquivo nao existe: {window}")
            return 1
    elif not args.slug:
        print("informe o slug da live ou use --file gravacao.mp4")
        return 1
    else:
        work = cfg.work_dir / args.slug
        ring = RingBuffer(work / "ring", keep_seconds=int(cfg["live"]["buffer_seconds"]))
        window = work / "facecam_probe.mp4"
        if window.exists():
            window.unlink()
        if not ring.materialize(25, window):
            print(f"sem buffer suficiente para {args.slug} (a live esta rodando?)")
            return 1

    rect = detect(
        window,
        samples=int(cfg["facecam"].get("samples", 20)),
        pad=float(cfg["facecam"].get("pad", 2.6)),
    )
    if not rect:
        print("nenhuma facecam detectada (rosto nao aparece ou nao esta num canto)")
        return 1

    print(
        f"facecam: x={rect['x']:.0f} y={rect['y']:.0f} "
        f"lado={rect['w']:.0f}px  confianca={rect['confidence']}"
    )
    if not args.file:
        cache = FacecamCache(cfg.work_dir / args.slug, cfg["facecam"])
        cache.current = rect
        from pipeline.util import save_json

        save_json(cache.path, rect)
        print(f"salvo em {cache.path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(prog="lance", description=__doc__)
    parser.add_argument("--config", default=None)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_add = sub.add_parser("add", help="cadastra uma live")
    p_add.add_argument("--url", required=True)
    p_add.add_argument("--platform", default=None)
    p_add.add_argument("--slug", default=None)
    p_add.add_argument("--title", default="")
    p_add.add_argument("--idioma", default=None, help="idioma da live: pt, en, es")
    p_add.add_argument("--legenda", default=None, help="idioma da legenda (traduz se diferente)")
    p_add.add_argument("--template", default=None, help="estilo do video e da legenda")
    p_add.add_argument(
        "--duracao",
        choices=["curto", "padrao", "longo"],
        default=None,
        help="duracao do clipe: curto (15-25s), padrao (20-45s), longo (40-75s)",
    )
    p_add.add_argument("--sobre", default=None, help="o que o juiz deve saber do canal")

    p_rm = sub.add_parser("rm", help="para uma live")
    p_rm.add_argument("slug")

    p_remover = sub.add_parser("remover", help="tira uma live da lista (os clipes ficam)")
    p_remover.add_argument("slug")

    p_apagar = sub.add_parser("apagar", help="apaga um clipe e os arquivos dele")
    p_apagar.add_argument("clip", type=int, help="numero do clipe (#id no painel)")

    sub.add_parser("list", help="lista lives")

    p_run = sub.add_parser("run", help="roda o supervisor")
    p_run.add_argument("--only", default=None)
    p_run.add_argument(
        "--source",
        default=None,
        help="override: arquivo (toca uma vez e para), loop:arquivo (repete) ou lavfi",
    )
    p_run.add_argument("--once", action="store_true", help="roda por um ciclo e sai")
    p_run.add_argument("--minutes", type=float, default=None, help="duracao maxima")
    p_run.add_argument(
        "--esperar", action="store_true", help="sem live ativa, espera uma entrar pelo painel"
    )

    p_clips = sub.add_parser("clips", help="lista clipes gerados")
    p_clips.add_argument("--limit", type=int, default=20)

    sub.add_parser("doctor", help="checa ambiente")
    sub.add_parser("selftest", help="teste E2E offline")

    p_face = sub.add_parser("facecam", help="detecta a facecam de uma live")
    p_face.add_argument("slug", nargs="?", default=None)
    p_face.add_argument("--file", default=None, help="video local em vez do buffer")

    p_serve = sub.add_parser("serve", help="painel web para acompanhar")
    p_serve.add_argument("--port", type=int, default=8787)
    p_serve.add_argument("--host", default="127.0.0.1", help="0.0.0.0 para expor na rede")
    p_serve.add_argument("--secure-cookie", action="store_true", help="use atras de HTTPS")
    p_serve.add_argument("--no-browser", action="store_true")

    p_ini = sub.add_parser("iniciar", help="abre o painel e roda o supervisor junto")
    p_ini.add_argument("--port", type=int, default=8787)
    p_ini.add_argument("--host", default="127.0.0.1", help="0.0.0.0 para abrir no celular")
    p_ini.add_argument("--secure-cookie", action="store_true", help="use atras de HTTPS")
    p_ini.add_argument("--no-browser", action="store_true")

    p_vod = sub.add_parser("vod", help="corta uma live que ja passou ou um video do YouTube")
    p_vod.add_argument("url", help="link da VOD (Twitch, Kick) ou do video (YouTube)")

    p_comp = sub.add_parser("compilado", help="junta os melhores clipes do dia de uma live")
    p_comp.add_argument("--live", required=True)
    p_comp.add_argument("--dia", default=None, help="AAAA-MM-DD (padrao: hoje)")
    p_comp.add_argument("--top", type=int, default=5)
    p_comp.add_argument("--tema", default=None, help="bug, acidente, susto, raiva, risada, jogada")
    p_comp.add_argument("--dias", type=int, default=1, help="quantos dias para tras (padrao 1)")

    sub.add_parser("passwd", help="define a senha do painel")

    p_cal = sub.add_parser("calibrar", help="acerto por nota minima com os votos 👍/👎")
    p_cal.add_argument("--aplicar", action="store_true", help="grava a nota sugerida")

    p_yt = sub.add_parser("youtube", help="configura publicacao no YouTube")
    p_yt.add_argument("action", choices=["auth", "status"])
    p_yt.add_argument("--port", type=int, default=0, help="porta do retorno do OAuth")
    p_yt.add_argument("--conta", default=None, help="nome da conta (padrao: principal)")

    p_pub = sub.add_parser("publish", help="envia um clipe para o YouTube")
    p_pub.add_argument("--clip", type=int, required=True)
    p_pub.add_argument("--privacy", default=None, choices=["public", "unlisted", "private"])

    p_edit = sub.add_parser("editar", help="troca gancho e chamada de um clipe e refaz o video")
    p_edit.add_argument("clip", type=int, help="numero do clipe (#id no painel)")
    p_edit.add_argument("--gancho", default=None, help="texto novo do gancho")
    p_edit.add_argument("--sem-gancho", action="store_true", help="tira o gancho")
    p_edit.add_argument("--com-gancho", action="store_true", help="volta a mostrar o gancho")
    p_edit.add_argument("--chamada", default=None, help='texto da chamada, ex.: "segue ai"')
    p_edit.add_argument("--sem-chamada", action="store_true", help="tira a chamada")
    p_edit.add_argument(
        "--posicao",
        choices=["auto", "top", "middle", "bottom"],
        default=None,
        help="onde fica a chamada: auto, top (em cima), middle (meio), bottom (embaixo)",
    )
    p_edit.add_argument("--frase-final", default=None, help="frase do cartao final")
    p_edit.add_argument("--sem-frase-final", action="store_true", help="tira o cartao final")
    p_edit.add_argument(
        "--corrigir",
        action="append",
        default=[],
        help='corrige palavra da legenda: --corrigir "luca=lucia" (pode repetir)',
    )

    p_purge = sub.add_parser("purge", help="apaga clipes antigos e limpa o banco")
    p_purge.add_argument("--dry-run", action="store_true", help="so mostra o que sairia")

    sub.add_parser(
        "enviar", help="agenda e envia a fila no YouTube uma vez e fecha (ao ligar o PC)"
    )

    p_queue = sub.add_parser("queue", help="fila de publicacao")
    p_queue.add_argument("--drain", action="store_true", help="processa os vencidos agora")
    p_queue.add_argument("--limit", type=int, default=10)

    args = parser.parse_args(argv)
    if args.config:
        # vira LANCE_CONFIG: worker, supervisor e painel recarregam daqui, nao da raiz
        os.environ["LANCE_CONFIG"] = str(Path(args.config).resolve())
    cfg = Config.load()

    handlers = {
        "add": cmd_add,
        "rm": cmd_rm,
        "remover": cmd_remover,
        "apagar": cmd_apagar,
        "list": cmd_list,
        "run": cmd_run,
        "clips": cmd_clips,
        "doctor": cmd_doctor,
        "selftest": cmd_selftest,
        "facecam": cmd_facecam,
        "serve": cmd_serve,
        "iniciar": cmd_iniciar,
        "vod": cmd_vod,
        "compilado": cmd_compilado,
        "calibrar": cmd_calibrar,
        "passwd": cmd_passwd,
        "youtube": cmd_youtube,
        "publish": cmd_publish,
        "editar": cmd_edit,
        "purge": cmd_purge,
        "queue": cmd_queue,
        "enviar": cmd_enviar,
    }
    return handlers[args.cmd](cfg, args)


if __name__ == "__main__":
    sys.exit(main())
