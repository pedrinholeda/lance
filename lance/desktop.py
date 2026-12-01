"""O lance no Windows: abrir junto com o sistema e nao deixar o PC dormir.

Publicar sozinho so funciona com o lance aberto nos horarios. Dois cuidados:

- Abrir com o Windows: um atalho (lance.cmd) na pasta Inicializar do usuario roda o
  iniciar.bat minimizado e sem abrir o navegador. Liga e desliga em Canal.
- PC acordado: enquanto o lance roda, pede ao Windows para nao suspender
  (SetThreadExecutionState). A tela ainda apaga; so a suspensao fica bloqueada.
  `system.keep_awake: false` desliga.

Fora do Windows as funcoes nao fazem nada (o Docker roda num servidor que nao dorme).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from pipeline.util import log

ROOT = Path(__file__).resolve().parent.parent
STARTUP_NAME = "lance.cmd"
# SetThreadExecutionState: ES_CONTINUOUS | ES_SYSTEM_REQUIRED
_ES_CONTINUOUS = 0x80000000
_ES_SYSTEM_REQUIRED = 0x00000001


def is_windows() -> bool:
    return sys.platform == "win32"


def startup_dir() -> Path | None:
    appdata = os.environ.get("APPDATA")
    if not is_windows() or not appdata:
        return None
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def startup_script(root: Path = ROOT) -> str:
    """O que o Windows roda ao entrar: o iniciar.bat minimizado, sem abrir o navegador."""
    bat = root / "iniciar.bat"
    return (
        "@echo off\r\n"
        "rem Criado pelo lance (Canal > Abrir com o Windows). Apague para desligar.\r\n"
        # o arquivo e UTF-8; sem isto o cmd le em cp850 e nao acha C:\Users\Usuário
        "chcp 65001 >nul\r\n"
        f'start "lance" /min cmd /c ""{bat}" --no-browser"\r\n'
    )


def autostart_enabled(folder: Path | None = None) -> bool:
    folder = folder or startup_dir()
    return bool(folder and (folder / STARTUP_NAME).exists())


def set_autostart(on: bool, folder: Path | None = None, root: Path = ROOT) -> bool:
    """Liga ou desliga o abrir com o Windows. Devolve o estado final."""
    folder = folder or startup_dir()
    if folder is None:
        raise ValueError("abrir com o sistema so existe no Windows")
    target = folder / STARTUP_NAME
    if on:
        folder.mkdir(parents=True, exist_ok=True)
        # bytes: write_text trocaria cada \n por \r\n de novo
        target.write_bytes(startup_script(root).encode("utf-8"))
        log("[desktop] o lance abre junto com o Windows")
    elif target.exists():
        target.unlink()
        log("[desktop] o lance nao abre mais com o Windows")
    return target.exists()


def keep_awake(on: bool = True) -> bool:
    """Impede a suspensao enquanto este processo roda. Devolve se conseguiu."""
    if not is_windows():
        return False
    try:
        import ctypes

        flags = _ES_CONTINUOUS | (_ES_SYSTEM_REQUIRED if on else 0)
        return bool(ctypes.windll.kernel32.SetThreadExecutionState(flags))  # type: ignore[attr-defined]
    except Exception as exc:
        log(f"[desktop] nao deu para manter o PC acordado: {exc}")
        return False
