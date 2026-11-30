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


def test_resumo_explica_por_que_saiu_pouco_clipe(db, stream_id):
    from lance import vod

    db.add_candidate(stream_id=stream_id, slug="x", peak_ts=1, score=6.2, keep=0, ts=50)  # antes
    t0 = 100.0
    for score, clip in ((6.2, None), (4.0, None), (7.5, 9), (3.0, None)):
        db.add_candidate(
            stream_id=stream_id, slug="x", peak_ts=1, score=score, keep=0, ts=t0 + 1, clip_id=clip
        )
    s = vod.summary(db, stream_id, since=t0, min_score=7.0)
    assert s == {"judged": 4, "best": 7.5, "min_score": 7.0}
    assert "4 momentos julgados" in vod.result_text({**s, "clips": 1})
    nada = vod.result_text({"judged": 15, "best": 6.2, "min_score": 7.0, "clips": 0})
    assert "nenhum passou da nota mínima 7" in nada and "6.2" in nada
    assert "nenhum momento" in vod.result_text(
        {"judged": 0, "best": None, "min_score": 7.0, "clips": 0}
    )


def test_juiz_da_vod_recebe_o_seu_gosto_e_o_jogo(tmp_path, monkeypatch):
    """Os votos da Revisao so chegavam ao juiz da live; a VOD julgava sem eles."""
    import json

    import lance.asr
    import lance.llm
    import lance.worker
    from lance import vod
    from lance.db import DB
    from pipeline.config import DEFAULTS, Config

    data = json.loads(json.dumps(DEFAULTS))
    data["work_dir"] = str(tmp_path / "work")
    cfg = Config(data)
    db = DB(tmp_path / "work" / "lance.db")
    sid = db.add_stream("cellbit", "https://www.twitch.tv/cellbit", "twitch")
    db.add_clip(sid, score=7.0, review="approved", title="Achou o corpo no porao", text="olha")
    video = tmp_path / "vod.mp4"
    video.write_bytes(b"x")
    info = {
        "id": "1",
        "title": "Live",
        "uploader_id": "cellbit",
        "duration": 100,
        "timestamp": 5000,
    }
    monkeypatch.setattr(
        vod,
        "download",
        lambda url, dest, progress, **kw: (video, {**info, "categories": ["GTA VI"]}),
    )
    monkeypatch.setattr(vod, "load_chat", lambda url, base: None)
    monkeypatch.setattr(lance.llm, "router_from_config", lambda c: None)
    monkeypatch.setattr(lance.asr, "ASR", lambda c: None)
    seen = []
    monkeypatch.setattr(
        lance.worker, "process_cycle", lambda **kw: seen.append(kw["context"]) or []
    )

    job = vod.run_import(cfg, db, "https://www.twitch.tv/videos/1")
    assert "Achou o corpo no porao" in seen[0]["taste"]
    assert seen[0]["category"] == "GTA VI"
    assert job["result"] == "nenhum momento chamou atenção no áudio"
