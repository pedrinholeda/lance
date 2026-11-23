"""Sobreposicoes de marca no clipe vertical: logo, @handle, CTA."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pipeline.util import ROOT

POSITIONS = {
    "tl": ("40", "40"),
    "tr": ("W-w-40", "40"),
    "bl": ("40", "H-h-200"),
    "br": ("W-w-40", "H-h-200"),
    # embaixo no centro: a imagem (e o nome dela) no meio, acima do credito
    "bc": ("(W-w)/2", "H-h-200"),
}


def _esc_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'").replace("%", "\\%")


def _esc_path(path: str) -> str:
    return str(path).replace("\\", "/").replace(":", "\\:")


def _font(branding: dict[str, Any]) -> str | None:
    explicit = branding.get("font")
    if explicit and Path(explicit).exists():
        return explicit
    from pipeline.fonts import font_file

    bundled = font_file(branding.get("font_family"))
    if bundled:
        return bundled
    for cand in (
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ):
        if Path(cand).exists():
            return cand
    return None


POSITIONS_CTA = {"auto", "top", "middle", "bottom"}


# marca d'agua: no meio da tela, um pouco abaixo do meio, ou num canto de baixo
WATERMARK_POS = {
    "centro": ("(w-text_w)/2", "(h-text_h)/2"),
    "baixo": ("(w-text_w)/2", "h*0.72"),
    "canto": ("w-text_w-40", "h-text_h-200"),
}


def _size(branding: dict[str, Any], key: str, default: int) -> int:
    try:
        return max(16, min(160, int(branding.get(key) or default)))
    except (TypeError, ValueError):
        return default


def end_text(branding: dict[str, Any]) -> str:
    """Frase do cartao final: a propria, ou a chamada quando nao ha uma separada."""
    return (branding.get("end_card_text") or "").strip() or (branding.get("cta") or "").strip()


PNG_SIGNATURE = bytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A])


def image_size(path: Path) -> tuple[int, int] | None:
    """Largura e altura de um PNG lendo so o cabecalho (sem abrir a imagem toda)."""
    import struct

    try:
        head = path.read_bytes()[:24]
    except OSError:
        return None
    if head[:8] != PNG_SIGNATURE or head[12:16] != b"IHDR":
        return None
    w, h = struct.unpack(">II", head[16:24])
    return (w, h) if w and h else None


# nome do canal embaixo da imagem do canto (branding.handle_style = "logo"): centrado
# na imagem, logo abaixo dela; nos cantos de baixo a imagem sobe para o nome caber
LOGO_LABEL_GAP = 8


def credit_text(url: str | None) -> str:
    """Credito do streamer a partir do link da live: twitch.tv/canal, kick.com/canal...

    Sem https e sem www, so o caminho do canal (nada de ?query). Link estranho: vazio.
    """
    import re

    raw = (url or "").strip()
    if not raw:
        return ""
    m = re.match(r"^(?:https?://)?(?:www\.|m\.)?([^/?#\s]+)(/[^?#\s]*)?", raw, re.IGNORECASE)
    if not m:
        return ""
    host = m.group(1).lower()
    parts = [p for p in (m.group(2) or "").split("/") if p]
    if host.endswith("twitch.tv") and parts:
        return f"twitch.tv/{parts[0].lower()}"
    if host.endswith("kick.com") and parts:
        return f"kick.com/{parts[0].lower()}"
    if host.endswith("youtube.com") and parts:
        first = parts[0]
        if first.startswith("@"):
            return f"youtube.com/{first}"
        if first in ("c", "channel", "user") and len(parts) > 1:
            return f"youtube.com/{first}/{parts[1]}"
        return ""  # link de video (watch?v=...) nao diz o canal
    if "." in host and parts:
        return f"{host}/{parts[0]}"
    return ""


def text_positions(
    branding: dict[str, Any], placement: str = "bottom"
) -> tuple[str | None, str | None]:
    """Expressao y do @ e da chamada.

    bottom: perto do rodape (o padrao). top: no alto do video, usado no empilhado, onde o
    rodape e a faixa do jogo e a chamada caia em cima da legenda do proprio jogo.
    middle: no meio da tela, com o @ logo acima.
    """
    handle = (branding.get("handle") or "").strip()
    cta = (branding.get("cta") or "").strip()
    if placement == "middle":
        cta_y = "(h-text_h)/2" if cta else None
        handle_y = ("(h-text_h)/2-74" if cta else "(h-text_h)/2") if handle else None
        return handle_y, cta_y
    if placement == "top":
        y = 56
        handle_y = str(y) if handle else None
        cta_y = str(y + 74 if handle else y) if cta else None
        return handle_y, cta_y
    handle_y = f"h-{int(branding.get('handle_offset', 210))}" if handle else None
    cta_y = f"h-{int(branding.get('cta_offset', 150))}" if cta else None
    return handle_y, cta_y


def build(
    vin: str,
    vout: str,
    next_input_index: int,
    branding: dict[str, Any] | None,
    placement: str = "bottom",
    show_after: float = 0.0,
    end_card_at: float = 0.0,
) -> tuple[list[list[str]], str]:
    """Devolve (inputs extras, trecho de filtro) ligando [vin] a [vout].

    show_after > 0 so mostra o @ e a chamada a partir desse segundo (no topo, o gancho
    ocupa o mesmo lugar nos primeiros segundos). end_card_at > 0 escurece o video a partir
    desse segundo e mostra a chamada grande no meio: o clipe acaba num convite, nao num
    corte seco. Sem chamada, sem cartao.
    """
    if not branding:
        return [], f"[{vin}]null[{vout}]"

    filters: list[str] = []
    extra_inputs: list[list[str]] = []
    current = vin

    logo = branding.get("logo")
    if logo:
        logo_path = Path(logo)
        if not logo_path.is_absolute():
            logo_path = ROOT / logo_path
        if logo_path.exists():
            width = int(branding.get("logo_width", 220))
            pos = str(branding.get("logo_position", "tr"))
            x, y = POSITIONS.get(pos, POSITIONS["tr"])
            opacity = max(0.1, min(1.0, float(branding.get("logo_opacity", 1.0) or 1.0)))
            size = image_size(logo_path) or (width, width)
            height = round(width * size[1] / size[0])
            label = ""
            if branding.get("handle_style") == "logo":
                label = (branding.get("end_name") or branding.get("handle") or "").strip()
            label_size = _size(branding, "logo_label_size", 34)
            # embaixo no centro fica entre a legenda (300px do fundo) e o credito
            base = 110 if pos == "bc" else 200
            if pos == "bc":
                y = f"H-h-{base}"
            if label and pos in ("bl", "br", "bc"):
                # sobe a imagem: o nome vai embaixo dela e nao pode sair da tela
                y = f"H-h-{base + label_size + LOGO_LABEL_GAP}"
            extra_inputs.append(["-i", str(logo_path)])
            fade = f",format=rgba,colorchannelmixer=aa={opacity:.2f}" if opacity < 1 else ""
            filters.append(f"[{next_input_index}:v]scale={width}:-1{fade}[lg]")
            # some quando a tela final entra: la o nome ja aparece grande
            until_end = (
                f":enable='lt(t,{end_card_at:.2f})'"
                if end_card_at > 0 and end_text(branding)
                else ""
            )
            filters.append(f"[{current}][lg]overlay={x}:{y}:format=auto{until_end}[lgd]")
            current = "lgd"
            from pipeline.fonts import font_file

            font = font_file(branding.get("logo_label_font")) or _font(branding)
            if label and font:
                # mesma coluna da imagem: x da imagem + metade da sobra
                if pos == "bc":
                    lx = "(w-text_w)/2"
                elif "W" in x:
                    lx = f"{x.replace('W', 'w').replace('-w-', f'-{width}-')}+({width}-text_w)/2"
                else:
                    lx = f"{x}+({width}-text_w)/2"
                if pos in ("bl", "br", "bc"):
                    ly = f"h-{base + label_size + LOGO_LABEL_GAP}+{LOGO_LABEL_GAP}"
                else:
                    ly = f"{y}+{height + LOGO_LABEL_GAP}"
                filters.append(
                    f"[{current}]drawtext=fontfile='{_esc_path(font)}':text='{_esc_text(label)}'"
                    f":fontsize={label_size}:fontcolor=white@{opacity:.2f}"
                    f":borderw=2:bordercolor=black@{opacity / 2:.2f}"
                    # centrado na imagem, mas sem sair da tela quando o nome e mais largo
                    f":x='max(24,min(w-text_w-24,{lx}))':y={ly}{until_end}[lgn]"
                )
                current = "lgn"

    # foto da conta na tela final (redonda), entra junto com a frase do fim
    avatar = branding.get("end_avatar")
    avatar_label = None
    if avatar and end_card_at > 0 and Path(avatar).exists():
        idx = next_input_index + len(extra_inputs)
        extra_inputs.append(["-loop", "1", "-i", str(avatar)])
        # foto redonda sobre um disco branco um pouco maior: o aro destaca do fundo escuro
        filters.append(f"[{idx}:v]split[avs][avr]")
        filters.append(
            "[avs]scale=280:280,format=rgba,"
            "geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='if(lte(hypot(X-W/2,Y-H/2),W/2-2),255,0)'[avc]"
        )
        filters.append(
            "[avr]scale=296:296,format=rgba,"
            "geq=r=255:g=255:b=255:a='if(lte(hypot(X-W/2,Y-H/2),W/2-1),255,0)'[avw]"
        )
        filters.append("[avw][avc]overlay=8:8[av]")
        avatar_label = "av"

    font = _font(branding)
    if font:
        font_arg = f"fontfile='{_esc_path(font)}'"
        handle_y, cta_y = text_positions(branding, placement)
        cta = (branding.get("cta") or "").strip()
        # com cartao final, o @ e a chamada pequenos saem quando ele entra (nao duplica)
        final = end_text(branding)
        until = end_card_at if end_card_at > 0 and final else 0.0
        if show_after > 0 and until:
            enable = f":enable='between(t,{show_after:.2f},{until:.2f})'"
        elif show_after > 0:
            enable = f":enable='gte(t,{show_after:.2f})'"
        elif until:
            enable = f":enable='lt(t,{until:.2f})'"
        else:
            enable = ""

        handle = (branding.get("handle") or "").strip()
        watermark = branding.get("handle_style") == "marca"
        if handle and watermark:
            # marca d'agua: o @ translucido e discreto o clipe inteiro, sem tarja
            alpha = max(0.1, min(0.8, float(branding.get("watermark_opacity") or 0.35)))
            x, y = WATERMARK_POS.get(
                str(branding.get("watermark_position") or "centro"), WATERMARK_POS["centro"]
            )
            filters.append(
                f"[{current}]drawtext={font_arg}:text='{_esc_text(handle)}'"
                f":fontsize={_size(branding, 'handle_size', 46)}:fontcolor=white@{alpha:.2f}"
                f":borderw=2:bordercolor=black@{alpha / 2:.2f}:x={x}:y={y}[wm]"
            )
            current = "wm"
        elif handle and handle_y and branding.get("handle_style") != "logo":
            filters.append(
                f"[{current}]drawtext={font_arg}:text='{_esc_text(handle)}'"
                f":fontsize={_size(branding, 'handle_size', 46)}:fontcolor=white:borderw=3:bordercolor=black@0.8"
                f":box=1:boxcolor=black@0.35:boxborderw=16"
                f":x=(w-text_w)/2:y={handle_y}{enable}[hd]"
            )
            current = "hd"

        if cta and cta_y:
            filters.append(
                f"[{current}]drawtext={font_arg}:text='{_esc_text(cta.upper())}'"
                f":fontsize={_size(branding, 'cta_size', 40)}:fontcolor={branding.get('accent', '0xFFD400')}"
                f":borderw=3:bordercolor=black@0.85"
                f":x=(w-text_w)/2:y={cta_y}{enable}[ct]"
            )
            current = "ct"

        credit = (branding.get("credit_text") or "").strip()
        if credit and branding.get("credit"):
            # credito do streamer: pequeno, embaixo no centro, ate o cartao final entrar
            off = int(branding.get("credit_offset", 70))
            until_end = f":enable='lt(t,{end_card_at:.2f})'" if end_card_at > 0 else ""
            filters.append(
                f"[{current}]drawtext={font_arg}:text='{_esc_text(credit)}'"
                f":fontsize={_size(branding, 'credit_size', 34)}:fontcolor=white@0.85"
                f":borderw=2:bordercolor=black@0.7"
                f":x=(w-text_w)/2:y=h-{off}-text_h{until_end}[cr]"
            )
            current = "cr"

        if end_card_at > 0 and final:
            on = f":enable='gte(t,{end_card_at:.2f})'"
            filters.append(f"[{current}]drawbox=x=0:y=0:w=iw:h=ih:color=black@0.55:t=fill{on}[ecb]")
            current = "ecb"
            from pipeline.fonts import font_file

            def font_for(key: str) -> str:
                path = font_file(branding.get(key) or "")
                return f"fontfile='{_esc_path(path)}'" if path else font_arg

            name = (branding.get("end_name") or "").strip()
            show_handle = bool(handle) and branding.get("end_card_handle", True) is not False
            phrase_size = _size(branding, "end_card_size", 84)
            # foto, nome, frase (e o @, se ligado) num bloco so, centrado na altura da tela
            parts = [(296 + 18) if avatar_label else 0, (60 + 26) if name else 0, phrase_size]
            if show_handle:
                parts.append(22 + 56)
            top = sum(parts) // 2
            y = 0
            if avatar_label:
                filters.append(
                    f"[{current}][{avatar_label}]overlay=(W-w)/2:(H/2)-{top}:shortest=1"
                    f":enable='gte(t,{end_card_at:.2f})'[eca]"
                )
                current = "eca"
                y += 296 + 18
            if name:
                # mesma fonte do nome embaixo da imagem do canto, para o canal ter uma cara so
                name_font = (
                    font_for("end_name_font")
                    if branding.get("end_name_font")
                    else font_for("logo_label_font")
                )
                filters.append(
                    f"[{current}]drawtext={name_font}:text='{_esc_text(name)}'"
                    f":fontsize=60:fontcolor=white:borderw=4:bordercolor=black@0.9"
                    f":x=(w-text_w)/2:y=(h/2)-{top}+{y}{on}[ecn]"
                )
                current = "ecn"
                y += 60 + 26
            filters.append(
                f"[{current}]drawtext={font_for('end_card_font')}:text='{_esc_text(final.upper())}'"
                f":fontsize={phrase_size}:fontcolor={branding.get('accent', '0xFFD400')}"
                f":borderw=5:bordercolor=black@0.9"
                f":x=(w-text_w)/2:y=(h/2)-{top}+{y}{on}[ecc]"
            )
            current = "ecc"
            y += phrase_size + 22
            if show_handle:
                filters.append(
                    f"[{current}]drawtext={font_arg}:text='{_esc_text(handle)}'"
                    f":fontsize=56:fontcolor=white:borderw=4:bordercolor=black@0.9"
                    f":x=(w-text_w)/2:y=(h/2)-{top}+{y}{on}[ech]"
                )
                current = "ech"

    filters.append(f"[{current}]null[{vout}]")
    return extra_inputs, ";".join(filters)
