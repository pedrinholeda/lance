"""O juiz recebe exemplos do que voce aprovou e rejeitou, e uma escala de nota.

Antes ele dava 7 para quase tudo (244 de 257 clipes revisados) e a nota nao separava nada.
"""

from __future__ import annotations

from lance import classify, prompts, taste


def _voted(db, stream_id, title, review, text="fala do clipe"):
    return db.add_clip(stream_id, score=7.0, path=None, review=review, title=title, text=text)


def test_exemplos_trazem_aprovados_e_rejeitados_da_live_primeiro(db, stream_id):
    other = db.add_stream("outra", "https://www.twitch.tv/outra", "twitch")
    _voted(db, other, "De outra live aprovado", "approved")
    _voted(db, stream_id, "Caiu do predio rindo", "approved", text="olha o tombo " * 40)
    _voted(db, stream_id, "Falou de comida", "rejected")
    _voted(db, stream_id, "Sem revisao", None)
    slug = db.conn().execute("SELECT slug FROM streams WHERE id=?", (stream_id,)).fetchone()[0]
    out = taste.examples(db, slug, per_side=1)
    assert "Caiu do predio rindo" in out and "Falou de comida" in out
    assert "De outra live" not in out  # a da propria live vem antes
    assert "Sem revisao" not in out
    assert len(out) < 800  # a fala vai cortada


def test_sem_voto_nao_manda_nada(db, stream_id):
    assert taste.examples(db, "ninguem") == ""


def test_exemplos_chegam_ao_juiz():
    class Spy:
        def __init__(self):
            self.user = ""

        def __bool__(self):
            return True

        def chat_json(self, system, user, *a, **k):
            self.user = user
            return {"score": 8, "keep": True}

    spy = Spy()
    classify.classify(spy, None, {}, 10, 30, context={"taste": "APROVADOS por ele: x"})
    assert "APROVADOS por ele: x" in spy.user


def test_prompt_tem_escala_de_nota():
    text = prompts.text("classify_system")
    assert "9-10" in text and "5-6" in text
