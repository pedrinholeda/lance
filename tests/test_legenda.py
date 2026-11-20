"""Legenda do clipe: casos vistos no primeiro teste com VOD real.

1. Fala de antes do inicio do corte ia para 0s e abria o clipe com varias palavras
   piscando juntas ("Nao, mas o, o FPS e, o jogo memo" tudo em 0:00:00).
2. "[risos]" e "(musica)" do ASR apareciam na legenda.
3. O cartao seguinte comecava antes do fim do anterior: duas linhas na tela.
"""

from __future__ import annotations

import re

from lance.worker import _shift
from pipeline.config import DEFAULTS
from pipeline.render import build_ass, strip_sound_tags

CFG = dict(DEFAULTS["render"])


def _w(word, start, end):
    return {"word": word, "start": start, "end": end}


def _transcript(words):
    return {
        "text": " ".join(w["word"] for w in words),
        "segments": [
            {
                "start": words[0]["start"],
                "end": words[-1]["end"],
                "text": " ".join(w["word"] for w in words),
                "words": words,
            }
        ],
    }


def _karaoke(ass):
    out = []
    for line in ass.splitlines():
        if ",Karaoke," not in line:
            continue
        _, start, end = line.split(",")[:3]
        text = re.sub(r"\{[^}]*\}", "", line.split(",,0,0,0,,", 1)[1])
        out.append((start, end, text))
    return out


def test_fala_de_antes_do_corte_nao_abre_o_clipe():
    # janela de contexto: o corte comeca em 10s; "nao mas o" foi dito antes
    janela = _transcript(
        [
            _w("Não,", 8.0, 8.3),
            _w("mas", 8.4, 8.6),
            _w("ó,", 8.7, 9.0),
            _w("ele", 10.5, 10.8),
            _w("levantou", 10.9, 11.4),
        ]
    )
    clipe = _shift(janela, -10.0)
    palavras = [w["word"] for s in clipe["segments"] for w in s["words"]]
    assert palavras == ["ele", "levantou"]
    assert clipe["segments"][0]["text"] == "ele levantou"
    eventos = _karaoke(build_ass(clipe, "", 20.0, CFG))
    assert all(start != "0:00:00.00" for start, _, _ in eventos)


def test_palavra_parada_em_zero_nao_vira_legenda():
    # transcricao ja deslocada por um caminho antigo: palavras com 0..0
    t = _transcript([_w("Não,", 0.0, 0.0), _w("mas", 0.0, 0.0), _w("isso", 1.0, 1.4)])
    eventos = _karaoke(build_ass(t, "", 10.0, CFG))
    assert {txt.strip() for _, _, txt in eventos} == {"isso"}


def test_eventos_de_som_saem_da_legenda():
    t = _transcript(
        [
            _w("Vai", 1.0, 1.2),
            _w("quê?", 1.3, 1.6),
            _w("Ai!", 1.7, 1.9),
            _w("[risos]", 2.0, 2.6),
            _w("(risos", 2.7, 2.9),
            _w("altos)", 2.9, 3.1),
            _w("mano", 3.2, 3.5),
        ]
    )
    texto = " ".join(txt for _, _, txt in _karaoke(build_ass(t, "", 10.0, CFG)))
    assert "risos" not in texto and "altos" not in texto
    assert "mano" in texto and "Ai!" in texto


def test_eventos_de_som_podem_ficar_se_desligado():
    t = _transcript([_w("Ai!", 1.0, 1.2), _w("[risos]", 1.3, 1.8)])
    ass = build_ass(t, "", 10.0, {**CFG, "caption_drop_events": False})
    assert "[risos]" in ass


def test_texto_sem_palavras_tambem_e_limpo():
    assert strip_sound_tags("Ai! [risos] olha (música alta) isso") == "Ai! olha isso"


def test_cartoes_nao_se_sobrepoem():
    # caso real: "para um" terminava em 3.29 e "perfil" comecava em 3.24
    t = _transcript(
        [
            _w("contribui", 2.60, 3.04),
            _w("para", 3.04, 3.14),
            _w("um", 3.14, 3.29),
            _w("perfil", 3.24, 3.62),
            _w("criminal", 3.62, 4.00),
        ]
    )
    eventos = _karaoke(build_ass(t, "", 10.0, {**CFG, "karaoke_words": 3}))

    def seg(ts):
        h, m, s = ts.split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)

    for (_, end, _), (start, _, _) in zip(eventos, eventos[1:]):
        assert seg(end) <= seg(start) + 1e-6
