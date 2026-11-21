"""Editar as frases de um clipe: o que o usuario pode pedir e o que e recusado."""

from __future__ import annotations

import json

import pytest

from lance import edit

STATE = {"hook": "ELE NAO MORRE", "branding": {"cta": "SEGUE PRA MAIS"}}


def test_sem_mudanca_mantem_o_que_saiu():
    assert edit.plan_edit(STATE, {}) == {
        "hook": "ELE NAO MORRE",
        "show_hook": True,
        "cta": "SEGUE PRA MAIS",
        "show_cta": True,
        "cta_position": "auto",
        "end_text": "",
        "show_end": True,
        "fixes": [],
    }


def test_troca_gancho_e_tira_a_chamada():
    plan = edit.plan_edit(STATE, {"hook": "  o  npc  surtou ", "show_cta": False})
    assert plan["hook"] == "o npc surtou"  # espacos normalizados
    assert plan["show_cta"] is False


@pytest.mark.parametrize(
    "changes",
    [
        {"hook": 42},
        {"show_cta": "nao"},
        {"cta": "x" * (edit.MAX_TEXT + 1)},
        {"layout": "face"},  # so frases por aqui
    ],
)
def test_pedido_invalido_e_recusado_antes_do_render(changes):
    with pytest.raises(ValueError):
        edit.plan_edit(STATE, changes)


class _DB:
    def __init__(self, row):
        self.row = row
        self.updated = None

    def clip(self, clip_id):
        return self.row

    def update_clip(self, clip_id, **fields):
        self.updated = fields


def test_clipe_publicado_nao_e_editado(tmp_path):
    row = {"path": str(tmp_path / "c.mp4"), "published": json.dumps({"state": "done"})}
    with pytest.raises(ValueError, match="publicado"):
        edit.rerender(_DB(row), 1, {"hook": "x"})


def test_clipe_antigo_sem_fonte_explica_o_motivo(tmp_path):
    clip = tmp_path / "c.mp4"
    clip.write_bytes(b"")
    with pytest.raises(ValueError, match="sem fonte"):
        edit.rerender(_DB({"path": str(clip), "published": None}), 1, {"hook": "x"})


def test_edicao_atualiza_json_e_banco(tmp_path, monkeypatch):
    clip = tmp_path / "c.mp4"
    clip.write_bytes(b"velho")
    edit.source_path(clip).write_bytes(b"fonte")
    state = {**STATE, "clip_len": 20.0, "render": {"width": 1080}, "layout": "game"}
    (tmp_path / "c.json").write_text(json.dumps({"hook": STATE["hook"], "edit": state}))
    pedidos = {}

    def fake_render(src, start, end, out, cfg, transcript, hook, **kw):
        pedidos.update(src=src, end=end, hook=hook, cta=kw["branding"]["cta"], cfg=cfg)
        out.write_bytes(b"novo")

    monkeypatch.setattr(edit, "render_clip", fake_render)
    monkeypatch.setattr(edit, "make_thumb", lambda p: None)
    db = _DB({"path": str(clip), "published": None})
    edit.rerender(db, 7, {"hook": "NOVO", "show_cta": False})

    assert pedidos["src"] == edit.source_path(clip) and pedidos["end"] == 20.0
    assert (pedidos["hook"], pedidos["cta"]) == ("NOVO", "")
    assert clip.read_bytes() == b"novo"
    saved = json.loads((tmp_path / "c.json").read_text())
    assert saved["hook"] == "NOVO" and saved["edit"]["show_cta"] is False
    assert saved["edit"]["branding"]["cta"] == "SEGUE PRA MAIS"  # texto guardado para religar
    assert db.updated == {"hook": "NOVO"}


def test_painel_recebe_a_chamada_guardada_mesmo_desligada(tmp_path):
    from lance.dashboard import clip_phrases

    clip = tmp_path / "c.mp4"
    state = {"edit": {"branding": {"cta": "segue ai"}, "show_cta": False, "show_hook": True}}
    clip.with_suffix(".json").write_text(json.dumps(state), encoding="utf-8")
    assert clip_phrases(clip) == {
        "cta": "segue ai",
        "show_cta": False,
        "show_hook": True,
        "cta_position": "auto",
        "end_text": "",
        "show_end": True,
    }
    # clipe antigo, sem estado de edicao: tudo ligado e sem chamada guardada
    assert clip_phrases(tmp_path / "velho.mp4") == {
        "cta": "",
        "show_cta": True,
        "show_hook": True,
        "cta_position": "auto",
        "end_text": "",
        "show_end": True,
    }


def test_posicao_e_frase_do_final_separada_da_chamada():
    plan = edit.plan_edit(
        STATE, {"cta": "segue ai", "cta_position": "middle", "end_text": "ate a proxima"}
    )
    assert (plan["cta"], plan["cta_position"], plan["end_text"]) == (
        "segue ai",
        "middle",
        "ate a proxima",
    )
    assert edit.plan_edit(STATE, {"show_end": False})["show_end"] is False


def test_posicao_desconhecida_e_recusada():
    with pytest.raises(ValueError):
        edit.plan_edit(STATE, {"cta_position": "canto"})


def test_corrige_palavra_da_legenda_mantendo_tempo_e_maiuscula():
    transcript = {
        "text": "luca, cadê a Luca?",
        "segments": [
            {
                "start": 0.0,
                "end": 2.0,
                "text": "luca, cadê a Luca?",
                "words": [
                    {"word": "luca,", "start": 0.0, "end": 0.4},
                    {"word": "cadê", "start": 0.5, "end": 0.8},
                    {"word": "a", "start": 0.9, "end": 1.0},
                    {"word": "Luca?", "start": 1.1, "end": 1.6},
                    {"word": "Lucas", "start": 1.7, "end": 2.0},
                ],
            }
        ],
    }
    out = edit.apply_fixes(transcript, [["luca", "lucia"]])
    words = out["segments"][0]["words"]
    assert [w["word"] for w in words] == ["lucia,", "cadê", "a", "Lucia?", "Lucas"]
    assert [w["start"] for w in words] == [0.0, 0.5, 0.9, 1.1, 1.7]
    assert out["segments"][0]["text"] == "lucia, cadê a Lucia?"


def test_correcao_invalida_e_recusada():
    with pytest.raises(ValueError):
        edit.plan_edit(STATE, {"fixes": [["so uma"]]})
    with pytest.raises(ValueError):
        edit.plan_edit(STATE, {"fixes": [["", "x"]]})
