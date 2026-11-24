"""Gancho destaque: frase em 2 linhas abaixo da webcam, complemento, jogo escurecido e fade.

E o estilo por clipe (gancho, legenda e fonte) trocado no clipe aberto.
"""

from __future__ import annotations

import re

import pytest

from lance import edit
from pipeline.config import DEFAULTS
from pipeline.render import (
    _brand_placement,
    _caption_at_seam,
    build_ass,
    split_hook,
    stack_geometry,
)

CFG = dict(DEFAULTS["render"])
FACE = {"box": {"x": 0, "y": 0, "w": 400, "h": 300}}


def _transcript(words):
    return {
        "text": " ".join(w for w, _ in words),
        "segments": [
            {
                "start": words[0][1],
                "end": words[-1][1] + 0.3,
                "text": " ".join(w for w, _ in words),
                "words": [{"word": w, "start": t, "end": t + 0.3} for w, t in words],
            }
        ],
    }


def _events(ass, style):
    return [
        line for line in ass.splitlines() if line.startswith("Dialogue:") and f",{style}," in line
    ]


def test_complemento_entre_parenteses_vira_segunda_linha():
    assert split_hook("ALAN FICOU PRESO NA LINHA DO TREM (CENA DE FILME)") == (
        "ALAN FICOU PRESO NA LINHA DO TREM",
        "(CENA DE FILME)",
    )
    assert split_hook("SO A FRASE") == ("SO A FRASE", "")
    # so o parentese, sem frase: fica tudo como frase
    assert split_hook("(NADA)") == ("(NADA)", "")


def test_destaque_na_emenda_com_jogo_escurecido_e_fade():
    cfg = _caption_at_seam(CFG)
    top, border, _ = stack_geometry(CFG)
    ass = build_ass(None, "usou o cofre pra arremessar o carro (fisica do gta 6)", 20.0, cfg)

    (main,) = _events(ass, "HookMain")
    (sub,) = _events(ass, "HookSub")
    (dim,) = _events(ass, "HookDim")
    assert "USOU O COFRE PRA\\NARREMESSAR O CARRO" in main
    assert f"\\pos(540,{top + border + 60})" in main
    assert sub.endswith("(FISICA DO GTA 6)")
    # escurece da emenda para baixo, 50% por padrao, e tudo sai em fade
    assert f"m 0 {top + border} l 1080 {top + border}" in dim
    assert "\\1a&H80&" in dim
    for line in (main, sub, dim):
        assert "\\fad(0,450)" in line
        assert ",0:00:03.00," in line
    assert not _events(ass, "Hook")


def test_sem_webcam_o_destaque_fica_no_alto_e_escurece_tudo():
    ass = build_ass(None, "ERA SO PEGAR O CARRO", 20.0, CFG)
    (main,) = _events(ass, "HookMain")
    (dim,) = _events(ass, "HookDim")
    assert "\\pos(540,140)" in main
    assert "m 0 0 l 1080 0" in dim


def test_fala_entra_quando_o_destaque_sai():
    words = [("olha", 0.5), ("isso", 1.0), ("agora", 3.4), ("foi", 4.0)]
    ass = build_ass(_transcript(words), "ERA SO PEGAR O CARRO", 20.0, CFG)
    falas = [line for line in ass.splitlines() if ",Karaoke," in line]
    assert falas and all("olha" not in line and "isso" not in line for line in falas)
    assert any("agora" in line for line in falas)
    # com o classico a fala aparece junto com o gancho, como antes
    ass = build_ass(
        _transcript(words), "ERA SO PEGAR O CARRO", 20.0, {**CFG, "hook_style": "classico"}
    )
    assert any("olha" in line for line in ass.splitlines() if ",Karaoke," in line)


def test_clipe_antigo_sem_a_chave_refaz_com_o_gancho_classico():
    old = {k: v for k, v in CFG.items() if not k.startswith("hook_style")}
    ass = build_ass(None, "ERA SO PEGAR O CARRO", 20.0, old)
    assert _events(ass, "Hook") and not _events(ass, "HookMain")


def test_frase_longa_encolhe_para_caber_em_duas_linhas():
    hook = "ELE TENTOU FUGIR DA POLICIA DE BICICLETA PELO ESGOTO INTEIRO"
    (main,) = _events(build_ass(None, hook, 20.0, CFG), "HookMain")
    size = int(re.search(r"\\fs(\d+)", main).group(1))
    assert size < 96
    assert main.count("\\N") == 1
    assert hook in main.split("}", 1)[1].replace("\\N", " ")


def test_chamada_no_alto_nao_espera_o_destaque_no_empilhado():
    _, after = _brand_placement(
        CFG, "stack", FACE, "ERA SO PEGAR O CARRO", 20.0, {"cta_position": "top"}
    )
    assert after == 0.0
    _, after = _brand_placement(
        {**CFG, "hook_style": "classico"},
        "stack",
        FACE,
        "ERA SO PEGAR O CARRO",
        20.0,
        {"cta_position": "top"},
    )
    assert after > 0


STATE = {"hook": "ELE NAO MORRE", "branding": {}, "clip_len": 20.0}


def test_estilo_por_clipe_valida_as_escolhas():
    plan = edit.plan_edit(
        STATE, {"style": {"hook_style": "destaque", "karaoke_style": "caixa", "font": "Anton"}}
    )
    assert plan["style"] == {"hook_style": "destaque", "karaoke_style": "caixa", "font": "Anton"}
    for bad in ({"hook_style": "neon"}, {"cor": "azul"}, "destaque", {"font": "Comic Sans"}):
        with pytest.raises(ValueError):
            edit.plan_edit(STATE, {"style": bad})


def test_estilo_atual_do_clipe():
    assert edit.current_style(None) == {
        "hook_style": "classico",
        "karaoke_style": "contorno",
        "font": "Arial Black",
    }
    assert edit.current_style(
        {"hook_style": "destaque", "karaoke_style": "caixa", "font": "Anton"}
    ) == {
        "hook_style": "destaque",
        "karaoke_style": "caixa",
        "font": "Anton",
    }


def test_estilo_escolhido_no_clipe_vai_para_o_render_e_fica_salvo(tmp_path, monkeypatch):
    import json

    clip = tmp_path / "c.mp4"
    clip.write_bytes(b"velho")
    edit.source_path(clip).write_bytes(b"fonte")
    state = {**STATE, "render": {"width": 1080, "font": "Arial Black"}, "layout": "game"}
    (tmp_path / "c.json").write_text(json.dumps({"hook": STATE["hook"], "edit": state}))
    pedidos = {}

    def fake_render(src, start, end, out, cfg, transcript, hook, **kw):
        pedidos["cfg"] = cfg
        out.write_bytes(b"novo")

    monkeypatch.setattr(edit, "render_clip", fake_render)
    monkeypatch.setattr(edit, "make_thumb", lambda p: None)
    edit.rerender_file(clip, {"style": {"hook_style": "destaque", "font": "Anton"}})

    assert pedidos["cfg"]["hook_style"] == "destaque" and pedidos["cfg"]["font"] == "Anton"
    saved = json.loads((tmp_path / "c.json").read_text())["edit"]["render"]
    assert saved == {"width": 1080, "font": "Anton", "hook_style": "destaque"}


def test_destaque_usa_o_amarelo_dourado_e_o_classico_a_cor_de_antes():
    ass = build_ass(None, "ERA SO PEGAR O CARRO", 20.0, CFG)
    assert "Style: HookMain,Archivo Black,92,&H0024C8FF," in ass
    assert "Style: Hook,Arial Black,92,&H0000FFFF," in ass


def test_quebra_equilibrada_sem_pendurar_artigo_e_sem_separar_gta_6():
    from pipeline.render import balanced_lines

    assert balanced_lines("ALAN FICOU PRESO NA LINHA DO TREM", 18) == [
        "ALAN FICOU PRESO",
        "NA LINHA DO TREM",
    ]
    # antes: "PERGUNTEI E O GTA / 6 RESPONDEU" (o 6 longe do GTA)
    assert balanced_lines("PERGUNTEI E O GTA 6 RESPONDEU", 18) == [
        "PERGUNTEI E",
        "O GTA 6 RESPONDEU",
    ]
    assert balanced_lines("ESSA CENA DO GTA VI E ASSIM??", 18) == [
        "ESSA CENA DO",
        "GTA VI E ASSIM??",
    ]
    assert balanced_lines("ALIENS NO GTA 6", 18) == ["ALIENS NO GTA 6"]
    assert balanced_lines("UMA FRASE QUE NAO CABE DE JEITO NENHUM AQUI", 10) is None


def test_gancho_real_sai_em_linhas_equilibradas():
    ass = build_ass(None, "PERGUNTEI E O GTA 6 RESPONDEU", 20.0, CFG)
    (main,) = _events(ass, "HookMain")
    assert main.endswith(r"PERGUNTEI E\NO GTA 6 RESPONDEU")
