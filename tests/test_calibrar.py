"""Calibrar a nota minima com os votos."""

from __future__ import annotations

from lance.calibrate import suggest, table

# os votos de verdade do painel na rodada de teste
REAL = [(7.0, 1)] * 12 + [(7.0, -1)] * 8 + [(7.5, 1)] * 2 + [(7.5, -1)] + [(8.0, 1)] * 3


def test_tabela_por_nota_minima():
    rows = {r["min_score"]: r for r in table(REAL)}
    assert (rows[7.0]["up"], rows[7.0]["down"]) == (17, 9)
    assert rows[7.5]["precision"] == round(5 / 6, 3)
    assert rows[8.0]["precision"] == 1.0 and rows[8.0]["kept_good"] == round(3 / 17, 3)


def test_com_os_votos_de_hoje_manter_7():
    out = suggest(REAL, 7.0)
    assert out["min_score"] is None and "manter 7" in out["why"]


def test_quando_os_ruins_se_juntam_embaixo_sugere_subir():
    votes = [(7.0, -1)] * 15 + [(7.0, 1)] * 2 + [(8.0, 1)] * 10 + [(8.0, -1)]
    out = suggest(votes, 7.0)
    assert out["min_score"] == 8.0 and "subir para 8" in out["why"]


def test_poucos_votos_nao_sugere():
    assert suggest(REAL[:5], 7.0)["min_score"] is None
    assert "poucos votos" in suggest(REAL[:5], 7.0)["why"]
