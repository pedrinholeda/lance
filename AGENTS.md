# AGENTS.md

Orientação para agentes de IA e contribuidores do **lance**: assiste lives, acha o momento
que vira corte e entrega o clipe vertical com legenda, pronto para revisar e publicar.

O papel de cada módulo e as decisões que não são óbvias estão em
[docs/DESENVOLVIMENTO.md](docs/DESENVOLVIMENTO.md). As regras de PR, commit e release estão
no [CONTRIBUTING.md](CONTRIBUTING.md). Aqui fica o que você precisa saber antes de mexer.

## Layout

```
lance.py              CLI (todos os comandos: iniciar, run, serve, vod, editar...)
lance/                tempo real: captura, worker, juiz, facecam, painel, publicação
  server.py           API do painel (biblioteca padrão, sem framework)
  worker.py           o loop de cada live: gate, transcrição, juiz, corte
  prompts/            prompts do LLM e perguntas do juiz (texto, não código)
pipeline/             motor: áudio, picos, render com ffmpeg, config
web/                  painel em React + Vite + Tailwind; o build vai para web/dist
tests/                pytest, sem rede nem ffmpeg (o selftest cobre o ffmpeg)
docs/                 configuração, YouTube, desenvolvimento, design, roadmap
```

## Stack

- **Python 3.10+** no backend, só com o que está em `requirements.txt`. O servidor do
  painel usa `http.server` da biblioteca padrão de propósito.
- **ffmpeg com libass** faz todo o vídeo; o filtergraph é montado em `pipeline/render.py`.
- **SQLite** em `work/lance.db` (`lance/db.py`), uma conexão por thread.
- **OpenRouter** para LLM, juiz e transcrição; toda chamada registra o custo em `usage`.
- **React + TypeScript** no painel, com TanStack Query para os dados.

## Convenções

- Código e comentários em português, sem acento nos identificadores; docs com acento.
- Comentário explica por quê, não o quê.
- Prompts ficam em `lance/prompts/*.txt`, nunca em string no código.
- Configuração nova entra em `pipeline/config.py` (padrão) e em `docs/CONFIGURACAO.md`.
- Exceção dentro do worker é logada e engolida: uma live com problema não derruba as
  outras. Fora do worker, deixe subir.
- Rota nova do painel que muda algo exige JSON e origem do próprio painel (já feito em
  `server.py`; siga o padrão das rotas vizinhas).

## Comandos

```bash
pip install -r requirements.txt -r requirements-dev.txt
python lance.py iniciar          # painel + supervisor em http://127.0.0.1:8787/app/
cd web && npm ci && npm run build  # painel (o CI roda o build)
pytest -q                        # testes
ruff format . && ruff check .    # formatação e lint
python lance.py selftest         # ponta a ponta sem rede (precisa de ffmpeg)
```

## Faça / Não faça

| Faça | Não faça |
|---|---|
| Teste que falha sem a correção, junto da correção | Mudança especulativa sem reproduzir o bug |
| Função pura para a parte testável (como `choose_bounds`) | Teste que chama rede, ffmpeg ou a API de IA |
| Chamada de API nova depois do gate, com custo em `usage` | Chamar o LLM em todo trecho da live |
| Ler arquivo de imagem por `pipeline/cvio.py` | `cv2.imread` direto (quebra em caminho com acento) |
| Segredo no `.env`, documentado no `.env.example` | Chave em código, config, doc ou log |

## Armadilhas

- Painel novo não aparece depois de mudar `web/src` → o servidor serve `web/dist`; rode o
  build.
- Mudou um módulo do backend e o painel dá erro estranho → o lance em execução tem módulos
  antigos carregados; reinicie o processo.
- Teste do gancho falhando depois de mexer em `classify_system.txt` → os exemplos entre
  "Como escrever o gancho" e "Voce tambem escolhe" precisam caber em 36 caracteres.
- Windows com acento no caminho do usuário → arquivo `.cmd` precisa ser gravado com a
  página de código certa (veja `lance/desktop.py`).

## Workflow

- Commits em Conventional Commits, uma ideia por commit, em português.
- Uma branch e um PR por mudança; README e `docs/` mudam no mesmo PR.
- Antes de dizer que terminou: `ruff format --check .`, `ruff check .`, `pytest -q`, o
  build do `web/` quando mexer no painel, e diga o que não foi verificado (live real,
  YouTube, ffmpeg).
- Mudou a estrutura, um comando ou uma convenção? Atualize este arquivo.
