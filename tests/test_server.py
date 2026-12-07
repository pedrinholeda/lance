"""Painel: barra CSRF e DNS rebinding, e trava os campos que desviariam a chave de API.

Sobe o servidor de verdade numa porta livre e faz as requisicoes que um site malicioso
faria a partir do navegador de quem tem o painel aberto.
"""

from __future__ import annotations

import http.client
import json
import threading

import pytest

from lance.auth import Auth
from lance.server import _handler, _Server, host_allowed, protected_changes, same_origin
from pipeline.config import DEFAULTS, Config


@pytest.fixture
def panel(tmp_path, db, monkeypatch):
    # o painel grava onde LANCE_CONFIG aponta: a pasta do teste
    monkeypatch.setenv("LANCE_CONFIG", str(tmp_path / "config.json"))
    monkeypatch.delenv("LANCE_PANEL_HOSTS", raising=False)
    data = json.loads(json.dumps(DEFAULTS))
    data["work_dir"] = str(tmp_path / "work")
    data["out_dir"] = str(tmp_path / "out")
    (tmp_path / "config.json").write_text(json.dumps(data), encoding="utf-8")
    cfg = Config(data)
    auth = Auth(tmp_path / "panel_auth.json")

    httpd = _Server(("127.0.0.1", 0), _handler(cfg, db, auth))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    port = httpd.server_address[1]

    def request(method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        hdrs = {"Host": f"127.0.0.1:{port}"}
        hdrs.update(headers or {})
        payload = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
        conn.request(method, path, body=payload, headers=hdrs)
        resp = conn.getresponse()
        out = resp.status, resp.read(), dict(resp.getheaders())
        conn.close()
        return out

    yield {"request": request, "port": port, "cfg": cfg, "root": tmp_path, "auth": auth}
    httpd.shutdown()
    httpd.server_close()


JSON = {"Content-Type": "application/json"}


def test_uso_normal_continua_funcionando(panel):
    origin = {"Origin": f"http://127.0.0.1:{panel['port']}"}
    status, _, _ = panel["request"]("GET", "/api/state")
    assert status == 200
    status, body, _ = panel["request"](
        "POST", "/api/streams", {"url": "https://www.twitch.tv/canal"}, {**JSON, **origin}
    )
    assert status == 200 and json.loads(body)["ok"]


def test_dns_rebinding_e_barrado(panel):
    # o site do atacante resolve evil.example para 127.0.0.1: o navegador manda o nome dele
    status, _, _ = panel["request"]("GET", "/api/config", headers={"Host": "evil.example:8787"})
    assert status == 403


def test_post_de_outro_site_e_barrado(panel):
    status, _, _ = panel["request"](
        "POST",
        "/api/streams",
        {"url": "https://www.twitch.tv/canal"},
        {**JSON, "Origin": "https://evil.example"},
    )
    assert status == 403


def test_post_sem_json_e_barrado(panel):
    # text/plain e o formato que um formulario ou fetch "simples" de outro site consegue mandar
    status, _, _ = panel["request"](
        "POST",
        "/api/streams",
        b'{"url":"https://www.twitch.tv/canal"}',
        {"Content-Type": "text/plain"},
    )
    assert status == 415


def test_trocar_endpoint_do_llm_e_recusado(panel):
    current = panel["cfg"].data
    payload = json.loads(json.dumps(current))
    payload["llm"]["providers"] = [
        {
            "name": "x",
            "kind": "openai",
            "base_url": "https://evil.example/v1",
            "model": "m",
            "key_env": "OPENROUTER_API_KEY",
        }
    ]
    before = (panel["root"] / "config.json").read_text(encoding="utf-8")
    status, body, _ = panel["request"]("POST", "/api/config", payload, JSON)
    assert status == 400 and "llm" in json.loads(body)["error"]
    assert (panel["root"] / "config.json").read_text(encoding="utf-8") == before


def test_salvar_config_inteira_sem_mexer_no_protegido_funciona(panel):
    # a pagina de configuracoes manda a config toda, com llm igual ao atual
    payload = json.loads(json.dumps(panel["cfg"].data))
    payload["moments"]["peak_z"] = 1.7
    status, _, _ = panel["request"]("POST", "/api/config", payload, JSON)
    assert status == 200
    saved = json.loads((panel["root"] / "config.json").read_text(encoding="utf-8"))
    assert saved["moments"]["peak_z"] == 1.7


def test_campos_da_tela_configuracoes_ficam_na_faixa(panel):
    # a tela nova manda so o que mudou; numero fora da faixa e enum errado nao passam
    payload = {
        "render": {"hook_s": -3, "preset": "placebo"},
        "branding": {"end_card_s": 99, "cta_position": "lado"},
        "publish": {"max_attempts": 0},
        "pricing": {"daily_alert_usd": -1},
        "classify": {"jev": {"min_event": 5}},
    }
    status, _, _ = panel["request"]("POST", "/api/config", payload, JSON)
    assert status == 200
    saved = json.loads((panel["root"] / "config.json").read_text(encoding="utf-8"))
    assert saved["render"]["hook_s"] == 1
    assert saved["render"]["preset"] != "placebo"
    assert saved["branding"]["end_card_s"] == 5
    assert saved["branding"]["cta_position"] != "lado"
    assert saved["publish"]["max_attempts"] == 1
    assert saved["pricing"]["daily_alert_usd"] == 0
    assert saved["classify"]["jev"]["min_event"] == 1
    # o resto da config continua la
    assert saved["moments"]["peak_z"] == panel["cfg"].data["moments"]["peak_z"]


def test_respostas_nao_podem_ir_para_iframe(panel):
    _, _, headers = panel["request"]("GET", "/login")
    assert headers.get("X-Frame-Options") == "DENY"
    assert headers.get("X-Content-Type-Options") == "nosniff"


def test_com_senha_api_exige_sessao(panel):
    panel["auth"].set_password("segredo-forte")
    status, _, _ = panel["request"]("GET", "/api/state")
    assert status == 401


@pytest.mark.parametrize(
    ("host", "auth_on", "extra", "ok"),
    [
        ("127.0.0.1:8787", False, "", True),
        ("localhost:8787", False, "", True),
        ("[::1]:8787", False, "", True),
        ("evil.example", False, "", False),
        ("192.168.0.10:8787", True, "", True),  # com senha, rede local funciona
        ("painel.exemplo.com", False, "painel.exemplo.com", True),
        ("evil.example", True, "painel.exemplo.com", False),  # lista definida vale mesmo com senha
    ],
)
def test_host_allowed(monkeypatch, host, auth_on, extra, ok):
    monkeypatch.setenv("LANCE_PANEL_HOSTS", extra)
    assert host_allowed(host, auth_on) is ok


def test_same_origin():
    host = "127.0.0.1:8787"
    assert same_origin("http://127.0.0.1:8787", None, host)
    assert same_origin(None, "http://127.0.0.1:8787/settings", host)
    assert same_origin(None, None, host)  # curl, script: nao e navegador
    assert not same_origin("https://evil.example", None, host)
    assert not same_origin("null", None, host)


def test_protected_changes_so_acusa_mudanca():
    current = {"llm": {"providers": [1]}, "out_dir": "out", "moments": {"peak_z": 1.3}}
    assert protected_changes(current, {"llm": {"providers": [1]}, "moments": {"peak_z": 2}}) == []
    assert protected_changes(current, {"out_dir": "/"}) == ["out_dir"]
    assert protected_changes(current, {"asr": {"base_urls": {"groq": "https://x"}}}) == [
        "asr.base_urls"
    ]


def test_video_atende_range_para_o_player_poder_pular(panel, db, stream_id):
    out = panel["root"] / "out"
    out.mkdir(parents=True, exist_ok=True)
    video = out / "clip.mp4"
    video.write_bytes(bytes(range(256)) * 4)  # 1024 bytes
    clip_id = db.add_clip(stream_id, path=str(video), score=8.0)

    status, body, headers = panel["request"]("GET", f"/media/{clip_id}.mp4")
    assert status == 200 and len(body) == 1024
    assert headers.get("Accept-Ranges") == "bytes"

    status, body, headers = panel["request"](
        "GET", f"/media/{clip_id}.mp4", headers={"Range": "bytes=100-199"}
    )
    assert status == 206
    assert body == (bytes(range(256)) * 4)[100:200]
    assert headers.get("Content-Range") == "bytes 100-199/1024"

    status, _, headers = panel["request"](
        "GET", f"/media/{clip_id}.mp4", headers={"Range": "bytes=5000-"}
    )
    assert status == 416 and headers.get("Content-Range") == "bytes */1024"


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (None, None),
        ("bytes=0-99", (0, 99)),
        ("bytes=900-", (900, 999)),
        ("bytes=-100", (900, 999)),
        ("bytes=950-5000", (950, 999)),  # fim alem do arquivo e cortado
        ("bytes=1000-", "invalid"),
        ("bytes=abc", None),
        ("items=0-1", None),
    ],
)
def test_parse_range(header, expected):
    from lance.server import parse_range

    assert parse_range(header, 1000) == expected


def test_editar_frases_pelo_painel(panel, db, stream_id, monkeypatch):
    from lance import edit

    out = panel["root"] / "out"
    out.mkdir(parents=True, exist_ok=True)
    clip = out / "clip.mp4"
    clip.write_bytes(b"video")
    edit.source_path(clip).write_bytes(b"fonte")
    state = {"hook": "VELHO", "clip_len": 10.0, "render": {}, "branding": {"cta": "SEGUE"}}
    clip.with_suffix(".json").write_text(json.dumps({"edit": state}))
    clip_id = db.add_clip(stream_id, path=str(clip), score=8.0, hook="VELHO")
    monkeypatch.setattr(edit, "render_clip", lambda *a, **k: a[3].write_bytes(b"novo"))
    monkeypatch.setattr(edit, "make_thumb", lambda p: None)
    origin = {**JSON, "Origin": f"http://127.0.0.1:{panel['port']}"}

    status, body, _ = panel["request"](
        "POST", f"/api/clip/{clip_id}/edit", {"hook": "NOVO", "show_cta": False}, origin
    )
    assert status == 200 and json.loads(body)["hook"] == "NOVO"
    assert db.clip(clip_id)["hook"] == "NOVO"

    status, body, _ = panel["request"]("POST", f"/api/clip/{clip_id}/edit", {"hook": 1}, origin)
    assert status == 400 and not json.loads(body)["ok"]
    # de outro site continua barrado, como todo POST
    status, _, _ = panel["request"](
        "POST",
        f"/api/clip/{clip_id}/edit",
        {"hook": "x"},
        {**JSON, "Origin": "https://evil.example"},
    )
    assert status == 403


def test_cadastrar_live_com_idioma_e_trocar_depois(panel, db):
    origin = {"Origin": f"http://127.0.0.1:{panel['port']}"}
    body = {"url": "https://www.twitch.tv/speed", "spoken_lang": "en", "caption_lang": "pt"}
    status, out, _ = panel["request"]("POST", "/api/streams", body, {**JSON, **origin})
    assert status == 200, out
    slug = json.loads(out)["slug"]

    _, state, _ = panel["request"]("GET", "/api/state")
    state = json.loads(state)
    live = next(s for s in state["streams"] if s["slug"] == slug)
    assert (live["spoken_lang"], live["caption_lang"]) == ("en", "pt")
    assert "pt" in state["options"]["langs"] and "default" in state["options"]["templates"]

    # vazio volta ao padrao do config: legenda igual a live
    status, _, _ = panel["request"](
        "POST", f"/api/streams/{slug}/options", {"caption_lang": ""}, {**JSON, **origin}
    )
    assert status == 200
    row = db.conn().execute("SELECT * FROM streams WHERE slug=?", (slug,)).fetchone()
    assert row["caption_lang"] is None


def test_idioma_ou_template_desconhecido_e_recusado(panel):
    origin = {"Origin": f"http://127.0.0.1:{panel['port']}"}
    for extra in ({"spoken_lang": "klingon"}, {"template": "nao-existe"}):
        status, out, _ = panel["request"](
            "POST",
            "/api/streams",
            {"url": "https://www.twitch.tv/canal", **extra},
            {**JSON, **origin},
        )
        assert status == 400 and not json.loads(out)["ok"]


def test_remover_live_e_apagar_clipe_pelo_painel(panel, db, stream_id, tmp_path):
    origin = {"Origin": f"http://127.0.0.1:{panel['port']}"}
    mp4 = tmp_path / "c.mp4"
    mp4.write_bytes(b"x")
    cid = db.add_clip(stream_id, path=str(mp4), score=7.0)

    status, out, _ = panel["request"]("POST", f"/api/clip/{cid}/delete", {}, {**JSON, **origin})
    assert status == 200 and json.loads(out)["ok"]
    assert db.clip(cid) is None and not mp4.exists()
    status, out, _ = panel["request"]("POST", f"/api/clip/{cid}/delete", {}, {**JSON, **origin})
    assert status == 400

    status, _, _ = panel["request"]("POST", "/api/streams/canal/remove", {}, {**JSON, **origin})
    assert status == 200
    _, state, _ = panel["request"]("GET", "/api/state")
    assert all(s["slug"] != "canal" for s in json.loads(state)["streams"])


def test_apagar_clipe_de_outro_site_e_barrado(panel, db, stream_id, tmp_path):
    mp4 = tmp_path / "c.mp4"
    mp4.write_bytes(b"x")
    cid = db.add_clip(stream_id, path=str(mp4), score=7.0)
    status, _, _ = panel["request"](
        "POST", f"/api/clip/{cid}/delete", {}, {**JSON, "Origin": "http://evil.example"}
    )
    assert status == 403 and mp4.exists()


def test_painel_novo_em_app_com_csp_e_sem_sair_da_pasta(panel, tmp_path, monkeypatch):
    import lance.server as srv

    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<div id=root></div>", encoding="utf-8")
    (dist / "assets" / "index-abc.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "segredo.txt").write_text("nao", encoding="utf-8")
    monkeypatch.setattr(srv, "WEB_DIST", dist)

    status, body, headers = panel["request"]("GET", "/app/")
    assert status == 200 and b"root" in body
    assert "script-src 'self'" in headers.get("Content-Security-Policy", "")
    status, body, headers = panel["request"]("GET", "/app/assets/index-abc.js")
    assert status == 200 and "immutable" in headers["Cache-Control"]
    assert headers["Content-Type"].startswith("text/javascript")
    # tentar sair de web/dist cai no index, nunca no arquivo de fora
    status, body, _ = panel["request"]("GET", "/app/..%2Fsegredo.txt")
    assert b"nao" not in body


def test_painel_novo_nao_compilado_explica_como_compilar(panel, tmp_path, monkeypatch):
    import lance.server as srv

    monkeypatch.setattr(srv, "WEB_DIST", tmp_path / "nada")
    status, body, _ = panel["request"]("GET", "/app")
    assert status == 200 and b"npm run build" in body


def test_painel_novo_exige_login_com_senha(panel):
    panel["auth"].set_password("senha-forte-123")
    status, _, headers = panel["request"]("GET", "/app/")
    assert status in (302, 303) and headers.get("Location", "").endswith("/login")


def test_rota_de_candidatos(panel, db, stream_id):
    db.add_candidate(stream_id=stream_id, slug="canal", score=7.5, keep=True, why="reacao forte")
    status, body, _ = panel["request"]("GET", "/api/candidates?limit=5")
    assert status == 200
    assert json.loads(body)["candidates"][0]["why"] == "reacao forte"


def test_revisar_clipe_pelo_painel(panel, db, stream_id):
    origin = {"Origin": f"http://127.0.0.1:{panel['port']}"}
    cid = db.add_clip(stream_id, score=7.5, path="c.mp4")
    status, body, _ = panel["request"](
        "POST", f"/api/clip/{cid}/review", {"status": "approved"}, {**JSON, **origin}
    )
    assert status == 200 and json.loads(body) == {"ok": True, "pending": 0}
    status, _, _ = panel["request"](
        "POST", f"/api/clip/{cid}/review", {"status": "x"}, {**JSON, **origin}
    )
    assert status == 400
    _, state, _ = panel["request"]("GET", "/api/state")
    assert json.loads(state)["review_pending"] == 0


def test_eventos_em_tempo_real_avisam_o_que_mudou(panel, db, stream_id, monkeypatch):
    import lance.server as srv

    monkeypatch.setattr(srv, "SSE_POLL_S", 0.1)
    monkeypatch.setattr(srv, "SSE_LIFETIME_S", 3.0)
    conn = http.client.HTTPConnection("127.0.0.1", panel["port"], timeout=5)
    conn.request("GET", "/api/events", headers={"Host": f"127.0.0.1:{panel['port']}"})
    resp = conn.getresponse()
    assert resp.status == 200
    assert resp.getheader("Content-Type").startswith("text/event-stream")
    assert b"event: hello" in resp.fp.readline() + resp.fp.readline()
    db.add_candidate(stream_id=stream_id, slug="canal", score=7.0, keep=True, why="x")
    seen = b""
    for _ in range(20):
        line = resp.fp.readline()
        seen += line
        if b"candidates" in seen:
            break
    conn.close()
    assert b"event: change" in seen and b'"candidates"' in seen


def test_marcas_de_mudanca(db, stream_id):
    before = db.change_marks()
    db.add_clip(stream_id, score=7.0, path="a.mp4")
    after = db.change_marks()
    assert before["clips"] != after["clips"] and before["candidates"] == after["candidates"]


def test_rota_de_custos(panel, db):
    db.add_usage("canal", "asr", 0.02)
    status, body, _ = panel["request"]("GET", "/api/costs?days=3")
    out = json.loads(body)
    assert status == 200 and out["days"] == 3 and out["today_usd"] == 0.02


def test_rota_de_publicacao_e_cancelar(panel, db, stream_id):
    clip = db.add_clip(stream_id, score=8.0, path="a.mp4", review="approved")
    job = db.enqueue_publish(clip)
    status, body, _ = panel["request"]("GET", "/api/publish")
    out = json.loads(body)
    assert status == 200 and out["queue"][0]["job"] == job

    status, body, _ = panel["request"]("POST", f"/api/publish/job/{job}/cancel", {}, JSON)
    assert status == 200 and json.loads(body)["clip"] == clip
    status, body, _ = panel["request"]("POST", f"/api/publish/job/{job}/cancel", {}, JSON)
    assert status == 409
    # de outro site, nao
    status, _, _ = panel["request"](
        "POST", f"/api/publish/job/{job}/retry", {}, {**JSON, "Origin": "https://mal.example"}
    )
    assert status == 403


def test_camera_errada_pelo_painel_valida_e_barra_outro_site(panel, db, stream_id):
    cid = db.add_clip(stream_id, score=8.0, path=str(panel["root"] / "nao_existe.mp4"))
    status, body, _ = panel["request"]("POST", f"/api/clip/{cid}/faces", {}, JSON)
    assert status == 400 and "fonte" in json.loads(body)["error"]
    status, _, _ = panel["request"](
        "POST", f"/api/clip/{cid}/camera", {"face": 0}, {**JSON, "Origin": "https://mal.example"}
    )
    assert status == 403
    # GET nao tira frame (efeito colateral so por POST)
    status, _, _ = panel["request"]("GET", f"/api/clip/{cid}/faces")
    assert status == 404


def test_cortar_agora_pelo_painel(panel, db, stream_id):
    status, body, _ = panel["request"]("POST", "/api/streams/canal/cut", {}, JSON)
    req = json.loads(body)["request"]
    assert status == 202
    status, body, _ = panel["request"]("GET", f"/api/cut/{req}")
    assert status == 200 and json.loads(body)["state"] == "pending"
    status, _, _ = panel["request"]("POST", "/api/streams/nao-existe/cut", {}, JSON)
    assert status == 404
    status, _, _ = panel["request"](
        "POST", "/api/streams/canal/cut", {}, {**JSON, "Origin": "https://mal.example"}
    )
    assert status == 403


def test_titulo_do_post_pelo_painel(panel, db, stream_id):
    mp4 = panel["root"] / "c.mp4"
    mp4.write_bytes(b"x")
    cid = db.add_clip(stream_id, score=8.0, path=str(mp4), title="velho")
    status, body, _ = panel["request"]("POST", f"/api/clip/{cid}/post", {"title": "novo"}, JSON)
    assert status == 200 and db.clip(cid)["title"] == "novo"
    status, _, _ = panel["request"]("POST", f"/api/clip/{cid}/post", {"title": ""}, JSON)
    assert status == 400
    status, _, _ = panel["request"](
        "POST", f"/api/clip/{cid}/post", {"title": "x"}, {**JSON, "Origin": "https://mal.example"}
    )
    assert status == 403


def test_compilado_pelo_painel_valida(panel):
    status, body, _ = panel["request"]("POST", "/api/compilation", {"slug": "canal"}, JSON)
    assert status == 400 and "2 clipes" in json.loads(body)["error"]
    status, _, _ = panel["request"](
        "POST", "/api/compilation", {"slug": "canal", "day": "ontem"}, JSON
    )
    assert status == 400
    # so nomes simples e data: nada de sair da pasta
    status, _, _ = panel["request"]("GET", "/compilado/..%2F..%2Fx/2026-01-01.mp4")
    assert status == 404


def test_rota_de_primeiros_passos(panel):
    status, body, _ = panel["request"]("GET", "/api/setup")
    out = json.loads(body)
    assert (
        status == 200 and out["total"] >= 5 and {s["id"] for s in out["steps"]} >= {"live", "llm"}
    )


def test_template_pela_montagem_valida_nome_faixa_e_substitui(panel):
    req = panel["request"]
    status, _, _ = req("POST", "/api/templates/Nome%20Ruim", {"render": {}}, JSON)
    assert status == 400
    body = {"render": {"hook_s": 99, "karaoke_words": 2}, "branding": {"cta_position": "lado"}}
    status, _, _ = req("POST", "/api/templates/meu-estilo", body, JSON)
    assert status == 200
    saved = json.loads((panel["root"] / "config.json").read_text(encoding="utf-8"))
    tpl = saved["templates"]["meu-estilo"]
    assert tpl["render"]["hook_s"] == 15 and tpl["render"]["karaoke_words"] == 2
    assert tpl["branding"]["cta_position"] != "lado"
    # replace: o ajuste desfeito sai do template
    body = {"render": {"karaoke_words": 2}, "branding": {}, "replace": True}
    status, _, _ = req("POST", "/api/templates/meu-estilo", body, JSON)
    saved = json.loads((panel["root"] / "config.json").read_text(encoding="utf-8"))
    assert saved["templates"]["meu-estilo"] == {"render": {"karaoke_words": 2}, "branding": {}}


def test_contas_pelo_painel(panel, db, stream_id):
    req = panel["request"]
    status, body, _ = req("POST", "/api/accounts", {"id": "cortes-dois", "name": "Cortes 2"}, JSON)
    assert status == 200 and json.loads(body)["id"] == "cortes-dois"
    saved = json.loads((panel["root"] / "config.json").read_text(encoding="utf-8"))
    assert saved["accounts"]["cortes-dois"]["name"] == "Cortes 2"
    status, _, _ = req("POST", "/api/accounts", {"id": "Nome Ruim"}, JSON)
    assert status == 400
    status, _, _ = req("POST", "/api/streams/canal/account", {"account": "cortes-dois"}, JSON)
    assert status == 200
    assert (
        db.conn().execute("SELECT account FROM streams WHERE slug='canal'").fetchone()[0]
        == "cortes-dois"
    )
    status, _, _ = req(
        "POST", "/api/accounts/cortes-dois/connect", {}, {**JSON, "Origin": "https://mal.example"}
    )
    assert status == 403


def test_conectar_de_novo_pelo_painel_recomeca(panel, monkeypatch):
    from lance import accounts

    seen = []
    monkeypatch.setattr(
        accounts,
        "start_connect",
        lambda acc, restart=False, after=None: seen.append((restart, after)),
    )
    req = panel["request"]
    assert req("POST", "/api/accounts/principal/connect", {}, JSON)[0] == 202
    assert req("POST", "/api/accounts/principal/connect", {"restart": True}, JSON)[0] == 202
    assert [r for r, _ in seen] == [False, True]
    assert seen[0][1]() == 0  # depois de conectar busca as views (nada publicado aqui)


def test_identidade_pelo_painel(panel):
    import base64

    import cv2
    import numpy as np

    req = panel["request"]
    status, _, _ = req(
        "POST", "/api/accounts", {"id": "cortes", "name": "Cortes", "handle": "cortes"}, JSON
    )
    saved = json.loads((panel["root"] / "config.json").read_text(encoding="utf-8"))
    assert status == 200 and saved["accounts"]["cortes"]["handle"] == "@cortes"
    ok, buf = cv2.imencode(".png", np.zeros((50, 50, 3), np.uint8))
    data = "data:image/png;base64," + base64.b64encode(buf.tobytes()).decode()
    status, _, _ = req("POST", "/api/accounts/cortes/avatar", {"data": data}, JSON)
    assert status == 200
    status, body, headers = req("GET", "/api/accounts/cortes/avatar.png")
    assert status == 200 and body[:4] == b"\x89PNG"
    status, _, _ = req("POST", "/api/accounts/cortes/avatar", {"data": "bm90IGFuIGltYWdl"}, JSON)
    assert status == 400
    # corpo gigante e recusado sem ler
    status, _, _ = req(
        "POST", "/api/accounts", b"x", {**JSON, "Content-Length": str(9 * 1024 * 1024)}
    )
    assert status == 413


def test_enderecos_do_painel_antigo_levam_ao_novo(panel):
    # o painel antigo saiu: / e /settings redirecionam para o /app
    status, _, headers = panel["request"]("GET", "/")
    assert status == 302 and headers["Location"] == "/app/"
    status, _, headers = panel["request"]("GET", "/settings")
    assert status == 302 and headers["Location"] == "/app/#/configuracoes"


def test_rotas_de_vod_e_de_marca_respondem(panel):
    # as duas entraram juntas no mesmo trecho do servidor: cada uma responde o seu
    status, body, _ = panel["request"]("GET", "/api/vods")
    assert status == 200 and "vods" in json.loads(body)
    status, body, _ = panel["request"]("GET", "/api/rebrand")
    assert status == 200 and "running" in json.loads(body)


def test_importar_vod_com_link_invalido_responde_400(panel):
    status, body, _ = panel["request"]("POST", "/api/vod", {"url": "nada a ver"}, JSON)
    assert status == 400 and not json.loads(body)["ok"]
    # corpo que nao e objeto: responde 400, nao derruba a conexao
    status, _, _ = panel["request"]("POST", "/api/vod", json.dumps("texto"), JSON)
    assert status == 400


def test_andamento_das_tarefas_e_o_estado_respondem(panel):
    # a rota de andamento nao pode esconder o estado do painel (mesmo nome, snapshot)
    status, body, _ = panel["request"]("GET", "/api/progress")
    assert status == 200 and json.loads(body) == {"tasks": []}
    status, _, _ = panel["request"]("GET", "/api/state")
    assert status == 200
