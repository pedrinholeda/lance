"""Camera pelo rosto do streamer (lance/faces.py) e a correcao na Revisao (camera_fix)."""

from __future__ import annotations

import json

import numpy as np
import pytest

from lance import faces


def test_rosto_dentro_da_caixa():
    face = {"x": 100, "y": 100, "w": 40, "h": 40}
    assert faces.inside(face, (80, 80, 100, 100))
    assert not faces.inside(face, (300, 80, 100, 100))
    assert faces.inside(face, {"x": 0, "y": 0, "w": 200, "h": 200})


def test_lados_achados_pelo_aperto():
    guess = {"x": 0, "y": 0, "w": 400, "h": 225}
    assert faces._sides_found(guess, dict(guess)) == 0
    assert faces._sides_found(guess, {"x": 20, "y": 0, "w": 360, "h": 200}) == 3


def _row(x, y, w, h):
    return np.array([x, y, w, h] + [0] * 10 + [0.9], dtype=np.float32)


def _fake_refs(scores):
    """Refs falsas: a semelhanca vem de uma tabela pela posicao x do rosto."""

    class R:
        feats = [1]

        def __bool__(self):
            return True

        def score(self, _img, row):
            return scores.get(int(row[0]), 0.0)

    return R()


def test_acha_o_streamer_entre_varios_rostos(monkeypatch):
    # o personagem do jogo no meio, o streamer no canto: so o canto parece com a referencia
    monkeypatch.setattr(
        faces, "detect", lambda img, score=0.8: [_row(800, 150, 150, 150), _row(170, 520, 50, 60)]
    )
    refs = _fake_refs({800: 0.07, 170: 0.95})
    found = faces.find_streamer([object()] * 3, refs)
    assert found["x"] == 170 and found["frames"] == 3 and found["similarity"] == 0.95


def test_parecido_em_um_frame_so_nao_muda_a_camera(monkeypatch):
    calls = iter([[_row(170, 520, 50, 60)], [], [], [], [], []])
    monkeypatch.setattr(faces, "detect", lambda img, score=0.8: next(calls))
    assert faces.find_streamer([object()] * 6, _fake_refs({170: 0.9})) is None


def test_ninguem_parecido_nao_acha(monkeypatch):
    monkeypatch.setattr(faces, "detect", lambda img, score=0.8: [_row(800, 150, 150, 150)])
    assert faces.find_streamer([object()] * 3, _fake_refs({800: 0.2})) is None


def test_camera_montada_no_rosto_pega_a_borda_da_webcam():
    # frame 1920x1080 com uma webcam desenhada (borda clara) no canto de baixo a esquerda e
    # um rosto pequeno dentro: o chute de 8x acha as bordas; o de 4,5x ficaria pequeno
    W, H = 1920, 1080
    rng = np.random.default_rng(1)
    imgs = []
    for _ in range(4):
        img = rng.integers(0, 60, (H, W, 3), dtype=np.uint8)  # "jogo" que muda
        img[440:640, 20:380] = 120  # webcam parada
        img[440:442, 20:380] = img[638:640, 20:380] = 255
        img[440:640, 20:22] = img[440:640, 378:380] = 255
        imgs.append(img)
    face = {"x": 170.0, "y": 500.0, "w": 48.0, "h": 60.0}
    out = faces.face_dict(imgs, face, W, H)
    box = out["box"]
    assert box["w"] > 300, box  # a webcam inteira, nao so o rosto
    assert box["x"] >= 18 and box["x"] + box["w"] <= 382, box
    assert out["provider"] == "rosto" and out["source_w"] == W
    assert 0 < box["face_cx"] < 1 and 0 < box["face_cy"] < 1


def test_referencias_guardam_o_rosto_e_limitam_as_automaticas(tmp_path, monkeypatch):
    monkeypatch.setattr(faces.Refs, "load", lambda self: None)
    refs = faces.Refs(tmp_path / "rostos" / "canal")
    img = np.zeros((1080, 1920, 3), dtype=np.uint8)
    for _ in range(faces.MAX_REFS + 3):
        refs.add(img, {"x": 100, "y": 100, "w": 50, "h": 60})
    saved = list((tmp_path / "rostos" / "canal").glob("auto_*.jpg"))
    assert len(saved) == faces.MAX_REFS


def test_sem_pasta_de_referencia_o_worker_nao_procura(tmp_path):
    from lance.worker import _camera_by_face

    class Cfg:
        work_dir = tmp_path

    assert _camera_by_face(Cfg(), "canal", tmp_path / "w.mp4", 0, 10, tmp_path) is None


def test_corrigir_camera_recusa_clipe_publicado(db, stream_id, tmp_path):
    from lance.camera_fix import fix_camera

    clip = tmp_path / "c.mp4"
    clip.write_bytes(b"x")
    clip.with_suffix(".src.mp4").write_bytes(b"x")
    clip.with_suffix(".json").write_text(
        json.dumps({"edit": {"layout": "stack"}}), encoding="utf-8"
    )
    cid = db.add_clip(stream_id, score=8.0, path=str(clip), published={"state": "done"})
    with pytest.raises(ValueError, match="publicado"):
        fix_camera(db, tmp_path, cid, 0)
