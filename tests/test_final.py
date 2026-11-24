"""Fim do clipe: respiro depois da fala, fade e cartao com a chamada, sem corte seco."""

from __future__ import annotations

from lance import branding
from lance.classify import choose_bounds
from pipeline.render import _audio_fade, _video_fade, end_card_start

BRAND = {"handle": "@canal", "cta": "segue pra mais"}


def test_cartao_entra_nos_ultimos_segundos():
    assert end_card_start(BRAND, 25.0) == 23.2
    assert end_card_start({**BRAND, "end_card_s": 2.5}, 25.0) == 22.5


def test_sem_chamada_ou_desligado_nao_tem_cartao():
    assert end_card_start({"handle": "@canal", "cta": ""}, 25.0) == 0.0
    assert end_card_start({**BRAND, "end_card": False}, 25.0) == 0.0
    assert end_card_start(None, 25.0) == 0.0


def test_clipe_curto_demais_nao_ganha_cartao():
    assert end_card_start(BRAND, 4.0) == 0.0


def test_cartao_escurece_e_mostra_a_chamada_grande(monkeypatch):
    monkeypatch.setattr(branding, "_font", lambda _b: "C:/fonte.ttf")
    _, filt = branding.build("v1", "vout", 1, BRAND, end_card_at=23.2)
    assert "drawbox" in filt
    assert filt.count("enable='gte(t,23.20)'") == 3  # caixa, chamada e @
    assert "SEGUE PRA MAIS" in filt
    # o @ e a chamada pequenos saem quando o cartao entra
    assert filt.count("enable='lt(t,23.20)'") == 2
    _, filt = branding.build(
        "v1", "vout", 1, BRAND, placement="top", show_after=6.2, end_card_at=23.2
    )
    assert filt.count("enable='between(t,6.20,23.20)'") == 2
    _, filt = branding.build("v1", "vout", 1, {"cta": ""}, end_card_at=23.2)
    assert "drawbox" not in filt


def test_video_e_audio_somem_suave_no_fim():
    assert _video_fade({}, 20.0, "vb", "vout") == "[vb]fade=t=out:st=19.650:d=0.350[vout]"
    assert _video_fade({"fade_out_s": 0}, 20.0, "vb", "vout") == "[vb]null[vout]"
    assert _audio_fade({"loudness_lufs": None}, 20.0) == (
        "afade=t=in:d=0.1,afade=t=out:st=19.400:d=0.600"
    )
    # padrao: volume em -14 LUFS antes da saida suave
    assert _audio_fade({}, 20.0) == (
        "afade=t=in:d=0.1,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,"
        "afade=t=out:st=19.400:d=0.600"
    )


def test_fim_deixa_um_respiro_depois_da_ultima_fala():
    transcript = {"segments": [{"start": 2.0, "end": 24.0, "text": "nao acredito"}]}
    bounds = choose_bounds({"start_s": 2.0, "end_s": 23.0}, transcript, 10, 40, 10, 45, tail_s=1.0)
    assert bounds == {"start": 2.0, "end": 25.0}
    # o respiro nao passa do fim da janela
    bounds = choose_bounds(
        {"start_s": 2.0, "end_s": 23.0}, transcript, 10, 24.5, 10, 45, tail_s=1.0
    )
    assert bounds["end"] == 24.5


def test_legenda_some_quando_o_cartao_entra():
    from pipeline.config import DEFAULTS
    from pipeline.render import build_ass

    cfg = dict(DEFAULTS["render"])
    words = [
        {"word": w, "start": t, "end": t + 0.4}
        for w, t in (("um", 1.0), ("dois", 18.5), ("tres", 19.4), ("quatro", 19.8))
    ]
    transcript = {
        "segments": [{"start": 1.0, "end": 20.2, "text": "um dois tres quatro", "words": words}]
    }
    ass = build_ass(transcript, "", 20.5, cfg, captions_until=end_card_start(BRAND, 20.5))
    # cartao em 18.70: "tres" e "quatro" ficam de fora e nada passa de 18.70
    assert "tres" not in ass and "quatro" not in ass
    ends = [line.split(",")[2] for line in ass.splitlines() if line.startswith("Dialogue")]
    assert max(ends) <= "0:00:18.70"
    # sem cartao, vai ate o fim
    assert "quatro" in build_ass(transcript, "", 20.5, cfg)


def test_volume_com_medida_da_primeira_passada_e_exato():
    measured = {
        "input_i": -22.3,
        "input_tp": -6.1,
        "input_lra": 7.2,
        "input_thresh": -32.9,
        "offset": 0.4,
    }
    out = _audio_fade({}, 20.0, measured)
    assert "measured_I=-22.3" in out and "linear=true" in out and "offset=0.4" in out


def test_frase_do_final_e_separada_da_chamada(monkeypatch):
    monkeypatch.setattr(branding, "_font", lambda _b: "C:/fonte.ttf")
    brand = {**BRAND, "end_card_text": "ate a proxima"}
    _, filt = branding.build("v1", "vout", 1, brand, end_card_at=23.2)
    assert "ATE A PROXIMA" in filt and "SEGUE PRA MAIS" in filt  # chamada pequena e frase final
    # sem chamada mas com frase do final, ainda tem cartao
    assert end_card_start({"cta": "", "end_card_text": "valeu"}, 25.0) == 23.2
    assert end_card_start({"cta": "", "end_card_text": ""}, 25.0) == 0.0


def test_posicao_da_chamada_escolhida(monkeypatch):
    from pipeline.render import _brand_placement

    cfg = {"hook_caption": True, "stack_brand_top": True}
    face = {"x": 1}
    assert _brand_placement(cfg, "stack", face, "GANCHO", 20.0) == ("top", 3.2)
    assert _brand_placement(cfg, "stack", face, "GANCHO", 20.0, {"cta_position": "bottom"}) == (
        "bottom",
        0.0,
    )
    assert _brand_placement(cfg, "game", None, "", 20.0, {"cta_position": "middle"}) == (
        "middle",
        0.0,
    )
    assert _brand_placement(cfg, "game", None, "GANCHO", 20.0, {"cta_position": "top"}) == (
        "top",
        3.2,
    )
    assert branding.text_positions(BRAND, "middle") == ("(h-text_h)/2-74", "(h-text_h)/2")


def test_duracao_do_gancho_configuravel():
    from pipeline.config import DEFAULTS
    from pipeline.render import _brand_placement, build_ass, hook_s

    cfg = {**DEFAULTS["render"], "hook_s": 3.0, "hook_style": "classico"}
    assert "0:00:03.00,Hook" in build_ass(None, "OLHA ISSO", 20.0, cfg)
    assert _brand_placement(cfg, "stack", {"x": 1}, "OLHA ISSO", 20.0) == ("top", 3.2)
    assert hook_s({}) == 3.0 and hook_s({"hook_s": 99}) == 15.0 and hook_s({"hook_s": "x"}) == 3.0


def test_barra_de_progresso_enche_ao_longo_do_clipe():
    from pipeline.render import _progress_bar

    cfg = {"width": 1080, "fps": 30}
    out = _progress_bar(cfg, {"accent": "0x00FF00"}, 20.0, "vb", "vp")
    assert "color=c=0x00FF00:s=1080x12:r=30" in out
    assert "overlay=x='-w+W*t/20.000':y=H-h" in out
    assert _progress_bar({**cfg, "progress_bar": False}, None, 20.0, "vb", "vp") == "[vb]null[vp]"


def test_teaser_pega_o_climax_e_so_quando_ligado():
    from pipeline.render import teaser_window

    on = {"teaser": True, "teaser_s": 2.5}
    assert teaser_window(on, 30.0, 20.0) == (19.2, 21.7)  # comeca 0.8s antes do pico
    assert teaser_window(on, 30.0, 29.5) == (27.5, 30.0)  # nao passa do fim
    assert teaser_window({}, 30.0, 20.0) is None  # desligado por padrao
    assert teaser_window(on, 10.0, 5.0) is None  # clipe curto
    assert teaser_window(on, 30.0, None) is None


def test_teaser_emenda_o_video():
    from pipeline.render import _with_segments

    filt = "[0:v]crop=1:1[a];[0:v]scale=2:2[b]"
    out = _with_segments(filt, [(19.2, 21.7), (0.0, 30.0)])
    assert "trim=start=19.200:end=21.700" in out and "concat=n=2:v=1:a=0" in out
    assert "[tvcat]split=2[tvs0][tvs1]" in out
    assert "[0:v]" not in out.split(";", 4)[-1]  # a cadeia usa as copias, nao a entrada


def test_gancho_aparece_desde_o_primeiro_frame():
    from pipeline.config import DEFAULTS
    from pipeline.render import build_ass

    ass = build_ass(None, "OLHA ISSO", 20.0, {**DEFAULTS["render"], "hook_style": "classico"})
    assert "Dialogue: 0,0:00:00.00," in ass and ",Hook," in ass
    # o destaque tambem: o escurecido e a frase ja estao no primeiro frame (o do feed)
    ass = build_ass(None, "OLHA ISSO", 20.0, dict(DEFAULTS["render"]))
    assert "Dialogue: 0,0:00:00.00,0:00:03.00,HookDim" in ass
    assert "Dialogue: 1,0:00:00.00,0:00:03.00,HookMain" in ass


def test_template_inicial_e_o_padrao():
    # empilhado 40%, legenda na divisao, gancho por 3s e barra de progresso, sem configurar
    from pipeline.config import DEFAULTS

    r = DEFAULTS["render"]
    assert r["cam_layout"] == "stack" and r["stack_split"] == 0.4
    assert r["stack_caption_at_seam"] is True and r["progress_bar"] is True
    assert r["hook_s"] == 3.0


def test_chamada_espera_o_gancho_na_mesma_faixa():
    from pipeline.render import _brand_placement

    cfg = {"hook_caption": True, "hook_s": 3.0, "hook_position": "bottom"}
    # gancho embaixo e chamada embaixo: a chamada so entra quando o gancho sai
    assert _brand_placement(cfg, "game", None, "GANCHO", 20.0) == ("bottom", 3.2)
    # chamada em cima, gancho embaixo: nao disputam lugar, entra ja
    assert _brand_placement(cfg, "game", None, "GANCHO", 20.0, {"cta_position": "top"}) == (
        "top",
        0.0,
    )
