"""O gosto do dono do canal, para o juiz: exemplos do que ele aprovou e rejeitou na Revisao.

Medido nos clipes revisados (so texto): com estes exemplos e a escala de nota do prompt, o
juiz manda 25% menos clipes para a Revisao e 74% deles sao aprovados (antes, 63%), perdendo
uns 3 de cada 26 bons. A capacidade de ordenar bons e ruins nao mudou (~0,6): a Revisao
continua sendo quem decide.
"""

from __future__ import annotations

from typing import Any

HEADER = "O dono do canal ja revisou outros cortes. Julgue com o gosto dele."


def _line(row: Any) -> str:
    title = " ".join(str(row["title"] or "").split())[:80]
    text = " ".join(str(row["text"] or "").split())[:160]
    return f'- {row["slug"]}: "{title}" — {text}'


def examples(db: Any, slug: str, per_side: int = 6) -> str:
    """Os votos mais recentes, os da propria live antes. Vazio se ainda nao ha voto."""
    rows = (
        db.conn()
        .execute(
            "SELECT c.title, c.text, c.review, s.slug FROM clips c"
            " JOIN streams s ON s.id = c.stream_id"
            " WHERE c.review IN ('approved','rejected') AND COALESCE(c.title,'') <> ''"
            " ORDER BY (s.slug = ?) DESC, c.created_at DESC LIMIT 400",
            (slug,),
        )
        .fetchall()
    )
    picked: dict[str, list[str]] = {"approved": [], "rejected": []}
    for row in rows:
        side = picked[row["review"]]
        if len(side) < per_side:
            side.append(_line(row))
    if not picked["approved"] and not picked["rejected"]:
        return ""
    return (
        f"{HEADER}\nAPROVADOS por ele:\n"
        + "\n".join(picked["approved"] or ["- (nenhum ainda)"])
        + "\nREJEITADOS por ele:\n"
        + "\n".join(picked["rejected"] or ["- (nenhum ainda)"])
    )
