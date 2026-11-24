from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def load_dotenv(path: Path | None = None) -> None:
    """Carrega .env simples (KEY=value) sem depender de python-dotenv."""
    p = path or (ROOT / ".env")
    if not p.exists():
        return
    for raw in p.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key, val = key.strip(), val.strip().strip("'\"")
        if key and key not in os.environ:
            os.environ[key] = val


def find_exe(name: str) -> str:
    """Acha ffmpeg/ffprobe mesmo quando o PATH do processo esta desatualizado."""
    found = shutil.which(name)
    if found:
        return found
    local = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        Path(local) / "Microsoft" / "WinGet" / "Links" / f"{name}.exe",
        Path(r"C:\ProgramData\chocolatey\bin") / f"{name}.exe",
        Path("/usr/bin") / name,
        Path("/usr/local/bin") / name,
    ]
    if local:
        packages = Path(local) / "Microsoft" / "WinGet" / "Packages"
        if packages.exists():
            candidates += sorted(packages.glob(f"Gyan.FFmpeg*/**/bin/{name}.exe"))
    for c in candidates:
        if c.exists():
            return str(c)
    raise FileNotFoundError(f"{name} nao encontrado. Instale com: winget install Gyan.FFmpeg")


def run(cmd: Sequence[str], quiet: bool = True) -> str:
    cmd = [str(c) for c in cmd]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-25:]
        raise RuntimeError(
            f"comando falhou ({proc.returncode}): {' '.join(cmd[:4])} ...\n" + "\n".join(tail)
        )
    if not quiet and proc.stderr:
        log(proc.stderr)
    return proc.stdout


def run_progress(cmd: Sequence[str], duration: float, on_progress: Any = None) -> str:
    """ffmpeg informando o andamento: on_progress(fracao) conforme o video sai.

    Usa -progress pipe:1 (linhas out_time_us=...). Sem duracao ou sem callback, vira run().
    """
    if not on_progress or duration <= 0:
        return run(cmd)
    cmd = [str(c) for c in cmd]
    full = [cmd[0], "-progress", "pipe:1", "-nostats", *cmd[1:]]
    proc = subprocess.Popen(
        full,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    err: list[str] = []
    reader = threading.Thread(target=lambda: err.append(proc.stderr.read()), daemon=True)
    reader.start()
    for line in proc.stdout:
        if line.startswith(("out_time_us=", "out_time_ms=")):
            try:
                secs = int(line.split("=", 1)[1]) / 1e6
            except ValueError:
                continue
            on_progress(secs / duration)
    proc.wait()
    reader.join(timeout=5)
    if proc.returncode != 0:
        tail = "".join(err).strip().splitlines()[-25:]
        raise RuntimeError(
            f"comando falhou ({proc.returncode}): {' '.join(cmd[:4])} ...\n" + "\n".join(tail)
        )
    on_progress(1.0)
    return ""


def load_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    # utf-8-sig: aceita arquivo salvo no Notepad (com BOM)
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
