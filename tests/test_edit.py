"""Editar as frases de um clipe: o que o usuario pode pedir e o que e recusado."""

from __future__ import annotations

import json

import pytest

from lance import edit

STATE = {"hook": "ELE NAO MORRE", "branding": {"cta": "SEGUE PRA MAIS"}, "clip_len": 20.0}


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
        "lines": [],
        "cut": [0.0, 20.0],
        "layout": "game",
        "style": {},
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
    got = clip_phrases(clip)
    assert got["cut"]["start_delta"] == 0 and got["has_face"] is False
    assert {
        k: got[k] for k in ("cta", "show_cta", "show_hook", "cta_position", "end_text", "show_end")
    } == {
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


PADDED = {
    **STATE,
    "src_offset": 4.0,
    "src_len": 28.0,
    "orig_len": 20.0,
    "cut": [4.0, 24.0],
    "layout": "stack",
    "face": {"x": 1, "y": 1, "w": 10, "h": 10},
}


def test_corte_estende_dentro_da_margem_e_aperta():
    assert edit.plan_edit(PADDED, {"cut_start": -2.5, "cut_end": 1.5})["cut"] == [1.5, 25.5]
    # nao passa da fonte: margem de 4s antes e depois
    assert edit.plan_edit(PADDED, {"cut_start": -9, "cut_end": 9})["cut"] == [0.0, 28.0]
    # clipe minimo de 5s
    assert edit.plan_edit(PADDED, {"cut_start": 18})["cut"] == [22.0, 27.0]


def test_clipe_antigo_sem_margem_so_aperta():
    old = {**STATE, "clip_len": 20.0}
    assert edit.plan_edit(old, {"cut_start": -3, "cut_end": 3})["cut"] == [0.0, 20.0]
    assert edit.plan_edit(old, {"cut_start": 2, "cut_end": -2})["cut"] == [2.0, 18.0]


def test_layout_valida_e_exige_facecam():
    assert edit.plan_edit(PADDED, {"layout": "face"})["layout"] == "face"
    with pytest.raises(ValueError):
        edit.plan_edit(PADDED, {"layout": "quadrado"})
    with pytest.raises(ValueError):
        edit.plan_edit(STATE, {"layout": "stack"})  # sem facecam
    with pytest.raises(ValueError):
        edit.plan_edit(PADDED, {"cut_start": "x"})


def test_legenda_acompanha_o_corte():
    tr = {
        "segments": [
            {
                "start": 1.0,
                "end": 3.0,
                "text": "oi",
                "words": [
                    {"word": "oi", "start": 1.0, "end": 1.5},
                    {"word": "tchau", "start": 2.5, "end": 3.0},
                ],
            }
        ]
    }
    out = edit._shift_words(tr, -2.0, 10.0)  # comecou 2s depois
    assert [w["word"] for w in out["segments"][0]["words"]] == ["tchau"]
    assert out["segments"][0]["words"][0]["start"] == 0.5


def test_fonte_guarda_dez_segundos_de_cada_lado():
    # com 4s, o editor parava no meio de uma frase que continuava; 10s cobre a reacao
    from pipeline.config import DEFAULTS

    assert DEFAULTS["render"]["source_pad_s"] == 10.0


def test_refazer_usa_a_censura_de_agora(tmp_path, monkeypatch):
    # clipe saiu com bipe; trocaram para distorcao depois: refazer ja sai com distorcao
    from pipeline import config as config_mod

    clip = tmp_path / "c.mp4"
    clip.write_bytes(b"velho")
    edit.source_path(clip).write_bytes(b"fonte")
    render = {"width": 1080, "audio_censor": "bipe", "font": "Anton"}
    state = {**STATE, "render": render, "layout": "game"}
    (tmp_path / "c.json").write_text(json.dumps({"hook": STATE["hook"], "edit": state}))
    pedidos = {}

    def fake_render(src, start, end, out, cfg, transcript, hook, **kw):
        pedidos["cfg"] = cfg
        out.write_bytes(b"novo")

    agora = json.loads(json.dumps(config_mod.DEFAULTS))
    agora["render"]["audio_censor"] = "distorcao"
    agora["render"]["font"] = "Bangers"
    monkeypatch.setattr(config_mod.Config, "load", classmethod(lambda cls, *a, **k: cls(agora)))
    monkeypatch.setattr(edit, "render_clip", fake_render)
    monkeypatch.setattr(edit, "make_thumb", lambda p: None)
    edit.rerender_file(clip, {"hook": "NOVO"})

    assert pedidos["cfg"]["audio_censor"] == "distorcao"
    assert pedidos["cfg"]["font"] == "Anton"  # o resto fica como o clipe foi feito


def test_marca_nova_em_clipe_antigo(tmp_path, monkeypatch, db, stream_id):
    # clipe saiu com o @ na faixa e "SEGUE PRA MAIS"; a marca de agora e outra
    from pipeline.config import DEFAULTS, Config

    clip = tmp_path / "c.mp4"
    clip.write_bytes(b"velho")
    edit.source_path(clip).write_bytes(b"fonte")
    velho = {"cta": "SEGUE PRA MAIS", "handle": "@antigo", "handle_style": "faixa"}
    state = {**STATE, "render": {"width": 1080}, "layout": "game", "branding": velho}
    (tmp_path / "c.json").write_text(json.dumps({"hook": STATE["hook"], "edit": state}))
    cid = db.add_clip(stream_id, path=str(clip), score=7.0)

    data = json.loads(json.dumps(DEFAULTS))
    data["work_dir"] = str(tmp_path)
    data["branding"].update(
        cta="", end_card_text="SEGUE PRA MAIS", credit=True, handle_style="logo", logo_opacity=0.6
    )
    cfg = Config(data)
    pedidos = {}

    def fake_render(src, start, end, out, cfg_, transcript, hook, **kw):
        pedidos["branding"] = kw["branding"]
        out.write_bytes(b"novo")

    monkeypatch.setattr(edit, "render_clip", fake_render)
    monkeypatch.setattr(edit, "make_thumb", lambda p: None)
    edit.apply_current_brand(db, cfg, cid)

    b = pedidos["branding"]
    assert b["handle_style"] == "logo" and b["logo_opacity"] == 0.6
    assert b["credit_text"] == "twitch.tv/canal"  # do link da live do clipe
    assert b["cta"] == "" and b["end_card_text"] == "SEGUE PRA MAIS"  # chamada so no fim
    assert (
        edit.plan_edit(json.loads((tmp_path / "c.json").read_text())["edit"], {})["hook"]
        == (STATE["hook"])
    )  # gancho e corte ficam


TRANS = {
    "segments": [
        {
            "start": 1.0,
            "end": 2.0,
            "text": "ele ta vivo",
            "words": [
                {"word": "ele", "start": 1.0, "end": 1.3},
                {"word": "ta", "start": 1.3, "end": 1.6},
                {"word": "vivo", "start": 1.6, "end": 2.0},
            ],
        },
        {
            "start": 3.0,
            "end": 4.0,
            "text": "barulho de fundo",
            "words": [
                {"word": "barulho", "start": 3.0, "end": 3.5},
                {"word": "de", "start": 3.5, "end": 3.7},
                {"word": "fundo", "start": 3.7, "end": 4.0},
            ],
        },
    ]
}


def test_trocar_linha_com_as_mesmas_palavras_mantem_o_tempo():
    out = edit.apply_lines(TRANS, [{"i": 0, "text": "ELE TÁ VIVO"}])
    seg = out["segments"][0]
    assert seg["text"] == "ELE TÁ VIVO"
    assert [(w["word"], w["start"]) for w in seg["words"]] == [
        ("ELE", 1.0),
        ("TÁ", 1.3),
        ("VIVO", 1.6),
    ]


def test_linha_com_outro_numero_de_palavras_divide_o_tempo_e_vazia_apaga():
    out = edit.apply_lines(TRANS, [{"i": 0, "text": "o CJ está vivo demais"}, {"i": 1, "text": ""}])
    assert len(out["segments"]) == 1  # a linha de fundo saiu
    words = out["segments"][0]["words"]
    assert len(words) == 5 and words[0]["start"] == 1.0 and abs(words[-1]["end"] - 2.0) < 0.01
    assert "barulho" not in out["text"]


def test_linhas_invalidas_sao_recusadas():
    with pytest.raises(ValueError):
        edit.plan_edit({**STATE, "render": {}}, {"lines": [{"text": "sem indice"}]})
    with pytest.raises(ValueError):
        edit.plan_edit({**STATE, "render": {}}, {"lines": [{"i": 0, "text": "x" * 201}]})
