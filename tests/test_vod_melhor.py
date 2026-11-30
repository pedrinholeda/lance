"""Cortar o que ja passou: sem chat nao e "ninguem reagiu", e o resultado se explica.

Na VOD de 3h39 do paulinholokobr (Kick, sem chat), o juiz deu 3 para 66 de 101 momentos
dizendo "chat zerado": o chat nao existia, mas chegava como "chat 0.00".
"""

from __future__ import annotations

from lance import classify


def test_sem_chat_o_juiz_sabe_que_nao_ha_chat():
    text = classify._user_prompt(None, {"loudness": 2.0, "flux": 1.0}, 10, 30)
    assert "chat 0.00" not in text
    assert "chat indisponivel" in text
    jev = classify._jev_state(None, {"loudness": 2.0}, 30, None)[0]
    assert "chat 0.00" not in jev and "chat indisponivel" in jev


def test_com_chat_continua_o_numero():
    text = classify._user_prompt(None, {"chat": 0.0, "loudness": 2.0}, 10, 30)
    assert "chat 0.00" in text
