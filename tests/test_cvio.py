"""OpenCV lendo arquivo em caminho com acento (C:\\Users\\Usuário no Windows).

cv2.imread e cv2.FaceDetectorYN.create(caminho) falham calados nesses caminhos no
Windows; com isso a confirmacao da facecam nunca achava rosto. Os testes usam uma pasta
com acento de proposito.
"""

from __future__ import annotations

import shutil

import numpy as np
import pytest

from pipeline import cvio
from pipeline.util import ROOT

cv2 = pytest.importorskip("cv2")


@pytest.fixture
def pasta_com_acento(tmp_path):
    pasta = tmp_path / "Usuário" / "lançamento"
    pasta.mkdir(parents=True)
    return pasta


def test_imread_le_imagem_em_caminho_com_acento(pasta_com_acento):
    img = np.zeros((40, 60, 3), dtype=np.uint8)
    img[:, :30] = (0, 0, 255)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    path = pasta_com_acento / "quadro.jpg"
    buf.tofile(str(path))

    lida = cvio.imread(path)
    assert lida is not None and lida.shape == (40, 60, 3)
    cinza = cvio.imread(path, cv2.IMREAD_GRAYSCALE)
    assert cinza is not None and cinza.shape == (40, 60)


def test_imread_de_arquivo_que_nao_existe_devolve_none(pasta_com_acento):
    assert cvio.imread(pasta_com_acento / "nao-existe.jpg") is None


def test_detector_de_rosto_carrega_de_caminho_com_acento(pasta_com_acento):
    modelo = ROOT / "models" / "yunet.onnx"
    if not modelo.exists():
        pytest.skip("modelo YuNet nao baixado (python lance.py doctor baixa)")
    copia = pasta_com_acento / "yunet.onnx"
    shutil.copyfile(modelo, copia)

    det = cvio.face_detector(copia, (64, 64))
    det.setInputSize((64, 64))
    _n, faces = det.detect(np.zeros((64, 64, 3), dtype=np.uint8))
    assert faces is None or len(faces) == 0  # imagem preta: carrega e roda, sem rosto
