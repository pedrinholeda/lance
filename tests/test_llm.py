"""Roteador de LLM: parametro de raciocinio e resposta vazia.

No primeiro teste com conteudo real, o GLM 5.3 Flash devolveu JSON invalido em 5 de 13
chamadas: o raciocinio (obrigatorio nele) gastava todo o max_tokens e a resposta vinha
vazia. Com reasoning effort low, 4 de 4 chamadas de diagnostico voltaram certas.
"""

from __future__ import annotations

import pytest

from lance import llm
from lance.llm import LLMRouter, Provider


class _Resp:
    def __init__(self, data, status=200):
        self._data = data
        self.status_code = status
        self.text = str(data)

    def json(self):
        return self._data


def _ok(content='{"score": 7, "keep": true}', finish="stop"):
    return {
        "choices": [{"message": {"content": content}, "finish_reason": finish}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.0001},
    }


@pytest.fixture
def capture(monkeypatch):
    sent = []

    def fake_post(url, headers=None, json=None, timeout=None):
        sent.append(json)
        return _Resp(fake_post.reply)

    fake_post.reply = _ok()
    monkeypatch.setattr(llm.requests, "post", fake_post)
    monkeypatch.setenv("OPENROUTER_API_KEY", "chave-de-teste")
    return sent, fake_post


def _prov(**extra):
    return Provider(
        name="glm",
        kind="openai",
        base_url="https://openrouter.ai/api/v1",
        model="z-ai/glm-5.3-flash",
        key_env="OPENROUTER_API_KEY",
        **extra,
    )


def test_reasoning_configurado_vai_na_chamada(capture):
    sent, _ = capture
    out = LLMRouter([_prov(reasoning={"effort": "low"})]).chat_json("sys", "user")
    assert sent[0]["reasoning"] == {"effort": "low"}
    assert out["score"] == 7


def test_sem_reasoning_configurado_nada_e_enviado(capture):
    sent, _ = capture
    LLMRouter([_prov()]).chat_json("sys", "user")
    assert "reasoning" not in sent[0]


def test_resposta_vazia_por_limite_explica_o_motivo(capture):
    _, fake = capture
    fake.reply = _ok(content="", finish="length")
    router = LLMRouter([_prov()])
    with pytest.raises(RuntimeError) as err:
        router.chat_json("sys", "user")
    assert "raciocinio" in str(err.value)
