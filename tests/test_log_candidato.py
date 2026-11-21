"""O log do candidato diz o que aconteceu, nao so o voto do juiz."""

from __future__ import annotations

from lance.worker import candidate_line


def test_abaixo_da_nota_minima_nao_aparece_como_aprovado():
    line = candidate_line(0.0, 6.0, {"keep": True, "layout": "pip", "why": "gatos"}, False, 7.0)
    assert "keep=False" in line and "keep=True" not in line
    assert "abaixo de 7" in line


def test_aprovado_e_reprovado_pelo_juiz():
    ok = candidate_line(0.0, 8.0, {"keep": True, "why": "x"}, True, 7.0)
    assert "keep=True" in ok and "abaixo" not in ok
    no = candidate_line(0.0, 3.0, {"keep": False, "why": "y"}, False, 7.0)
    assert "keep=False" in no and "abaixo" not in no
