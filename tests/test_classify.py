"""Limites do corte e leitura da resposta do LLM."""

from __future__ import annotations

import pytest

from lance.classify import choose_bounds, heuristic
from lance.llm import _parse_json

TRANSCRIPT = {
    "segments": [
        {"start": 3.0, "end": 8.0, "text": "olha isso"},
        {"start": 9.5, "end": 21.4, "text": "nao acredito"},
    ]
}


def test_corte_encosta_no_inicio_e_no_fim_da_fala():
    bounds = choose_bounds({"start_s": 4.0, "end_s": 20.0}, TRANSCRIPT, 10, 37, 10, 37)
    assert bounds == {"start": 3.0, "end": 21.4}


def test_corte_curto_demais_e_estendido_ate_o_minimo():
    bounds = choose_bounds({"start_s": 10.0, "end_s": 13.0}, None, 10, 37, 10, 37)
    assert bounds["end"] - bounds["start"] == pytest.approx(10.0)


def test_corte_longo_demais_e_limitado_ao_maximo():
    bounds = choose_bounds({"start_s": 0.0, "end_s": 60.0}, None, 10, 60, 10, 20)
    assert bounds["end"] - bounds["start"] == pytest.approx(20.0)


def test_heuristica_sem_llm_aprova_pico_forte():
    assert heuristic({"loudness": 3.0}, 15)["keep"] is True
    assert heuristic({"loudness": 0.5}, 15)["keep"] is False


@pytest.mark.parametrize(
    "raw",
    [
        '{"score": 8}',
        '```json\n{"score": 8}\n```',
        'Claro! Aqui esta: {"score": 8} espero que ajude',
    ],
)
def test_json_do_llm_e_extraido_mesmo_com_sobra(raw):
    assert _parse_json(raw) == {"score": 8}


def test_prompts_carregam_dos_arquivos():
    from lance import classify, prompts

    assert classify.SYSTEM.startswith("Voce e editor-chefe")
    assert classify.SYSTEM.rstrip().endswith("}")  # termina no esquema JSON
    gate = prompts.data("jev_gate")
    assert len(gate["viral"]["criteria"]) == 5
    assert set(gate["layout"]["criteria"]) == {"pip", "face", "game"}
