"""Prompts e perguntas dos modelos, fora do código.

Ficam em arquivo para poderem ser lidos, revisados e trocados por canal sem mexer em
Python. `text("nome")` lê `nome.txt`; `data("nome")` lê `nome.json`.
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

DIR = Path(__file__).resolve().parent


@cache
def text(name: str) -> str:
    return (DIR / f"{name}.txt").read_text(encoding="utf-8").rstrip("\n")


def data(name: str) -> Any:
    # sem cache: quem chama costuma mexer no resultado (ex.: tirar a pergunta de layout)
    return json.loads((DIR / f"{name}.json").read_text(encoding="utf-8"))
