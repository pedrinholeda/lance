"""Camera do streamer pelo rosto dele, nao so pela posicao.

A deteccao da facecam (Jev ou YuNet) acha "uma webcam". Em react, cutscene com rosto ou
cam trocada de lugar, ela pode pegar a pessoa errada. Aqui o rosto do streamer e
reconhecido (OpenCV SFace) a partir de fotos de referencia por canal, em
`<work_dir>/rostos/<slug>/`. Quem corrige a camera na Revisao escolhe o rosto certo, e
esse rosto vira mais uma referencia: cada correcao ensina o sistema.

Ideia do livecut-ai (MIT). Tudo local: nao gasta API.
"""

from __future__ import annotations

import hashlib
import statistics
import threading
import time
from pathlib import Path
from typing import Any

from pipeline import cvio
from pipeline.util import ROOT, find_exe, log, run

from .facecam import _cv, _probe_size, ensure_model, refine_box

SFACE_URL = (
    "https://github.com/opencv/opencv_zoo/raw/main/models/"
    "face_recognition_sface/face_recognition_sface_2021dec.onnx"
)
SFACE_SHA256 = "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79"
SFACE_PATH = ROOT / "models" / "sface.onnx"

# similaridade (cosseno) minima para "e o streamer"; o SFace recomenda 0,363
MATCH = 0.40
# rosto menor que isso (fracao da area do frame) e plateia, avatar ou ruido
MIN_FACE_AREA = 0.0008
# resolucao nativa ate 1080p: rosto de webcam tem ~50px e some se o frame encolher
DETECT_W = 1920
IMG_EXT = {".jpg", ".jpeg", ".png", ".webp"}
MAX_REFS = 12

_lock = threading.Lock()
_recognizer: Any = None


def ensure_sface() -> Path | None:
    """Modelo SFace (~37 MB), baixado uma vez e conferido por SHA-256."""
    if SFACE_PATH.exists() and SFACE_PATH.stat().st_size > 1_000_000:
        return SFACE_PATH
    try:
        import requests

        log("[rosto] baixando modelo SFace (~37 MB)")
        resp = requests.get(SFACE_URL, timeout=180)
        resp.raise_for_status()
        if hashlib.sha256(resp.content).hexdigest() != SFACE_SHA256:
            log("[rosto] modelo baixado com hash diferente do esperado -> descartado")
            return None
        SFACE_PATH.parent.mkdir(parents=True, exist_ok=True)
        SFACE_PATH.write_bytes(resp.content)
        return SFACE_PATH
    except Exception as exc:
        log(f"[rosto] modelo indisponivel ({exc}) -> reconhecimento desligado")
        return None


def _recog() -> Any:
    """FaceRecognizerSF a partir dos bytes (caminho com acento quebra o OpenCV no Windows)."""
    global _recognizer
    if _recognizer is None:
        import numpy as np

        model = ensure_sface()
        if model is None:
            return None
        cv2 = _cv()
        weights = np.fromfile(str(model), dtype=np.uint8)
        try:
            _recognizer = cv2.FaceRecognizerSF.create("onnx", weights, np.empty(0, dtype=np.uint8))
        except (TypeError, cv2.error):
            _recognizer = cv2.FaceRecognizerSF.create(str(model), "")
    return _recognizer


def refs_dir(work_dir: Path, slug: str) -> Path:
    return Path(work_dir) / "rostos" / slug.lower()


def detect(img: Any, score: float = 0.8) -> list[Any]:
    """Linhas YuNet [x,y,w,h, 5 pontos, score] em pixels da imagem, sem rosto minusculo."""
    model = ensure_model()
    if model is None or img is None:
        return []
    cv2 = _cv()
    H, W = img.shape[:2]
    k = DETECT_W / W if W > DETECT_W else 1.0
    small = cv2.resize(img, (int(W * k), int(H * k))) if k != 1.0 else img
    h, w = small.shape[:2]
    det = cvio.face_detector(model, (w, h), score, 0.3, 5000)
    det.setInputSize((w, h))
    _n, found = det.detect(small)
    rows = []
    for row in found if found is not None else []:
        if row[2] * row[3] < MIN_FACE_AREA * w * h:
            continue
        out = row.copy()
        out[:14] = out[:14] / k  # caixa e 5 pontos de volta para o tamanho original
        rows.append(out)
    return rows


def feature(img: Any, row: Any) -> Any:
    rec = _recog()
    if rec is None:
        return None
    with _lock:
        aligned = rec.alignCrop(img, row)
        return rec.feature(aligned).copy()


def similarity(a: Any, b: Any) -> float:
    rec = _recog()
    cv2 = _cv()
    with _lock:
        return float(rec.match(a, b, cv2.FaceRecognizerSF_FR_COSINE))


class Refs:
    """Fotos de referencia de um canal (as que voce poe e as salvas pelas correcoes)."""

    def __init__(self, folder: Path):
        self.dir = Path(folder)
        self.feats: list[Any] = []
        self.load()

    def load(self) -> None:
        self.feats = []
        if not self.dir.is_dir():
            return
        for p in sorted(self.dir.iterdir()):
            if p.suffix.lower() not in IMG_EXT:
                continue
            img = cvio.imread(p)
            rows = detect(img, score=0.6)
            if not rows:
                log(f"[rosto] sem rosto na foto de referencia {p.name}")
                continue
            biggest = max(rows, key=lambda r: r[2] * r[3])
            f = feature(img, biggest)
            if f is not None:
                self.feats.append(f)

    def __bool__(self) -> bool:
        return bool(self.feats)

    def score(self, img: Any, row: Any) -> float:
        if not self.feats:
            return 0.0
        f = feature(img, row)
        if f is None:
            return 0.0
        return max(similarity(f, r) for r in self.feats)

    def add(self, img: Any, box: dict[str, float]) -> Path | None:
        """Guarda o rosto escolhido (com folga em volta) como nova referencia."""
        cv2 = _cv()
        H, W = img.shape[:2]
        pad = 0.6
        x0 = int(max(0, box["x"] - box["w"] * pad))
        y0 = int(max(0, box["y"] - box["h"] * pad))
        x1 = int(min(W, box["x"] + box["w"] * (1 + pad)))
        y1 = int(min(H, box["y"] + box["h"] * (1 + pad)))
        crop = img[y0:y1, x0:x1]
        if crop.size == 0:
            return None
        self.dir.mkdir(parents=True, exist_ok=True)
        # as automaticas mais antigas saem: referencia demais deixa tudo mais lento
        autos = sorted(self.dir.glob("auto_*.jpg"))
        for old in autos[: max(0, len(autos) - (MAX_REFS - 1))]:
            old.unlink(missing_ok=True)
        ok, buf = cv2.imencode(".jpg", crop)
        if not ok:
            return None
        # nanossegundos e conferencia: duas correcoes no mesmo milissegundo nao se sobrescrevem
        stamp = time.time_ns()
        out = self.dir / f"auto_{stamp}.jpg"
        while out.exists():
            stamp += 1
            out = self.dir / f"auto_{stamp}.jpg"
        out.write_bytes(buf.tobytes())
        self.load()
        return out


def _box(row: Any) -> dict[str, float]:
    return {"x": float(row[0]), "y": float(row[1]), "w": float(row[2]), "h": float(row[3])}


def find_streamer(imgs: list[Any], refs: Refs, min_share: float = 0.34) -> dict[str, Any] | None:
    """Rosto do streamer nos frames, pelas referencias. Mediana das caixas reconhecidas.

    Precisa aparecer em pelo menos min_share dos frames: um frame parecido por acaso nao
    muda a camera.
    """
    if not refs or not imgs:
        return None
    hits: list[tuple[dict[str, float], float]] = []
    for img in imgs:
        best: tuple[float, Any] | None = None
        for row in detect(img):
            s = refs.score(img, row)
            if s >= MATCH and (best is None or s > best[0]):
                best = (s, row)
        if best:
            hits.append((_box(best[1]), best[0]))
    if len(hits) < max(1, round(min_share * len(imgs))):
        return None
    face = {k: statistics.median(h[0][k] for h in hits) for k in ("x", "y", "w", "h")}
    return {**face, "similarity": round(max(h[1] for h in hits), 3), "frames": len(hits)}


def inside(face: dict[str, float], box: tuple[int, int, int, int] | dict[str, float]) -> bool:
    """O centro do rosto cai dentro da caixa da camera?"""
    if isinstance(box, dict):
        bx, by, bw, bh = box["x"], box["y"], box["w"], box["h"]
    else:
        bx, by, bw, bh = box
    cx, cy = face["x"] + face["w"] / 2, face["y"] + face["h"] / 2
    return bx <= cx <= bx + bw and by <= cy <= by + bh


# chutes de tamanho da webcam (x a largura do rosto): webcam grande com rosto pequeno
# precisa de 8x; o refine_box so aperta, entao chute pequeno demais nunca cresce
GUESS_MULTS = (4.5, 6.0, 8.0)


def _guess(face: dict[str, float], mult: float, W: int, H: int) -> dict[str, float]:
    """Webcam 16:9 em volta do rosto, com o rosto um pouco acima do meio."""
    cw = min(float(W), face["w"] * mult)
    ch = min(float(H), cw * 9 / 16)
    gx = min(max(0.0, face["x"] + face["w"] / 2 - cw / 2), W - cw)
    gy = min(max(0.0, face["y"] + face["h"] * 0.5 - ch * 0.45), H - ch)
    return {"x": gx, "y": gy, "w": cw, "h": ch}


def _sides_found(guess: dict[str, float], box: dict[str, float], k: float = 0.02) -> int:
    """Quantos lados o refine_box apertou: cada um e uma borda de webcam achada."""
    dx, dy = k * guess["w"], k * guess["h"]
    return sum(
        (
            box["x"] - guess["x"] > dx,
            box["y"] - guess["y"] > dy,
            (guess["x"] + guess["w"]) - (box["x"] + box["w"]) > dx,
            (guess["y"] + guess["h"]) - (box["y"] + box["h"]) > dy,
        )
    )


def face_dict(imgs: list[Any], face: dict[str, float], W: int, H: int) -> dict[str, Any]:
    """O dict de facecam que o render usa, montado em volta de um rosto escolhido.

    Tres chutes de webcam 16:9 (4,5x, 6x e 8x a largura do rosto), cada um apertado nas
    bordas de verdade pelo refine_box; fica o que achou mais bordas (empate: o menor, que
    leva menos jogo junto). Sem borda nenhuma, o de 4,5x, que ja mostra o rosto com folga.
    """
    cv2 = _cv()
    grays = [cv2.cvtColor(i, cv2.COLOR_BGR2GRAY) for i in imgs if i is not None]
    best: tuple[int, dict[str, float]] | None = None
    for mult in GUESS_MULTS:
        guess = _guess(face, mult, W, H)
        box = refine_box(grays, guess, face) if grays else dict(guess)
        found = _sides_found(guess, box)
        if best is None or found > best[0]:
            best = (found, box)
    box = best[1] if best else _guess(face, GUESS_MULTS[0], W, H)
    box = {k: round(float(v), 1) for k, v in box.items()}
    box["face_cx"] = round((face["x"] + face["w"] / 2 - box["x"]) / box["w"], 3)
    box["face_cy"] = round((face["y"] + face["h"] / 2 - box["y"]) / box["h"], 3)
    side = min(face["w"] * 2.6, float(W), float(H))
    sx = min(max(0.0, face["x"] + face["w"] / 2 - side / 2), W - side)
    sy = min(max(0.0, face["y"] + face["h"] / 2 - side / 2), H - side)
    return {
        "x": round(sx, 1),
        "y": round(sy, 1),
        "w": round(side, 1),
        "h": round(side, 1),
        "box": box,
        "source_w": W,
        "source_h": H,
        "face_px": round(face["w"], 1),
        "provider": "rosto",
        "detected_at": time.time(),
    }


def grab_frames(video: Path, start_s: float, dur_s: float, n: int, out_dir: Path) -> list[Any]:
    """n frames espalhados no trecho, como imagens BGR (via ffmpeg, sem seek do OpenCV)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("g*.jpg"):
        old.unlink(missing_ok=True)
    step = max(0.3, dur_s / max(1, n))
    run(
        [
            find_exe("ffmpeg"),
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{max(0.0, start_s + step / 2):.3f}",
            "-t",
            f"{max(0.3, dur_s):.3f}",
            "-i",
            str(video),
            "-vf",
            f"fps=1/{step:.3f}",
            "-frames:v",
            str(n),
            "-q:v",
            "2",
            str(out_dir / "g%03d.jpg"),
        ]
    )
    imgs = [cvio.imread(p) for p in sorted(out_dir.glob("g*.jpg"))]
    return [i for i in imgs if i is not None]


def locate(
    video: Path, start_s: float, dur_s: float, refs: Refs, tmp: Path, samples: int = 5
) -> dict[str, Any] | None:
    """Facecam do trecho montada no rosto do streamer, ou None se ele nao aparece."""
    if not refs:
        return None
    imgs = grab_frames(video, start_s, dur_s, samples, tmp)
    face = find_streamer(imgs, refs)
    if face is None:
        return None
    W, H = _probe_size(video)
    out = face_dict(imgs, face, W, H)
    out["similarity"] = face["similarity"]
    return out
