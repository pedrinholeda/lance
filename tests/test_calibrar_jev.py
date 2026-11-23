"""Calibrar o Jev: a nota dele fica gravada e a tabela mostra o que subir a nota custa."""

from __future__ import annotations

from lance.calibrate import jev_table
from lance.worker import _save_candidate


def test_nota_do_jev_fica_gravada_quando_o_llm_decide(db, stream_id):
    verdict = {"judge": "llm", "_model": "m", "gate_score": 6.2, "keep": False}
    cid = _save_candidate(db, stream_id, "canal", 0.0, 4.0, False, verdict, {})
    row = db.conn().execute("SELECT gate_score FROM candidates WHERE id=?", (cid,)).fetchone()
    assert row["gate_score"] == 6.2


def test_quando_o_jev_decide_a_nota_dele_e_a_do_candidato(db, stream_id):
    cid = _save_candidate(db, stream_id, "canal", 0.0, 3.1, False, {"judge": "jev"}, {})
    row = db.conn().execute("SELECT gate_score FROM candidates WHERE id=?", (cid,)).fetchone()
    assert row["gate_score"] == 3.1


def test_tabela_mostra_llm_poupado_e_clipe_perdido(db, stream_id):
    # LLM julgou 4: notas do Jev 5.6 (reprovado), 6.0 (aprovado), 7.0 e 8.0 (aprovados)
    for gate, keep in ((5.6, False), (6.0, True), (7.0, True), (8.0, True)):
        _save_candidate(
            db, stream_id, "canal", 0.0, 7.5, keep, {"judge": "llm", "gate_score": gate}, {}
        )
    rows = {r["min_score"]: r for r in jev_table(db, 5.5)}
    assert rows[5.5]["llm_calls"] == 4 and rows[5.5]["clips_lost"] == 0
    assert rows[6.0]["llm_saved"] == 1 and rows[6.0]["clips_lost"] == 0
    assert rows[6.5]["llm_saved"] == 2 and rows[6.5]["clips_lost"] == 1
