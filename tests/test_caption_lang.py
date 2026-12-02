"""Legenda num idioma so: o que traduz, o que fica, o que sai."""

from __future__ import annotations

from lance import caption_lang as cl


def _seg(text, start, end, words=None):
    return {"start": start, "end": end, "text": text, "words": words or []}


MIXED = {
    "segments": [
        _seg(
            "meu deus tem gato",
            1.0,
            2.5,
            [
                {"word": "meu", "start": 1.0, "end": 1.2},
                {"word": "deus", "start": 1.2, "end": 1.6},
                {"word": "tem", "start": 1.7, "end": 1.9},
                {"word": "gato", "start": 2.0, "end": 2.5},
            ],
        ),
        _seg("I'm gonna get you", 3.0, 4.0),
        _seg("uh", 4.2, 4.4),
    ]
}


def test_adivinha_o_idioma_pelas_palavras_frequentes():
    assert cl.guess("mano o que é isso") == "pt"
    assert cl.guess("bro what is this") == "en"
    assert cl.guess("Lucia") is None


def test_live_em_outro_idioma_sempre_passa_pelo_modelo():
    only_en = {"segments": [_seg("bro what is this", 0, 1)]}
    assert cl.needs_pass(only_en, "pt", "en")


def test_mesmo_idioma_so_passa_com_fala_estranha():
    assert cl.needs_pass(MIXED, "pt", "pt")
    clean = {"segments": [MIXED["segments"][0]]}
    assert not cl.needs_pass(clean, "pt", "pt")
    assert not cl.needs_pass(None, "pt", "pt")


def test_fala_igual_mantem_o_tempo_de_cada_palavra():
    out = cl.apply(MIXED, {0: "Meu deus, tem gato", 1: "vou te pegar", 2: ""})
    assert out["segments"][0]["words"] == MIXED["segments"][0]["words"]


def test_fala_traduzida_espalha_as_palavras_pela_duracao():
    out = cl.apply(MIXED, {1: "vou te pegar"})
    seg = out["segments"][1]
    assert seg["text"] == "vou te pegar" and seg["translated"]
    words = seg["words"]
    assert [w["word"] for w in words] == ["vou", "te", "pegar"]
    assert words[0]["start"] == 3.0
    assert abs(words[-1]["end"] - 4.0) < 0.01
    assert all(a["end"] <= b["start"] + 1e-6 for a, b in zip(words, words[1:]))


def test_texto_vazio_tira_a_fala_e_sem_resposta_fica_como_estava():
    out = cl.apply(MIXED, {2: ""})
    assert [s["text"] for s in out["segments"]] == ["meu deus tem gato", "I'm gonna get you"]


class FakeRouter:
    def __init__(self, reply):
        self.reply = reply
        self.user = ""

    def chat_json(self, system, user, temperature=0.3, max_tokens=900):
        self.user = user
        return self.reply


def test_unify_numera_as_falas_e_ignora_resposta_quebrada():
    router = FakeRouter(
        {"lines": [{"i": 1, "text": "vou te pegar"}, {"x": 9}, {"i": "2", "text": ""}]}
    )
    out, raw = cl.unify(router, MIXED, "pt")
    assert "Idioma alvo: portugues do Brasil" in router.user
    assert "1: I'm gonna get you" in router.user
    assert [s["text"] for s in out["segments"]] == ["meu deus tem gato", "vou te pegar"]
    assert raw is router.reply


def test_unify_aceita_as_outras_formas_que_o_modelo_devolve():
    """Em 30/11 o modelo devolveu "lines" como lista de textos: 6 clipes perderam a legenda."""
    want = ["meu deus tem gato", "vou te pegar"]
    for reply in (
        {"lines": ["meu deus tem gato", "vou te pegar", ""]},  # um texto por fala, em ordem
        {"lines": {"0": "meu deus tem gato", "1": "vou te pegar", "2": ""}},
    ):
        out, _ = cl.unify(FakeRouter(reply), MIXED, "pt")
        assert [s["text"] for s in out["segments"]] == want, reply


def test_unify_lixo_no_meio_nao_derruba_a_legenda():
    reply = {"lines": [{"i": 1, "text": "vou te pegar"}, "solto", ["x"], 7, None]}
    out, _ = cl.unify(FakeRouter(reply), MIXED, "pt")
    assert [s["text"] for s in out["segments"]] == ["meu deus tem gato", "vou te pegar", "uh"]
    # lista de textos com tamanho errado: nao da para saber qual e qual, fica como veio
    out, _ = cl.unify(FakeRouter({"lines": ["vou te pegar"]}), MIXED, "pt")
    assert [s["text"] for s in out["segments"]] == [s["text"] for s in MIXED["segments"]]


CFG = {"asr": {"language": "pt"}, "render": {}, "pricing": {}}
EN_ONLY = {"segments": [_seg("bro what is this", 0.0, 1.0)]}


def test_worker_traduz_live_em_ingles_para_legenda_em_portugues():
    from lance.worker import _one_language

    router = FakeRouter({"lines": [{"i": 0, "text": "mano, o que é isso"}]})
    out = _one_language(router, EN_ONLY, CFG, None, "speed", "en", "pt")
    assert out["segments"][0]["text"] == "mano, o que é isso"


def test_worker_nao_chama_o_modelo_quando_ja_esta_num_idioma_so():
    from lance.worker import _one_language

    clean = {"segments": [MIXED["segments"][0]]}
    router = FakeRouter({})
    assert _one_language(router, clean, CFG, None, "canal", None, None) is clean
    assert router.user == ""


def test_worker_sem_llm_ou_desligado_mantem_a_legenda():
    from lance.worker import _one_language

    assert _one_language(None, EN_ONLY, CFG, None, "speed", "en", "pt") is EN_ONLY
    off = {**CFG, "render": {"caption_one_language": False}}
    assert _one_language(FakeRouter({}), EN_ONLY, off, None, "speed", "en", "pt") is EN_ONLY


def test_worker_modelo_falhou_sai_a_legenda_como_veio():
    from lance.worker import _one_language

    class Broken:
        def chat_json(self, *a, **k):
            raise RuntimeError("fora do ar")

    assert _one_language(Broken(), EN_ONLY, CFG, None, "speed", "en", "pt") is EN_ONLY
