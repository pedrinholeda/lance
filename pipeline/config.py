from __future__ import annotations

import copy
import json
import os
import shutil
from pathlib import Path
from typing import Any

from .util import ROOT, load_json

DEFAULTS: dict[str, Any] = {
    "work_dir": "work",
    "out_dir": "out",
    "live": {
        "buffer_seconds": 600,
        # cabe context_pre + context_post + um ciclo: ate o primeiro pico ganha o setup inteiro
        "window_s": 90,
        "cycle_s": 20,
        "min_buffer_s": 95,
        "quality": "best",
        "chat_enabled": True,
        "max_streams": 5,
        # ciclo lento deixa um buraco: o proximo cobre ate isto de atraso, o resto pula
        "max_catchup_s": 180,
    },
    "moments": {
        "top_n": 10,
        "min_sep_s": 45,
        "peak_z": 1.3,
        # referencia longa do z-score: ultimos 20 min da live (vale depois de 3 min)
        "baseline_s": 1200,
        "baseline_min_s": 180,
        # piso da escala do volume: menos que isso de variacao e ruido, nao pico
        "loud_min_scale_db": 1.5,
        "pre_roll_s": 15,
        "post_roll_s": 20,
        # o modelo so escolhe o inicio dentro do que ve: 35s antes do pico cabe o setup
        "context_pre_s": 35,
        "context_post_s": 25,
        "min_clip_s": 20,
        "max_clip_s": 45,
        # respiro depois da ultima fala, para o fim nao cortar a reacao na ultima silaba
        "tail_s": 1.0,
        # fala ainda no ar no fim do corte: estende ate ela acabar, no maximo isto (0 desliga)
        "speech_guard_s": 2.5,
        # contrast: silencio -> explosao (moments.contrast_series)
        "weights": {"loudness": 1.0, "flux": 0.7, "chat": 1.3, "contrast": 0.4},
    },
    "asr": {
        "language": "pt",
        "chain": ["openrouter", "groq", "openai", "local"],
        # triagem barata da janela de todo candidato; a cadeia acima so no clipe aprovado.
        # Sem chave de nenhum destes, tudo vai na cadeia acima (um nivel so).
        "triage_chain": ["groq"],
        "models": {
            "openrouter": "elevenlabs/scribe-v2",
            "groq": "whisper-large-v3-turbo",
            "openai": "whisper-1",
        },
        "local_model": "small",
        "keyterms": ["GTA", "GTA V", "GTA 6", "Los Santos", "Trevor", "Franklin", "Michael"],
    },
    "llm": {"cooldown_s": 180, "providers": []},
    "classify": {
        "min_score": 7.0,
        "frames": 6,
        "mode": "cascade",
        "jev": {
            "enabled": True,
            "model": "typesafe/jev-1.14",
            "min_score": 5.5,
            "min_event": 0.5,
        },
    },
    "pricing": {
        # US$/min; Groq: US$ 0,04/hora no whisper-large-v3-turbo (groq.com/pricing)
        "asr": {"openai": 0.006, "groq": 0.000667, "local": 0.0},
        "llm": {"default": {"in": 0.50, "out": 2.00}},
        "brl_per_usd": 5.40,
        # aviso no painel quando o gasto do dia passa disto (US$); 0 desliga
        "daily_alert_usd": 0,
        # travas (lance/budget.py): passou do orcamento do dia ou do limite por hora, a
        # triagem pausa; 0 desliga
        "daily_budget_usd": 0,
        "max_candidates_per_hour": 0,
    },
    # clipes dos espectadores na Twitch (lance/twitch_clips.py); precisa de TWITCH_CLIENT_ID
    # e TWITCH_CLIENT_SECRET no .env. Dispara com minimum+ clipes em window_s e mult x o
    # normal do canal, olhando a janela que terminou age_s atras (a API mostra com atraso)
    "twitch_clips": {"enabled": True, "window_s": 90, "minimum": 6, "mult": 3.0, "age_s": 180},
    "facecam": {
        "enabled": True,
        "provider": "jev",
        "refresh_s": 900,
        "samples": 20,
        "jev_samples": 3,
        "min_confidence": 0.12,
        "pad": 3.4,
        "min_frame_hits": 0.3,
    },
    "render": {
        "mode": "pad_blur",
        "focus_x": 0.5,
        # fim suave: video escurece e audio abaixa nos ultimos instantes
        "fade_out_s": 0.35,
        "audio_fade_out_s": 0.6,
        # volume do clipe no padrao de Shorts/TikTok/Reels (None desliga)
        "loudness_lufs": -14,
        # corta pausa de silencio entre falas (so quando o jogo tambem esta quieto)
        "cut_silence": False,
        "silence_min_gap": 0.8,
        # gancho teaser: 2.5s do climax abrem o clipe, depois ele volta ao comeco
        "teaser": False,
        "teaser_s": 2.5,
        # quanto tempo o gancho fica na tela (s); a chamada do topo entra depois dele
        # gancho por 3s: le-se rapido e libera a tela para o lance (template inicial)
        "hook_s": 3.0,
        # gancho "destaque": frase amarela em 2 linhas logo abaixo da webcam, complemento
        # entre parenteses em branco, jogo escurecido (hook_dim) e saida em fade;
        # "classico": o texto amarelo no alto de antes
        "hook_style": "destaque",
        "hook_font": "Archivo Black",
        "hook_destaque_color": "&H0024C8FF",
        "hook_destaque_size": 96,
        "hook_dim": 0.5,
        "hook_fade_s": 0.45,
        # a fala entra quando o gancho destaque sai (os dois disputariam a emenda)
        "hook_hides_captions": True,
        # palavrao no audio: "off" (padrao), "distorcao" (voz tremida e abafada), "bipe" ou
        # "mudo"; liga na Montagem
        "audio_censor": "off",
        # troca de camera no meio do clipe: reacao forte vai para a webcam, lance do jogo
        # para o jogo em tela cheia (pipeline/camswitch.py, local)
        "cam_switch": True,
        # fala ininteligivel vira legenda comica (arabe ou ???, alternando)
        "garbled_caption": True,
        # barra fina embaixo que enche ao longo do clipe
        "progress_bar": True,
        "progress_bar_h": 12,
        "width": 1080,
        "height": 1920,
        "fps": 30,
        "crf": 20,
        "preset": "veryfast",
        "audio_bitrate": "192k",
        "burn_subs": True,
        "hook_caption": True,
        "sub_size": 76,
        "karaoke_size": 96,
        "karaoke_words": 3,
        "karaoke_margin_v": 300,
        "hook_size": 92,
        "sub_margin_v": 300,
        "blur_sigma": 22,
        "pip_scale": 0.37,
        "pip_position": "tr",
        "pip_offset_y": 400,
        "pip_margin": 44,
        "pip_border": 8,
        # "jogo + reacao": stack (webcam em cima, jogo embaixo) ou pip (webcam num canto)
        "cam_layout": "stack",
        "stack_split": 0.4,
        "stack_border": 6,
        "stack_caption_at_seam": True,
        # no empilhado, @ e chamada no alto da webcam (fora da legenda do jogo)
        "stack_brand_top": True,
        # tira "[risos]", "(musica)" e afins da legenda (o juiz ainda le)
        "caption_drop_events": True,
        # palavrao na legenda queimada vira p*** (o audio nao muda)
        "caption_censor": True,
        # legenda num idioma so: traduz (LLM barato) a fala de outro idioma no clipe aprovado
        "caption_one_language": True,
        # guarda o trecho limpo (.src.mp4) para trocar gancho e chamada depois
        "keep_source": True,
        # margem da fonte limpa antes e depois do corte: a revisao estende o clipe nela
        # (10s de cada lado; o fim tambem para onde a live ainda nao tinha chegado)
        "source_pad_s": 10.0,
    },
    "publish": {
        # publicar sozinho: fila de aprovados, 1 por horario de schedule_hours (vazio =
        # 9, 12, 15, 18, 20 e 22h), ate daily_max por dia
        "auto": False,
        # ordem da fila: "nota" (mais alta antes), "novos" ou "antigos"
        "order": "nota",
        # com privacy "public": envia antes, ja agendado no YouTube (publishAt), e o PC nao
        # precisa estar ligado no horario; false = envia so na hora de cada horario
        "ahead": True,
        "daily_max": 6,
        "privacy": "unlisted",
        "category_id": "20",
        "description_footer": "",
        "schedule_hours": [],
        "max_attempts": 5,
        "retry_minutes": 5,
    },
    # estilos prontos de video e legenda; cada live escolhe um (painel: opcoes da live)
    "templates": {
        "default": {},
        "palavra-grande": {"render": {"karaoke_words": 1, "karaoke_size": 130}},
        "destaque-verde": {"render": {"karaoke_accent": "&H0066FF00"}},
        "frase-inteira": {
            "render": {"karaoke_words": 6, "karaoke_size": 72, "karaoke_accent": "&H00FFFFFF"}
        },
    },
    # importar VOD/video: altura maxima do download, espaco que sempre fica livre e se
    # guarda o video depois de cortado (por padrao apaga: cada clipe ja tem o trecho)
    "vod": {"max_height": 720, "min_free_gb": 10, "keep_source": False},
    # Windows: o PC nao suspende com o lance aberto (publicar sozinho depende disso)
    "system": {"keep_awake": True},
    "maintenance": {
        "enabled": True,
        "clip_retention_days": 30,
        "keep_unpublished_days": 0,
        # rejeitado perde o video depois de N dias (o voto fica); 0 = nunca
        "rejected_days": 7,
        "db_retention_days": 90,
        "run_every_hours": 6,
    },
    "branding": {
        "logo": "branding/logo.png",
        "logo_width": 220,
        "logo_position": "tr",
        # 1 = imagem como esta; menos que 1 deixa a imagem do canto translucida
        "logo_opacity": 1.0,
        "logo_label_size": 34,
        # fonte so do nome embaixo da imagem (Anton, Archivo Black, Bebas Neue, Bangers);
        # vazio = a mesma dos outros textos
        "logo_label_font": "",
        "handle": "",
        "cta": "SEGUE PRA MAIS",
        "accent": "0xFFD400",
        "handle_offset": 210,
        "cta_offset": 150,
        # credito do streamer embaixo no centro (twitch.tv/canal, kick.com/canal), do link
        # da live; desligado por padrao, liga na Montagem
        "credit": False,
        "credit_size": 34,
        "credit_offset": 70,
        # ultimos segundos: video escurece e a chamada aparece grande no meio
        "end_card": True,
        # tela final: fonte e tamanho da frase (vazio = a dos outros textos), e se mostra o @
        # (o nome do canal sai na fonte do nome embaixo da imagem, logo_label_font)
        "end_card_font": "",
        "end_card_size": 84,
        "end_card_handle": True,
        "end_card_s": 1.8,
    },
}


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


ENV_PREFIX = "LANCE_"
CONFIG_ENV = "LANCE_CONFIG"
# variaveis LANCE_* que configuram o processo, nao uma chave do config.json
RESERVED_ENV = {CONFIG_ENV, "LANCE_PANEL_HOSTS"}


def config_path() -> Path:
    """Onde fica o config.json. LANCE_CONFIG vence (Docker monta uma pasta; --config o
    define); sem ele, o da raiz do projeto. Todo mundo que le ou grava passa por aqui,
    para worker, supervisor e painel usarem o mesmo arquivo."""
    raw = os.environ.get(CONFIG_ENV)
    return Path(raw) if raw else ROOT / "config.json"


def save_config(data: dict[str, Any], path: Path | None = None) -> Path:
    """Grava sem nunca deixar o arquivo pela metade.

    Escreve num .tmp ao lado e troca com os.replace: quem le ao mesmo tempo (o supervisor
    relendo a cada 5s, outro container) ve o arquivo antigo inteiro ou o novo inteiro.
    A versao anterior fica em .bak.
    """
    target = path or config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        shutil.copyfile(target, target.with_name(target.name + ".bak"))
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, target)
    return target


def _seed(path: Path) -> None:
    """Primeira subida com LANCE_CONFIG numa pasta vazia: comeca do config.json do projeto."""
    default = ROOT / "config.json"
    if not path.exists() and path.resolve() != default.resolve() and default.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(default, path)


def _coerce(value: str, current: Any) -> Any:
    text = value.strip()
    if isinstance(current, bool):
        return text.lower() in ("1", "true", "yes", "on", "sim")
    if isinstance(current, int) and not isinstance(current, bool):
        return int(float(text))
    if isinstance(current, float):
        return float(text)
    if isinstance(current, list):
        return [p.strip() for p in text.split(",") if p.strip()]
    if current is None:
        for cast in (int, float):
            try:
                return cast(text)
            except ValueError:
                pass
        if text.lower() in ("true", "false"):
            return text.lower() == "true"
    return text


def _apply_env(data: dict[str, Any]) -> dict[str, Any]:
    """LANCE_RENDER__KARAOKE_SIZE=110 sobrepoe config.json sem editar arquivo.

    Separador __ porque chaves legitimas tem underscore (auto_min_score).
    """
    for key, raw in os.environ.items():
        if not key.startswith(ENV_PREFIX) or key in RESERVED_ENV:
            continue
        path = key[len(ENV_PREFIX) :].lower().split("__")
        if not all(path):
            continue
        node: Any = data
        for part in path[:-1]:
            if not isinstance(node.get(part), dict):
                node[part] = {}
            node = node[part]
        node[path[-1]] = _coerce(raw, node.get(path[-1]))
    return data


class Config:
    def __init__(self, data: dict[str, Any]):
        self.data = data
        self.work_dir = (ROOT / data["work_dir"]).resolve()
        self.out_dir = (ROOT / data["out_dir"]).resolve()

    def __getitem__(self, key: str) -> Any:
        return self.data[key]

    def section(self, key: str) -> dict[str, Any]:
        return self.data[key]

    @classmethod
    def load(cls, path: Path | None = None) -> Config:
        """JSON invalido levanta erro em vez de cair nos padroes calado: o worker e o
        supervisor pegam o erro e seguem com a ultima config boa."""
        p = path or config_path()
        _seed(p)
        try:
            data = load_json(p, {}) or {}
        except json.JSONDecodeError as exc:
            raise ValueError(f"config invalida em {p}: {exc}") from exc
        return cls(_apply_env(_deep_merge(DEFAULTS, data)))
