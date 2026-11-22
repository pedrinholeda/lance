"""Fontes dos textos do clipe (legenda, gancho, chamada).

As de assets/fonts vem com o lance (SIL OFL): o clipe sai igual no Windows e no Docker.
"Arial Black" e a do sistema (o padrao de sempre).
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from .util import ROOT

FONTS_DIR = ROOT / "assets" / "fonts"
# nome da familia (como o libass procura) -> arquivo em assets/fonts
BUNDLED = {
    "Anton": "Anton-Regular.ttf",
    "Archivo Black": "ArchivoBlack-Regular.ttf",
    "Bebas Neue": "BebasNeue-Regular.ttf",
    "Bangers": "Bangers-Regular.ttf",
}
DEFAULT = "Arial Black"
CHOICES = [DEFAULT, *BUNDLED]


def ascii_path(path: Path | str) -> str:
    """Caminho sem acento para o ffmpeg no Windows (nome curto 8.3).

    O drawtext do ffmpeg fecha com erro de acesso (0xC0000005) quando o fontfile tem acento,
    como na pasta do usuario com acento. O nome curto do Windows e so ASCII e aponta para o
    mesmo arquivo.
    """
    text = str(path)
    if os.name != "nt" or text.isascii():
        return text
    import ctypes

    buf = ctypes.create_unicode_buffer(1024)
    if ctypes.windll.kernel32.GetShortPathNameW(text, buf, 1024) and buf.value.isascii():
        return buf.value
    return text


def font_file(family: str | None) -> str | None:
    """Arquivo da fonte para o drawtext (sem acento no caminho); None = a do sistema."""
    name = BUNDLED.get(family or "")
    if not name:
        return None
    path = FONTS_DIR / name
    return ascii_path(path) if path.exists() else None


def ass_color(value: str | None, default: str) -> str:
    """'#RRGGBB' (o seletor de cor do painel) ou '&HAABBGGRR' (ASS) -> cor ASS."""
    text = (value or "").strip()
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", text)
    if m:
        rr, gg, bb = m.group(1)[0:2], m.group(1)[2:4], m.group(1)[4:6]
        return f"&H00{bb}{gg}{rr}".upper()
    if re.fullmatch(r"&H[0-9a-fA-F]{6,8}", text):
        return text.upper()
    return default
