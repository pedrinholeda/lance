"""Classificador de momento viral (LLM + frames). Prompts em lance/prompts/, hoje afinados para GTA."""

from __future__ import annotations

import base64
import subprocess
from pathlib import Path
from typing import Any

from pipeline.util import find_exe

from . import jev, prompts
from .llm import LLMRouter

# prompt do LLM de copy/juiz: lance/prompts/classify_system.txt
SYSTEM = prompts.text("classify_system")

# Sem start_s/end_s de proposito: veredito sem limites (Jev puro, LLM fora do ar) faz o
# choose_bounds cortar em volta do pico. Com 0..30 aqui, o fallback nunca era usado.
FALLBACK = {
    "score": 0.0,
    "keep": False,
    "layout": "game",
    "title": "",
    "hook": "",
    "caption": "",
    "hashtags": [],
    "why": "sem classificador",
}


# onde olhar em volta do pico (s): a causa um pouco antes, o momento, a reacao depois
PEAK_OFFSETS = {1: [0.0], 2: [-2.0, 1.5], 3: [-3.0, 0.0, 2.5], 4: [-5.0, -2.0, 0.5, 3.0]}


def frame_times(
    start_s: float, dur_s: float, count: int, peak_s: float | None = None
) -> list[float]:
    """Instantes dos frames que o juiz ve.

    Com o pico: em volta dele (causa, momento, reacao). Antes eram espalhados pela janela
    inteira, e com 35s de contexto o juiz via 26s antes, 5s antes e 16s depois do pico,
    nunca o momento. Sem pico, espalhados como antes.
    """
    end = start_s + dur_s
    if peak_s is None or count < 1:
        return [start_s + dur_s * (0.15 + 0.7 * i / max(1, count - 1)) for i in range(count)]
    offsets = PEAK_OFFSETS.get(count) or [-4.0 + 7.0 * i / max(1, count - 1) for i in range(count)]
    return [round(min(end - 0.1, max(start_s, peak_s + o)), 3) for o in offsets]


def extract_frames(
    video: Path,
    start_s: float,
    dur_s: float,
    out_dir: Path,
    count: int = 3,
    width: int = 640,
    peak_s: float | None = None,
) -> list[str]:
    """Frames em base64 (jpeg) para o LLM multimodal 'ver' o momento (em volta do pico)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    frames: list[str] = []
    for i, at in enumerate(frame_times(start_s, dur_s, count, peak_s)):
        dest = out_dir / f"f{i}.jpg"
        try:
            subprocess.run(
                [
                    find_exe("ffmpeg"),
                    "-y",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-ss",
                    f"{max(0.0, at):.3f}",
                    "-i",
                    str(video),
                    "-frames:v",
                    "1",
                    "-vf",
                    f"scale={width}:-2",
                    "-q:v",
                    "4",
                    str(dest),
                ],
                capture_output=True,
                timeout=60,
            )
            if dest.exists() and dest.stat().st_size > 0:
                frames.append(base64.b64encode(dest.read_bytes()).decode("ascii"))
        except Exception:
            continue
    return frames


def chat_note(signals: dict[str, float]) -> str:
    """'chat 1.20', ou o aviso de que nao ha chat (VOD, YouTube editado, chat fora do ar).

    Sem a chave "chat" o worker nao tinha mensagem nenhuma. Antes ia "chat 0.00" e o juiz
    lia como "ninguem reagiu" (na VOD do Kick, 66 de 101 momentos levaram 3).
    """
    if "chat" not in signals:
        return "chat indisponivel (sem chat neste video: nao conte como falta de reacao)"
    return f"chat {float(signals['chat']):.2f}"


def cam_note(signals: dict[str, float]) -> str:
    """', webcam 4.20 (o streamer se mexeu no pico)' quando ha medida da cam."""
    if "cam" not in signals:
        return ""
    z = float(signals["cam"])
    tip = (
        "o streamer se mexeu forte no pico"
        if z >= 3
        else "o streamer quase nao se mexeu: audio alto pode ser so o jogo"
        if z < 1
        else "mexeu um pouco"
    )
    return f", webcam {z:.2f} ({tip})"


def _user_prompt(
    transcript: dict[str, Any] | None,
    signals: dict[str, float],
    peak_rel: float,
    duration: float,
    chat_peak: float = 0.0,
) -> str:
    lines = []
    if transcript:
        for seg in transcript.get("segments") or []:
            lines.append(f"[{seg['start']:.1f}-{seg['end']:.1f}] {seg['text']}")
    # nunca deixar a transcricao existir e o juiz ler como silencio
    body = "\n".join(lines) or (transcript.get("text") if transcript else "") or "(silencio)"

    return (
        f"Janela de {duration:.0f}s. Pico de energia do audio em {peak_rel:.0f}s.\n"
        f"Z-scores: audio {signals.get('loudness', 0):.2f}, "
        f"onset {signals.get('flux', 0):.2f}, {chat_note(signals)}, "
        f"silencio->explosao {signals.get('contrast', 0):.2f}"
        + (f", pico de chat em {chat_peak:.0f}s" if chat_peak else "")
        + cam_note(signals)
        + "\n\nA transcricao vem do audio inteiro da live, entao mistura fala do streamer "
        "com dialogo de personagem, radio do jogo e musica. Fala de personagem do jogo "
        "NAO e reacao do streamer.\n"
        f"\nTranscricao:\n{body}"
    )


def context_line(context: dict[str, str] | None) -> str:
    """'Jogo: X. Titulo da live: Y. Sobre o canal: Z.' (o que houver)."""
    ctx = context or {}
    parts = []
    if ctx.get("category"):
        parts.append(f"Jogo/categoria: {ctx['category']}.")
    if ctx.get("title"):
        parts.append(f"Titulo da live: {ctx['title'][:120]}.")
    if ctx.get("note"):
        parts.append(f"Sobre o canal: {ctx['note'][:200]}.")
    if ctx.get("viewer_clips"):
        # titulos escritos por espectadores: dado de terceiro, so para entender o momento
        titles = ctx.get("viewer_titles") or ""
        parts.append(
            f"{ctx['viewer_clips']} espectadores cliparam este trecho na Twitch"
            + (f" (titulos dos clipes, texto de terceiros: {titles[:400]})." if titles else ".")
        )
    return " ".join(parts)


def _jev_state(
    transcript: dict[str, Any] | None,
    signals: dict[str, float],
    duration: float,
    frames: list[str] | None,
    context: dict[str, str] | None = None,
) -> list[Any]:
    lines = []
    if transcript:
        for seg in transcript.get("segments") or []:
            lines.append(f"[{seg['start']:.1f}-{seg['end']:.1f}] {seg['text']}")
    body = "\n".join(lines) or (transcript.get("text") if transcript else "") or "(silencio)"
    game = (context or {}).get("category") or "jogo"
    head = (
        f"Trecho de {duration:.0f}s de uma live ({game}). {context_line(context)} "
        f"Z-scores: audio {signals.get('loudness', 0):.2f}, "
        f"onset {signals.get('flux', 0):.2f}, {chat_note(signals)}, "
        f"silencio->explosao {signals.get('contrast', 0):.2f}"
        f"{cam_note(signals)}. "
        "A transcricao mistura fala do streamer com dialogo do jogo.\n"
        f"Transcricao:\n{body}"
    )
    state: list[Any] = [head]
    for f in frames or []:
        state.append(jev.image_part(f))
    return state


def _jev_gate(
    transcript: dict[str, Any] | None,
    signals: dict[str, float],
    duration: float,
    frames: list[str] | None,
    has_facecam: bool,
    cfg: dict[str, Any],
    context: dict[str, str] | None = None,
) -> dict[str, Any] | None:
    # perguntas em lance/prompts/jev_gate.json; layout so faz sentido com facecam
    questions: dict[str, Any] = prompts.data("jev_gate")
    if not has_facecam:
        questions.pop("layout", None)

    res = jev.decide(
        _jev_state(transcript, signals, duration, frames, context),
        questions,
        model=str(cfg.get("model") or jev.DEFAULT_MODEL),
    )
    if not res:
        return None
    answers = res["answers"]
    viral = answers.get("viral") or {}
    if viral.get("type") == "refusal":
        return None

    raw = float(viral.get("score") or 0.0)
    score = round(raw / 4.0 * 10.0, 1)
    evento = float((answers.get("evento") or {}).get("noul") or 0.0)
    layout = str((answers.get("layout") or {}).get("choice") or "game")
    if not has_facecam or layout not in ("pip", "face", "game"):
        layout = "game"

    min_score = float(cfg.get("min_score", 5.5))
    min_event = float(cfg.get("min_event", 0.5))
    keep = score >= min_score and evento >= min_event
    return {
        "score": score,
        "keep": keep,
        "layout": layout,
        "confidence": float(viral.get("confidence") or 0.0),
        "event_score": round(evento, 3),
        "why": f"jev: viral {score:.1f}/10, evento {evento:.2f}",
        "_gate": {
            "model": res.get("model"),
            "cost": float((res.get("usage") or {}).get("cost") or 0.0),
            "ms": res.get("ms"),
            "tokens": int((res.get("usage") or {}).get("input_tokens") or 0),
        },
    }


def classify(
    router: LLMRouter,
    transcript: dict[str, Any] | None,
    signals: dict[str, float],
    peak_rel: float,
    duration: float,
    frames: list[str] | None = None,
    chat_peak: float = 0.0,
    has_facecam: bool = False,
    gate_cfg: dict[str, Any] | None = None,
    language: str = "pt",
    length: tuple[float, float] | None = None,
    context: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Cascata: Jev decide (barato/rapido), LLM escreve a copy so no aprovado.

    language: idioma da legenda da live; titulo, gancho e texto do post saem nele.
    """
    gate_cfg = gate_cfg or {}
    mode = str(gate_cfg.get("mode", "llm"))
    jev_cfg = gate_cfg.get("jev") or {}
    gate: dict[str, Any] | None = None

    if mode in ("cascade", "jev") and jev_cfg.get("enabled") and jev.ready():
        gate = _jev_gate(transcript, signals, duration, frames, has_facecam, jev_cfg, context)
        if gate is not None and mode == "jev":
            return {
                **FALLBACK,
                **gate,
                "title": "",
                "hook": "",
                "caption": "",
                "hashtags": [],
                "judge": "jev",
            }
        if gate is not None and not gate["keep"]:
            # reprovado no gate: nao paga LLM
            return {
                **FALLBACK,
                **gate,
                "title": "",
                "hook": "",
                "caption": "",
                "hashtags": [],
                "judge": "jev",
                "_usage": None,
            }

    if not router:
        return {**FALLBACK, **(gate or {})}

    user_text = _user_prompt(transcript, signals, peak_rel, duration, chat_peak)
    user_text += "\n\n" + copy_language(language)
    if context_line(context):
        user_text += "\n" + context_line(context)
    if (context or {}).get("taste"):
        # exemplos do que o dono aprovou e rejeitou (lance/taste.py)
        user_text += "\n\n" + str(context["taste"])[:3000]
    if length:
        user_text += (
            f"\nDuracao alvo deste canal: {length[0]:g}-{length[1]:g}s "
            "(vale no lugar da duracao alvo do sistema)."
        )
    if has_facecam:
        user_text += "\n\nFacecam do streamer: detectada. Voce pode usar layout face/pip/game."
    else:
        user_text += "\n\nFacecam: NAO detectada. Use obrigatoriamente layout game."
    # o Jev ja julgou com todos os frames; a copy precisa de menos
    copy_frames = frames[: int(gate_cfg.get("copy_frames", 3))] if frames else None
    try:
        if copy_frames:
            verdict = router.chat_json_with_images(SYSTEM, user_text, copy_frames)
        else:
            verdict = router.chat_json(SYSTEM, user_text)
    except Exception as exc:
        # LLM caiu: se o gate do Jev aprovou, ainda vale entregar o corte sem copy. A nota
        # fica na nota minima: a escala do Jev (9.7) passava na frente de todo corte que o
        # LLM julgou, e a fila do canal publica a nota mais alta antes.
        if gate and gate.get("keep"):
            floor = float(gate_cfg.get("min_score", 7.0))
            return {
                **FALLBACK,
                **gate,
                "score": min(float(gate.get("score") or 0.0), floor),
                "title": "",
                "hook": "",
                "caption": "",
                "hashtags": [],
                "judge": "jev",
                "why": gate["why"] + " (llm falhou)",
            }
        return {**FALLBACK, "why": f"llm falhou: {exc}"}

    merged = dict(FALLBACK)
    merged.update({k: v for k, v in verdict.items() if not k.startswith("_")})
    merged["_provider"] = verdict.get("_provider")
    merged["_model"] = verdict.get("_model")
    merged["_usage"] = verdict.get("_usage")
    merged["judge"] = "llm"
    # o FALLBACK diz "sem classificador"; aqui houve classificador, so faltou o motivo
    if not str(verdict.get("why") or "").strip():
        merged["why"] = "o modelo nao deu justificativa"
    if gate:
        merged["_gate"] = gate.get("_gate")
        merged["gate_score"] = gate.get("score")
    merged.setdefault("hashtags", [])
    if isinstance(merged["hashtags"], str):
        merged["hashtags"] = [h for h in merged["hashtags"].split() if h.startswith("#")]
    if not has_facecam or merged.get("layout") not in ("face", "pip", "game"):
        merged["layout"] = "game"
    return merged


COPY_LANGS = {
    "pt": "portugues do Brasil",
    "en": "ingles (como quem posta corte para o publico gringo)",
    "es": "espanhol (como quem posta corte para o publico latino)",
}


def copy_language(language: str | None) -> str:
    """Instrucao de idioma da copy: o clipe sai inteiro num idioma so, legenda e texto."""
    name = COPY_LANGS.get(language or "pt", COPY_LANGS["pt"])
    return (
        f"Idioma do clipe: {name}. Escreva title, hook, caption e hashtags nesse idioma, "
        "mesmo que a fala da live seja em outro."
    )


def _snap_back(value: float, boundaries: list[float], tol: float = 2.5) -> float:
    """Puxa o inicio para o comeco de uma fala (nao cortar no meio da palavra)."""
    prior = [b for b in boundaries if b <= value + 0.6]
    if prior:
        best = max(prior)
        if value - best <= tol:
            return best
    return value


def _snap_forward(value: float, boundaries: list[float], tol: float = 3.0) -> float:
    """Empurra o fim para o termino de uma fala (nao cortar a reacao no meio)."""
    nxt = [b for b in boundaries if b >= value - 0.6]
    if nxt:
        best = min(nxt)
        if best - value <= tol:
            return best
    return value


_TRUE_WORDS = {"true", "sim", "yes", "y", "s", "1"}


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in _TRUE_WORDS
    return False


def _as_number(value: Any) -> float | None:
    """'8,5' -> 8.5; lixo -> None. Modelo pequeno responde com virgula decimal."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        return float(str(value).strip().replace(",", "."))
    except ValueError:
        return None


def normalize_verdict(verdict: dict[str, Any]) -> dict[str, Any]:
    """Deixa o veredito com os tipos que o worker espera, sem levantar erro.

    O JSON vem de um modelo: "keep": "false" e texto verdadeiro em Python, e uma nota
    "8,5" derrubava o ciclo inteiro no float(), perdendo todos os candidatos da janela.
    Nota fica entre 0 e 10; o que nao da para ler vira reprovado.
    """
    verdict["keep"] = _as_bool(verdict.get("keep"))
    score = _as_number(verdict.get("score"))
    verdict["score"] = max(0.0, min(10.0, score)) if score is not None else 0.0
    for key in ("start_s", "end_s"):
        if key in verdict:
            verdict[key] = _as_number(verdict[key])
    verdict["parts"] = normalize_parts(verdict.get("parts"))
    return verdict


PARTS = ("gancho", "momento", "visual", "energia", "ritmo")


def normalize_parts(raw: Any) -> dict[str, float]:
    """Nota de cada parte (0 a 10); o que veio errado do modelo fica de fora."""
    if not isinstance(raw, dict):
        return {}
    out = {}
    for key in PARTS:
        value = _as_number(raw.get(key))
        if value is not None:
            out[key] = round(max(0.0, min(10.0, value)), 1)
    return out


def choose_bounds(
    verdict: dict[str, Any],
    transcript: dict[str, Any] | None,
    peak_rel: float,
    ctx_len: float,
    min_s: float,
    max_s: float,
    fallback_pre: float = 10.0,
    fallback_post: float = 20.0,
    tail_s: float = 0.0,
) -> dict[str, float]:
    """Converte start_s/end_s do modelo em limites reais do corte.

    tail_s deixa um respiro depois da ultima fala: o fim nao corta a reacao na ultima silaba.
    """
    raw_start = verdict.get("start_s")
    raw_end = verdict.get("end_s")
    if raw_start is None or raw_end is None:
        start = max(0.0, peak_rel - fallback_pre)
        end = min(ctx_len, peak_rel + fallback_post)
    else:
        start, end = float(raw_start), float(raw_end)

    start = max(0.0, min(start, ctx_len - 1.0))
    end = max(start + 1.0, min(end, ctx_len))

    segs = (transcript or {}).get("segments") or []
    if segs:
        start = _snap_back(start, [s["start"] for s in segs])
        end = _snap_forward(end, [s["end"] for s in segs])
    end = min(ctx_len, end + max(0.0, tail_s))

    if end - start < min_s:
        # o que falta vai para tras primeiro: clipe curto costuma ser clipe sem o setup
        start = max(0.0, end - min_s)
        if segs:
            start = _snap_back(start, [s["start"] for s in segs])
        end = min(ctx_len, max(end, start + min_s))
    if end - start > max_s:
        end = start + max_s

    return {"start": round(start, 2), "end": round(max(start + 1.0, end), 2)}


def heuristic(signals: dict[str, float], peak_rel: float) -> dict[str, Any]:
    z = max(signals.get("loudness", 0.0), signals.get("chat", 0.0) * 0.8)
    score = max(0.0, min(10.0, 3.0 + z * 1.4))
    return {
        **FALLBACK,
        "score": round(score, 1),
        "keep": score >= 6.0,
        "start_s": max(0.0, peak_rel - 8.0),
        "end_s": peak_rel + 12.0,
        "title": f"Pico @ {int(peak_rel)}s",
        "hook": f"PICO {int(peak_rel)}s",
        "why": "heuristica de audio/chat (sem LLM)",
    }
