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


def test_corte_curto_ganha_o_setup_antes_e_mantem_o_fim():
    # o modelo pediu so a reacao (30..36); o que falta para 20s vem de antes, o fim fica
    bounds = choose_bounds({"start_s": 30.0, "end_s": 36.0}, None, 33, 60, 20, 45)
    assert bounds == {"start": 16.0, "end": 36.0}


def test_corte_curto_no_comeco_da_janela_estende_o_fim():
    bounds = choose_bounds({"start_s": 2.0, "end_s": 8.0}, None, 5, 60, 20, 45)
    assert bounds == {"start": 0.0, "end": 20.0}


def test_setup_estendido_comeca_numa_fala():
    transcript = {"segments": [{"start": 14.6, "end": 20.0, "text": "vou tentar pular"}]}
    bounds = choose_bounds({"start_s": 30.0, "end_s": 36.0}, transcript, 33, 60, 20, 45)
    assert bounds == {"start": 14.6, "end": 36.0}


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


def test_sem_limites_do_modelo_corta_em_volta_do_pico():
    # Jev puro ou LLM fora do ar: o veredito vem sem start_s/end_s
    from lance.classify import FALLBACK

    bounds = choose_bounds(dict(FALLBACK), None, 12.0, 37.0, 10, 37, 10.0, 20.0)
    assert bounds == {"start": 2.0, "end": 32.0}


@pytest.mark.parametrize(
    ("raw", "keep", "score"),
    [
        ({"keep": True, "score": 8}, True, 8.0),
        ({"keep": "false", "score": "8,5"}, False, 8.5),  # texto e virgula decimal
        ({"keep": "sim", "score": "7.2"}, True, 7.2),
        ({"keep": None, "score": "otimo"}, False, 0.0),  # lixo vira reprovado, nao erro
        ({"keep": 1, "score": 14}, True, 10.0),  # nota fora da escala e limitada
    ],
)
def test_veredito_do_llm_e_normalizado(raw, keep, score):
    from lance.classify import normalize_verdict

    out = normalize_verdict(dict(raw))
    assert out["keep"] is keep
    assert out["score"] == pytest.approx(score)


def test_limites_com_virgula_viram_numero():
    from lance.classify import normalize_verdict

    out = normalize_verdict({"start_s": "3,5", "end_s": "x"})
    assert out["start_s"] == 3.5 and out["end_s"] is None


def test_modelo_sem_justificativa_nao_vira_sem_classificador():
    from lance.classify import classify

    class Router:
        def __bool__(self):
            return True

        def chat_json(self, system, user):
            return {"score": 6, "keep": True, "layout": "game", "_model": "m"}

    out = classify(Router(), None, {"loudness": 1.0}, 10.0, 37.0, gate_cfg={"mode": "llm"})
    assert out["why"] == "o modelo nao deu justificativa"


@pytest.mark.parametrize(
    ("lang", "expected"),
    [("pt", "portugues do Brasil"), ("es", "espanhol"), ("en", "ingles"), (None, "portugues")],
)
def test_copy_sai_no_idioma_da_legenda(lang, expected):
    from lance.classify import classify

    seen = {}

    class Router:
        def __bool__(self):
            return True

        def chat_json(self, system, user):
            seen["user"] = user
            return {"score": 8, "keep": True, "layout": "game"}

    classify(Router(), None, {"loudness": 1.0}, 10.0, 37.0, gate_cfg={"mode": "llm"}, language=lang)
    assert f"Idioma do clipe: {expected}" in seen["user"]


def test_juiz_ve_a_causa_o_momento_e_a_reacao():
    from lance.classify import frame_times

    # janela de 60s comecando em 100s, pico em 135s
    assert frame_times(100.0, 60.0, 3, 135.0) == [132.0, 135.0, 137.5]


def test_frames_nao_saem_da_janela_e_sem_pico_ficam_espalhados():
    from lance.classify import frame_times

    near_end = frame_times(100.0, 60.0, 3, 159.0)
    assert max(near_end) <= 159.9 and min(near_end) >= 100.0
    spread = frame_times(0.0, 60.0, 3)
    assert spread == pytest.approx([9.0, 30.0, 51.0])


def test_nota_por_parte_validada():
    from lance.classify import normalize_verdict

    out = normalize_verdict(
        {"score": 8, "parts": {"gancho": "9", "momento": 7.5, "visual": 14, "energia": "x"}}
    )
    assert out["parts"] == {"gancho": 9.0, "momento": 7.5, "visual": 10.0}
    assert normalize_verdict({"score": 8})["parts"] == {}
    assert normalize_verdict({"score": 8, "parts": "lixo"})["parts"] == {}


def test_exemplos_de_gancho_cabem_no_limite():
    # os exemplos do prompt viram modelo: se passarem do limite, o modelo copia. O limite
    # vale para a frase; o complemento entre parenteses vai em outra linha, menor
    import re

    from lance.classify import SYSTEM
    from pipeline.render import split_hook

    guia = SYSTEM.split("Como escrever o gancho")[1].split("Voce tambem escolhe")[0]
    exemplos = re.findall(r'"([A-Z0-9][^"]+)"', guia)
    assert len(exemplos) >= 6
    frases = [split_hook(e) for e in exemplos]
    assert all(len(f) <= 36 and len(c) <= 20 for f, c in frases), frases


def test_llm_fora_do_ar_nao_infla_a_nota(monkeypatch):
    """O Jev aprovava com 9.7 quando o LLM caia, e o clipe furava a fila do canal."""
    from lance import classify

    monkeypatch.setattr(classify.jev, "ready", lambda: True)
    monkeypatch.setattr(
        classify,
        "_jev_gate",
        lambda *a, **k: {"score": 9.7, "keep": True, "why": "jev gostou", "_gate": {}},
    )

    class Down:
        def __bool__(self):
            return True

        def chat_json(self, *a, **k):
            raise RuntimeError("503")

    cfg = {"mode": "cascade", "min_score": 7.0, "jev": {"enabled": True}}
    v = classify.classify(Down(), TRANSCRIPT, {}, 10, 30, gate_cfg=cfg)
    assert v["keep"] is True and v["score"] == 7.0
    assert "llm falhou" in v["why"]


def test_regras_do_corte_pedem_algo_na_tela_nos_2_primeiros_segundos():
    """Quem rola o feed decide em ~1,5 s: o setup nao pode abrir em tela parada (issue #167)."""
    from lance.classify import SYSTEM

    regras = SYSTEM.split("Regras do corte")[1].split("Como escrever o gancho")[0]
    assert "2 primeiros segundos" in regras
    assert "tela parada" in regras
