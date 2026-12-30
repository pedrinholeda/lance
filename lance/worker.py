"""Loop por stream: janela deslizante -> gate -> ASR -> classificador -> corte."""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any

import numpy as np

from pipeline import audio as audio_mod
from pipeline import moments as moments_mod
from pipeline.ingest import probe_duration
from pipeline.render import cam_box, make_thumb, probe_size, render_clip, resolve_layout
from pipeline.util import log, save_json

from . import classify as classify_mod
from . import costs
from . import faces as faces_mod
from .asr import ASR
from .capture import (
    build_capture_cmd,
    build_pipe_capture_cmd,
    build_streamlink_cmd,
    capture_process,
    resolve_stream_url,
    start_piped_capture,
    stream_info,
    streamlink_cmd,
)
from .chatlive import LiveChat
from .db import DB
from .facecam import FacecamCache, detect_in_range, keep_box
from .facecam import confirm as confirm_face
from .llm import LLMRouter
from .ring import RingBuffer
from .twitch_irc import TwitchIRC, channel_from_url


def _log(db: DB | None, slug: str, level: str, msg: str) -> None:
    log(f"[{slug}] {level}: {msg}")
    if db is not None:
        try:
            db.log(slug, level, msg)
        except Exception:
            pass


_budget_warned: dict[str, float] = {}


def _camera_switches(
    render_cfg: Any,
    layout: str,
    face: Any,
    window: Path,
    clip_start: float,
    clip_len: float,
    series: dict[str, Any],
    brand_cfg: Any,
) -> list[tuple[float, float, str]]:
    """Onde trocar para a webcam ou para o jogo no meio do clipe (render.cam_switch)."""
    if not render_cfg.get("cam_switch", True) or layout not in ("stack", "pip") or not face:
        return []
    try:
        from pipeline import camswitch
        from pipeline.render import cam_box, hook_s

        bx, by, bw, bh = cam_box(face)
        cam = camswitch.cam_motion_series(
            window, {"x": bx, "y": by, "w": bw, "h": bh}, clip_start, clip_len
        )
        s0, s1 = int(clip_start), int(clip_start + clip_len)
        tail = float((brand_cfg or {}).get("end_card_s") or 0) + 1.0
        return camswitch.pick(
            cam,
            np.asarray(series["loudness"][s0:s1]),
            np.asarray(series["flux"][s0:s1]),
            clip_len,
            hook_s=hook_s(render_cfg),
            tail_s=tail,
        )
    except Exception as exc:
        log(f"[camera] troca de camera falhou: {exc}")
        return []


def _garbled(
    render_cfg: Any,
    verdict: dict[str, Any],
    transcript: dict[str, Any] | None,
    ctx_start: float,
    clip_start: float,
    clip_len: float,
) -> dict[str, Any] | None:
    """Fala ininteligivel vira legenda comica (pipeline/garbled.py), se o template quiser."""
    if not render_cfg.get("garbled_caption", True) or not transcript:
        return transcript
    from pipeline import garbled

    # o juiz da os tempos relativos a janela de contexto; a legenda esta no tempo do clipe
    raw = [
        [float(a) + ctx_start - clip_start, float(b) + ctx_start - clip_start]
        for a, b in (
            x for x in (verdict.get("garbled") or []) if isinstance(x, list) and len(x) == 2
        )
    ]
    spans = garbled.clean_spans(raw, clip_len) + garbled.local_spans(transcript)
    return garbled.apply(transcript, spans, seed=int(clip_start * 10))


def _theme(raw: Any) -> str | None:
    from .compilation import clean_theme

    return clean_theme(raw)


_refs_cache: dict[str, tuple[float, Any]] = {}


def _camera_by_face(
    cfg: Any, slug: str, window: Path, start: float, length: float, work_dir: Path
) -> dict[str, Any] | None:
    """Facecam do clipe pelo rosto do streamer, se o canal tem fotos de referencia."""
    folder = faces_mod.refs_dir(cfg.work_dir, slug)
    if not folder.is_dir():
        return None
    try:
        # recarrega so quando uma foto entra ou sai (a correcao na Revisao poe fotos novas)
        stamp = max((p.stat().st_mtime for p in folder.iterdir()), default=0.0)
        cached = _refs_cache.get(slug)
        if cached is None or cached[0] != stamp:
            cached = (stamp, faces_mod.Refs(folder))
            _refs_cache[slug] = cached
        refs = cached[1]
        if not refs:
            return None
        return faces_mod.locate(window, start, length, refs, work_dir / "_faces")
    except Exception as exc:
        log(f"[{slug}] camera pelo rosto falhou: {exc}")
        return None


def _warn_budget(db: DB | None, slug: str, reason: str) -> None:
    """Avisa no log que a trava segurou, no maximo uma vez a cada 10 min por live."""
    now = time.time()
    if now - _budget_warned.get(slug, 0.0) < 600:
        return
    _budget_warned[slug] = now
    _log(db, slug, "warn", f"{reason} -> triagem pausada")


def _add_asr_usage(db: Any, slug: str, pricing: dict[str, Any], raw: dict[str, Any]) -> None:
    if db is None:
        return
    backend = raw.get("backend")
    c = costs.asr_cost(
        pricing, backend, float(raw.get("usage_seconds") or 0), raw.get("usage_cost")
    )
    if c > 0:
        db.add_usage(
            slug,
            "asr",
            c,
            {"backend": backend, "s": raw.get("usage_seconds"), "tier": raw.get("tier")},
        )


def _duplicate_of(
    db: Any, stream_id: Any, start_ts: float, end_ts: float, score: float
) -> tuple[str, int] | None:
    """("skip", id) se ja ha clipe do mesmo momento com nota igual ou maior (ou publicado),
    ("replace", id) se o novo e melhor, None se e momento novo."""
    if db is None or not stream_id:
        return None
    try:
        old_id = db.overlapping_clip(int(stream_id), start_ts, end_ts)
        if not old_id:
            return None
        row = db.clip(old_id)
    except Exception:
        return None
    if row is None:
        return None
    try:
        state = (json.loads(row["published"]) or {}).get("state") if row["published"] else None
    except ValueError:
        state = None
    if state in ("done", "uploading", "interrupted") or float(row["score"] or 0) >= score:
        return ("skip", int(old_id))
    return ("replace", int(old_id))


def _save_candidate(
    db: Any,
    stream_id: Any,
    slug: str,
    peak_wall: float,
    score: float,
    keep: bool,
    verdict: dict[str, Any],
    signals: dict[str, float],
) -> int | None:
    """Candidato estruturado na tabela (o painel novo le dela; o log continua igual)."""
    if db is None:
        return None
    judge = verdict.get("judge") or ("llm" if verdict.get("_model") else "heuristica")
    # nota do Jev: a propria quando ele decidiu; a gate_score quando passou para o LLM
    gate_score = score if judge == "jev" else verdict.get("gate_score")
    try:
        return db.add_candidate(
            stream_id=int(stream_id) if stream_id else None,
            slug=slug,
            peak_ts=round(peak_wall, 2),
            score=score,
            keep=keep,
            judge=judge,
            gate_score=None if gate_score is None else float(gate_score),
            layout=verdict.get("layout"),
            why=(verdict.get("why") or "")[:500],
            signals={k: round(float(v), 2) for k, v in (signals or {}).items()},
            parts=verdict.get("parts") or {},
        )
    except Exception:
        return None


def candidate_line(
    peak_wall: float, score: float, verdict: dict[str, Any], keep: bool, gate: float
) -> str:
    """Linha do candidato no log e no painel, com a decisao de verdade.

    keep= e o que aconteceu (virou clipe ou nao). Antes era o voto do juiz: aparecia
    keep=True num candidato que nao virava clipe por ficar abaixo de min_score.
    """
    below = bool(verdict.get("keep")) and not keep and score < gate
    note = f" (juiz aprovou, mas a nota ficou abaixo de {gate:g})" if below else ""
    return (
        f"candidato @{time.strftime('%H:%M:%S', time.localtime(peak_wall))} "
        f"score={score} keep={keep}{note} "
        f"layout={verdict.get('layout')} — {verdict.get('why') or 'sem justificativa'}"
    )


def is_file_source(source: str | None) -> bool:
    """--source aponta para um arquivo (VOD baixado), nao para um gerador lavfi."""
    if not source:
        return False
    try:
        return Path(source).is_file()
    except (OSError, ValueError):
        return False


def _one_language(
    router: Any,
    transcript: dict[str, Any] | None,
    cfg: Any,
    db: Any,
    slug: str,
    spoken_lang: str | None,
    caption_lang: str | None,
) -> dict[str, Any] | None:
    """Legenda num idioma so: traduz a live de outro idioma e a fala do jogo no meio.

    Uma chamada ao LLM barato por clipe aprovado, e so quando precisa. Se falhar, o clipe
    sai com a legenda como veio (melhor misturada do que sem clipe).
    """
    from . import caption_lang as cl

    spoken = spoken_lang or str(cfg["asr"].get("language") or "pt")
    target = caption_lang or spoken
    if router is None or not cfg["render"].get("caption_one_language", True):
        return transcript
    if not cl.needs_pass(transcript, target, spoken):
        return transcript
    try:
        out, raw = cl.unify(router, transcript or {}, target)
    except Exception as exc:
        _log(db, slug, "warn", f"legenda em {target} falhou ({exc}) -> legenda como veio")
        return transcript
    if db is not None and raw.get("_usage"):
        c = costs.llm_cost(cfg["pricing"], raw.get("_model"), raw.get("_usage"))
        if c > 0:
            db.add_usage(
                slug, "llm", c, {"model": raw.get("_model"), "task": "legenda", **raw["_usage"]}
            )
    moved = sum(1 for seg in out.get("segments") or [] if seg.get("translated"))
    dropped = len((transcript or {}).get("segments") or []) - len(out.get("segments") or [])
    _log(
        db, slug, "info", f"legenda em {target}: {moved} fala(s) traduzida(s), {dropped} tirada(s)"
    )
    return out


def _shift(transcript: dict[str, Any] | None, delta: float) -> dict[str, Any] | None:
    """Move os tempos da transcricao em delta segundos.

    O que fica antes do zero (fala de antes do inicio do corte) sai. Antes ia para 0s:
    a legenda do clipe abria com varias palavras piscando juntas no primeiro decimo.
    """
    if not transcript:
        return None
    segs = []
    for seg in transcript["segments"]:
        if seg["end"] + delta <= 0.05:
            continue
        words = [
            {
                "start": max(0.0, w["start"] + delta),
                "end": max(0.0, w["end"] + delta),
                "word": w["word"],
            }
            for w in seg.get("words", [])
            if w["end"] + delta > 0.05
        ]
        had_words = bool(seg.get("words"))
        if had_words and not words:
            continue
        cut = had_words and len(words) < len(seg["words"])
        segs.append(
            {
                "start": max(0.0, seg["start"] + delta),
                "end": max(0.0, seg["end"] + delta),
                "text": " ".join(w["word"].strip() for w in words) if cut else seg["text"],
                "words": words,
            }
        )
    return {**transcript, "segments": segs}


def catchup_span(
    window_s: float,
    scanned_until: float | None,
    now: float,
    ctx_pre: float,
    ctx_post: float,
    max_catchup: float,
    buffer_s: float,
) -> float:
    """Quantos segundos do buffer materializar neste ciclo.

    Normalmente a janela fixa. Se o ciclo anterior demorou (ASR, LLM, render) e ficou
    um buraco desde o ultimo ponto varrido, a janela cresce para cobrir o buraco, com
    teto em max_catchup e no que o buffer ainda guarda.
    """
    if scanned_until is None:
        return window_s
    lag = max(0.0, now - scanned_until)
    need = min(lag, max_catchup) + ctx_pre + ctx_post + 4
    return max(window_s, min(need, buffer_s))


def scan_range(
    secs: float,
    win_start_wall: float,
    scanned_until: float | None,
    ctx_post: float,
    cycle: float,
    max_catchup: float,
) -> tuple[float, float, float]:
    """Trecho da janela (em s) onde procurar picos: (inicio, fim, segundos pulados).

    O fim deixa ctx_post de folga, para o corte poder terminar depois do pico. O inicio
    e o ponto onde o ciclo anterior parou (2s antes, o dedupe absorve a sobreposicao),
    nao uma faixa fixa: antes, um ciclo lento deixava picos sem avaliar. Sem historico
    (primeiro ciclo, captura reiniciada, live voltou) usa a faixa de um ciclo. Atraso
    maior que max_catchup pula o mais antigo, para nao reprocessar buffer velho.
    """
    hi = secs - ctx_post
    if scanned_until is None:
        lo = secs - ctx_post - cycle - 2
        skipped = 0.0
    else:
        lo = scanned_until - win_start_wall - 2
        floor = hi - max_catchup
        skipped = max(0.0, floor - lo)
        lo = max(lo, floor)
    return max(0.0, lo), hi, skipped


def process_cycle(
    *,
    ring: RingBuffer,
    work_dir: Path,
    cfg: Any,
    router: LLMRouter | None,
    asr: ASR | None,
    chat: LiveChat | None = None,
    db: DB | None = None,
    stream_id: int | None = None,
    slug: str = "test",
    out_dir: Path | None = None,
    peak_z: float | None = None,
    min_score: float | None = None,
    recent: list[float] | None = None,
    baseline: moments_mod.Baseline | None = None,
    force_keep: bool = False,
    manual: bool = False,
    manual_at: float | None = None,
    account: str | None = None,
    transcript_stub: dict[str, Any] | None = None,
    face: dict[str, Any] | None = None,
    face_cache: Any | None = None,
    template: str | None = None,
    scan: dict[str, Any] | None = None,
    spoken_lang: str | None = None,
    caption_lang: str | None = None,
    clip_length: str | None = None,
    context: dict[str, str] | None = None,
    source_url: str | None = None,
    now: float | None = None,
) -> list[dict[str, Any]]:
    """Um ciclo de uma live. `scan` guarda entre ciclos ate onde ja foi varrido
    ({"until": tempo de parede}); sem ele, cada ciclo olha so a faixa de um ciclo.

    now: relogio do ciclo. Na live e o de agora; numa VOD (lance/vod.py) e um relogio
    virtual que anda pelo arquivo, entao o ciclo varre o video mais rapido que o real.
    """
    clock = time.time() if now is None else float(now)
    live_cfg = cfg["live"]
    moments_cfg = dict(cfg["moments"])
    from .templates import resolve as resolve_template

    render_cfg, brand_cfg = resolve_template(cfg, template)
    # identidade da conta que publica a live: @, nome e foto na tela final
    from .accounts import identity

    brand_cfg = {**brand_cfg, **identity(cfg, account)}
    if brand_cfg.get("credit"):
        from .branding import credit_text

        brand_cfg["credit_text"] = credit_text(source_url)
    cls_cfg = cfg["classify"]

    if peak_z is not None:
        moments_cfg["peak_z"] = peak_z
    gate = float(min_score if min_score is not None else cls_cfg.get("min_score", 7.0))

    from .streams import moments_for

    # duracao escolhida para a live (curto, padrao, longo) por cima do config
    moments_cfg = moments_for(moments_cfg, clip_length)
    ctx_pre = float(moments_cfg.get("context_pre_s", 12))
    ctx_post = float(moments_cfg.get("context_post_s", 25))
    # janela cabe o contexto inteiro e um ciclo (o "longo" pede mais que os 90s do config)
    live_cfg = {
        **live_cfg,
        "window_s": max(
            float(live_cfg["window_s"]), ctx_pre + ctx_post + float(live_cfg["cycle_s"]) + 4
        ),
    }
    max_catchup = float(live_cfg.get("max_catchup_s", 180))
    scanned_until = scan.get("until") if scan is not None else None
    span = catchup_span(
        float(live_cfg["window_s"]),
        scanned_until,
        clock,
        ctx_pre,
        ctx_post,
        max_catchup,
        ring.buffer_seconds(),
    )
    if manual and manual_at is not None:
        # corte num instante do passado: a janela vai ate ele, dentro do que o buffer guarda
        back = clock - float(manual_at) + ctx_pre + ctx_post + 4
        span = max(span, min(back, ring.buffer_seconds()))
    work_dir.mkdir(parents=True, exist_ok=True)
    # nome por processo: duas instancias no mesmo work_dir nao podem se atropelar
    pid = os.getpid()
    window = work_dir / f"window_{pid}.mp4"
    if window.exists():
        window.unlink()
    if not ring.materialize(span, window):
        return []

    dur = probe_duration(window)
    if dur < 10:
        return []
    win_start_wall = clock - dur

    if face is None and face_cache is not None:
        try:
            face = face_cache.get(window)
        except Exception as exc:
            _log(db, slug, "warn", f"facecam falhou: {exc}")
            face = None

    wav = work_dir / f"window_{pid}.wav"
    if wav.exists():
        wav.unlink()
    audio_mod.extract_wav(window, wav)
    samples = audio_mod.read_wav(wav)
    secs = len(samples) // audio_mod.SR
    if secs < 10:
        return []
    profile = audio_mod.analyze(samples)

    chat_snapshot = chat.snapshot(win_start_wall, secs) if chat else None
    refs = None
    if baseline is not None:
        baseline.update(win_start_wall, profile)
        refs = baseline.refs()
    series = moments_mod.score_series(
        profile,
        chat_snapshot,
        moments_cfg["weights"],
        refs=refs,
        loud_min_scale_db=float(moments_cfg.get("loud_min_scale_db", 1.5)),
    )
    peaks = moments_mod.pick_peaks(series, moments_cfg)
    try:
        # medidor do painel: o score por segundo e a linha do gate
        from .signal import update as save_signal

        save_signal(work_dir, win_start_wall, series["score"], float(moments_cfg["peak_z"]))
    except Exception:
        pass

    min_clip = float(moments_cfg["min_clip_s"])
    max_clip = float(moments_cfg["max_clip_s"])
    cycle = float(live_cfg["cycle_s"])
    lo, hi, skipped = scan_range(
        float(secs), win_start_wall, scanned_until, ctx_post, cycle, max_catchup
    )
    if skipped > 0:
        _log(db, slug, "warn", f"atraso de {skipped:.0f}s alem do teto de recuperacao -> pulado")
    elif hi - lo > cycle + 10:
        _log(db, slug, "info", f"recuperando atraso: analisando {hi - lo:.0f}s")
    ready = [p for p in peaks if lo <= p["peak_s"] <= hi]
    if manual:
        # "cortar agora": um candidato so, terminando no fim do buffer, sem esperar pico;
        # com manual_at, centrado naquele instante (chuva de clipes da Twitch)
        if manual_at is not None:
            at_s = float(manual_at) - win_start_wall
            if at_s < 0:
                _log(db, slug, "warn", "o momento ja saiu do buffer -> sem corte")
                return []
            ready = [{"peak_s": min(at_s, float(secs) - 1)}]
        else:
            ready = [{"peak_s": max(min(ctx_pre, float(secs)), float(secs) - ctx_post)}]

    recent = recent if recent is not None else []
    min_sep = float(moments_cfg["min_sep_s"])

    results: list[dict[str, Any]] = []
    for cand in sorted(ready, key=lambda c: c["peak_s"]):
        peak_s = float(cand["peak_s"])
        peak_wall = win_start_wall + peak_s

        # dedupe por tempo de parede: o mesmo evento aparece em janelas vizinhas
        if not manual and any(abs(peak_wall - t) < min_sep for t in recent):
            continue
        recent.append(peak_wall)
        if len(recent) > 60:
            del recent[: len(recent) - 60]

        # dedupe contra clipes JA gravados (sobrevive a restart)
        if db is not None and stream_id and not manual:
            try:
                ja = db.overlapping_clip(int(stream_id), peak_wall - ctx_pre, peak_wall + ctx_post)
                if ja:
                    _log(db, slug, "info", f"evento ja virou clipe #{ja} -> pulando")
                    continue
            except Exception:
                pass

        # janela de contexto: onde o modelo pode escolher o corte
        ctx_start = max(0.0, peak_s - ctx_pre)
        ctx_end = min(float(secs), peak_s + ctx_post)
        ctx_len = ctx_end - ctx_start
        if ctx_len < min_clip:
            continue

        # travas de gasto: daqui para baixo cada candidato custa (triagem, juiz, copy)
        if not force_keep:
            from .budget import blocked

            stop = blocked(cfg, db)
            if stop:
                _warn_budget(db, slug, stop)
                break

        # --- transcricao (janela de contexto) ---
        transcript = None
        asr_backend = None
        if asr:
            slice_path = work_dir / f"asr_{pid}.wav"
            audio_mod.write_wav_slice(samples, slice_path, ctx_start, ctx_end)
            raw = asr.triage(slice_path, spoken_lang)
            if raw:
                asr_backend = raw.get("backend")
                transcript = _shift(raw, 0.0)
                _add_asr_usage(db, slug, cfg["pricing"], raw)
        elif transcript_stub:
            transcript = _shift(transcript_stub, 0.0)

        # --- frames para o LLM "olhar" o momento ---
        frames: list[str] = []
        want_frames = router is not None or str(cls_cfg.get("mode")) in ("cascade", "jev")
        if want_frames:
            frames = classify_mod.extract_frames(
                window,
                ctx_start,
                ctx_len,
                work_dir / "frames",
                count=int(cls_cfg.get("frames", 3)),
                peak_s=peak_s,
            )

        signals = {
            k: float(series[k][int(peak_s)])
            for k in ("loudness", "flux", "chat", "contrast")
            # sem mensagem de chat na janela, "chat" fica de fora: o juiz le "indisponivel"
            if k in series and not (k == "chat" and chat_snapshot is None)
        }
        if face is not None:
            # o streamer se mexeu na cam no pico? separa reacao de fala do jogo (local)
            from pipeline.motion import cam_motion_z

            bx, by, bw, bh = cam_box(face)
            cam_z = cam_motion_z(
                window, {"x": bx, "y": by, "w": bw, "h": bh}, ctx_start, ctx_len, peak_s - ctx_start
            )
            if cam_z is not None:
                signals["cam"] = cam_z
        verdict = (
            classify_mod.classify(
                router,
                transcript,
                signals,
                peak_s - ctx_start,
                ctx_len,
                frames=frames or None,
                chat_peak=float(np.argmax(chat_snapshot["rate"])) if chat_snapshot else 0.0,
                has_facecam=bool(face),
                gate_cfg=cls_cfg,
                language=caption_lang or spoken_lang or str(cfg["asr"].get("language") or "pt"),
                length=(min_clip, max_clip),
                context=context,
            )
            if router
            else classify_mod.heuristic(signals, peak_s - ctx_start)
        )
        # o JSON vem de um modelo: tipos errados nao podem derrubar o ciclo
        verdict = classify_mod.normalize_verdict(verdict)

        score = float(verdict["score"])
        if db is not None and verdict.get("_gate"):
            g = verdict["_gate"]
            if float(g.get("cost") or 0) > 0:
                db.add_usage(
                    slug,
                    "jev",
                    float(g["cost"]),
                    {"model": g.get("model"), "ms": g.get("ms"), "tokens": g.get("tokens")},
                )
        if db is not None and verdict.get("_usage"):
            c = costs.llm_cost(cfg["pricing"], verdict.get("_model"), verdict.get("_usage"))
            if c > 0:
                db.add_usage(
                    slug,
                    "llm",
                    c,
                    {"model": verdict.get("_model"), **verdict["_usage"]},
                )
        keep = force_keep or (bool(verdict.get("keep")) and score >= gate)
        _log(db, slug, "info", candidate_line(peak_wall, score, verdict, keep, gate))
        cand_id = _save_candidate(db, stream_id, slug, peak_wall, score, keep, verdict, signals)
        if not keep:
            continue

        # limites do corte decididos pelo modelo, ancorados em fala; sem eles, pre/post roll
        # em volta do pico (antes ia o contexto inteiro, 12s + 25s)
        bounds = classify_mod.choose_bounds(
            verdict,
            transcript,
            peak_s - ctx_start,
            ctx_len,
            min_clip,
            max_clip,
            float(moments_cfg["pre_roll_s"]),
            float(moments_cfg["post_roll_s"]),
            tail_s=float(moments_cfg.get("tail_s", 1.0)),
        )
        clip_start = ctx_start + bounds["start"]
        clip_end = ctx_start + bounds["end"]
        # frase ainda no ar no fim do corte? espera ela acabar (pipeline/voice.py)
        guard = float(moments_cfg.get("speech_guard_s", 2.5) or 0)
        if guard > 0:
            from pipeline.voice import speech_end

            longer = speech_end(samples, clip_start, clip_end, max_extra=guard)
            if longer > clip_end:
                _log(db, slug, "info", f"fala no fim: corte +{longer - clip_end:.1f}s")
                clip_end = longer
        clip_len = clip_end - clip_start
        # o mesmo momento ja virou clipe? fica o de maior nota (e o repetido nem renderiza)
        dup = _duplicate_of(
            db, stream_id, win_start_wall + clip_start, win_start_wall + clip_end, score
        )
        if dup and dup[0] == "skip" and not manual:
            _log(db, slug, "info", f"repete o clipe #{dup[1]} com nota igual ou maior -> pulando")
            continue
        clip_transcript = _shift(transcript, ctx_start - clip_start)
        clip_transcript = _garbled(
            render_cfg, verdict, clip_transcript, ctx_start, clip_start, clip_len
        )
        # dois niveis: a triagem barata decidiu; a legenda sai do ASR final, so neste trecho
        if asr is not None and asr.two_tier and transcript and transcript.get("tier") == "triage":
            final_path = work_dir / f"asr_{pid}_clip.wav"
            audio_mod.write_wav_slice(samples, final_path, clip_start, clip_end)
            final = asr.transcribe(final_path, spoken_lang)
            if final:
                clip_transcript = _shift(final, 0.0)
                _add_asr_usage(db, slug, cfg["pricing"], final)
            else:
                _log(db, slug, "warn", "ASR final falhou -> legenda da triagem")
        clip_transcript = _one_language(
            router, clip_transcript, cfg, db, slug, spoken_lang, caption_lang
        )
        _log(
            db,
            slug,
            "info",
            (f"corte {bounds['start']:.1f}s..{bounds['end']:.1f}s da janela ({clip_len:.1f}s)"),
        )

        # clipe aprovado: confere a facecam neste trecho, nunca no cache
        layout = str(verdict.get("layout") or "game")
        clip_face = None
        if layout in ("pip", "face"):
            if face is None:
                layout = "game"
            else:
                clip_face = confirm_face(window, clip_start, clip_len, face)
                if clip_face is None:
                    fresh = detect_in_range(window, clip_start, clip_len)
                    if fresh:
                        # so o rosto: no mesmo lugar, fica a caixa da camera que ja tinhamos
                        fresh = keep_box(fresh, face)
                        _log(db, slug, "info", "facecam mudou de lugar -> usando a nova posicao")
                        clip_face = fresh
                        if face_cache is not None:
                            face_cache.current = fresh
                            face_cache.checked_at = time.time()
                            save_json(face_cache.path, fresh)
        # com fotos de referencia do canal, o rosto do streamer decide a camera: em react ou
        # cutscene a deteccao pode ter pegado outra pessoa (lance/faces.py, local)
        wanted = str(verdict.get("layout") or "game")
        if wanted in ("pip", "face"):
            by_face = _camera_by_face(cfg, slug, window, clip_start, clip_len, work_dir)
            if by_face and (clip_face is None or not faces_mod.inside(by_face, cam_box(clip_face))):
                _log(
                    db,
                    slug,
                    "info",
                    f"camera achada pelo rosto do streamer (semelhanca {by_face['similarity']:.2f})",
                )
                clip_face, layout = by_face, wanted
        if layout in ("pip", "face") and clip_face is None:
            _log(db, slug, "warn", "facecam nao confirmada no clipe -> layout game")
            layout = "game"
        # "jogo + reacao" vira empilhado ou janela conforme o template (render.cam_layout)
        layout = resolve_layout(layout, clip_face, render_cfg)

        out_v = out_dir or cfg.out_dir
        day = time.strftime("%Y-%m-%d", time.localtime(peak_wall))
        folder = out_v / day / slug
        stamp = time.strftime("%H%M%S", time.localtime(peak_wall))
        out_path = folder / f"{slug}_{stamp}_{int(score * 10):03d}.mp4"

        try:
            focus = None
            if str(render_cfg.get("mode")) == "crop":
                from pipeline.motion import focus_x as compute_focus

                size = probe_size(window)
                if size:
                    focus = compute_focus(
                        window,
                        clip_start,
                        clip_len,
                        size[0],
                        size[1],
                        int(render_cfg["width"]),
                        int(render_cfg["height"]),
                    )
                    _log(db, slug, "info", f"enquadramento por movimento: {focus:.2f}")
            switches = _camera_switches(
                render_cfg, layout, clip_face, window, clip_start, clip_len, series, brand_cfg
            )
            if switches:
                _log(
                    db,
                    slug,
                    "info",
                    "troca de camera: "
                    + ", ".join(f"{k} {a:.1f}-{b:.1f}s" for a, b, k in switches),
                )
            render_clip(
                window,
                clip_start,
                clip_end,
                out_path,
                render_cfg,
                clip_transcript,
                verdict.get("hook") or "",
                branding=brand_cfg,
                layout=layout,
                face=clip_face,
                focus_x=focus,
                teaser_at=peak_s - clip_start,
                switches=switches,
            )
        except Exception as exc:
            _log(db, slug, "error", f"render falhou: {exc}")
            log(f"[{slug}] render falhou: {exc}")
            continue

        # fonte limpa + estado do render: deixa trocar gancho e chamada depois (lance/edit.py)
        edit_state = None
        if render_cfg.get("keep_source", True):
            try:
                from .edit import save_source

                # margem antes e depois: a revisao pode estender o corte sem a live
                pad = float(render_cfg.get("source_pad_s", 10.0))
                pad_before = min(pad, clip_start)
                pad_after = max(0.0, min(pad, dur - clip_end))
                save_source(
                    window, clip_start - pad_before, clip_len + pad_before + pad_after, out_path
                )
                edit_state = {
                    "clip_len": round(clip_len, 3),
                    "src_offset": round(pad_before, 3),
                    "src_len": round(clip_len + pad_before + pad_after, 3),
                    "orig_len": round(clip_len, 3),
                    "cut": [round(pad_before, 3), round(pad_before + clip_len, 3)],
                    "render": dict(render_cfg),
                    "branding": dict(brand_cfg or {}),
                    "transcript": clip_transcript,
                    "hook": verdict.get("hook") or "",
                    "layout": layout,
                    "face": clip_face,
                    "focus_x": focus,
                    # onde fica o pico no clipe: o editor refaz o teaser no mesmo momento
                    "teaser_at": round(peak_s - clip_start, 3),
                    "switches": switches,
                }
            except Exception as exc:
                _log(db, slug, "warn", f"fonte para edicao nao salva: {exc}")

        thumb = make_thumb(out_path)
        title = (verdict.get("title") or "").strip()
        if not title and router:
            # juiz falhou: a IA escreve o post so com a fala do clipe (sem isso o clipe
            # nasce "Corte 200215" e a fila automatica nao o publica)
            from .post_suggest import suggest

            try:
                post = suggest(
                    router,
                    " ".join(str((clip_transcript or {}).get("text") or "").split()),
                    slug,
                    caption_lang or spoken_lang or str(cfg["asr"].get("language") or "pt"),
                )
                title = post["title"]
                if not verdict.get("caption"):
                    verdict["caption"] = post["caption"]
                if not verdict.get("hashtags"):
                    verdict["hashtags"] = post["hashtags"]
            except Exception as exc:
                _log(db, slug, "warn", f"titulo pela IA falhou: {exc}")
        title = title or f"Corte {stamp}"
        used_face = clip_face or face
        record = {
            "slug": slug,
            "score": score,
            "title": title,
            "hook": verdict.get("hook") or "",
            "caption": verdict.get("caption") or "",
            "hashtags": verdict.get("hashtags") or [],
            "why": verdict.get("why") or "",
            "start_ts": round(win_start_wall + clip_start, 2),
            "end_ts": round(win_start_wall + clip_end, 2),
            "path": str(out_path),
            "thumb": str(thumb) if thumb else None,
            "text": transcript["text"] if transcript else "",
            "meta": {
                "signals": signals,
                "asr": asr_backend,
                "provider": verdict.get("_provider") or verdict.get("provider"),
                "model": verdict.get("_model"),
                "peak_s": peak_s,
                # nota por parte (gancho, momento, visual, energia, ritmo), mesma chamada
                "parts": verdict.get("parts") or {},
                # tema do momento (bug, acidente...): o compilado tematico junta por ele
                "theme": _theme(verdict.get("tema")),
                "window_s": round(dur, 1),
                "layout": layout,
                "facecam": {
                    k: used_face[k]
                    for k in ("x", "y", "w", "confidence")
                    if used_face and k in used_face
                },
            },
        }

        out_path.with_suffix(".txt").write_text(
            "\n".join([title, "", record["caption"], "", " ".join(record["hashtags"])]).strip(),
            encoding="utf-8",
        )
        save_json(
            out_path.with_suffix(".json"), {**record, "edit": edit_state} if edit_state else record
        )

        if db and stream_id:
            clip_id = db.add_clip(
                stream_id,
                status="rendered",
                score=score,
                title=title,
                hook=record["hook"],
                caption=record["caption"],
                hashtags=" ".join(record["hashtags"]),
                why=record["why"],
                start_ts=record["start_ts"],
                end_ts=record["end_ts"],
                path=record["path"],
                thumb=record["thumb"],
                text=record["text"],
                meta=record["meta"],
            )
            record["id"] = clip_id
            if cand_id:
                db.link_candidate(cand_id, clip_id)
            if dup and dup[0] == "replace":
                from .maintenance import delete_clip

                try:
                    delete_clip(db, dup[1])
                    _log(db, slug, "info", f"clipe #{clip_id} substitui o #{dup[1]} (nota maior)")
                except ValueError as exc:
                    _log(db, slug, "warn", f"nao deu para tirar o repetido #{dup[1]}: {exc}")

            # publicar sozinho nao pega clipe novo: ele vai para a Revisao, e o que for
            # aprovado entra na fila de aprovados (lance/publish.py, auto_tick)
        log(f"[{slug}] CLIP {out_path.name} score={score} ({clip_len:.0f}s)")
        results.append(record)

    # so no fim: se o ciclo cair no meio, o proximo varre de novo (o dedupe evita repetir)
    if scan is not None and not manual:
        scan["until"] = max(scanned_until or 0.0, win_start_wall + hi)
    return results


class StreamWorker(threading.Thread):
    def __init__(
        self,
        row: Any,
        cfg: Any,
        db: DB,
        router: LLMRouter | None,
        asr: ASR | None,
        stop: threading.Event,
        source_override: str | None = None,
    ):
        super().__init__(daemon=True, name=f"worker-{row['slug']}")
        self.row = row
        self.cfg = cfg
        self.db = db
        self.router = router
        self.asr = asr
        self.stop = stop
        self.source_override = source_override
        self.info: dict[str, str] = {}
        self._info_at = 0.0
        self.source_done = False
        self.slug = row["slug"]
        self.work = cfg.work_dir / self.slug
        self.ring = RingBuffer(
            self.work / "ring",
            keep_seconds=int(cfg["live"]["buffer_seconds"]),
        )
        self.recent: list[float] = []
        mcfg = cfg["moments"]
        self.baseline = moments_mod.Baseline(
            int(mcfg.get("baseline_s", 1200)), int(mcfg.get("baseline_min_s", 180))
        )
        # ate onde o buffer ja foi varrido atras de picos (tempo de parede)
        self.scan: dict[str, Any] = {"until": None}
        self.face_cache = FacecamCache(self.work, cfg["facecam"])
        opts = self._row_options()
        self.template = opts.get("template")
        self.spoken_lang = opts.get("spoken_lang")
        self.caption_lang = opts.get("caption_lang")
        self.clip_length = opts.get("clip_length")
        self.account = opts.get("account")
        self.note = opts.get("note")
        self.chat: LiveChat | None = None
        self.clip_watch: Any = None
        self._proc = None
        self._backoff = 5.0
        self._idle_logged = False

    # -- captura -------------------------------------------------------
    def _ensure_capture(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            return
        if self._proc is not None and is_file_source(self.source_override):
            # VOD em arquivo: o fim do arquivo e o fim. Antes recomecava do zero e repetia
            # clipes (e gastava de novo o juiz e a transcricao nos mesmos momentos).
            if not self.source_done:
                log(f"[{self.slug}] arquivo terminou: analisando o resto do buffer e parando")
                self.source_done = True
            return
        if self._proc is not None:
            log(f"[{self.slug}] capture morreu (rc={self._proc.poll()}), reiniciando")
            self.stop.wait(self._backoff)
            self._backoff = min(60.0, self._backoff * 1.7)
        log_path = self.work / "logs" / "capture.log"
        quality = self.cfg["live"]["quality"]
        streamlink = None if self.source_override else streamlink_cmd()
        url = None
        if not self.source_override and streamlink is None:
            # sem streamlink: caminho antigo, o ffmpeg baixa a URL que o yt-dlp resolve
            try:
                url = resolve_stream_url(self.row["url"], quality)
            except Exception as exc:
                _log(self.db, self.slug, "error", f"resolve falhou: {exc}")
                log(f"[{self.slug}] resolve falhou: {exc}")
                self.stop.wait(min(60.0, self._backoff * 2))
                self._backoff = min(60.0, self._backoff * 1.7)
                return
        try:
            dropped = self.ring.reset()
            self.scan["until"] = None  # buffer novo: nao ha atraso para recuperar
            if dropped:
                log(f"[{self.slug}] ring limpo ({dropped} segmentos antigos)")
            if streamlink is not None:
                self._proc = start_piped_capture(
                    build_streamlink_cmd(streamlink, self.row["url"], quality),
                    build_pipe_capture_cmd(self.ring),
                    log_path,
                )
            else:
                cmd = build_capture_cmd(self.ring, url=url, source=self.source_override)
                self._proc = capture_process(cmd, log_path)
        except Exception as exc:
            _log(self.db, self.slug, "error", f"capture falhou: {exc}")
            self.stop.wait(self._backoff)
            self._backoff = min(60.0, self._backoff * 1.7)

    # -- loop ----------------------------------------------------------
    def _context(self) -> dict[str, str]:
        """Jogo e titulo da live (Twitch, a cada 10 min) e a nota do canal, para o juiz."""
        if not self.source_override and time.time() - self._info_at > 600:
            self._info_at = time.time()
            try:
                info = stream_info(self.row["url"])
                if info:
                    if info.get("category") != self.info.get("category"):
                        log(f"[{self.slug}] jogo: {info.get('category') or '?'}")
                    self.info = info
            except Exception:
                pass
        ctx = dict(self.info)
        if self.note:
            ctx["note"] = self.note
        # o gosto do dono (votos da Revisao), relido a cada 10 min
        if self.db is not None and time.time() - getattr(self, "_taste_at", 0.0) > 600:
            self._taste_at = time.time()
            try:
                from .taste import examples

                self._taste = examples(self.db, self.slug)
            except Exception:
                self._taste = ""
        if getattr(self, "_taste", ""):
            ctx["taste"] = self._taste
        return ctx

    def _row_options(self) -> dict[str, str | None]:
        """Template e idiomas da live, como estao no banco agora (o painel pode trocar)."""
        try:
            row = (
                self.db.conn()
                .execute(
                    "SELECT template, spoken_lang, caption_lang, clip_length, note, account"
                    " FROM streams"
                    " WHERE slug=?",
                    (self.slug,),
                )
                .fetchone()
            )
        except Exception:
            return {}
        if not row:
            return {}
        return {
            k: (row[k] or None)
            for k in ("template", "spoken_lang", "caption_lang", "clip_length", "note", "account")
        }

    def _refresh(self) -> None:
        """Recarrega config e template do banco: mudanca no painel vale no proximo ciclo."""
        try:
            from pipeline.config import Config

            self.cfg = Config.load()
            opts = self._row_options()
            self.template = opts.get("template")
            self.spoken_lang = opts.get("spoken_lang")
            self.caption_lang = opts.get("caption_lang")
            self.clip_length = opts.get("clip_length")
            self.account = opts.get("account")
            self.note = opts.get("note")
        except Exception as exc:
            log(f"[{self.slug}] recarga de config falhou: {exc}")

    def _start_clip_watch(self) -> None:
        """Clipes dos espectadores da Twitch (lance/twitch_clips.py), se houver chaves."""
        from . import twitch_clips

        tc = self.cfg.data.get("twitch_clips") or {}
        channel = channel_from_url(self.row["url"])
        if self.source_override or not channel or not tc.get("enabled", True):
            return
        if not twitch_clips.configured():
            return
        self.clip_watch = twitch_clips.ClipWatch(channel, self.stop, self._on_clip_rain, tc)
        self.clip_watch.start()

    def _on_clip_rain(self, hit: dict[str, Any]) -> None:
        """Muita gente clipou um trecho: pede o corte dele, se ainda nao virou clipe."""
        at = float(hit["at"])
        ctx_pre = float(self.cfg["moments"].get("context_pre_s", 12))
        ctx_post = float(self.cfg["moments"].get("context_post_s", 25))
        try:
            ja = self.db.overlapping_clip(int(self.row["id"]), at - ctx_pre, at + ctx_post)
        except Exception:
            ja = None
        if ja:
            _log(self.db, self.slug, "info", f"chuva de clipes no clipe #{ja}: ja estava cortado")
            return
        self.db.request_cut(self.slug, at=at, source="twitch", note=hit)

    def _manual_cut(self) -> None:
        """Atende o "cortar agora" do painel: corta o fim do buffer, sem esperar pico."""
        try:
            req = self.db.take_cut(self.slug)
        except Exception:
            return
        if req is None:
            return
        info = self.db.cut_request(req) or {}
        source = info.get("source") or "painel"
        note = info.get("note") or {}
        context = self._context()
        if source == "twitch":
            context["viewer_clips"] = str(note.get("count") or "")
            context["viewer_titles"] = " | ".join(note.get("titles") or [])
            _log(
                self.db,
                self.slug,
                "info",
                f"chuva de clipes da Twitch ({note.get('count')} clipes) -> julgando o momento",
            )
        else:
            _log(self.db, self.slug, "info", "cortar agora pedido no painel")
        try:
            clips = process_cycle(
                ring=self.ring,
                work_dir=self.work,
                cfg=self.cfg,
                router=self.router,
                asr=self.asr,
                chat=self.chat,
                db=self.db,
                stream_id=int(self.row["id"]),
                slug=self.slug,
                baseline=self.baseline,
                face_cache=self.face_cache,
                template=self.template,
                spoken_lang=self.spoken_lang,
                caption_lang=self.caption_lang,
                clip_length=self.clip_length,
                account=self.account,
                context=context,
                source_url=self.row["url"],
                # pedido do painel sai sempre; o da Twitch passa pelo juiz (e pelas travas)
                force_keep=source == "painel",
                manual=True,
                manual_at=info.get("at"),
            )
            clip_id = next((c.get("id") for c in clips if c.get("id")), None)
            self.db.finish_cut(req, clip_id, None if clip_id else "nao saiu clipe")
        except Exception as exc:
            self.db.finish_cut(req, None, str(exc))
            _log(self.db, self.slug, "error", f"cortar agora falhou: {exc}")

    def run(self) -> None:
        min_buffer = float(self.cfg["live"]["min_buffer_s"])
        cycle = float(self.cfg["live"]["cycle_s"])
        log(f"[{self.slug}] worker iniciado (buffer {min_buffer:.0f}s)")

        if self.cfg["live"].get("chat_enabled", True) and not self.source_override:
            channel = channel_from_url(self.row["url"])
            if channel:
                self.chat = TwitchIRC(channel, self.stop)
            else:
                self.chat = LiveChat(self.row["url"], self.stop)
            self.chat.start()
            log(f"[{self.slug}] chat: {'irc' if channel else 'chat-downloader'}")
        self._start_clip_watch()

        while not self.stop.is_set():
            try:
                self._refresh()
                self._ensure_capture()
                removed = self.ring.gc()
                if removed:
                    log(f"[{self.slug}] ring: -{removed} segmentos")
                if self.ring.buffer_seconds() < min_buffer:
                    if self.source_done:
                        log(f"[{self.slug}] VOD menor que o buffer minimo: nada para analisar")
                        break
                    self.stop.wait(cycle)
                    continue

                # captura parada/offline: nao reprocessar buffer velho (gastaria API)
                age = self.ring.newest_age()
                if age is None or age > max(45.0, cycle * 2):
                    if self.source_done:
                        log(f"[{self.slug}] VOD analisado ate o fim")
                        break
                    if not self._idle_logged:
                        log(
                            f"[{self.slug}] sem segmento novo ha {age if age else 0:.0f}s -> aguardando a live"
                        )
                        self._idle_logged = True
                    # live parada: quando voltar, comeca do agora, sem reprocessar o parado
                    self.scan["until"] = None
                    self.stop.wait(cycle)
                    continue
                self._idle_logged = False
                self._backoff = 5.0
                self._manual_cut()
                process_cycle(
                    ring=self.ring,
                    work_dir=self.work,
                    cfg=self.cfg,
                    router=self.router,
                    asr=self.asr,
                    chat=self.chat,
                    db=self.db,
                    stream_id=int(self.row["id"]),
                    slug=self.slug,
                    recent=self.recent,
                    baseline=self.baseline,
                    face_cache=self.face_cache,
                    template=self.template,
                    scan=self.scan,
                    spoken_lang=self.spoken_lang,
                    caption_lang=self.caption_lang,
                    source_url=self.row["url"],
                    clip_length=self.clip_length,
                    account=self.account,
                    context=self._context(),
                )
            except Exception as exc:
                _log(self.db, self.slug, "error", f"cycle falhou: {exc}")
                log(f"[{self.slug}] cycle falhou: {exc}")
            self.stop.wait(cycle)

        if self._proc is not None and self._proc.poll() is None:
            self._proc.terminate()
        log(f"[{self.slug}] worker encerrado")
