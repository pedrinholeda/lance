"""Corte + reframe vertical + legenda queimada (ffmpeg/libass)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .fonts import FONTS_DIR, ascii_path, ass_color
from .util import find_exe, log, run, run_progress

# gancho: em cima (8), no meio (5) ou embaixo (2), no alinhamento do ASS
HOOK_ALIGN = {"top": 8, "middle": 5, "bottom": 2}

ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{font},{sub_size},&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,6,3,2,64,64,{sub_mv},1
Style: Karaoke,{font},{karaoke_size},{karaoke_color},&H0000FFFF,{karaoke_outline},&H64000000,-1,0,0,0,100,100,0,0,{karaoke_border},{karaoke_ow},4,2,48,48,{karaoke_mv},1
Style: Hook,{font},{hook_size},{hook_color},&H0000FFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,7,4,{hook_align},56,56,{hook_mv},1
Style: HookMain,{hook_font},{hook_size},{hook_main_color},&H0000FFFF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,1,3,6,8,60,60,0,1
Style: HookSub,{hook_font},{hook_size},&H00FFFFFF,&H0000FFFF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,1,3,5,8,60,60,0,1
Style: HookDim,Arial,10,&H00000000,&H00000000,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _fontsdir() -> str:
    """As fontes que vem com o lance, para o libass achar pelo nome."""
    if not FONTS_DIR.is_dir():
        return ""
    # sem resolve(): ele devolveria o caminho longo, com acento, de novo
    short = ascii_path(FONTS_DIR).replace("\\", "/").replace(":", r"\:")
    return f":fontsdir='{short}'"


def _ass_time(t: float) -> str:
    t = max(0.0, t)
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _ass_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}").replace("\n", " ")


def _wrap(text: str, max_chars: int, max_lines: int = 2) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for word in words:
        candidate = f"{cur} {word}".strip()
        if len(candidate) <= max_chars or not cur:
            cur = candidate
        else:
            lines.append(cur)
            cur = word
        if len(lines) == max_lines:
            break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    return lines


# gancho "destaque": largura media de cada letra (fracao do tamanho) nas fontes do lance,
# para quebrar em ate 2 linhas que enchem a largura sem passar dela
HOOK_FONT_WIDTH = {"Archivo Black": 0.55, "Anton": 0.30, "Bebas Neue": 0.32, "Bangers": 0.42}
_HOOK_SUB = re.compile(r"^(.*?)\s*(\([^()]*\))\s*$")


# palavras que pedem a seguinte: no fim da linha 1 deixam a frase "pendurada"
# ("PERGUNTEI E O / GTA 6"): artigo, preposicao e contracao
_HANG = {
    "O",
    "A",
    "OS",
    "AS",
    "UM",
    "UMA",
    "DE",
    "DO",
    "DA",
    "DOS",
    "DAS",
    "NO",
    "NA",
    "NOS",
    "NAS",
    "EM",
    "AO",
    "AOS",
    "PRA",
    "PRO",
    "PARA",
    "COM",
    "POR",
    "PELO",
    "PELA",
    "SEU",
    "SUA",
    "MEU",
    "MINHA",
    "THE",
    "OF",
    "TO",
    "EL",
    "LA",
    "LOS",
    "LAS",
    "DEL",
    "AL",
}
# numero ou algarismo romano fica junto da palavra de antes ("GTA 6", "GTA VI")
_GLUED = re.compile(r"^(\d+[%Kk]?|[IVX]{1,4})[!?.,]*$")


def _hook_tokens(text: str) -> list[str]:
    tokens: list[str] = []
    for word in text.split():
        if tokens and _GLUED.match(word):
            tokens[-1] = f"{tokens[-1]} {word}"
        else:
            tokens.append(word)
    return tokens


def balanced_lines(text: str, max_chars: int) -> list[str] | None:
    """A frase em 1 linha, se couber; senao em 2 linhas de largura parecida, sem deixar
    artigo ou preposicao no fim da primeira e sem separar "GTA 6". None se nao couber."""
    text = " ".join(text.split())
    if len(text) <= max_chars:
        return [text]
    tokens = _hook_tokens(text)
    best: tuple[float, list[str]] | None = None
    for i in range(1, len(tokens)):
        top, bottom = " ".join(tokens[:i]), " ".join(tokens[i:])
        if max(len(top), len(bottom)) > max_chars:
            continue
        last = tokens[i - 1].split()[-1].strip("!?.,").upper()
        cost = max(len(top), len(bottom)) + 0.5 * abs(len(top) - len(bottom))
        cost += 8 if last in _HANG else 0
        if best is None or cost < best[0]:
            best = (cost, [top, bottom])
    return best[1] if best else None


def _hangs(lines: list[str]) -> bool:
    return len(lines) > 1 and lines[0].split()[-1].strip("!?.,").upper() in _HANG


def hook_style(cfg: dict[str, Any]) -> str:
    """ "destaque" (2 linhas na emenda, jogo escurecido, sai em fade) ou "classico" (no alto).

    Sem a chave, classico: clipe feito antes desta versao refaz igual ao que saiu.
    """
    return "destaque" if str(cfg.get("hook_style") or "classico") == "destaque" else "classico"


def split_hook(text: str) -> tuple[str, str]:
    """ "ALAN FICOU PRESO (CENA DE FILME)" -> ("ALAN FICOU PRESO", "(CENA DE FILME)")."""
    m = _HOOK_SUB.match(text.strip())
    if not m or not m.group(1).strip():
        return text.strip(), ""
    return m.group(1).strip(), m.group(2).strip()


def _hook_destaque(text: str, clip_len: float, cfg: dict[str, Any]) -> list[str]:
    """Gancho em destaque: frase grande em 2 linhas logo abaixo da webcam, complemento
    menor em branco embaixo, a faixa do jogo escurecida atras e tudo saindo em fade."""
    w, h = int(cfg["width"]), int(cfg["height"])
    font = str(cfg.get("hook_font") or "Archivo Black")
    k = HOOK_FONT_WIDTH.get(font, 0.6)
    main, sub = split_hook(text.upper())
    usable = w - 120
    lines: list[str] = []
    start = int(cfg.get("hook_destaque_size") or 96)
    size = start
    # o maior tamanho em que a frase inteira cabe em ate 2 linhas equilibradas; se ali a
    # linha 1 termina pendurada ("IA ASSALTAR O"), ate 2 tamanhos menores para soltar
    first = 0
    for size in range(start, 40, -4):
        found = balanced_lines(main, max(6, int(usable / (size * k))))
        if not found:
            continue
        if not lines:
            lines, first = found, size
        if not _hangs(found):
            lines, first = found, size
            break
        if first - size >= 8:
            break
    size = first or size
    if not lines:
        lines = _wrap(main, max(6, int(usable / (size * k))), 2)
    end = _ass_time(min(hook_s(cfg), clip_len))
    seam = int(cfg.get("hook_seam_y") or 0)
    # sem webcam em cima (jogo em tela cheia), o gancho fica no alto e escurece tudo
    y = seam + 60 if seam else int(cfg.get("hook_margin_v") or 140)
    dim = min(0.85, max(0.0, float(cfg.get("hook_dim", 0.5))))
    alpha = format(int(round(255 * (1 - dim))), "02X")
    fade = int(float(cfg.get("hook_fade_s", 0.45)) * 1000)
    cx = w // 2
    out = []
    if dim > 0:
        rect = f"m 0 {seam} l {w} {seam} l {w} {h} l 0 {h}"
        out.append(
            f"Dialogue: 0,{_ass_time(0.0)},{end},HookDim,,0,0,0,,"
            f"{{\\pos(0,0)\\1a&H{alpha}&\\fad(0,{fade})\\p1}}{rect}"
        )
    body = "\\N".join(_ass_escape(line) for line in lines)
    out.append(
        f"Dialogue: 1,{_ass_time(0.0)},{end},HookMain,,0,0,0,,"
        f"{{\\an8\\pos({cx},{y})\\fs{size}\\fad(0,{fade})}}{body}"
    )
    if sub:
        sub_y = y + len(lines) * int(size * 1.12) + 6
        out.append(
            f"Dialogue: 1,{_ass_time(0.0)},{end},HookSub,,0,0,0,,"
            f"{{\\an8\\pos({cx},{sub_y})\\fs{int(size * 0.58)}\\fad(0,{fade})}}{_ass_escape(sub)}"
        )
    return out


def hook_s(cfg: dict[str, Any]) -> float:
    """Quanto tempo o gancho fica na tela (render.hook_s, padrao 3s; antes fixo em 6s)."""
    try:
        return min(15.0, max(1.0, float(cfg.get("hook_s", 3.0))))
    except (TypeError, ValueError):
        return 3.0


def build_ass(
    transcript: dict[str, Any] | None,
    hook: str,
    clip_len: float,
    cfg: dict[str, Any],
    captions_until: float | None = None,
) -> str:
    """Legenda do clipe (.ass). captions_until > 0 corta a fala ali: o cartao final entra
    e a ultima palavra nao fica por cima da chamada."""
    w, h = int(cfg["width"]), int(cfg["height"])
    speech_len = min(clip_len, captions_until) if captions_until else clip_len
    sub_size = int(cfg.get("sub_size") or 76)
    # ~0.55 * fontsize px por caractere
    max_chars = max(12, int((w - 128) / (sub_size * 0.55)))

    out = [
        ASS_HEADER.format(
            w=w,
            h=h,
            font=cfg.get("font") or "Arial Black",
            sub_size=sub_size,
            karaoke_size=int(cfg.get("karaoke_size") or 96),
            karaoke_mv=int(cfg.get("karaoke_margin_v") or 300),
            karaoke_color=ass_color(cfg.get("karaoke_color"), "&H00FFFFFF"),
            # "caixa": tarja escura atras do texto (BorderStyle 3); "contorno": borda preta
            karaoke_border=3 if cfg.get("karaoke_style") == "caixa" else 1,
            karaoke_outline="&H99000000" if cfg.get("karaoke_style") == "caixa" else "&H00000000",
            karaoke_ow=14 if cfg.get("karaoke_style") == "caixa" else 7,
            hook_size=int(cfg.get("hook_size") or 92),
            hook_font=cfg.get("hook_font") or "Archivo Black",
            # amarelo dourado do destaque (o classico segue em render.hook_color)
            hook_main_color=ass_color(cfg.get("hook_destaque_color"), "&H0024C8FF"),
            hook_color=ass_color(cfg.get("hook_color"), "&H0000FFFF"),
            hook_align=HOOK_ALIGN.get(str(cfg.get("hook_position") or "top"), 8),
            hook_mv=int(cfg.get("hook_margin_v") or 140),
            sub_mv=int(cfg.get("sub_margin_v") or 300),
        )
    ]

    captions_from = 0.0
    if hook and cfg.get("hook_caption", True) and hook_style(cfg) == "destaque":
        out.extend(_hook_destaque(hook, clip_len, cfg))
        # a fala entra quando o gancho sai: os dois ficariam um em cima do outro na emenda
        if cfg.get("hook_hides_captions", True):
            captions_from = min(hook_s(cfg), clip_len)
    elif hook and cfg.get("hook_caption", True):
        text = hook.upper().strip()
        margin = 56
        usable = w - 2 * margin
        hook_size = int(cfg.get("hook_size") or 92)
        chosen = lines = None

        # 1) tenta 1 linha sem encolher demais (mantem impacto)
        for size in range(hook_size, int(hook_size * 0.8), -4):
            max_chars = max(8, int(usable / (size * 0.56)))
            candidate = _wrap(text, max_chars, 1)
            if " ".join(candidate) == text:
                chosen, lines = size, candidate
                break

        # 2) senao, 2 linhas no maior tamanho que couber inteiro
        if lines is None:
            for size in range(hook_size, 38, -4):
                max_chars = max(8, int(usable / (size * 0.56)))
                candidate = _wrap(text, max_chars, 2)
                if sum(len(line) for line in candidate) >= len(text) - 1:
                    chosen, lines = size, candidate
                    break

        if lines:
            body = "\\N".join(_ass_escape(line) for line in lines)
            out.append(
                # desde o primeiro frame: e ele que aparece parado no feed antes do play
                f"Dialogue: 0,{_ass_time(0.0)},{_ass_time(min(hook_s(cfg), clip_len))},Hook,,0,0,0,,{{\\fs{chosen}}}{body}"
            )

    if transcript:
        drop_events = bool(cfg.get("caption_drop_events", True))
        words = _flatten_words(transcript, drop_events)
        # palavrao vira p***: so na legenda, o audio fica como foi falado
        censor_on = bool(cfg.get("caption_censor", True))
        if censor_on:
            from .censor import censor

            words = [wd if wd.get("comic") else {**wd, "word": censor(wd["word"])} for wd in words]
        words = [wd for wd in words if wd["start"] >= captions_from]
        if words:
            out.extend(_word_events(words, speech_len, cfg, w))
        else:
            for seg in transcript["segments"]:
                text = (seg["text"] or "").strip()
                if drop_events:
                    text = strip_sound_tags(text)
                if censor_on:
                    text = censor(text)
                if not text or seg["end"] <= max(0.05, captions_from) or seg["start"] >= speech_len:
                    continue
                lines = _wrap(text, max_chars)
                if not lines:
                    continue
                body = "\\N".join(_ass_escape(line) for line in lines)
                start = max(captions_from, seg["start"])
                end = min(speech_len, seg["end"])
                if end - start < 0.25:
                    end = min(speech_len, start + 0.25)
                out.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Sub,,0,0,0,,{body}")
    return "\n".join(out) + "\n"


_SOUND_TAG = re.compile(r"[\(\[][^\)\]]*[\)\]]")


def strip_sound_tags(text: str) -> str:
    """Tira anotacao de som do ASR: "[risos]", "(musica)", "(risos altos)"."""
    return re.sub(r"\s{2,}", " ", _SOUND_TAG.sub("", text)).strip()


def _drop_sound_words(words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Mesma coisa palavra a palavra: a anotacao pode vir partida ("(risos", "altos)")."""
    out: list[dict[str, Any]] = []
    depth = 0
    for w in words:
        kept = []
        for ch in w["word"]:
            if ch in "([":
                depth += 1
            elif ch in ")]":
                depth = max(0, depth - 1)
            elif depth == 0:
                kept.append(ch)
        text = "".join(kept).strip()
        if text:
            out.append({**w, "word": text})
    return out


def _flatten_words(transcript: dict[str, Any], drop_events: bool = True) -> list[dict[str, Any]]:
    words: list[dict[str, Any]] = []
    for seg in transcript.get("segments") or []:
        for w in seg.get("words") or []:
            text = (w.get("word") or "").strip()
            if not text:
                continue
            start = float(w.get("start") or 0.0)
            end = float(w.get("end") or 0.0)
            # palavra parada em 0s e de antes do corte (fala que nao entrou no clipe)
            if end <= 0.05:
                continue
            item = {"word": text, "start": start, "end": end}
            if w.get("comic"):
                item["comic"] = True
            words.append(item)
    words.sort(key=lambda x: x["start"])
    return _drop_sound_words(words) if drop_events else words


def _word_cards(
    words: list[dict[str, Any]], max_words: int, max_chars: int
) -> list[list[dict[str, Any]]]:
    cards: list[list[dict[str, Any]]] = []
    cur: list[dict[str, Any]] = []
    for word in words:
        if word.get("comic"):
            # a frase comica (arabe, ???) aparece sozinha, inteira
            if cur:
                cards.append(cur)
            cards.append([word])
            cur = []
            continue
        candidate = cur + [word]
        joined = " ".join(x["word"] for x in candidate)
        if cur and (len(candidate) > max_words or len(joined) > max_chars):
            cards.append(cur)
            cur = [word]
        else:
            cur = candidate
    if cur:
        cards.append(cur)
    return cards


def _word_events(
    words: list[dict[str, Any]], clip_len: float, cfg: dict[str, Any], width: int
) -> list[str]:
    """Legenda estilo clipe viral: 2-3 palavras na tela, palavra atual em destaque."""
    size = int(cfg.get("karaoke_size") or 96)
    max_words = int(cfg.get("karaoke_words") or 3)
    usable = width - 128
    max_chars = max(10, int(usable / (size * 0.58)))
    accent = ass_color(cfg.get("karaoke_accent"), "&H0000FFFF")  # amarelo (AABBGGRR)
    base = ass_color(cfg.get("karaoke_color"), "&H00FFFFFF")

    words = [w for w in words if w["start"] < clip_len]
    if not words:
        return []

    cards = _word_cards(words, max_words, max_chars)
    events: list[str] = []
    for ci, card in enumerate(cards):
        card_end = card[-1]["end"] or card[-1]["start"] + 0.4
        # o cartao seguinte pode comecar antes do fim deste: dois na tela ao mesmo tempo
        next_start = cards[ci + 1][0]["start"] if ci + 1 < len(cards) else clip_len
        # cada palavra vira um evento: o resto do cartao fica visivel, a atual acende
        for wi, word in enumerate(card):
            start = max(0.0, word["start"])
            if wi + 1 < len(card):
                end = max(start + 0.1, card[wi + 1]["start"])
            else:
                end = max(start + 0.15, min(card_end, clip_len))
            end = min(end, clip_len, next_start)
            if end <= start:
                continue
            parts = []
            for xi, other in enumerate(card):
                txt = _ass_escape(other["word"])
                if other.get("comic"):
                    # fonte com letras arabes (as de legenda nao tem); volta a do estilo depois
                    txt = f"{{\\fnArial}}{txt}{{\\fn}}"
                parts.append(f"{{\\c{accent}&}}{txt}{{\\c{base}&}}" if xi == wi else txt)
            body = " ".join(parts)
            events.append(
                f"Dialogue: 1,{_ass_time(start)},{_ass_time(end)},Karaoke,,0,0,0,,{{\\fs{size}}}{body}"
            )
    return events


def _escape_filter_path(path: Path) -> str:
    return str(path.resolve()).replace("\\", "/").replace(":", "\\:")


def _fps_prefix(cfg: dict[str, Any]) -> str:
    """Descarta frames antes de filtrar: live de 60fps entregava 60 e saia a 30."""
    fps = int(cfg.get("fps") or 30)
    return f"fps={fps}," if fps > 0 else ""


def _game_chain(cfg: dict[str, Any], src: str = "0:v") -> str:
    w, h = int(cfg["width"]), int(cfg["height"])
    mode = cfg.get("mode", "pad_blur")
    pre = _fps_prefix(cfg) if src == "0:v" else ""
    if mode == "crop":
        focus = min(0.95, max(0.05, float(cfg.get("focus_x", 0.5))))
        return f"[{src}]{pre}scale=-2:{h},crop={w}:{h}:(iw-{w})*{focus}:0,setsar=1[v0]"
    if mode != "pad_blur":
        raise ValueError(f"render.mode invalido: {mode}")
    sigma = int(cfg.get("blur_sigma") or 22)
    return (
        f"[{src}]{pre}split=2[a][b];"
        f"[a]scale={w}:{h}:force_original_aspect_ratio=increase,"
        f"crop={w}:{h},gblur=sigma={sigma},eq=brightness=-0.10[bg];"
        f"[b]scale={w}:{h}:force_original_aspect_ratio=decrease[fg];"
        f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1[v0]"
    )


def _face_box(face: dict[str, Any]) -> tuple[int, int, int]:
    """Retangulo quadrado da facecam, seguro dentro do frame da fonte."""
    x = max(0, int(face["x"]))
    y = max(0, int(face["y"]))
    side = max(16, int(min(face["w"], face["h"])))
    sw = int(face.get("source_w") or 0)
    sh = int(face.get("source_h") or 0)
    if sw:
        side = min(side, sw - x)
    if sh:
        side = min(side, sh - y)
    side = max(16, side - (side % 2))
    return x, y, side


def _face_crop(face: dict[str, Any]) -> str:
    x, y, side = _face_box(face)
    return f"crop={side}:{side}:{x}:{y}"


def _face_chain(cfg: dict[str, Any], face: dict[str, Any]) -> str:
    """Zoom total na facecam: ela preenche o centro, fundo desfocado da propria facecam."""
    w, h = int(cfg["width"]), int(cfg["height"])
    sigma = int(cfg.get("blur_sigma") or 22)
    crop = _face_crop(face)
    return (
        f"[0:v]{_fps_prefix(cfg)}{crop},split=2[fa][fb];"
        f"[fa]scale={w}:{h}:force_original_aspect_ratio=increase,"
        f"crop={w}:{h},gblur=sigma={sigma},eq=brightness=-0.15[fbg];"
        f"[fb]scale={w}:{w}:flags=lanczos[ffg];"
        f"[fbg][ffg]overlay=(W-w)/2:(H-h)/2,setsar=1[v0]"
    )


def _pip_chain(cfg: dict[str, Any], face: dict[str, Any]) -> str:
    """Gameplay em tela cheia + facecam ampliada num canto.

    A facecam original do gameplay e desfocada para nao aparecer duplicada.
    """
    w, _h = int(cfg["width"]), int(cfg["height"])
    pip = max(160, int(w * float(cfg.get("pip_scale", 0.37))))
    border = int(cfg.get("pip_border", 8))
    anchor = str(cfg.get("pip_position", "tr"))
    margin = int(cfg.get("pip_margin", 44))
    top = int(cfg.get("pip_offset_y", 400))
    blur = int(cfg.get("face_patch_blur", 18))

    if anchor in ("tr", "br"):
        px = f"W-{pip + 2 * border}-{margin}"
    else:
        px = str(margin)
    py = f"H-{pip + 2 * border}-{margin}" if anchor in ("br", "bl") else str(top)

    fx, fy, fside = _face_box(face)
    return (
        f"[0:v]{_fps_prefix(cfg)}crop={fside}:{fside}:{fx}:{fy},gblur=sigma={blur}[bp];"
        f"[0:v][bp]overlay={fx}:{fy}[gb];"
        f"{_game_chain(cfg, 'gb').replace('[v0]', '[g]')};"
        f"[0:v]{_fps_prefix(cfg)}{_face_crop(face)},scale={pip}:{pip}:flags=lanczos,"
        f"pad={pip + 2 * border}:{pip + 2 * border}:{border}:{border}:color=white@1[fc];"
        f"[g][fc]overlay={px}:{py},setsar=1[v0]"
    )


def stack_geometry(cfg: dict[str, Any]) -> tuple[int, int, int]:
    """(altura da webcam, faixa entre as duas, altura do jogo), somando a altura do video."""
    h = int(cfg["height"])
    split = min(0.6, max(0.25, float(cfg.get("stack_split", 0.4))))
    top = int(h * split)
    top -= top % 2
    border = max(0, int(cfg.get("stack_border", 6)))
    border -= border % 2
    return top, border, h - top - border


def _stack_chain(cfg: dict[str, Any], face: dict[str, Any]) -> str:
    """Empilhado: webcam em cima, jogo embaixo, cada um preenchendo a sua faixa.

    O formato mais comum de corte de jogo: a reacao fica grande e o jogo nao encolhe
    para o meio da tela entre barras desfocadas. A webcam original dentro do jogo e
    desfocada, como no pip, para nao aparecer duas vezes.
    """
    w = int(cfg["width"])
    top, border, bottom = stack_geometry(cfg)
    blur = int(cfg.get("face_patch_blur", 18))
    focus = min(0.95, max(0.05, float(cfg.get("focus_x", 0.5))))
    bx, by, bw, bh = cam_box(face)
    # a caixa inteira da cam preenche a faixa de cima cortando so o que sobra; o que
    # sobra sai do lado oposto ao rosto (streamer sentado de lado nao perde a cara)
    fcx, fcy = face_anchor(face)
    cam = (
        f"[sa]crop={bw}:{bh}:{bx}:{by},"
        f"scale={w}:{top}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={w}:{top}:'min(max(iw*{fcx}-ow/2,0),iw-ow)':'min(max(ih*{fcy}-oh*0.45,0),ih-oh)'"
    )
    if border:
        cam += f",pad={w}:{top + border}:0:0:color=white@1"
    return (
        f"[0:v]{_fps_prefix(cfg)}split=3[sa][g1][g2];"
        f"{cam}[cam];"
        f"[g1]crop={bw}:{bh}:{bx}:{by},gblur=sigma={blur}[bp];"
        f"[g2][bp]overlay={bx}:{by},scale=-2:{bottom},"
        f"crop={w}:{bottom}:(iw-{w})*{focus}:0[game];"
        f"[cam][game]vstack=inputs=2,setsar=1[v0]"
    )


def face_anchor(face: dict[str, Any]) -> tuple[float, float]:
    """Onde o rosto fica dentro da caixa da cam (0 a 1); sem a medida, o meio."""
    box = face.get("box") or {}
    cx = float(box.get("face_cx", 0.5))
    cy = float(box.get("face_cy", 0.45))
    return round(min(1.0, max(0.0, cx)), 3), round(min(1.0, max(0.0, cy)), 3)


def cam_box(face: dict[str, Any]) -> tuple[int, int, int, int]:
    """(x, y, largura, altura) da webcam inteira, par e dentro do frame.

    Usa a caixa da cam quando a deteccao trouxe (Jev); senao o quadrado do rosto.
    """
    box = face.get("box") or {}
    if not box or box.get("w", 0) < 16 or box.get("h", 0) < 16:
        x, y, side = _face_box(face)
        return x, y, side, side
    sw = int(face.get("source_w") or 0)
    sh = int(face.get("source_h") or 0)
    x, y = max(0, int(box["x"])), max(0, int(box["y"]))
    bw, bh = int(box["w"]), int(box["h"])
    if sw:
        bw = min(bw, sw - x)
    if sh:
        bh = min(bh, sh - y)
    bw, bh = max(16, bw - bw % 2), max(16, bh - bh % 2)
    return x, y, bw, bh


def resolve_layout(chosen: str, face: dict[str, Any] | None, cfg: dict[str, Any]) -> str:
    """Layout final do clipe.

    O modelo escolhe pip (jogo e reacao importam), face ou game. Como mostrar "jogo e
    reacao" e escolha do template: render.cam_layout = stack (empilhado) ou pip. Sem
    facecam confirmada, sempre game.
    """
    if not face:
        return "game"
    if chosen == "pip" and str(cfg.get("cam_layout", "stack")) == "stack":
        return "stack"
    return chosen if chosen in ("pip", "face", "stack") else "game"


def _brand_placement(
    cfg: dict[str, Any],
    layout: str,
    face: dict[str, Any] | None,
    hook: str,
    clip_len: float,
    branding: dict[str, Any] | None = None,
) -> tuple[str, float]:
    """Onde vai o @ e a chamada, e a partir de quando.

    branding.cta_position escolhe: top, middle, bottom ou auto. No auto, no empilhado o
    rodape e a faixa do jogo, e la a chamada caia em cima da legenda do proprio jogo: ela
    sobe para o alto da webcam. Na mesma faixa do gancho (render.hook_position, em cima
    por padrao), entra quando o gancho sai.
    """
    hook_on = bool(hook and cfg.get("hook_caption", True))
    after_hook = round(min(hook_s(cfg), clip_len) + 0.2, 2) if hook_on else 0.0
    # a chamada espera o gancho sair quando os dois ficam na mesma faixa da tela
    hook_zone = str(cfg.get("hook_position") or "top")
    # o destaque fica na faixa do jogo: a chamada no alto da webcam nao precisa esperar
    if hook_style(cfg) == "destaque":
        hook_zone = "middle" if layout == "stack" and face else "top"
    chosen = str((branding or {}).get("cta_position") or "auto")
    if chosen not in ("top", "middle", "bottom"):
        use_top = layout == "stack" and face and cfg.get("stack_brand_top", True)
        chosen = "top" if use_top else "bottom"
    return chosen, after_hook if chosen == hook_zone else 0.0


def _caption_at_seam(cfg: dict[str, Any]) -> dict[str, Any]:
    """No empilhado, a legenda fica centrada na divisao entre webcam e jogo (ASS mede a
    margem a partir de baixo). O gancho destaque comeca logo abaixo dela (hook_seam_y)."""
    top, border, _bottom = stack_geometry(cfg)
    cfg = {**cfg, "hook_seam_y": top + border}
    if not cfg.get("stack_caption_at_seam", True):
        return cfg
    h = int(cfg["height"])
    seam = top + border / 2
    out = dict(cfg)
    for size_key, margin_key in (
        ("karaoke_size", "karaoke_margin_v"),
        ("sub_size", "sub_margin_v"),
    ):
        size = float(cfg.get(size_key) or 80)
        out[margin_key] = max(20, int(h - seam - size * 0.55))
    return out


def _video_chain(
    cfg: dict[str, Any], layout: str = "game", face: dict[str, Any] | None = None
) -> str:
    if face and layout == "face":
        return _face_chain(cfg, face)
    if face and layout == "pip":
        return _pip_chain(cfg, face)
    if face and layout == "stack":
        return _stack_chain(cfg, face)
    return _game_chain(cfg)


def _prefix_labels(chain: str, prefix: str) -> str:
    """Renomeia os rotulos internos de uma cadeia ([a] -> [fa]); a entrada [0:v] fica."""
    import re as _re

    return _re.sub(r"\[([A-Za-z_]\w*)\]", lambda m: f"[{prefix}{m.group(1)}]", chain)


def _switch_chain(
    base: str, cfg: dict[str, Any], face: dict[str, Any] | None, switches: list[Any]
) -> str:
    """Cadeia normal + webcam e jogo em tela cheia, trocando so nos trechos escolhidos.

    Cada variante e montada inteira e entra por cima da normal com enable no tempo do
    trecho (overlay de um quadro do mesmo tamanho): sem emendar video, sem mexer no audio.
    """
    kinds = {str(k) for _a, _b, k in switches}
    if not switches or not face:
        return base
    out = _prefix_labels(base.replace("[v0]", "[vbase]"), "b_").replace("[b_vbase]", "[vbase]")
    current = "vbase"
    for kind in ("face", "zoom"):
        if kind not in kinds:
            continue
        spans = [(float(a), float(b)) for a, b, k in switches if k == kind]
        if kind == "face":
            chain = _face_chain(cfg, face)
        else:
            chain = _game_chain({**cfg, "mode": "crop", "focus_x": 0.5})
        chain = _prefix_labels(chain, f"{kind}_")
        cond = "+".join(f"between(t,{a:.2f},{b:.2f})" for a, b in spans)
        nxt = f"sw_{kind}"
        out += f";{chain};[{current}][{kind}_v0]overlay=0:0:enable='{cond}'[{nxt}]"
        current = nxt
    return out + f";[{current}]null[v0]"


def switches_on_pieces(
    switches: list[Any], pieces: list[tuple[float, float | None]], clip_len: float
) -> list[tuple[float, float, str]]:
    """Trocas de camera no tempo do video emendado (teaser + trechos sem silencio).

    Cada troca vale onde cruza um trecho, deslocada para onde o trecho cai no video final;
    o teaser repete o climax, entao a troca que cai nele aparece de novo ali.
    """
    out: list[tuple[float, float, str]] = []
    offset = 0.0
    for a, b in pieces:
        end = clip_len if b is None else float(b)
        for s, e, kind in switches:
            lo, hi = max(float(s), a), min(float(e), end)
            if hi - lo >= 0.3:
                out.append((round(offset + lo - a, 3), round(offset + hi - a, 3), str(kind)))
        offset += end - a
    return out


def end_card_start(branding: dict[str, Any] | None, clip_len: float) -> float:
    """Segundo em que o cartao final entra; 0 = sem cartao.

    So com chamada, e so em clipe que sobra pelo menos 3s antes do cartao.
    """
    if not branding or not branding.get("end_card", True):
        return 0.0
    from lance.branding import end_text

    if not end_text(branding):
        return 0.0
    length = float(branding.get("end_card_s", 1.8))
    if length <= 0 or clip_len - length < 3.0:
        return 0.0
    return round(clip_len - length, 2)


def _progress_bar(
    cfg: dict[str, Any],
    branding: dict[str, Any] | None,
    clip_len: float,
    vin: str,
    vout: str,
) -> str:
    """Barra fina que enche ao longo do clipe: quem esta assistindo ve quanto falta.

    Uma faixa da cor de destaque entra pela esquerda (overlay avalia o tempo a cada
    frame; drawbox nao). render.progress_bar desliga; progress_bar_h e a altura.
    """
    if not cfg.get("progress_bar", True) or clip_len <= 0:
        return f"[{vin}]null[{vout}]"
    w = int(cfg["width"])
    h = max(2, int(cfg.get("progress_bar_h", 12)))
    color = str((branding or {}).get("accent") or "0xFFD400")
    fps = int(cfg.get("fps", 30))
    return (
        f"color=c={color}:s={w}x{h}:r={fps}[pbar];"
        f"[{vin}][pbar]overlay=x='-w+W*t/{clip_len:.3f}':y=H-h:shortest=1[{vout}]"
    )


def _video_fade(cfg: dict[str, Any], clip_len: float, vin: str, vout: str) -> str:
    """Escurece os ultimos instantes: o fim deixa de ser um corte seco."""
    d = min(float(cfg.get("fade_out_s", 0.35)), clip_len / 4)
    if d <= 0:
        return f"[{vin}]null[{vout}]"
    return f"[{vin}]fade=t=out:st={clip_len - d:.3f}:d={d:.3f}[{vout}]"


def measure_loudness(
    source: Path, start_s: float, length_s: float, target: float
) -> dict[str, float] | None:
    """Primeira passada do loudnorm: mede o volume do trecho (so audio, poucos segundos)."""
    import json
    import subprocess

    try:
        proc = subprocess.run(
            [
                find_exe("ffmpeg"),
                "-hide_banner",
                "-nostats",
                "-ss",
                f"{start_s:.3f}",
                "-t",
                f"{length_s:.3f}",
                "-i",
                str(source),
                "-vn",
                "-af",
                f"loudnorm=I={target:g}:TP=-1.5:LRA=11:print_format=json",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
        raw = proc.stderr[proc.stderr.rindex("{") : proc.stderr.rindex("}") + 1]
        data = json.loads(raw)
        out = {k: float(data[k]) for k in ("input_i", "input_tp", "input_lra", "input_thresh")}
        out["offset"] = float(data["target_offset"])
        # trecho mudo: nao ha o que normalizar
        return out if out["input_i"] > -70 else None
    except Exception:
        return None


def _audio_fade(
    cfg: dict[str, Any],
    clip_len: float,
    measured: dict[str, float] | None = None,
    transcript: dict[str, Any] | None = None,
) -> str:
    """Volume no padrao das plataformas, entrada curta (sem estalo) e saida suave.

    render.loudness_lufs (-14, o que Shorts, TikTok e Reels usam): clipe baixo demais
    some no feed e alto demais a plataforma abaixa e distorce. None desliga. Com a
    medida da primeira passada, a correcao e exata (linear); sem ela, uma passada so,
    que chega perto.
    """
    d = min(float(cfg.get("audio_fade_out_s", 0.6)), clip_len / 4)
    parts = ["afade=t=in:d=0.1"]
    # palavrao no audio: bipe ou silencio no tempo exato da palavra (pipeline/censor.py)
    from .censor import audio_filter as censor_audio
    from .censor import bad_spans

    mode = str(cfg.get("audio_censor") or "off")
    bleep = censor_audio(bad_spans(transcript), mode)
    if bleep:
        parts.insert(0, bleep)
    target = cfg.get("loudness_lufs", -14)
    if target is not None:
        norm = f"loudnorm=I={float(target):g}:TP=-1.5:LRA=11"
        if measured:
            norm += (
                f":measured_I={measured['input_i']:g}:measured_TP={measured['input_tp']:g}"
                f":measured_LRA={measured['input_lra']:g}"
                f":measured_thresh={measured['input_thresh']:g}"
                f":offset={measured['offset']:g}:linear=true"
            )
        # loudnorm reamostra por dentro; volta para 48 kHz antes do aac
        parts.append(norm + ",aresample=48000")
    if d > 0:
        parts.append(f"afade=t=out:st={clip_len - d:.3f}:d={d:.3f}")
    return ",".join(parts)


def teaser_window(
    cfg: dict[str, Any], clip_len: float, teaser_at: float | None
) -> tuple[float, float] | None:
    """Trecho do climax que abre o clipe (s, dentro do clipe), ou None.

    render.teaser liga; teaser_s e a duracao (2.5s). Comeca um pouco antes do pico para
    pegar o gatilho. Clipe curto (menos de 12s) nao ganha teaser: viraria repeticao.
    """
    if not cfg.get("teaser", False) or teaser_at is None or clip_len < 12:
        return None
    length = min(4.0, max(1.0, float(cfg.get("teaser_s", 2.5))))
    start = min(max(0.0, teaser_at - 0.8), clip_len - length)
    return round(start, 3), round(start + length, 3)


def _trim(kind: str, a: float, b: float | None) -> str:
    end = f":end={b:.3f}" if b is not None else ""
    pts = "setpts" if kind == "v" else "asetpts"
    name = "trim" if kind == "v" else "atrim"
    return f"{name}=start={a:.3f}{end},{pts}=PTS-STARTPTS"


def _with_segments(filt: str, pieces: list[tuple[float, float | None]]) -> str:
    """Troca a entrada [0:v] da cadeia pelos trechos emendados em ordem.

    Serve ao teaser (climax + clipe) e ao corte de silencio (so o que fica). A cadeia usa
    [0:v] mais de uma vez (o pip, por exemplo); saida de filtro so pode ser usada uma vez,
    entao o video emendado e dividido em quantas copias precisar.
    """
    uses = filt.count("[0:v]")
    n = len(pieces)
    pre = f"[0:v]split={n}" + "".join(f"[tv{i}]" for i in range(n)) + ";"
    for i, (a, b) in enumerate(pieces):
        pre += f"[tv{i}]{_trim('v', a, b)}[tvp{i}];"
    pre += "".join(f"[tvp{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[tvcat];"
    labels = [f"[tvs{i}]" for i in range(uses)]
    pre += f"[tvcat]split={uses}{''.join(labels)};" if uses > 1 else "[tvcat]null[tvs0];"
    for label in labels:
        filt = filt.replace("[0:v]", label, 1)
    return pre + filt


def _audio_segments(pieces: list[tuple[float, float | None]], audio_filter: str) -> str:
    """O audio passa pelos mesmos trechos do video, dentro do filtergraph."""
    n = len(pieces)
    out = f"[0:a]asplit={n}" + "".join(f"[ta{i}]" for i in range(n)) + ";"
    for i, (a, b) in enumerate(pieces):
        out += f"[ta{i}]{_trim('a', a, b)}[tap{i}];"
    out += "".join(f"[tap{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1[tacat];"
    return out + f"[tacat]{audio_filter}[aout]"


def _has_audio(source: Path) -> bool:
    import subprocess

    try:
        out = subprocess.run(
            [
                find_exe("ffprobe"),
                "-v",
                "error",
                "-select_streams",
                "a",
                "-show_entries",
                "stream=index",
                "-of",
                "csv=p=0",
                str(source),
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        return bool(out.stdout.strip())
    except Exception:
        return False


def render_clip(
    source: Path,
    start_s: float,
    end_s: float,
    out_path: Path,
    cfg: dict[str, Any],
    transcript: dict[str, Any] | None,
    hook: str,
    branding: dict[str, Any] | None = None,
    layout: str = "game",
    face: dict[str, Any] | None = None,
    focus_x: float | None = None,
    teaser_at: float | None = None,
    switches: list[Any] | None = None,
) -> Path:
    clip_len = max(1.0, end_s - start_s)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if focus_x is not None:
        cfg = {**cfg, "focus_x": focus_x}
    filt = _video_chain(cfg, layout, face)
    # trechos do video final: [teaser] + o que fica do clipe (sem as pausas de silencio).
    # Tudo o que depende do tempo (legenda, cartao, barra, fade) usa o total emendado.
    segments: list[tuple[float, float]] = [(0.0, clip_len)]
    if cfg.get("cut_silence", False) and transcript:
        from .silence import keep_segments, rms_series

        segments = keep_segments(
            transcript,
            rms_series(source, start_s, clip_len),
            clip_len,
            min_gap=float(cfg.get("silence_min_gap", 0.8)),
        )
    teaser = teaser_window(cfg, clip_len, teaser_at)
    pieces: list[tuple[float, float | None]] = ([teaser] if teaser else []) + list(segments)
    if len(pieces) > 1 and not _has_audio(source):
        teaser, segments, pieces = None, [(0.0, clip_len)], [(0.0, clip_len)]
    lead = (teaser[1] - teaser[0]) if teaser else 0.0
    body = sum(e - s for s, e in segments)
    total = lead + body
    spliced = len(pieces) > 1
    # troca de camera no meio do clipe (pipeline/camswitch.py); emendado (teaser ou corte
    # de silencio), os tempos das trocas vao para o tempo do video final
    if switches and layout in ("stack", "pip"):
        timed = switches_on_pieces(switches, pieces, clip_len) if spliced else switches
        filt = _switch_chain(filt, cfg, face, timed)
    if spliced:
        from .silence import remap_transcript

        filt = _with_segments(filt, pieces)
        transcript = remap_transcript(transcript, segments, lead)
    if layout == "stack" and face:
        cfg = _caption_at_seam(cfg)
    if cfg.get("burn_subs", True):
        ass_path = out_path.with_suffix(".ass")
        # a fala some quando o cartao final entra: a ultima palavra nao cobre a chamada
        until = end_card_start(branding, total) or None
        ass_path.write_text(
            build_ass(transcript, hook, total, cfg, captions_until=until), encoding="utf-8"
        )
        filt += f";[v0]ass=filename='{_escape_filter_path(ass_path)}'{_fontsdir()}[v1]"
    else:
        filt += ";[v0]null[v1]"

    from lance.branding import build as build_branding

    branding = {**(branding or {}), "font_family": cfg.get("font")} if branding else branding
    placement, show_after = _brand_placement(cfg, layout, face, hook, total, branding)
    extra_inputs, brand_filter = build_branding(
        "v1",
        "vb",
        1,
        branding,
        placement=placement,
        show_after=show_after,
        end_card_at=end_card_start(branding, total),
    )
    filt += ";" + brand_filter + ";" + _progress_bar(cfg, branding, total, "vb", "vp")
    filt += ";" + _video_fade(cfg, total, "vp", "vout")

    target = cfg.get("loudness_lufs", -14)
    measured = (
        measure_loudness(source, start_s, clip_len, float(target)) if target is not None else None
    )
    audio_filter = _audio_fade(cfg, total, measured, transcript)
    if spliced:
        filt += ";" + _audio_segments(pieces, audio_filter)
        audio_args = ["-map", "[aout]"]
    else:
        audio_args = ["-map", "0:a:0?", "-af", audio_filter]
    teaser_note = f" + teaser {lead:.1f}s" if teaser else ""
    if clip_len - body > 0.05:
        teaser_note += f", -{clip_len - body:.1f}s de silencio"
    log(f"[render] {out_path.name}  {start_s:.1f}s -> {end_s:.1f}s ({clip_len:.0f}s{teaser_note})")
    from .progress import report

    run_progress(
        [
            find_exe("ffmpeg"),
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{start_s:.3f}",
            "-t",
            f"{clip_len:.3f}",
            "-i",
            str(source),
            *[arg for pair in extra_inputs for arg in pair],
            "-filter_complex",
            filt,
            "-map",
            "[vout]",
            *audio_args,
            "-c:v",
            "libx264",
            "-preset",
            str(cfg.get("preset", "veryfast")),
            "-crf",
            str(cfg.get("crf", 20)),
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(cfg.get("fps", 30)),
            "-c:a",
            "aac",
            "-b:a",
            str(cfg.get("audio_bitrate", "192k")),
            "-movflags",
            "+faststart",
            str(out_path),
        ],
        total,
        report,
    )
    return out_path


def render_still(
    source: Path,
    at_s: float,
    out_path: Path,
    cfg: dict[str, Any],
    transcript: dict[str, Any] | None,
    hook: str,
    branding: dict[str, Any] | None = None,
    layout: str = "game",
    face: dict[str, Any] | None = None,
    focus_x: float | None = None,
) -> Path:
    """Mesmo visual do clipe, mas um unico frame (preview do builder)."""
    if focus_x is not None:
        cfg = {**cfg, "focus_x": focus_x}
    filt = _video_chain(cfg, layout, face)
    if layout == "stack" and face:
        cfg = _caption_at_seam(cfg)
    if cfg.get("burn_subs", True):
        ass_path = out_path.with_suffix(".ass")
        ass_path.write_text(build_ass(transcript, hook, 10.0, cfg), encoding="utf-8")
        filt += f";[v0]ass=filename='{_escape_filter_path(ass_path)}'{_fontsdir()}[v1]"
    else:
        filt += ";[v0]null[v1]"
    from lance.branding import build as build_branding

    # previa de um quadro: mostra a marca onde ela vai ficar, sem esperar o gancho sair
    branding = {**(branding or {}), "font_family": cfg.get("font")} if branding else branding
    placement, _ = _brand_placement(cfg, layout, face, hook, 0.0, branding)
    extra_inputs, brand_filter = build_branding("v1", "vout", 1, branding, placement=placement)
    filt += ";" + brand_filter
    out_path.parent.mkdir(parents=True, exist_ok=True)
    run(
        [
            find_exe("ffmpeg"),
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(source),
            *[arg for pair in extra_inputs for arg in pair],
            "-filter_complex",
            filt,
            "-map",
            "[vout]",
            # seek na SAIDA: mantem o tempo do ASS (hook/legenda) correto no frame
            "-ss",
            f"{max(0.0, at_s):.3f}",
            "-frames:v",
            "1",
            "-q:v",
            "3",
            str(out_path),
        ]
    )
    return out_path


def make_thumb(clip: Path, at_s: float = 1.0) -> Path | None:
    thumb = clip.with_suffix(".jpg")
    try:
        run(
            [
                find_exe("ffmpeg"),
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-ss",
                f"{at_s}",
                "-i",
                str(clip),
                "-frames:v",
                "1",
                "-q:v",
                "3",
                str(thumb),
            ]
        )
        return thumb
    except Exception:
        return None


def probe_size(path: Path) -> tuple[int, int] | None:
    try:
        out = run(
            [
                find_exe("ffprobe"),
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height",
                "-of",
                "csv=p=0",
                str(path),
            ]
        )
        w, h = out.strip().split(",")[:2]
        return int(w), int(h)
    except Exception:
        return None
