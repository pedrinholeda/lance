# Desenvolvendo o lance

Python puro, sem framework: uma thread por live, subprocessos de ffmpeg para tudo que é
vídeo, SQLite para o estado e um painel em `http.server` da biblioteca padrão.

## Requisitos

- Python 3.10+ (CI roda em 3.12)
- ffmpeg com libass, para o selftest e para rodar de verdade
- `OPENROUTER_API_KEY` só para rodar numa live; testes e selftest não usam rede

## Setup e o dia a dia

```bash
python -m venv .venv
.venv\Scripts\activate                            # Windows
pip install -r requirements.txt -r requirements-dev.txt

ruff check . && ruff format .                     # lint e formatação
pytest                                            # unitários, ~1s, sem ffmpeg
python lance.py selftest                          # E2E offline: vídeo sintético → clipe
python lance.py run --only canal1 --minutes 10    # uma live de verdade, por 10 min
python lance.py serve                             # painel em http://127.0.0.1:8787
```

O que está em `CONTRIBUTING.md` vale aqui: commits no formato Conventional Commits e docs
atualizadas no mesmo PR.

### Testes

`tests/` cobre o que é função pura: config, gate de picos, limites do corte, leitura do
JSON do LLM, banco, sessão do painel e fila. O **selftest** cobre o caminho de vídeo de
ponta a ponta com um vídeo gerado pelo próprio ffmpeg (duas explosões de áudio),
heurística no lugar do LLM e um ASR falso em dois níveis (confere que o ASR final só
recebe o trecho do clipe). Nenhum dos dois cobre captura real, chat
ou APIs: mudanças nessas partes precisam de um teste numa live.

## Painel novo (`web/`)

O painel novo é React + Vite + TypeScript + Tailwind + TanStack Query, na pasta `web/`
(direção e telas em [DESIGN.md](DESIGN.md)). O Node só é preciso para compilar: o build vira
arquivos estáticos em `web/dist`, que o `server.py` serve em `/app`, atrás do mesmo login e
com CSP estrita (script, estilo e requisição só do próprio servidor). O painel antigo
continua em `/` até o novo fazer tudo o que ele faz.

```bash
cd web
npm ci
npm run build     # confere os tipos e gera web/dist
npm run dev       # desenvolvimento em http://localhost:5173/app/, falando com o lance em 8787
```

Tempo real: o painel novo escuta `/api/events` (SSE). Como o worker roda em outro
processo, o servidor olha marcas baratas do banco a cada segundo e avisa o que mudou
(candidatos, clipes, lives, log); o navegador recarrega só aquilo. Sem a conexão, o painel
volta a buscar o estado a cada 3s.

Sem o build, `/app` mostra como compilar. O CI tem um job `web` que roda `npm ci` e
`npm run build`.

## Arquitetura

```mermaid
flowchart LR
  subgraph Captura["por live (thread)"]
    SL["streamlink / yt-dlp"] --> FF["ffmpeg<br/>segmentos de 6s"] --> RING[("ring/<br/>últimos 10 min")]
    CHAT["chat<br/>IRC / chat-downloader"]
  end
  RING --> WIN["janela de 90s<br/>a cada 20s"]
  WIN --> GATE{"gate grátis<br/>áudio + chat"}
  CHAT --> GATE
  GATE -- "candidato (~10%)" --> ASR["transcrição"] --> JEV{"Jev<br/>juiz barato"}
  JEV -- aprovado --> LLM["LLM de visão<br/>nota, corte, layout, copy"]
  LLM -- "nota ≥ min_score" --> RENDER["render 9:16<br/>legenda + facecam + marca"]
  RENDER --> OUT[("out/ + SQLite")] --> PUB["fila de publicação<br/>YouTube"]
```

A regra que manda no desenho: **cada etapa só roda no que passou pela anterior**, e as
etapas ficam mais caras da esquerda para a direita. O gate de áudio e chat é grátis e
descarta ~90% do tempo; transcrição e Jev custam frações de centavo; o LLM de copy só vê
o que o Jev aprovou. É isso que deixa 5 lives em ~US$ 1,80/dia.

### Módulos

| arquivo | responsabilidade |
|---|---|
| [`lance.py`](../lance.py) | CLI: `add`, `run`, `serve`, `doctor`, `selftest`, `publish`, `purge`… e a migração do nome do banco. |
| [`lance/supervisor.py`](../lance/supervisor.py) | Sobe um worker por live ativa, reinicia o que morre, pega lives novas do painel sem reiniciar, roda a fila de publicação (30s) e a limpeza. |
| [`lance/worker.py`](../lance/worker.py) | O ciclo de uma live: garante a captura, materializa a janela, roda o gate, e para cada candidato chama ASR → juiz → corte → facecam → render → banco → auto-publicação. |
| [`lance/capture.py`](../lance/capture.py), [`lance/ring.py`](../lance/ring.py) | Captura como um par `streamlink --stdout \| ffmpeg` (`PipedCapture`: se um morre, o outro é encerrado), gravando segmentos `.ts` de 6s; sem streamlink, o ffmpeg baixa a URL do yt-dlp. O ring mantém os últimos N segundos e concatena a janela sem re-encode. |
| [`pipeline/audio.py`](../pipeline/audio.py) | STFT do áudio a 16 kHz → volume, fluxo espectral, centroide e ZCR por segundo. |
| [`pipeline/moments.py`](../pipeline/moments.py) | Funde áudio e chat em z-score robusto (mediana/MAD) e escolhe os picos separados por `min_sep_s`. |
| [`lance/chatlive.py`](../lance/chatlive.py), [`lance/twitch_irc.py`](../lance/twitch_irc.py) | Mensagens por segundo e mensagens de "hype", em memória. Twitch por IRC anônimo, o resto por chat-downloader. |
| [`lance/asr.py`](../lance/asr.py) | Transcrição em dois níveis: triagem barata (`triage_chain`, Groq) no candidato e cadeia final (OpenRouter → Groq → OpenAI → faster-whisper local) no clipe aprovado, com timestamp por palavra quando o backend dá. |
| [`lance/jev.py`](../lance/jev.py) | Cliente da Decisions API do OpenRouter para o Jev: várias perguntas tipadas numa chamada. |
| [`lance/classify.py`](../lance/classify.py) | A cascata Jev → LLM, extração de frames, e `choose_bounds`, que ancora o corte em fala e aplica piso e teto. |
| [`lance/prompts/`](../lance/prompts) | Prompt do LLM (`classify_system.txt`) e perguntas do Jev (`jev_gate.json`). |
| [`lance/llm.py`](../lance/llm.py) | Roteador OpenAI-compatible/Anthropic com cooldown por provider e parse tolerante de JSON. |
| [`lance/facecam.py`](../lance/facecam.py) | Acha a facecam (Jev ou YuNet), cacheia por live e confere em cada clipe aprovado. |
| [`pipeline/render.py`](../pipeline/render.py), [`pipeline/motion.py`](../pipeline/motion.py) | Filtergraph do ffmpeg para os layouts `stack` (empilhado)/`pip`/`face`/`game`, com `resolve_layout` decidindo o final pelo template; legenda ASS karaokê, gancho e marca; enquadramento por movimento no modo `crop`. |
| [`lance/templates.py`](../lance/templates.py), [`lance/branding.py`](../lance/branding.py) | Perfis de render e marca por canal. |
| [`lance/publish.py`](../lance/publish.py), [`lance/publish_youtube.py`](../lance/publish_youtube.py) | Fila com agendamento e retry exponencial; upload resumível e OAuth do YouTube. |
| [`lance/db.py`](../lance/db.py) | SQLite em WAL, uma conexão por thread: lives, clipes, log, custo, fila. Migrações leves por `ALTER TABLE`. |
| [`lance/server.py`](../lance/server.py), [`lance/dashboard.py`](../lance/dashboard.py) | API do painel: estado, preview ao vivo, mídia, configurações; serve o `web/` em `/app`. |
| [`lance/auth.py`](../lance/auth.py) | Senha PBKDF2, sessão assinada por HMAC, bloqueio por IP após 5 erros. |
| [`lance/maintenance.py`](../lance/maintenance.py) | Retenção de clipes, log e custo. Clipe não publicado fica com todos os arquivos (a não ser que `keep_unpublished_days` diga outra coisa); o rejeitado perde o vídeo depois de `rejected_days`. |
| [`pipeline/config.py`](../pipeline/config.py) | Defaults + `config.json` + overrides `LANCE_*`. |

### Decisões que não são óbvias

- **O worker engole exceção de propósito.** Cada ciclo roda num `try` que loga e segue:
  uma live com problema nunca derruba as outras. Fora do loop, a exceção sobe.
- **Buffer em disco, não em memória.** Segmentos `.ts` com `-c:v copy` custam quase nada
  de CPU, e a janela sai por concat sem re-encode (0,1s).
- **O streamlink baixa, não só resolve.** O filtro de anúncio da Twitch só age quando o
  streamlink faz o download; com `--stream-url` os anúncios entravam no buffer e o token da
  URL expirava no meio da live. No streamlink 8 o filtro é sempre ligado; a flag
  `--twitch-disable-ads` fica para as versões 6.x.
- **OpenCV nunca abre arquivo pelo caminho.** No Windows, `cv2.imread` e
  `FaceDetectorYN.create(caminho)` falham calados em caminho com acento
  (`C:\Users\Usuário\...`). Toda leitura passa por `pipeline/cvio.py`, que lê os bytes
  com numpy e entrega o conteúdo ao OpenCV.
- **Captura parada não reprocessa.** Se o segmento mais novo tem mais de ~45s, o worker
  espera em vez de analisar buffer velho, porque isso gastaria API à toa.
- **Dedupe em dois níveis.** Em memória por tempo de parede (janelas vizinhas veem o mesmo
  evento) e no banco por sobreposição ≥ 50% (sobrevive a restart).
- **Varredura contínua.** O worker guarda até onde já procurou picos (`scan["until"]`,
  tempo de parede) e cada ciclo começa dali, não de uma faixa fixa do fim da janela. O
  ponto só avança no fim do ciclo: se ele cair no meio, o próximo varre de novo e o dedupe
  evita repetir. Captura reiniciada ou live parada zeram o ponto. A lógica está em
  `catchup_span` e `scan_range`, funções puras testadas em `tests/test_scan.py`.
- **Custo medido, não estimado.** O custo vem de `usage.cost` da resposta da API, porque
  imagem tem preço próprio por provedor.

### Limites conhecidos

Estão em [ROADMAP.md](ROADMAP.md) com o plano de correção. Os principais: a referência do
gate é só a própria janela (ruído vira candidato em live calma, há um teste que documenta
isso) e reiniciar a captura limpa o buffer.

## Releases

O [release-please](https://github.com/googleapis/release-please) lê os commits da `main`
e mantém um PR de release com o changelog acumulado e a versão nova em `pyproject.toml` e
`lance/__init__.py`. Fazer merge desse PR cria a tag `vX.Y.Z` e a Release. `feat` sobe a
minor, `fix` a patch; `!` ou `BREAKING CHANGE:` sobe a major (a minor enquanto for 0.x).
