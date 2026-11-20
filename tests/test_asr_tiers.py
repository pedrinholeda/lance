"""Transcricao em dois niveis: triagem barata no candidato, ASR final so no clipe aprovado."""

from __future__ import annotations

import pytest

from lance import asr as asr_mod
from lance.asr import ASR

CFG = {"chain": ["openrouter"], "triage_chain": ["groq"], "language": "pt"}


@pytest.fixture
def chamadas(monkeypatch):
    feitas = []

    def fake_remote(self, wav, spec):
        feitas.append(spec["key_env"])
        return {"text": "oi", "segments": [{"start": 0, "end": 1, "text": "oi", "words": []}]}

    monkeypatch.setattr(asr_mod.ASR, "_remote", fake_remote)
    return feitas


def test_triagem_usa_a_cadeia_barata_e_o_clipe_a_final(monkeypatch, chamadas, tmp_path):
    monkeypatch.setenv("OPENROUTER_API_KEY", "x")
    monkeypatch.setenv("GROQ_API_KEY", "x")
    asr = ASR(CFG)
    assert asr.two_tier
    tri = asr.triage(tmp_path / "a.wav")
    fin = asr.transcribe(tmp_path / "b.wav")
    assert (tri["backend"], tri["tier"]) == ("groq", "triage")
    assert (fin["backend"], fin["tier"]) == ("openrouter", "final")
    assert chamadas == ["GROQ_API_KEY", "OPENROUTER_API_KEY"]


def test_sem_chave_de_triagem_vira_um_nivel_so(monkeypatch, chamadas, tmp_path):
    monkeypatch.setenv("OPENROUTER_API_KEY", "x")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    asr = ASR(CFG)
    assert not asr.two_tier
    out = asr.triage(tmp_path / "a.wav")
    assert (out["backend"], out["tier"]) == ("openrouter", "final")  # nao retranscreve depois


def test_triagem_igual_a_final_nao_conta_como_dois_niveis(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "x")
    asr = ASR({"chain": ["openrouter"], "triage_chain": ["openrouter"]})
    assert not asr.two_tier and asr.triage_chain == []


def test_so_triagem_configurada_ainda_transcreve(monkeypatch, chamadas, tmp_path):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "x")
    asr = ASR(CFG)
    assert asr and not asr.two_tier
    assert asr.triage(tmp_path / "a.wav")["tier"] == "triage"
