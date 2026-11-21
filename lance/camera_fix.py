"""Camera errada num clipe pronto: mostra os rostos de um frame e refaz com o escolhido.

1. `clip_faces`: tira um frame do meio do corte (da fonte limpa guardada ao lado do clipe),
   acha os rostos e diz qual parece o streamer (pelas referencias) e qual e a camera atual.
2. `fix_camera`: monta a camera no rosto escolhido, guarda esse rosto como referencia do
   canal (os proximos clipes ja acham sozinhos) e refaz o clipe sem gastar API.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from pipeline import cvio
from pipeline.render import cam_box
from pipeline.util import find_exe, load_json, run, save_json

from . import faces
from .edit import cut_info, rerender, source_path

FRAME_SUFFIX = ".faces.jpg"


def _clip(db: Any, clip_id: int) -> tuple[Path, str, dict[str, Any]]:
    row = (
        db.conn()
        .execute(
            "SELECT c.path, s.slug FROM clips c LEFT JOIN streams s ON s.id = c.stream_id"
            " WHERE c.id=?",
            (clip_id,),
        )
        .fetchone()
    )
    if row is None or not row["path"]:
        raise ValueError(f"clipe #{clip_id} nao existe")
    path = Path(row["path"])
    record = load_json(path.with_suffix(".json"), {}) or {}
    if not record.get("edit") or not source_path(path).exists():
        raise ValueError("clipe sem fonte para editar (gerado antes desta versao)")
    return path, str(row["slug"] or "sem-canal"), record


def _frame(src: Path, at: float, out: Path) -> None:
    run(
        [
            find_exe("ffmpeg"),
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{max(0.0, at):.3f}",
            "-i",
            str(src),
            "-frames:v",
            "1",
            "-q:v",
            "3",
            str(out),
        ]
    )


def clip_faces(db: Any, work_dir: Path, clip_id: int) -> dict[str, Any]:
    path, slug, record = _clip(db, clip_id)
    state = record["edit"]
    info = cut_info(state)
    shot = path.with_suffix(FRAME_SUFFIX)
    _frame(source_path(path), (info["start"] + info["end"]) / 2, shot)
    img = cvio.imread(shot)
    if img is None:
        raise ValueError("nao deu para tirar um frame do clipe")
    H, W = img.shape[:2]
    refs = faces.Refs(faces.refs_dir(work_dir, slug))
    current = cam_box(state["face"]) if state.get("face") else None
    out = []
    for i, row in enumerate(faces.detect(img)):
        box = faces._box(row)
        out.append(
            {
                "i": i,
                "x": round(box["x"] / W, 4),
                "y": round(box["y"] / H, 4),
                "w": round(box["w"] / W, 4),
                "h": round(box["h"] / H, 4),
                "match": round(refs.score(img, row), 3) if refs else None,
                "current": bool(current and faces.inside(box, current)),
            }
        )
    return {
        "image": f"/media/{clip_id}{FRAME_SUFFIX}",
        "width": W,
        "height": H,
        "faces": out,
        "refs": len(refs.feats),
        "layout": state.get("layout"),
    }


def fix_camera(db: Any, work_dir: Path, clip_id: int, index: int) -> dict[str, Any]:
    path, slug, record = _clip(db, clip_id)
    try:
        published = json.loads(db.clip(clip_id)["published"] or "{}")
    except ValueError:
        published = {}
    if (published or {}).get("state") in ("done", "uploading"):
        raise ValueError("clipe ja publicado: edite antes de publicar")
    shot = path.with_suffix(FRAME_SUFFIX)
    img = cvio.imread(shot) if shot.exists() else None
    if img is None:
        raise ValueError("abra a escolha de rosto de novo: o frame sumiu")
    rows = faces.detect(img)
    if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(rows):
        raise ValueError("rosto nao existe neste frame")
    chosen = faces._box(rows[index])

    state = record["edit"]
    info = cut_info(state)
    tmp = path.parent / f"_faces_{clip_id}"
    try:
        frames = faces.grab_frames(
            source_path(path), info["start"], info["end"] - info["start"], 5, tmp
        )
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    H, W = img.shape[:2]
    saved = faces.Refs(faces.refs_dir(work_dir, slug)).add(img, chosen)
    old_face = state.get("face")
    if old_face and faces.inside(chosen, cam_box(old_face)):
        # o rosto escolhido ja e o da camera: a caixa fica (ela ja foi apertada nas bordas
        # da webcam); so a referencia nova entra
        new_face = old_face
    else:
        new_face = faces.face_dict(frames or [img], chosen, W, H)

    # camera nova no estado do clipe; clipe que saiu sem camera ganha o layout do template
    layout = state.get("layout") or "game"
    if layout == "game":
        layout = str((state.get("render") or {}).get("cam_layout") or "stack")
    state["face"] = new_face
    record["edit"] = state
    save_json(path.with_suffix(".json"), record)
    plan = rerender(db, clip_id, {"layout": layout})
    shot.unlink(missing_ok=True)
    return {**plan, "reference": saved.name if saved else None}
