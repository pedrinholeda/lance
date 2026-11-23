"""Calibrar a nota minima com os votos 👍/👎 dos clipes.

So os clipes que passaram da nota minima viram clipe e recebem voto: daqui da para ver
se vale SUBIR a nota (os 👎 se juntam nas notas mais baixas), nunca se vale descer (o
candidato reprovado nao tem voto). A metrica e F0.5: pesa mais acertar do que pegar tudo,
sem jogar fora clipe bom demais.
"""

from __future__ import annotations

from typing import Any

MIN_VOTES = 20


def _f05(precision: float, recall: float) -> float:
    if precision <= 0 or recall <= 0:
        return 0.0
    return 1.25 * precision * recall / (0.25 * precision + recall)


def table(votes: list[tuple[float, int]]) -> list[dict[str, Any]]:
    """Para cada nota minima possivel: quantos 👍/👎 ficariam, acerto, quanto do bom fica."""
    total_up = sum(1 for _s, v in votes if v > 0)
    rows = []
    for t in sorted({s for s, _v in votes}):
        up = sum(1 for s, v in votes if s >= t and v > 0)
        down = sum(1 for s, v in votes if s >= t and v < 0)
        precision = up / (up + down) if up + down else 0.0
        recall = up / total_up if total_up else 0.0
        rows.append(
            {
                "min_score": t,
                "up": up,
                "down": down,
                "precision": round(precision, 3),
                "kept_good": round(recall, 3),
                "f05": round(_f05(precision, recall), 3),
            }
        )
    return rows


def suggest(votes: list[tuple[float, int]], current: float) -> dict[str, Any]:
    """Nota minima sugerida (so para cima da atual) e o porque."""
    n = len(votes)
    if n < MIN_VOTES:
        return {"min_score": None, "votes": n, "why": f"poucos votos ({n} de {MIN_VOTES})"}
    rows = [r for r in table(votes) if r["min_score"] >= current]
    if not rows:
        return {"min_score": None, "votes": n, "why": "nenhum voto acima da nota atual"}
    best = max(rows, key=lambda r: (r["f05"], -r["min_score"]))
    if best["min_score"] <= current:
        why = f"manter {current:g}: acerto {best['precision']:.0%} sem perder clipe bom"
        return {"min_score": None, "votes": n, "why": why, "table": rows}
    why = (
        f"subir para {best['min_score']:g}: acerto {best['precision']:.0%} "
        f"e fica {best['kept_good']:.0%} dos clipes bons"
    )
    return {"min_score": best["min_score"], "votes": n, "why": why, "table": rows}


def votes_from_db(db: Any) -> list[tuple[float, int]]:
    """Votos da Revisao e, nos clipes sem voto a mao, os das views do YouTube."""
    from .views import votes as view_votes

    rows = db.conn().execute(
        "SELECT score, feedback FROM clips WHERE feedback IS NOT NULL AND feedback != 0"
        " AND score IS NOT NULL"
    )
    manual = [(float(r["score"]), int(r["feedback"])) for r in rows]
    try:
        return manual + view_votes(db)
    except Exception:
        return manual


JEV_MIN = 30  # candidatos que o Jev passou ao LLM, para a tabela valer alguma coisa


def jev_table(db: Any, current: float) -> list[dict[str, Any]]:
    """Subir a nota minima do Jev: quanto LLM se poupa e quanto clipe aprovado se perde.

    Le so candidatos que o Jev deixou passar e o LLM julgou (com a nota do Jev gravada).
    """
    rows = (
        db.conn()
        .execute(
            "SELECT gate_score, keep FROM candidates WHERE judge='llm' AND gate_score IS NOT NULL"
        )
        .fetchall()
    )
    data = [(float(r["gate_score"]), bool(r["keep"])) for r in rows]
    total = len(data)
    kept = sum(1 for _, k in data if k)
    out = []
    step = 0
    while True:
        t = round(current + 0.5 * step, 1)
        if t > 9.0:
            break
        cut = [(g, k) for g, k in data if g < t]
        out.append(
            {
                "min_score": t,
                "llm_calls": total - len(cut),
                "llm_saved": len(cut),
                "clips_lost": sum(1 for _, k in cut if k),
                "clips_kept": kept - sum(1 for _, k in cut if k),
            }
        )
        step += 1
    return out
