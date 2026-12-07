"""Publicacao no YouTube: OAuth2 (uma vez) + upload resumivel.

Como usar:
  1. baixe o client_secret.json do Google Cloud e ponha na raiz do projeto
  2. python lance.py youtube auth      (abre o navegador, autoriza, salva o token)
  3. python lance.py publish --clip 15 --privacy unlisted
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pipeline.util import ROOT, log

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
# a autorizacao pede tambem leitura: as views dos clipes voltam para a nota (lance/views.py)
SCOPES_AUTH = [*SCOPES, "https://www.googleapis.com/auth/youtube.readonly"]
TOKEN_PATH = ROOT / "work" / "youtube_token.json"
# varias contas: a "principal" fica no arquivo de sempre; as outras, uma por arquivo aqui
TOKEN_DIR = ROOT / "work" / "youtube"
DEFAULT_ACCOUNT = "principal"
ACCOUNT = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")


def account_id(account: str | None) -> str:
    """Nome de conta valido (vira nome de arquivo): minusculas, numeros e hifen."""
    acc = (account or DEFAULT_ACCOUNT).strip().lower()
    if not ACCOUNT.match(acc):
        raise ValueError("nome da conta: letras minusculas, numeros e hifen (ate 32)")
    return acc


def token_path(account: str | None = None) -> Path:
    acc = account_id(account)
    return TOKEN_PATH if acc == DEFAULT_ACCOUNT else TOKEN_DIR / f"{acc}.json"


def connected_accounts() -> list[str]:
    """Contas com token salvo."""
    out = [DEFAULT_ACCOUNT] if TOKEN_PATH.exists() else []
    if TOKEN_DIR.is_dir():
        out += sorted(p.stem for p in TOKEN_DIR.glob("*.json") if ACCOUNT.match(p.stem))
    return out


# aceita o arquivo na raiz (uso local) ou em work/ (que e volume no Docker)
CLIENT_SECRET_CANDIDATES = [ROOT / "client_secret.json", ROOT / "work" / "client_secret.json"]


class YouTubeError(RuntimeError):
    pass


def client_secret_path() -> Path | None:
    for path in CLIENT_SECRET_CANDIDATES:
        if path.is_file():
            return path
    return None


def client_secret_ok() -> bool:
    path = client_secret_path()
    if not path:
        return False
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return False
    return "installed" in data or "web" in data


def authorized(account: str | None = None) -> bool:
    path = token_path(account)
    if not path.exists():
        return False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return False
    return bool(data.get("refresh_token") or data.get("token"))


def can_read(account: str | None = None) -> bool:
    """O token tambem le o canal? Sem isso as views nunca voltam (token antigo, so upload)."""
    try:
        data = json.loads(token_path(account).read_text(encoding="utf-8"))
    except Exception:
        return False
    scopes = data.get("scopes") or []
    if isinstance(scopes, str):
        scopes = scopes.split()
    return SCOPES_AUTH[-1] in scopes


def status(account: str | None = None) -> dict[str, Any]:
    path = client_secret_path()
    # para PUBLICAR basta o token: ele carrega client_id/secret para o refresh.
    # o client_secret.json so e necessario para autorizar uma vez.
    return {
        "client_secret": client_secret_ok(),
        "client_secret_path": str(path) if path else None,
        "can_authorize": client_secret_ok(),
        "authorized": authorized(account),
        "ready": authorized(account),
        "token_path": str(token_path(account)),
    }


def _credentials(account: str | None = None):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    path = token_path(account)
    if not path.exists():
        raise YouTubeError(f"conta {account_id(account)} sem token: conecte em Publicacao")
    # sem forcar escopo: renovar pedindo so upload gravava o token de volta sem a leitura,
    # e as views paravam de voltar no primeiro envio depois de conectar
    creds = Credentials.from_authorized_user_file(str(path))
    if not creds.valid:
        if not creds.refresh_token:
            raise YouTubeError("token sem refresh: conecte a conta de novo")
        creds.refresh(Request())
        path.write_text(creds.to_json(), encoding="utf-8")
    return creds


def authorize(
    port: int = 0,
    account: str | None = None,
    timeout: int | None = None,
    on_url: Any = None,
) -> dict[str, Any]:
    """Abre o navegador, autoriza e salva o token. Precisa rodar uma vez.

    timeout: segundos esperando o Google voltar; sem ele, aba fechada = espera eterna.
    on_url: recebe o link da autorizacao, para o painel mostrar quando o navegador que
    abriu nao e o certo.
    """
    if not client_secret_ok():
        raise YouTubeError(
            "client_secret.json nao encontrado. Coloque na raiz do projeto ou em work/. "
            "Veja o README, secao 'Publicar no YouTube'."
        )
    from google_auth_oauthlib.flow import InstalledAppFlow

    class Flow(InstalledAppFlow):
        def authorization_url(self, **kwargs: Any) -> Any:
            url, state = super().authorization_url(**kwargs)
            if on_url:
                on_url(url)
            return url, state

    secret_file = client_secret_path()
    flow = Flow.from_client_secrets_file(str(secret_file), SCOPES_AUTH)
    creds = flow.run_local_server(
        port=port,
        open_browser=True,
        authorization_prompt_message="Autorize no navegador que abrir...",
        success_message="Autorizado. Pode fechar esta aba.",
        timeout_seconds=timeout,
    )
    path = token_path(account)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(creds.to_json(), encoding="utf-8")
    log(f"[youtube] conta {account_id(account)} conectada")
    return {"ok": True, "account": account_id(account)}


def disconnect(account: str | None = None) -> bool:
    """Apaga o token da conta (no Google, o acesso se revoga em myaccount.google.com)."""
    path = token_path(account)
    if not path.exists():
        return False
    path.unlink()
    return True


def video_stats(ids: list[str], account: str | None = None) -> dict[str, dict[str, int]]:
    """Views e likes dos videos (ate 50 por chamada, 1 unidade de cota)."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError

    if not ids:
        return {}
    path = token_path(account)
    if not path.exists():
        raise YouTubeError(f"conta {account_id(account)} sem token")
    # sem forcar escopo: o token pode ter so upload (autorizado antes desta versao)
    creds = Credentials.from_authorized_user_file(str(path))
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())
        path.write_text(creds.to_json(), encoding="utf-8")
    youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)
    try:
        resp = youtube.videos().list(part="statistics", id=",".join(ids[:50])).execute()
    except HttpError as exc:
        if exc.status_code in (401, 403):
            raise YouTubeError(
                "token sem permissao de leitura: rode 'python lance.py youtube auth' de novo"
            ) from exc
        raise YouTubeError(f"erro do YouTube ({exc.status_code})") from exc
    out = {}
    for item in resp.get("items") or []:
        st = item.get("statistics") or {}
        out[item["id"]] = {
            "views": int(st.get("viewCount") or 0),
            "likes": int(st.get("likeCount") or 0),
        }
    return out


def upload(
    video: Path,
    title: str,
    description: str = "",
    tags: list[str] | None = None,
    privacy: str = "unlisted",
    category_id: str = "20",
    publish_at: str | None = None,
    progress: Callable[[float], None] | None = None,
    account: str | None = None,
) -> dict[str, Any]:
    """Envia o arquivo e devolve {'id', 'url'}. publish_at = ISO8601 agendado."""
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    if not video.exists():
        raise YouTubeError(f"arquivo nao existe: {video}")

    creds = _credentials(account)
    youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)

    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:5000],
            "tags": [t.lstrip("#") for t in (tags or [])][:30],
            "categoryId": category_id,
        },
        "status": {
            "privacyStatus": (
                "private"
                if publish_at
                else (privacy if privacy in ("public", "unlisted", "private") else "unlisted")
            ),
            "selfDeclaredMadeForKids": False,
        },
    }
    if publish_at:
        body["status"]["publishAt"] = publish_at
    media = MediaFileUpload(str(video), mimetype="video/mp4", chunksize=-1, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        try:
            chunk, response = request.next_chunk()
        except HttpError as exc:
            reason = ""
            try:
                reason = (
                    json.loads(exc.content.decode())
                    .get("error", {})
                    .get("errors", [{}])[0]
                    .get("reason", "")
                )
            except Exception:
                pass
            if reason == "quotaExceeded":
                raise YouTubeError("cota diaria do YouTube esgotada (volta em 24h)") from exc
            if reason == "uploadLimitExceeded":
                raise YouTubeError("limite de uploads do canal atingido por hoje") from exc
            if reason == "youtubeSignupRequired":
                raise YouTubeError("a conta Google nao tem canal no YouTube") from exc
            raise YouTubeError(f"erro do YouTube ({reason or exc.status_code})") from exc
        if chunk and progress:
            progress(float(chunk.progress() or 0.0))

    vid = response.get("id")
    return {
        "id": vid,
        "url": f"https://youtu.be/{vid}",
        "title": title,
        "account": account_id(account),
    }
