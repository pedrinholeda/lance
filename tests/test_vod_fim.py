"""VOD em arquivo para no fim: nao recomeca do zero nem repete clipes."""

from __future__ import annotations

import threading

from lance.worker import StreamWorker, is_file_source


class DeadProc:
    def poll(self):
        return 0


def _worker(source):
    w = object.__new__(StreamWorker)
    w.slug = "vod"
    w.source_override = source
    w.source_done = False
    w._proc = DeadProc()
    w.stop = threading.Event()
    w._backoff = 5.0
    return w


def test_arquivo_e_fonte_de_arquivo_lavfi_nao(tmp_path):
    vod = tmp_path / "vod.ts"
    vod.write_bytes(b"x")
    assert is_file_source(str(vod))
    assert not is_file_source("testsrc=size=1280x720:rate=30")
    assert not is_file_source(None)


def test_fim_do_arquivo_nao_reinicia_a_captura(tmp_path):
    vod = tmp_path / "vod.ts"
    vod.write_bytes(b"x")
    w = _worker(str(vod))
    w._ensure_capture()  # se tentasse reiniciar, cairia no ring/ffmpeg que nao existem aqui
    assert w.source_done
    assert isinstance(w._proc, DeadProc)


def test_arquivo_toca_uma_vez_e_loop_so_quando_pede(tmp_path, monkeypatch):
    from lance import capture
    from lance.capture import build_capture_cmd

    # o job de testes do CI nao tem ffmpeg; aqui so importa o comando montado
    monkeypatch.setattr(capture, "find_exe", lambda name: name)

    class Ring:
        def sink_args(self):
            return ["saida"]

    vod = str(tmp_path / "vod.ts")
    once = build_capture_cmd(Ring(), source=vod)
    assert "-stream_loop" not in once and vod in once
    looped = build_capture_cmd(Ring(), source="loop:" + vod)
    assert looped[looped.index("-stream_loop") + 1] == "-1" and vod in looped
