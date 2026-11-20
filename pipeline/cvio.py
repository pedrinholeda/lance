"""Leitura de arquivos pelo OpenCV que funciona em qualquer caminho.

No Windows, cv2.imread e cv2.FaceDetectorYN.create(caminho) falham calados quando o
caminho tem acento ou cedilha (C:\\Users\\Usuário\\...): o imread devolve None e o
detector levanta "Can't read ONNX file". Com isso a confirmacao da facecam nunca achava
rosto e todo clipe saia em layout "game". O Python abre esses caminhos sem problema,
entao lemos os bytes com numpy e entregamos o conteudo ao OpenCV.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def imread(path: Path | str, flags: int | None = None) -> Any:
    """Como cv2.imread, mas aceita qualquer caminho. None se nao der para ler."""
    import cv2
    import numpy as np

    try:
        data = np.fromfile(str(path), dtype=np.uint8)
    except OSError:
        return None
    if data.size == 0:
        return None
    return cv2.imdecode(data, cv2.IMREAD_COLOR if flags is None else flags)


def face_detector(
    model: Path | str,
    input_size: tuple[int, int] = (320, 320),
    score_threshold: float = 0.55,
    nms_threshold: float = 0.3,
    top_k: int = 5000,
) -> Any:
    """cv2.FaceDetectorYN a partir dos bytes do modelo, nao do caminho."""
    import cv2
    import numpy as np

    weights = np.fromfile(str(model), dtype=np.uint8)
    return cv2.FaceDetectorYN.create(
        "onnx",
        weights,
        np.empty(0, dtype=np.uint8),
        input_size,
        score_threshold,
        nms_threshold,
        top_k,
    )
