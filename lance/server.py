"""Painel web local (stdlib only). `python lance.py serve` e abre o navegador."""

from __future__ import annotations

import json
import re
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from pipeline.util import log

from .dashboard import snapshot
from .db import DB

# tempo real (SSE): quantas conexoes, quanto vive cada uma, de quanto em quanto olha
SSE_MAX = 20
SSE_LIFETIME_S = 1800.0
SSE_POLL_S = 1.0
_sse_lock = threading.Lock()
_sse_open = [0]

# painel novo (web/): build do Vite servido em /app
WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"
APP_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".json": "application/json; charset=utf-8",
}
APP_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; "
    "media-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
    "form-action 'self'"
)
APP_NOT_BUILT = """<!doctype html><html lang="pt-BR"><meta charset="utf-8">
<title>lance</title><body style="font:14px system-ui;background:#09090b;color:#fafafa;padding:40px">
<h1 style="font-size:20px">Painel novo ainda nao compilado</h1>
<p>Rode uma vez: <code>cd web &amp;&amp; npm ci &amp;&amp; npm run build</code></p>
</body></html>"""

LOGIN_PAGE = r"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>lance — entrar</title>
<style>
:root{--bg:#0b0c0f;--card:#14161b;--line:#23262e;--fg:#e8eaed;--dim:#8b929e;--acc:#ffd400;--bad:#ff5c5c}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg);color:var(--fg);
font:14px/1.5 ui-sans-serif,system-ui,Segoe UI,Roboto,sans-serif}
form{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:28px;width:min(92vw,340px)}
h1{margin:0 0 4px;font-size:16px;font-weight:600}
h1 b{color:var(--acc)}
p{margin:0 0 18px;color:var(--dim);font-size:12px}
input{width:100%;padding:11px 13px;border-radius:9px;border:1px solid var(--line);background:#0f1116;color:var(--fg);font-size:14px}
input:focus{outline:none;border-color:#3a3f4b}
button{margin-top:12px;width:100%;padding:11px;border-radius:9px;border:1px solid #2f3540;background:#1b1e25;color:var(--fg);font-weight:600;cursor:pointer}
button:hover{border-color:#4a515f}
.err{margin-top:12px;color:var(--bad);font-size:12px}
</style></head><body>
<form method="post" action="/login">
  <h1>lance <b>·</b> cortes</h1>
  <p>painel privado</p>
  <input type="password" name="password" placeholder="senha" autofocus autocomplete="current-password">
  <button type="submit">entrar</button>
  {erro}
</form></body></html>"""


def _deep_merge(base: dict, override: dict) -> dict:
    import copy

    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


LIMITS: dict[str, tuple[float, float]] = {
    "live.window_s": (30, 180),
    "live.cycle_s": (5, 60),
    "live.buffer_seconds": (120, 1800),
    "live.min_buffer_s": (20, 300),
    "live.max_catchup_s": (30, 600),
    "moments.peak_z": (0.3, 4.0),
    "moments.min_sep_s": (5, 300),
    "moments.context_pre_s": (2, 60),
    "moments.context_post_s": (5, 90),
    "moments.min_clip_s": (5, 60),
    "moments.max_clip_s": (10, 90),
    "classify.min_score": (0, 10),
    "classify.frames": (1, 10),
    "render.fps": (15, 60),
    "render.crf": (14, 32),
    "render.karaoke_size": (40, 140),
    "render.karaoke_words": (1, 6),
    "render.karaoke_margin_v": (40, 700),
    "render.hook_size": (40, 160),
    "render.blur_sigma": (0, 60),
    "render.pip_scale": (0.15, 0.6),
    "render.pip_offset_y": (0, 1200),
    "render.stack_split": (0.25, 0.6),
    "render.stack_border": (0, 20),
    "branding.logo_width": (60, 600),
    "publish.daily_max": (1, 6),
    "maintenance.clip_retention_days": (1, 3650),
    "maintenance.keep_unpublished_days": (0, 3650),
    "maintenance.db_retention_days": (7, 3650),
    "maintenance.run_every_hours": (1, 168),
    "vod.min_free_gb": (1, 500),
    "vod.max_height": (360, 2160),
    "classify.jev.min_score": (0, 10),
    "classify.jev.min_event": (0, 1),
    "render.hook_s": (1, 15),
    "branding.end_card_s": (0, 5),
    "branding.handle_offset": (0, 800),
    "branding.cta_offset": (0, 800),
    "publish.max_attempts": (1, 20),
    "publish.retry_minutes": (1, 240),
    "pricing.daily_alert_usd": (0, 1000),
    "render.hook_margin_v": (20, 1700),
    "branding.cta_size": (24, 120),
    "branding.handle_size": (24, 120),
    "branding.watermark_opacity": (0.1, 0.8),
    "branding.credit_size": (20, 80),
    "branding.logo_opacity": (0.1, 1.0),
    "branding.logo_label_size": (20, 80),
    "branding.end_card_size": (40, 140),
    "branding.credit_offset": (0, 800),
    "pricing.daily_budget_usd": (0, 1000),
    "pricing.max_candidates_per_hour": (0, 10000),
    "pricing.brl_per_usd": (0.1, 100),
}


def _sanitize_config(data: dict) -> dict:
    """Evita config que quebra o pipeline (numero fora de faixa, enum invalido)."""
    for path, (lo, hi) in LIMITS.items():
        keys = path.split(".")
        node = data
        for key in keys[:-1]:
            node = node.get(key) if isinstance(node, dict) else None
            if not isinstance(node, dict):
                break
        if isinstance(node, dict) and keys[-1] in node:
            try:
                value = float(node[keys[-1]])
                node[keys[-1]] = int(value) if float(value).is_integer() and lo >= 1 else value
                node[keys[-1]] = max(lo, min(hi, node[keys[-1]]))
            except (TypeError, ValueError):
                node[keys[-1]] = lo

    enums = {
        ("render", "mode"): {"pad_blur", "crop"},
        ("render", "pip_position"): {"tl", "tr", "bl", "br"},
        ("render", "cam_layout"): {"stack", "pip"},
        ("branding", "logo_position"): {"tl", "tr", "bl", "br", "bc"},
        ("branding", "logo_label_font"): {"", "Anton", "Archivo Black", "Bebas Neue", "Bangers"},
        ("branding", "end_card_font"): {"", "Anton", "Archivo Black", "Bebas Neue", "Bangers"},
        ("publish", "privacy"): {"public", "unlisted", "private"},
        ("publish", "order"): {"nota", "novos", "antigos"},
        ("classify", "mode"): {"cascade", "llm", "jev"},
        ("render", "preset"): {"ultrafast", "superfast", "veryfast", "faster", "fast", "medium"},
        ("branding", "cta_position"): {"auto", "top", "middle", "bottom"},
        ("render", "hook_position"): {"top", "middle", "bottom"},
        ("render", "karaoke_style"): {"contorno", "caixa"},
        ("render", "audio_censor"): {"bipe", "mudo", "distorcao", "off"},
        ("branding", "handle_style"): {"faixa", "marca", "logo"},
        ("branding", "watermark_position"): {"centro", "baixo", "canto"},
        ("render", "font"): {"Arial Black", "Anton", "Archivo Black", "Bebas Neue", "Bangers"},
    }
    for (section, key), allowed in enums.items():
        node = data.get(section)
        if isinstance(node, dict) and key in node and node[key] not in allowed:
            node[key] = sorted(allowed)[0]
    return data


# Mudar estes caminhos pelo painel deixaria quem chega no painel desviar a chave de API
# (endpoint de LLM/ASR com key_env) ou apontar a limpeza de orfaos para qualquer pasta.
# Ficam so no config.json, editado a mao.
# maior corpo aceito num POST (a foto de perfil vai em base64, ate 3 MB)
MAX_BODY = 8 * 1024 * 1024

PROTECTED_CONFIG = ("llm", "asr.base_urls", "work_dir", "out_dir")

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
_MISSING = object()


def _dig(data: Any, keys: list[str]) -> Any:
    node = data
    for key in keys:
        if not isinstance(node, dict) or key not in node:
            return _MISSING
        node = node[key]
    return node


def protected_changes(current: dict, payload: dict) -> list[str]:
    """Caminhos protegidos que o payload tenta mudar (mandar igual ao atual e ok)."""
    changed = []
    for path in PROTECTED_CONFIG:
        keys = path.split(".")
        wanted = _dig(payload, keys)
        if wanted is not _MISSING and wanted != _dig(current, keys):
            changed.append(path)
    return changed


def host_name(value: str | None) -> str:
    """'Localhost:8787' -> 'localhost'; '[::1]:8787' -> '::1'."""
    raw = (value or "").strip().lower()
    if raw.startswith("["):
        return raw[1:].split("]", 1)[0]
    if raw.count(":") == 1:
        return raw.split(":", 1)[0]
    return raw


def extra_hosts() -> set[str]:
    """Nomes liberados alem do loopback: LANCE_PANEL_HOSTS=painel.exemplo.com,192.168.0.10"""
    import os

    raw = os.environ.get("LANCE_PANEL_HOSTS") or ""
    return {host_name(h) for h in raw.split(",") if h.strip()}


def host_allowed(host_header: str | None, auth_enabled: bool) -> bool:
    """Barra DNS rebinding: um site que aponta o proprio dominio para 127.0.0.1.

    Sem senha o painel so responde a nomes de loopback (ou aos liberados). Com senha, o
    cookie de sessao nao vai para o dominio do atacante, entao qualquer nome serve, a menos
    que LANCE_PANEL_HOSTS esteja definido: ai vale a lista.
    """
    name = host_name(host_header)
    extra = extra_hosts()
    if name in LOOPBACK_HOSTS or name in extra:
        return True
    return auth_enabled and not extra


def same_origin(origin: str | None, referer: str | None, host_header: str | None) -> bool:
    """Para metodo que muda estado: Origin (ou Referer) tem que ser o proprio painel.

    Sem nenhum dos dois e cliente fora do navegador (curl, script): passa, porque CSRF so
    acontece dentro de um navegador, e todo navegador atual manda Origin em POST.
    """
    from urllib.parse import urlsplit

    host = (host_header or "").strip().lower()
    for value in (origin, referer):
        if value is None:
            continue
        if value.strip().lower() == "null":
            return False
        return urlsplit(value.strip()).netloc.lower() == host
    return True


def _cookie(token: str, secure: bool, max_age: int) -> str:
    parts = [
        f"lance_session={token}",
        "Path=/",
        "HttpOnly",
        "SameSite=Strict",
        f"Max-Age={max_age}",
    ]
    if secure:
        parts.append("Secure")
    return "; ".join(parts)


def _handler(cfg: Any, db: DB, auth: Any = None, cookie_secure: bool = False):
    out_dir = cfg.out_dir.resolve()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args: Any) -> None:  # silencia o log de cada request
            return

        # -- helpers de sessao ------------------------------------------
        def _token(self) -> str | None:
            raw = self.headers.get("Cookie") or ""
            for part in raw.split(";"):
                name, _, value = part.strip().partition("=")
                if name == "lance_session":
                    return value
            return None

        def _authed(self) -> bool:
            if auth is None or not auth.enabled:
                return True  # sem senha configurada: so roda em localhost
            return auth.validate(self._token())

        def _security_headers(self, csp: str = "frame-ancestors 'none'") -> None:
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", csp)
            self.send_header("Referrer-Policy", "same-origin")

        def _guard(self, path: str) -> bool:
            """Host, Origin e tipo do corpo. Devolve False se ja respondeu com erro."""
            auth_on = bool(auth is not None and auth.enabled)
            if not host_allowed(self.headers.get("Host"), auth_on):
                self._send(403, b"host nao permitido", "text/plain; charset=utf-8")
                return False
            if self.command not in UNSAFE_METHODS:
                return True
            if not same_origin(
                self.headers.get("Origin"), self.headers.get("Referer"), self.headers.get("Host")
            ):
                self._send(403, b"origem nao permitida", "text/plain; charset=utf-8")
                return False
            # application/json obriga o navegador a perguntar antes (preflight CORS), e o
            # painel nunca libera outra origem: um site de fora nao consegue nem enviar.
            ctype = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
            if path.startswith("/api/") and ctype != "application/json":
                self._send(415, b"use Content-Type: application/json", "text/plain; charset=utf-8")
                return False
            return True

        def _redirect(self, location: str, cookie: str | None = None) -> None:
            self.send_response(302)
            self.send_header("Location", location)
            self.send_header("Content-Length", "0")
            self._security_headers()
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()

        def _send(self, code: int, body: bytes, ctype: str, cache: bool = False) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store" if not cache else "public, max-age=3600")
            self._security_headers()
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            path = unquote(self.path.split("?")[0])
            if not self._guard(path):
                return

            if path == "/login":
                body = LOGIN_PAGE.replace("{erro}", "").encode("utf-8")
                self._send(200, body, "text/html; charset=utf-8")
                return

            if path == "/logout":
                self._redirect("/login", _cookie("", cookie_secure, 0))
                return

            if not self._authed():
                if path.startswith("/api/"):
                    self._send(401, b'{"error":"unauthorized"}', "application/json; charset=utf-8")
                    return
                self._redirect("/login")
                return

            # o painel e o de /app; os enderecos antigos levam para la
            if path in ("/", "/index.html"):
                self._redirect("/app/")
                return

            if path == "/app" or path.startswith("/app/"):
                self._serve_app(path)
                return

            if path == "/settings":
                self._redirect("/app/#/configuracoes")
                return

            if path == "/api/config":
                body = json.dumps(cfg.data, ensure_ascii=False, default=str).encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
                return

            if path == "/api/costs":
                from urllib.parse import parse_qs, urlparse

                from pipeline.config import Config

                from .costs_report import report

                q = parse_qs(urlparse(self.path).query)
                try:
                    days = int((q.get("days") or ["14"])[0])
                except ValueError:
                    days = 14
                body = json.dumps(report(Config.load(), db, days)).encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
                return

            if path == "/api/publish":
                from pipeline.config import Config

                from .publish_report import report as publish_report

                body = json.dumps(publish_report(Config.load(), db)).encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
                return

            if path == "/api/setup":
                from pipeline.config import Config

                from .setup_status import status as setup_status

                body = json.dumps(setup_status(Config.load(), db)).encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
                return

            if path == "/api/events":
                self._serve_events()
                return

            mreq = re.match(r"^/api/cut/(\d+)$", path)
            if mreq:
                req = db.cut_request(int(mreq.group(1)))
                code = 200 if req else 404
                self._send(code, json.dumps(req or {}).encode(), "application/json; charset=utf-8")
                return

            if path == "/api/clips":
                from urllib.parse import parse_qs, urlparse

                from .dashboard import _clip_row

                q = parse_qs(urlparse(self.path).query)
                one = lambda k, d=None: (q.get(k) or [d])[0]  # noqa: E731
                try:
                    slug = one("slug") or None
                    rows = db.clips_by(
                        one("tab", "revisar"),
                        slug,
                        one("order", "novos"),
                        favorites=one("fav") == "1",
                    )
                    out = {
                        "clips": [_clip_row(r, db) for r in rows],
                        "counts": db.clip_counts(slug),
                    }
                    code = 200
                except ValueError as exc:
                    code, out = 400, {"error": str(exc)}
                body = json.dumps(out, ensure_ascii=False).encode("utf-8")
                self._send(code, body, "application/json; charset=utf-8")
                return

            if path == "/api/storage":
                from .storage import usage as storage_usage

                body = json.dumps(storage_usage(cfg, db), ensure_ascii=False)
                self._send(200, body.encode("utf-8"), "application/json; charset=utf-8")
                return

            if path == "/api/vods":
                from .vod import jobs as vod_jobs

                body = json.dumps({"vods": vod_jobs(cfg.work_dir)[:20]}, ensure_ascii=False)
                self._send(200, body.encode("utf-8"), "application/json; charset=utf-8")
                return

            if path == "/api/progress":
                # alias: "snapshot" ja e o estado do painel (lance.dashboard) nesta funcao
                from pipeline.progress import snapshot as progress_snapshot

                body = json.dumps({"tasks": progress_snapshot()}).encode()
                self._send(200, body, "application/json; charset=utf-8")
                return

            if path == "/api/rebrand":
                from .edit import REBRAND

                self._send(200, json.dumps(REBRAND).encode(), "application/json; charset=utf-8")
                return

            if path == "/api/candidates":
                from urllib.parse import parse_qs, urlparse

                q = parse_qs(urlparse(self.path).query)
                try:
                    limit = int((q.get("limit") or ["100"])[0])
                except ValueError:
                    limit = 100
                rows = db.candidates((q.get("slug") or [None])[0], limit)
                body = json.dumps({"candidates": rows}, ensure_ascii=False).encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
                return

            if path == "/api/state":
                body = json.dumps(snapshot(cfg, db), ensure_ascii=False).encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
                return

            mavg = re.match(r"^/api/accounts/([a-z0-9][a-z0-9-]{0,31})/avatar\.png$", path)
            if mavg:
                from .accounts import avatar_path

                pic = avatar_path(cfg.work_dir, mavg.group(1))
                if pic.exists():
                    self._send_file(pic, "image/png", cache=False)
                else:
                    self._send(404, b"sem foto", "text/plain")
                return

            if path.startswith("/media/"):
                self._serve_media(path)
                return

            mcomp = re.match(
                r"^/compilado/([a-z0-9_-]{1,64})/(\d{4}-\d{2}-\d{2})(?:-([a-z]{1,20}))?\.mp4$",
                path,
            )
            if mcomp:
                from .compilation import clean_theme, output_path

                theme = clean_theme(mcomp.group(3)) if mcomp.group(3) else None
                target = output_path(out_dir, mcomp.group(1), mcomp.group(2), theme)
                if target.exists() and target.resolve().is_relative_to(out_dir):
                    self._send_file(target, "video/mp4", cache=False)
                else:
                    self._send(404, b"file missing", "text/plain")
                return

            if path.startswith("/preview/"):
                self._serve_preview(path)
                return

            self._send(404, b"not found", "text/plain")

        def do_POST(self) -> None:  # noqa: N802
            path = unquote(self.path.split("?")[0])
            # sempre drena o corpo: sobra de bytes quebra o keep-alive
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if length > MAX_BODY:
                # nao le: um corpo gigante encheria a memoria. Fecha a conexao.
                self.close_connection = True
                self._send(413, b'{"ok":false,"error":"envio grande demais"}', "application/json")
                return
            body = self.rfile.read(length) if length > 0 else b""
            if not self._guard(path):
                return

            if path == "/login":
                self._handle_login(body)
                return

            if not self._authed():
                self._send(401, b"unauthorized", "text/plain")
                return

            if path == "/api/config":
                self._handle_save_config(body)
                return

            if path == "/api/preview":
                self._handle_preview(body)
                return

            msug = re.match(r"^/api/clip/(\d+)/suggest$", path)
            if msug or path == "/api/titles/fill":
                from . import post_suggest
                from .llm import router_from_config

                try:
                    router = router_from_config(cfg["llm"])
                    lang = str(cfg["asr"].get("language") or "pt")
                    if msug:
                        out = {
                            "ok": True,
                            **post_suggest.suggest_for_clip(db, router, int(msug.group(1)), lang),
                        }
                    else:
                        out = {"ok": True, **post_suggest.fill_missing(db, router, lang)}
                    code = 200
                except ValueError as exc:
                    code, out = 400, {"ok": False, "error": str(exc)}
                self._send(code, post_suggest.dumps(out), "application/json; charset=utf-8")
                return

            if path == "/api/system/autostart":
                from .desktop import set_autostart

                try:
                    payload = json.loads(body or b"{}")
                    # "enviar": ao ligar o PC so agenda e envia a fila e fecha
                    mode = str(payload.get("mode") or "iniciar")
                    on = set_autostart(bool(payload.get("on")), mode=mode)
                    code, out = 200, {"ok": True, "on": on}
                except (ValueError, OSError) as exc:
                    code, out = 400, {"ok": False, "error": str(exc)}
                self._send(code, json.dumps(out).encode(), "application/json; charset=utf-8")
                return

            if path == "/api/storage/clean":
                from .storage import clean as storage_clean

                try:
                    payload = json.loads(body or b"{}")
                    code, out = 200, storage_clean(cfg, db, str(payload.get("key") or ""))
                except ValueError as exc:
                    code, out = 400, {"error": str(exc)}
                self._send(
                    code,
                    json.dumps(out, ensure_ascii=False).encode("utf-8"),
                    "application/json; charset=utf-8",
                )
                return

            if path == "/api/purge":
                from .maintenance import purge as run_purge

                try:
                    payload = json.loads(body or b"{}")
                    report = run_purge(cfg, db, dry_run=bool(payload.get("dry_run")))
                    self._send(
                        200,
                        json.dumps(report, ensure_ascii=False).encode(),
                        "application/json; charset=utf-8",
                    )
                except Exception as exc:
                    self._send(
                        500,
                        json.dumps({"error": str(exc)}).encode(),
                        "application/json; charset=utf-8",
                    )
                return

            mjob = re.match(r"^/api/publish/job/(\d+)/(cancel|retry|sent)$", path)
            if mjob:
                job_id, action = int(mjob.group(1)), mjob.group(2)
                run, refused = {
                    "cancel": (db.cancel_job, "envio ja comecou ou nao existe"),
                    "retry": (db.retry_job, "envio nao falhou"),
                    "sent": (db.confirm_sent, "envio nao parou no meio"),
                }[action]
                clip = run(job_id)
                out = {"ok": clip is not None, "clip": clip}
                if clip is None:
                    out["error"] = refused
                self._send(
                    200 if clip else 409,
                    json.dumps(out).encode(),
                    "application/json; charset=utf-8",
                )
                return

            if path == "/api/clips/bulk":
                code, out = self._clips_bulk(body)
                self._send(code, json.dumps(out).encode(), "application/json; charset=utf-8")
                return

            mvod = re.match(r"^/api/vod/(\d+)/(retry|remove)$", path)
            if mvod:
                from . import vod as vod_mod

                try:
                    if mvod.group(2) == "retry":
                        out = {"ok": True, "job": vod_mod.retry(cfg, lambda: db, mvod.group(1))}
                    else:
                        out = {"ok": True, **vod_mod.remove(cfg, mvod.group(1))}
                    code = 200
                except ValueError as exc:
                    code, out = 400, {"ok": False, "error": str(exc)}
                self._send(code, json.dumps(out).encode(), "application/json; charset=utf-8")
                return

            if path == "/api/vod":
                from .vod import start as start_vod

                try:
                    payload = json.loads(body or b"{}")
                    if not isinstance(payload, dict):
                        raise ValueError("corpo precisa ser um objeto")
                    job = start_vod(cfg, lambda: db, str(payload.get("url") or ""))
                    code, out = 202, {"ok": True, "job": job}
                except ValueError as exc:
                    code, out = 400, {"ok": False, "error": str(exc)}
                self._send(code, json.dumps(out).encode(), "application/json; charset=utf-8")
                return

            if path == "/api/compilation":
                from .compilation import build as build_compilation

                try:
                    payload = json.loads(body or b"{}")
                    out = build_compilation(
                        db,
                        cfg,
                        str(payload.get("slug") or ""),
                        payload.get("day") or None,
                        top=max(2, min(10, int(payload.get("top") or 5))),
                        theme=payload.get("theme") or None,
                        days=int(payload.get("days") or 1),
                    )
                    tail = f"-{out['theme']}" if out.get("theme") else ""
                    out["url"] = f"/compilado/{out['slug']}/{out['day']}{tail}.mp4"
                    code, out = 200, {"ok": True, **out}
                except (ValueError, TypeError) as exc:
                    code, out = 400, {"ok": False, "error": str(exc)}
                except Exception as exc:
                    code, out = 500, {"ok": False, "error": str(exc)}
                self._send(code, json.dumps(out).encode(), "application/json; charset=utf-8")
                return

            if path == "/api/accounts" or path.startswith("/api/accounts/"):
                self._handle_accounts(path, body)
                return

            macc = re.match(r"^/api/streams/([^/]+)/account$", path)
            if macc:
                from . import publish_youtube as yt

                try:
                    payload = json.loads(body or b"{}")
                    raw = payload.get("account")
                    acc = None if not raw or raw == yt.DEFAULT_ACCOUNT else yt.account_id(raw)
                    ok = db.set_account(unquote(macc.group(1)), acc)
                    code, out = (
                        (200, {"ok": True})
                        if ok
                        else (404, {"ok": False, "error": "live nao existe"})
                    )
                except (ValueError, AttributeError) as exc:
                    code, out = 400, {"ok": False, "error": str(exc)}
                self._send(code, json.dumps(out).encode(), "application/json; charset=utf-8")
                return

            mtpl = re.match(r"^/api/templates/([^/]+)$", path)
            if mtpl:
                self._handle_save_template(unquote(mtpl.group(1)), body)
                return

            mcut = re.match(r"^/api/streams/([^/]+)/cut$", path)
            if mcut:
                slug = unquote(mcut.group(1))
                active = {r["slug"] for r in db.streams("active")}
                if slug not in active:
                    out, code = {"ok": False, "error": "live nao esta ativa"}, 404
                else:
                    out, code = {"ok": True, "request": db.request_cut(slug)}, 202
                self._send(code, json.dumps(out).encode(), "application/json; charset=utf-8")
                return

            mopt = re.match(r"^/api/streams/([^/]+)/options$", path)
            if mopt:
                try:
                    payload = json.loads(body or b"{}")
                    if not isinstance(payload, dict):
                        raise ValueError("corpo precisa ser um objeto")
                    db.set_stream_options(unquote(mopt.group(1)), **self._stream_opts(payload))
                    self._send(200, b'{"ok":true}', "application/json; charset=utf-8")
                except Exception as exc:
                    self._send(
                        400,
                        json.dumps({"ok": False, "error": str(exc)}).encode(),
                        "application/json; charset=utf-8",
                    )
                return
            mstpl = re.match(r"^/api/streams/([^/]+)/template$", path)
            if mstpl:
                try:
                    payload = json.loads(body or b"{}")
                    db.set_template(unquote(mstpl.group(1)), payload.get("template"))
                    self._send(200, b'{"ok":true}', "application/json; charset=utf-8")
                except Exception as exc:
                    self._send(
                        400,
                        json.dumps({"ok": False, "error": str(exc)}).encode(),
                        "application/json; charset=utf-8",
                    )
                return

            mfaces = re.match(r"^/api/clip/(\d+)/faces$", path)
            if mfaces:
                from .camera_fix import clip_faces

                try:
                    out = {"ok": True, **clip_faces(db, cfg.work_dir, int(mfaces.group(1)))}
                    code = 200
                except Exception as exc:
                    code, out = 400, {"ok": False, "error": str(exc)}
                self._send(code, json.dumps(out).encode(), "application/json; charset=utf-8")
                return

            mcam = re.match(r"^/api/clip/(\d+)/camera$", path)
            if mcam:
                from .camera_fix import fix_camera

                try:
                    payload = json.loads(body or b"{}")
                    out = fix_camera(db, cfg.work_dir, int(mcam.group(1)), payload.get("face"))
                    code, out = 200, {"ok": True, **out}
                except Exception as exc:
                    code, out = 400, {"ok": False, "error": str(exc)}
                self._send(code, json.dumps(out).encode(), "application/json; charset=utf-8")
                return

            mpost = re.match(r"^/api/clip/(\d+)/post$", path)
            if mpost:
                from .post_text import update_post

                try:
                    payload = json.loads(body or b"{}")
                    out = {"ok": True, **update_post(db, int(mpost.group(1)), payload)}
                    code = 200
                except (ValueError, AttributeError) as exc:
                    code, out = 400, {"ok": False, "error": str(exc)}
                self._send(code, json.dumps(out).encode(), "application/json; charset=utf-8")
                return

            mrev = re.match(r"^/api/clip/(\d+)/review$", path)
            if mrev:
                try:
                    payload = json.loads(body or b"{}")
                    ok = db.set_review(int(mrev.group(1)), str(payload.get("status") or ""))
                    code = 200 if ok else 404
                    out = {"ok": ok, "pending": db.pending_review()}
                except (ValueError, AttributeError) as exc:
                    code, out = 400, {"ok": False, "error": str(exc)}
                self._send(code, json.dumps(out).encode(), "application/json; charset=utf-8")
                return
            m = re.match(r"^/api/clip/(\d+)/feedback$", path)
            if not m:
                if path == "/api/streams":
                    self._handle_add_stream(body)
                    return
                mrem = re.match(r"^/api/streams/([^/]+)/remove$", path)
                if mrem:
                    slug = unquote(mrem.group(1))
                    db.remove_stream(slug)
                    body_out = json.dumps({"ok": True, "slug": slug}).encode()
                    self._send(200, body_out, "application/json; charset=utf-8")
                    return
                mdel = re.match(r"^/api/clip/(\d+)/delete$", path)
                if mdel:
                    from .maintenance import delete_clip

                    try:
                        out = delete_clip(db, int(mdel.group(1)))
                        self._send(
                            200,
                            json.dumps({"ok": True, **out}).encode(),
                            "application/json; charset=utf-8",
                        )
                    except ValueError as exc:
                        self._send(
                            400,
                            json.dumps({"ok": False, "error": str(exc)}).encode(),
                            "application/json; charset=utf-8",
                        )
                    return
                mstop = re.match(r"^/api/streams/([^/]+)/stop$", path)
                if mstop:
                    slug = mstop.group(1)
                    db.set_stream_status(slug, "stopped")
                    body_out = json.dumps({"ok": True, "slug": slug}).encode()
                    self._send(200, body_out, "application/json; charset=utf-8")
                    return
                medit = re.match(r"^/api/clip/(\d+)/edit$", path)
                if medit:
                    from .edit import rerender

                    try:
                        payload = json.loads(body or b"{}")
                        if not isinstance(payload, dict):
                            raise ValueError("corpo precisa ser um objeto")
                        out = rerender(db, int(medit.group(1)), payload)
                        self._send(
                            200,
                            json.dumps({"ok": True, **out}).encode(),
                            "application/json; charset=utf-8",
                        )
                    except Exception as exc:
                        self._send(
                            400,
                            json.dumps({"ok": False, "error": str(exc)}).encode(),
                            "application/json; charset=utf-8",
                        )
                    return
                mpub = re.match(r"^/api/clip/(\d+)/publish$", path)
                if mpub:
                    from .publish import publish_clip

                    try:
                        state = publish_clip(db, cfg, int(mpub.group(1)))
                        code = 202
                    except Exception as exc:
                        state = {"state": "error", "error": str(exc)}
                        code = 400
                    self._send(code, json.dumps(state).encode(), "application/json; charset=utf-8")
                    return
                self._send(404, b"not found", "text/plain")
                return
            try:
                payload = json.loads(body or b"{}")
                vote = int(payload.get("vote", 0))
            except Exception:
                self._send(400, b"bad body", "text/plain")
                return
            ok = db.set_feedback(int(m.group(1)), vote)
            stats = db.feedback_stats()
            body = json.dumps({"ok": ok, **stats}).encode("utf-8")
            self._send(200 if ok else 404, body, "application/json; charset=utf-8")

        def _clips_bulk(self, body: bytes) -> tuple[int, dict[str, Any]]:
            """Acao em varios clipes de uma vez (tela Clipes, barra de selecionados)."""
            try:
                payload = json.loads(body or b"{}")
                if not isinstance(payload, dict):
                    raise ValueError("corpo precisa ser um objeto")
                ids = [int(i) for i in (payload.get("ids") or [])][:500]
                action = str(payload.get("action") or "")
                if not ids:
                    raise ValueError("nenhum clipe escolhido")
                if action in ("favorite", "unfavorite"):
                    done = sum(1 for i in ids if db.set_favorite(i, action == "favorite"))
                    return 200, {"ok": True, "done": done}
                if action in ("approve", "reject", "pending"):
                    status = {"approve": "approved", "reject": "rejected", "pending": "pending"}
                    done = sum(1 for i in ids if db.set_review(i, status[action]))
                    return 200, {"ok": True, "done": done, "pending": db.pending_review()}
                if action == "delete":
                    from .maintenance import delete_clip

                    done, errors = 0, []
                    for i in ids:
                        try:
                            delete_clip(db, i)
                            done += 1
                        except ValueError as exc:
                            errors.append(f"#{i}: {exc}")
                    return 200, {"ok": True, "done": done, "errors": errors}
                if action == "style":
                    from .edit import restyle

                    tpl = payload.get("template") or None
                    return 202, {"ok": True, **restyle(db, cfg, ids, tpl)}
                if action == "compile":
                    from .compilation import build as build_compilation

                    out = build_compilation(db, cfg, "selecao", ids=ids)
                    tail = f"-{out['theme']}" if out.get("theme") else ""
                    out["url"] = f"/compilado/{out['slug']}/{out['day']}{tail}.mp4"
                    return 200, {"ok": True, **out}
                raise ValueError(
                    "acao: approve, reject, pending, favorite, unfavorite, delete, style ou compile"
                )
            except (ValueError, TypeError) as exc:
                return 400, {"ok": False, "error": str(exc)}

        def _stream_opts(self, payload: dict[str, Any]) -> dict[str, str | None]:
            from pipeline.config import Config

            from .streams import options
            from .templates import names

            return options(
                payload.get("spoken_lang"),
                payload.get("caption_lang"),
                payload.get("template"),
                templates=names(Config.load()),
                clip_length=payload.get("clip_length"),
                note=payload.get("note"),
            )

        def _handle_add_stream(self, body: bytes) -> None:
            from .streams import add

            try:
                payload = json.loads(body or b"{}")
                url = str(payload.get("url") or "").strip()
                title = str(payload.get("title") or "").strip()
                platform = payload.get("platform") or None
                slug, sid = add(db, url, platform, title, opts=self._stream_opts(payload))
            except ValueError as exc:
                self._send(
                    400,
                    json.dumps({"ok": False, "error": str(exc)}).encode(),
                    "application/json; charset=utf-8",
                )
                return
            except Exception as exc:
                self._send(
                    500,
                    json.dumps({"ok": False, "error": str(exc)}).encode(),
                    "application/json; charset=utf-8",
                )
                return
            out = json.dumps({"ok": True, "slug": slug, "id": sid}).encode()
            self._send(200, out, "application/json; charset=utf-8")

        def do_DELETE(self) -> None:  # noqa: N802
            path = unquote(self.path.split("?")[0])
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if length:
                    self.rfile.read(length)
            except ValueError:
                pass
            if not self._guard(path):
                return
            if not self._authed():
                self._send(401, b"unauthorized", "text/plain")
                return
            m = re.match(r"^/api/templates/([^/]+)$", path)
            if not m:
                self._send(404, b"not found", "text/plain")
                return
            from pipeline.config import Config, config_path, save_config
            from pipeline.util import load_json

            from .templates import delete as delete_template

            try:
                name = unquote(m.group(1))
                cfg_path = config_path()
                current = load_json(cfg_path, {}) or {}
                if not delete_template(current, name):
                    self._send(
                        400,
                        b'{"ok":false,"error":"template default"}',
                        "application/json; charset=utf-8",
                    )
                    return
                save_config(current, cfg_path)
                cfg.data = Config.load(cfg_path).data
            except Exception as exc:
                self._send(
                    400,
                    json.dumps({"ok": False, "error": str(exc)}).encode(),
                    "application/json; charset=utf-8",
                )
                return
            self._send(200, b'{"ok":true}', "application/json; charset=utf-8")

        def _handle_save_config(self, body: bytes) -> None:
            from pipeline.config import Config, config_path, save_config
            from pipeline.util import load_json

            try:
                payload = json.loads(body or b"{}")
                if not isinstance(payload, dict):
                    raise ValueError("config precisa ser um objeto")
                blocked = protected_changes(cfg.data, payload)
                if blocked:
                    raise ValueError(
                        "so pode ser alterado editando o config.json: " + ", ".join(blocked)
                    )
                path = config_path()
                current = load_json(path, {}) or {}
                merged = _sanitize_config(_deep_merge(current, payload))
                save_config(merged, path)
                cfg.data = Config.load(path).data
            except Exception as exc:
                self._send(
                    400,
                    json.dumps({"ok": False, "error": str(exc)}).encode(),
                    "application/json; charset=utf-8",
                )
                return
            self._send(200, b'{"ok":true}', "application/json; charset=utf-8")

        def _handle_preview(self, body: bytes) -> None:
            from .template_preview import preview_png

            try:
                payload = json.loads(body or b"{}")
                png = preview_png(
                    cfg,
                    str(payload.get("template") or "default"),
                    hook=str(payload.get("hook") or "NAO E POSSIVEL"),
                    layout=str(payload.get("layout") or "pip"),
                    render_override=payload.get("render") or {},
                    branding_override=payload.get("branding") or {},
                )
            except Exception as exc:
                log(f"[preview] {exc}")
                png = None
            if not png:
                self._send(500, b"preview failed", "text/plain")
                return
            self._send(200, png, "image/png")

        def _handle_accounts(self, path: str, body: bytes) -> None:
            """Contas do YouTube: criar, conectar (local) e desconectar."""
            from pipeline.config import Config, config_path
            from pipeline.util import load_json

            from . import accounts
            from . import publish_youtube as yt

            def reply(code: int, out: dict[str, Any]) -> None:
                self._send(code, json.dumps(out).encode(), "application/json; charset=utf-8")

            try:
                payload = json.loads(body or b"{}")
                if not isinstance(payload, dict):
                    raise ValueError("corpo precisa ser um objeto")
                if path == "/api/accounts":
                    cfg_path = config_path()
                    current = load_json(cfg_path, {}) or {}
                    acc = accounts.add(
                        cfg_path,
                        current,
                        str(payload.get("id") or ""),
                        payload.get("name"),
                        payload.get("handle"),
                    )
                    cfg.data = Config.load(cfg_path).data
                    return reply(200, {"ok": True, "id": acc})
                mav = re.match(r"^/api/accounts/([^/]+)/avatar$", path)
                if mav:
                    import base64

                    raw = str(payload.get("data") or "")
                    raw = raw.split(",", 1)[1] if raw.startswith("data:") else raw
                    try:
                        data = base64.b64decode(raw, validate=True)
                    except ValueError as exc:
                        raise ValueError("foto invalida") from exc
                    accounts.save_avatar(cfg.work_dir, unquote(mav.group(1)), data)
                    return reply(200, {"ok": True})
                m = re.match(r"^/api/accounts/([^/]+)/(connect|disconnect)$", path)
                if not m:
                    return reply(404, {"ok": False, "error": "nao existe"})
                acc = yt.account_id(unquote(m.group(1)))
                if m.group(2) == "disconnect":
                    return reply(200, {"ok": yt.disconnect(acc)})
                # a autorizacao abre o navegador desta maquina: painel na rede usa o terminal
                if self.server.server_address[0] not in LOOPBACK_HOSTS:
                    return reply(
                        400,
                        {
                            "ok": False,
                            "error": f"painel na rede: no servidor, rode python lance.py youtube auth --conta {acc}",
                        },
                    )
                try:
                    restart = bool(json.loads(body or b"{}").get("restart"))
                except (ValueError, AttributeError):
                    restart = False
                from .views import refresh as refresh_views

                # as views aparecem logo depois de conectar, sem esperar o ciclo de 6h
                accounts.start_connect(acc, restart=restart, after=lambda: refresh_views(db))
                return reply(202, {"ok": True, "id": acc})
            except ValueError as exc:
                return reply(400, {"ok": False, "error": str(exc)})

        def _handle_save_template(self, name: str, body: bytes) -> None:
            from pipeline.config import Config, config_path
            from pipeline.util import load_json

            from .templates import save as save_template

            try:
                payload = json.loads(body or b"{}")
                if not isinstance(payload, dict):
                    raise ValueError("corpo precisa ser um objeto")
                # mesmas faixas e opcoes do config: template nao quebra o render
                clean = _sanitize_config(
                    {
                        "render": dict(payload.get("render") or {}),
                        "branding": dict(payload.get("branding") or {}),
                    }
                )
                payload = {**payload, **clean}
                path = config_path()
                current = load_json(path, {}) or {}
                save_template(path, current, name, payload)
                cfg.data = Config.load(path).data
            except Exception as exc:
                self._send(
                    400,
                    json.dumps({"ok": False, "error": str(exc)}).encode(),
                    "application/json; charset=utf-8",
                )
                return
            self._send(200, b'{"ok":true}', "application/json; charset=utf-8")

        def _handle_login(self, body: bytes) -> None:
            from urllib.parse import parse_qs

            try:
                form = parse_qs(body.decode("utf-8", "replace"))
            except Exception:
                self._send(400, b"bad body", "text/plain")
                return
            password = (form.get("password") or [""])[0]
            ip = self.client_address[0] if self.client_address else "?"
            ok, result = auth.login(ip, password) if auth else (False, "auth indisponivel")
            if ok:
                self._redirect("/", _cookie(result, cookie_secure, auth.ttl))
                return
            msg = f'<div class="err">{result}</div>'
            body = LOGIN_PAGE.replace("{erro}", msg).encode("utf-8")
            self._send(200, body, "text/html; charset=utf-8")

        def _serve_preview(self, path: str) -> None:
            slug = path.rsplit("/", 1)[-1].removesuffix(".mp4")
            known = {r["slug"] for r in db.streams(None)}
            if slug not in known:
                self._send(404, b"unknown stream", "text/plain")
                return
            from .preview import ensure

            file = ensure(cfg, slug)
            if not file or not file.exists():
                self._send(204, b"", "video/mp4")
                return
            self._send_file(file, "video/mp4")

        def _serve_media(self, path: str) -> None:
            name = path.rsplit("/", 1)[-1]
            stem, _, ext = name.partition(".")
            try:
                clip_id = int(stem)
            except ValueError:
                self._send(400, b"bad id", "text/plain")
                return
            row = db.clip(clip_id)
            if not row or not row["path"]:
                self._send(404, b"clip not found", "text/plain")
                return

            target = Path(row["path"])
            if ext == "jpg":
                target = target.with_suffix(".jpg")
            elif ext == "faces.jpg":
                # frame da escolha de rosto (camera errada): muda a cada abertura
                target = target.with_suffix(".faces.jpg")
                if target.exists() and target.resolve().is_relative_to(out_dir):
                    self._send_file(target, "image/jpeg", cache=False)
                    return
            elif ext != "mp4":
                self._send(404, b"file missing", "text/plain")
                return
            if not target.exists() or not target.resolve().is_relative_to(out_dir):
                self._send(404, b"file missing", "text/plain")
                return

            ctype = "video/mp4" if ext == "mp4" else "image/jpeg"
            self._send_file(target, ctype, cache=True)

        def _serve_events(self) -> None:
            """Tempo real por SSE: um evento a cada mudanca no banco.

            O worker roda em outro processo, entao o painel olha marcas baratas do banco a
            cada segundo e avisa o que mudou (candidates, clips, streams, log); o navegador
            recarrega so aquilo. Ping a cada 15s; a conexao fecha em 30 min e o navegador
            reconecta sozinho. No maximo SSE_MAX conexoes abertas ao mesmo tempo.
            """
            import time as _time

            with _sse_lock:
                if _sse_open[0] >= SSE_MAX:
                    self._send(503, b'{"error":"muitas conexoes"}', "application/json")
                    return
                _sse_open[0] += 1
            try:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.send_header("X-Accel-Buffering", "no")
                self._security_headers()
                self.end_headers()
                self.close_connection = True
                from .signal import mark as signal_mark

                def marks_now() -> dict[str, str]:
                    return {**db.change_marks(), "signal": signal_mark(cfg.work_dir)}

                last = marks_now()
                self.wfile.write(b"retry: 3000\nevent: hello\ndata: {}\n\n")
                self.wfile.flush()
                started = beat = _time.time()
                while _time.time() - started < SSE_LIFETIME_S:
                    _time.sleep(SSE_POLL_S)
                    marks = marks_now()
                    kinds = [k for k in marks if marks[k] != last.get(k)]
                    if kinds:
                        last = marks
                        data = json.dumps({"kinds": kinds})
                        self.wfile.write(f"event: change\ndata: {data}\n\n".encode())
                        self.wfile.flush()
                        beat = _time.time()
                    elif _time.time() - beat > 15:
                        self.wfile.write(b": ping\n\n")
                        self.wfile.flush()
                        beat = _time.time()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                pass
            finally:
                with _sse_lock:
                    _sse_open[0] -= 1

        def _serve_app(self, path: str) -> None:
            """Painel novo (web/, React): o build em web/dist, servido em /app.

            CSP estrita: script, estilo e requisicao so deste servidor.
            """
            dist = (WEB_DIST).resolve()
            if not (dist / "index.html").exists():
                body = APP_NOT_BUILT.encode("utf-8")
                self._send(200, body, "text/html; charset=utf-8")
                return
            rel = path[len("/app/") :] if path.startswith("/app/") else ""
            target = (dist / rel).resolve() if rel else dist / "index.html"
            # nada fora de web/dist; rota desconhecida cai no index (o painel usa #/rota)
            if dist not in target.parents and target != dist / "index.html":
                target = dist / "index.html"
            if not target.is_file():
                target = dist / "index.html"
            ctype = APP_TYPES.get(target.suffix.lower(), "application/octet-stream")
            body = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            # os arquivos de assets/ tem hash no nome: podem ficar em cache; o index nao
            immutable = "/assets/" in target.as_posix()
            self.send_header(
                "Cache-Control", "public, max-age=31536000, immutable" if immutable else "no-store"
            )
            self._security_headers(APP_CSP)
            self.end_headers()
            self.wfile.write(body)

        def _send_file(self, file: Path, ctype: str, cache: bool = False) -> None:
            """Arquivo em pedacos, com suporte a Range.

            Sem Range o player do navegador nao consegue pular para o meio do video (o
            Safari nem toca), e o arquivo inteiro ia para a memoria antes de responder.
            """
            size = file.stat().st_size
            wanted = parse_range(self.headers.get("Range"), size)
            if wanted == "invalid":
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self._security_headers()
                self.end_headers()
                return
            start, end = wanted if wanted else (0, size - 1)
            length = end - start + 1 if size else 0
            self.send_response(206 if wanted else 200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(length))
            self.send_header("Accept-Ranges", "bytes")
            if wanted:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Cache-Control", "public, max-age=3600" if cache else "no-store")
            self._security_headers()
            self.end_headers()
            with file.open("rb") as fh:
                fh.seek(start)
                left = length
                while left > 0:
                    chunk = fh.read(min(256 * 1024, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)

    return Handler


def parse_range(header: str | None, size: int) -> tuple[int, int] | str | None:
    """'bytes=100-199' -> (100, 199). None sem Range valido para usar; 'invalid' quando
    o pedido cai fora do arquivo (vira 416). So um intervalo: e o que players pedem."""
    if not header or not header.startswith("bytes=") or size <= 0:
        return None
    spec = header[len("bytes=") :].split(",", 1)[0].strip()
    first, _, last = spec.partition("-")
    try:
        if first == "":  # 'bytes=-500': os ultimos 500
            n = int(last)
            if n <= 0:
                return "invalid"
            return max(0, size - n), size - 1
        start = int(first)
        end = int(last) if last else size - 1
    except ValueError:
        return None
    if start >= size or start > end:
        return "invalid"
    return start, min(end, size - 1)


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request: Any, client_address: Any) -> None:
        """Cliente fechando conexao (reload da pagina, video trocando) nao e erro."""
        return


def lan_ip() -> str:
    """IP desta maquina na rede de casa (o que o celular digita); 127.0.0.1 sem rede.

    connect em UDP so escolhe a interface de saida: nenhum pacote sai.
    """
    import socket

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))
        return str(sock.getsockname()[0])
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def serve(
    cfg: Any,
    db: DB,
    port: int = 8787,
    open_browser: bool = True,
    host: str = "127.0.0.1",
    auth: Any = None,
    cookie_secure: bool = False,
    open_path: str = "/",
) -> None:
    httpd = _Server((host, port), _handler(cfg, db, auth, cookie_secure))
    shown = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    url = f"http://{shown}:{port}/"
    if auth is not None and auth.enabled:
        log(f"[painel] {url}  (senha ativa, ctrl+c para sair)")
    else:
        log(f"[painel] {url}  (SEM SENHA — apenas local)")
    if open_browser:
        target = url.rstrip("/") + open_path
        threading.Timer(1.0, lambda: webbrowser.open(target)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        log("[painel] encerrado")
    finally:
        httpd.server_close()
