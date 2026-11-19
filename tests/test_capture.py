"""Captura: streamlink | ffmpeg como um par, e os comandos de cada lado.

O par e testado com dois processos Python de verdade no lugar do streamlink e do ffmpeg:
o que importa aqui e que um nao fica vivo quando o outro morre.
"""

from __future__ import annotations

import subprocess
import sys
import time

import pytest

from lance import capture
from lance.capture import PipedCapture, build_pipe_capture_cmd, build_streamlink_cmd
from lance.ring import RingBuffer


def test_streamlink_pula_anuncio_da_twitch():
    cmd = build_streamlink_cmd(["streamlink"], "https://www.twitch.tv/canal", "best")
    assert "--stdout" in cmd
    assert "--twitch-disable-ads" in cmd
    assert cmd[-2:] == ["https://www.twitch.tv/canal", "best"]


def test_flag_da_twitch_nao_vai_para_outras_plataformas():
    cmd = build_streamlink_cmd(["streamlink"], "https://www.youtube.com/@canal", "720p")
    assert "--twitch-disable-ads" not in cmd
    assert cmd[-2:] == ["https://www.youtube.com/@canal", "720p"]


def test_ffmpeg_le_do_stdin_e_grava_no_ring(tmp_path, monkeypatch):
    monkeypatch.setattr(capture, "find_exe", lambda name: name)
    ring = RingBuffer(tmp_path / "ring")
    cmd = build_pipe_capture_cmd(ring)
    assert cmd[cmd.index("-i") + 1] == "pipe:0"
    assert "-nostdin" in cmd  # teclado desligado: byte do video nao vira comando
    assert cmd[-len(ring.sink_args()) :] == ring.sink_args()


SLEEPER = [sys.executable, "-c", "import time; time.sleep(60)"]
EMITTER = [
    sys.executable,
    "-c",
    "import sys, time\nwhile True:\n    sys.stdout.write('x'); sys.stdout.flush(); time.sleep(0.05)",
]
READER = [sys.executable, "-c", "import sys\nwhile sys.stdin.read(1): pass"]


def _wait(cond, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False


@pytest.fixture
def pair(tmp_path):
    made = []

    def make(producer_cmd, consumer_cmd):
        pc = capture.start_piped_capture(producer_cmd, consumer_cmd, tmp_path / "capture.log")
        made.append(pc)
        return pc

    yield make
    for pc in made:
        pc.terminate()


def test_par_vivo_responde_none(pair):
    pc = pair(EMITTER, READER)
    time.sleep(0.3)
    assert pc.poll() is None


def test_streamlink_morre_e_o_ffmpeg_vai_junto(pair):
    pc = pair(EMITTER, READER)
    time.sleep(0.3)
    pc.producer.kill()
    assert _wait(lambda: pc.poll() is not None)
    assert pc.consumer.poll() is not None


def test_ffmpeg_morre_e_o_streamlink_vai_junto(pair):
    pc = pair(EMITTER, READER)
    time.sleep(0.3)
    pc.consumer.kill()
    assert _wait(lambda: pc.poll() is not None)
    assert pc.producer.poll() is not None


def test_terminate_encerra_os_dois(tmp_path):
    producer = subprocess.Popen(SLEEPER)
    consumer = subprocess.Popen(SLEEPER)
    PipedCapture(producer, consumer).terminate()
    assert producer.poll() is not None and consumer.poll() is not None
