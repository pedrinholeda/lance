from __future__ import annotations

from pathlib import Path

from .util import find_exe, run


def probe_duration(path: Path) -> float:
    out = run(
        [
            find_exe("ffprobe"),
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "csv=p=0",
            str(path),
        ]
    )
    return float(out.strip().splitlines()[0])
