<h1 align="center">lance</h1>

<p align="center">
  <em>Assiste suas lives, acha o lance e entrega o corte vertical pronto para postar.</em>
</p>

<p align="center">
  <a href="https://github.com/pedrinholeda/lance/actions/workflows/ci.yml"><img src="https://github.com/pedrinholeda/lance/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licen%C3%A7a-MIT-blue" alt="Licença MIT"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="Python 3.10+">
</p>

Live boa tem um ou dois momentos por hora que viram corte. Achar esses momentos é
assistir a live inteira, e cortar, legendar e postar é mais meia hora por clipe.

O lance faz isso sozinho, em várias lives ao mesmo tempo. Ele ouve o áudio e lê o chat em
tempo real e, quando algo explode, transcreve o trecho, mostra alguns frames para um modelo
de IA decidir se vale e corta em 9:16, com legenda palavra por palavra, facecam e a sua
marca. Se você quiser, publica no YouTube.

> Fork do [cortai](https://github.com/hadagalberto/cortai). Veja [Origem e licença](#origem-e-licença).

## O que faz

**Assiste**
- Várias lives ao mesmo tempo: Twitch, YouTube e Kick, uma thread por live
- Guarda os últimos 10 minutos em disco, sem re-encode
- Chat da Twitch por IRC anônimo, sem login; YouTube e Kick por chat-downloader
- Live nova ou parada pelo painel, sem reiniciar nada

**Decide**
- Um gate grátis de áudio e chat descarta ~90% do tempo antes de qualquer API
- Só o candidato é transcrito e julgado por um modelo barato (Jev)
- Só o que o Jev aprova vai para o LLM de visão, que dá a nota, escolhe onde começa e
  termina o corte e escreve título, gancho e hashtags
- O juiz julga com o seu gosto: cada pedido leva exemplos do que você aprovou e rejeitou
- Clipe repetido não sai duas vezes, nem depois de reiniciar
- Custo medido de verdade em cada chamada: ~US$ 1,80/dia em 5 lives

**Corta**
- Vertical 1080x1920, com o corte ancorado no começo e no fim da fala
- Legenda karaokê: 2–3 palavras por vez, a palavra falada acende
- Facecam detectada sozinha e conferida em cada clipe; o modelo escolhe o layout:
  **empilhado** (webcam em cima, jogo embaixo, o padrão), webcam num canto, só a reação ou
  só o jogo
- Logo, @ e chamada por canal, com templates

**Publica**
- Você aprova na Revisão; o canal publica sozinho os aprovados, um por horário, até 6 por dia
- Título, legenda e hashtags pela IA quando o juiz não deu; nova tentativa com espera crescente
- Público sai agendado no YouTube: o PC pode ficar desligado no horário. Ao ligar o PC, o
  lance pode só enviar a fila e fechar
- Ou pegue os arquivos (`.mp4`, `.txt`, `.json`) e use o seu postador

**Painel**
- Início com o dia (para revisar, o que sai no canal, gasto), Lives com o sinal ao vivo,
  Clipes com a Revisão, Estilo do vídeo com prévia, Canal com a fila e Ajustes
- Funciona no celular, na rede de casa (`iniciar --host`, com senha)

## Como funciona

```mermaid
flowchart LR
  LIVE["live"] --> RING[("últimos<br/>10 min")] --> GATE{"áudio + chat<br/>grátis"}
  GATE -- "~10% do tempo" --> ASR["transcrição"] --> JEV{"juiz barato"}
  JEV -- aprovado --> LLM["LLM vê frames<br/>+ texto"] --> RENDER["corte 9:16<br/>legenda + facecam"] --> PUB["YouTube<br/>ou seu postador"]
```

Cada etapa só roda no que passou pela anterior, e elas ficam mais caras da esquerda para
a direita. É isso que mantém o custo baixo. A arquitetura completa está em
[docs/DESENVOLVIMENTO.md](docs/DESENVOLVIMENTO.md).

## Instalação

Precisa de **Python 3.10+**, **ffmpeg com libass** e uma chave do
**[OpenRouter](https://openrouter.ai)**, que resolve transcrição, juiz e LLM.

### Docker (recomendado para VPS)

```bash
git clone https://github.com/pedrinholeda/lance.git
cd lance
cp .env.example .env                          # preencha OPENROUTER_API_KEY e PANEL_PASSWORD
docker compose up -d --build
```

Painel em `http://SEU_IP:8787`. `work/`, `out/`, `config/` e `branding/` ficam montados
como volume: você edita na máquina, não dentro do container. A config fica em
`config/config.json`; na primeira subida a pasta é criada com o `config.json` do projeto, e
o painel grava nela.

> **Vindo de uma versão anterior com Docker?** A config passou de `./config.json` para
> `./config/config.json`. Antes de subir: `mkdir config && cp config.json config/`.

### Direto na máquina

```bash
git clone https://github.com/pedrinholeda/lance.git
cd lance
python -m venv .venv
.venv\Scripts\activate                        # Windows · source .venv/bin/activate no Linux/macOS
pip install -r requirements.txt
copy .env.example .env                        # cp no Linux/macOS; preencha OPENROUTER_API_KEY
python lance.py doctor                        # diz exatamente o que falta
```

Sem Python ou ffmpeg:

| sistema | Python | ffmpeg |
|---|---|---|
| Windows | `winget install Python.Python.3.12` (marque "Add to PATH") | `winget install Gyan.FFmpeg` |
| Ubuntu/Debian | `sudo apt install python3 python3-venv python3-pip` | `sudo apt install ffmpeg` |
| macOS | `brew install python@3.12` | `brew install ffmpeg` |

Feche e reabra o terminal depois de instalar, para entrar no PATH.

## Primeiro uso

**No Windows, dois cliques em `iniciar.bat`.** Abre o painel no navegador e deixa o
supervisor rodando; a live que você cadastrar no painel começa sozinha. Para parar, feche a
janela. Pelo terminal é o mesmo comando:

```bash
python lance.py iniciar             # painel + supervisor; abre http://127.0.0.1:8787/app/
```

O painel precisa ser compilado uma vez (`cd web && npm ci && npm run build`). Os comandos
de sempre continuam valendo:

```bash
python lance.py add --url https://www.twitch.tv/canal1
python lance.py add --url https://www.twitch.tv/ishowspeed --idioma en --legenda pt
python lance.py run                 # todas as lives ativas
python lance.py serve               # só o painel, em http://127.0.0.1:8787/app/
python lance.py editar 15 --gancho "O NPC SURTOU" --sem-chamada   # refaz o clipe #15
python lance.py apagar 15          # apaga o clipe #15 e os arquivos dele
python lance.py remover canal1     # tira a live da lista (os clipes ficam)
python lance.py calibrar           # nota mínima sugerida pelos seus votos 👍/👎
```

Os clipes saem em `out/AAAA-MM-DD/<live>/<live>_HHMMSS_<nota>.mp4`, com um `.txt` (título,
legenda e hashtags), um `.json` (metadados) e o trecho limpo `.src.mp4` ao lado, que deixa
trocar o gancho e a chamada depois.

| comando | faz |
|---|---|
| `add --url URL` · `rm` · `list` | cadastra, para e lista lives |
| `iniciar [--host 0.0.0.0]` | painel e supervisor juntos (o que o `iniciar.bat` roda); `--host` abre no celular |
| `run [--only live] [--minutes N] [--esperar]` | roda o supervisor (`--esperar`: sem live, espera uma entrar pelo painel) |
| `serve [--host 0.0.0.0]` | painel web |
| `clips` | lista o que saiu |
| `vod LINK` | corta uma live que já passou (VOD da Twitch/Kick) ou um vídeo do YouTube, mais rápido que o tempo real; também no painel, em Lives |
| `compilado --live X [--dia AAAA-MM-DD] [--top 5] [--tema bug] [--dias 7]` | junta os melhores clipes do dia num vídeo só; `--tema` só um tipo (bug, acidente, susto, raiva, risada, jogada), `--dias` mais dias para trás, `--live todas` todas as lives |
| `editar ID [--gancho T] [--chamada T] [--sem-chamada]` | troca as frases e refaz o clipe |
| `publish --clip ID` · `queue [--drain]` | publica e mostra a fila do YouTube |
| `enviar` | agenda e envia a fila no YouTube uma vez e fecha (o que roda ao ligar o PC) |
| `facecam live` | testa a detecção da facecam |
| `purge [--dry-run]` | limpeza de disco |
| `doctor` · `selftest` | confere o ambiente · teste de ponta a ponta sem rede |
| `passwd` | senha do painel |

Os primeiros candidatos com nota baixa são o classificador trabalhando: ele está dizendo
"isso não presta" e evitando lixo no seu canal.

## Configuração

Pelo painel (**Ajustes**) ou no `config.json`. Qualquer chave também aceita override
por ambiente: `LANCE_MOMENTS__PEAK_Z=1.7`. As três que mais importam:

| chave | padrão | efeito |
|---|---|---|
| `moments.peak_z` | 1.3 | sensibilidade do gate. Mais alto = menos candidatos e menos custo |
| `classify.min_score` | 7.0 | nota mínima do clipe. 8+ é seco, 6 é spam |
| `publish.auto` / `daily_max` | `false` / 6 | publica sozinho os aprovados, um por horário de `schedule_hours`, na ordem de `publish.order` (nota, novos ou antigos) |

Todas as chaves, os modelos e como trocar, custo e CPU estão em
[docs/CONFIGURACAO.md](docs/CONFIGURACAO.md). Para publicar no YouTube, siga
[docs/YOUTUBE.md](docs/YOUTUBE.md) (seis passos, uma vez só).

## Acesso pela rede

Na sua máquina o painel abre em `127.0.0.1` sem senha. Para abrir no celular ou em outro
computador da mesma rede:

```bash
python lance.py passwd
python lance.py iniciar --host 0.0.0.0     # no Windows: iniciar.bat --host 0.0.0.0
```

O console mostra o endereço para digitar no celular (`http://192.168.x.x:8787/app/`). Na
primeira vez o Windows pergunta se libera o Python no firewall: libere só para redes
privadas. Com `--host`, o painel pede a senha também no próprio computador. Para só o painel,
sem o supervisor, use `serve --host 0.0.0.0`.

Fora de casa, o jeito mais simples é o [Tailscale](https://tailscale.com): instale no
computador e no celular e abra `http://<nome-do-pc>:8787/app/`, com o nome liberado em
`LANCE_PANEL_HOSTS` (abaixo).

Sem senha configurada, o painel gera uma e imprime no console na primeira vez que sobe
exposto. A sessão é um cookie `HttpOnly; SameSite=Strict` assinado, de 12h; cinco erros
bloqueiam o IP por 5 minutos. Na internet, coloque um proxy com HTTPS na frente (nginx,
Caddy) e rode com `--secure-cookie`.

**Proteção contra outros sites.** Um site aberto no seu navegador não consegue mexer no
painel nem ler dele:

- sem senha, o painel só responde a `127.0.0.1`, `localhost` e `::1` (barra DNS rebinding);
- toda ação que muda algo exige que a requisição venha do próprio painel e em JSON;
- o painel não aceita mudar endpoints de IA (`llm`, `asr.base_urls`) nem as pastas
  (`work_dir`, `out_dir`): isso só no `config.json`, editado à mão.

Atrás de um proxy ou com um domínio próprio, libere o nome:
`LANCE_PANEL_HOSTS=painel.exemplo.com` (vários separados por vírgula). Com essa variável
definida, só esses nomes e o loopback são aceitos, mesmo com senha.

## Integrar com o seu postador

1. **Pasta**: varra `out/**/*.json` (`title`, `hook`, `caption`, `hashtags`, `start_ts`,
   `end_ts`, `score`), poste e marque como enviado.
2. **SQLite**: `SELECT ... FROM clips WHERE status='rendered'` em `work/lance.db`, depois
   `UPDATE clips SET status='published'`.
3. **Python**: em `lance/worker.py`, depois de `db.add_clip`, chame o seu módulo.

O clipe é gravado e registrado antes de qualquer postagem; nada aqui bloqueia.

## Perguntas frequentes

**Quanto custa?**
Numa live calma, ~26 candidatos por hora, que dá ~US$ 1,80/dia em 5 lives. O custo está na
triagem, não no clipe. Fora a API, 5 lives 1080p60 baixam ~72 GB/dia. Detalhe por etapa
em [docs/CONFIGURACAO.md](docs/CONFIGURACAO.md#custo).

**Precisa de GPU?**
Não. O render de um clipe de 18s leva 4–9s de CPU, e 5 lives com 1 clipe/hora cada usam
menos de meia CPU. GPU não ajuda: o gargalo é o filtergraph, não o encode.

**Só funciona com GTA?**
Funciona com qualquer live, mas o prompt de hoje foi afinado para GTA. Ele fica em
`lance/prompts/` e o plano é ter prompt por canal ([roadmap](docs/ROADMAP.md)).

**O modelo vê o vídeo?**
Vê alguns frames do trecho, a transcrição e os sinais de áudio e chat. Acerta reação com
contexto, mas pode perder algo que só aparece em movimento.

**Posso clipar qualquer canal?**
Tecnicamente sim, mas o direito sobre a live é do streamer. A regra do projeto: **só
clipe canal que autoriza**. Muitos têm programa de clipping, alguns pagam por view, outros
proíbem. Twitch, a política do jogo e a regra de "conteúdo reutilizado" do YouTube valem
para o que você publica. O lance não verifica permissão; essa parte é sua.

## Solução de problemas

| mensagem | causa | solução |
|---|---|---|
| `python não é reconhecido` | não entrou no PATH | use `py` no Windows, ou reinstale marcando "Add to PATH" |
| `externally-managed-environment` (Linux) | Python do sistema protegido | use o venv, não `--break-system-packages` |
| `ffmpeg não encontrado` | terminal aberto antes da instalação | feche e reabra; confira com `ffmpeg -version` |
| `ModuleNotFoundError` | venv não ativado | ative o `.venv` de novo |
| `Microsoft Visual C++ 14.0 required` | pip velho tentando compilar | `pip install --upgrade pip` |
| sem segmento novo, "aguardando a live" | live offline ou URL mudou | confira a URL; o log da captura está em `work/<live>/logs/capture.log` |
| upload falha no YouTube | token, cota ou API | veja [as quatro coisas que vão te morder](docs/YOUTUBE.md#quatro-coisas-que-vão-te-morder) |

Para tudo que der errado, `python lance.py doctor` é o primeiro passo.

## Limites conhecidos

- Reiniciar a captura limpa o buffer: você perde o histórico, não ganha clipe corrompido.
- A facecam é achada por rosto: streamer de costas ou com a câmera desligada sai em `game`.
- A legenda erra nome de jogo e gíria; `asr.keyterms` ajuda.
- Se o disco encher, a captura para. O `doctor` mostra o espaço livre.

O que está sendo corrigido, e em que ordem, está no [roadmap](docs/ROADMAP.md).

## Estrutura

```
lance.py              CLI
lance/                tempo real: captura, worker, juiz, facecam, painel, publicação
  prompts/            prompt do LLM e perguntas do juiz
pipeline/             motor: áudio, picos, render, config
tests/                testes unitários (pytest)
docs/                 configuração, YouTube, desenvolvimento, design, roadmap
  design/prototipo/   telas do protótipo do painel novo
branding/             logo e marca
work/  out/           estado e clipes (fora do git)
```

O papel de cada módulo está em [docs/DESENVOLVIMENTO.md](docs/DESENVOLVIMENTO.md#módulos).

## Status e roadmap

**1.0: pronto para o uso diário** numa máquina Windows. Assiste as lives, corta, você revisa no
painel e o canal publica sozinho os aprovados.

Depois da 1.0, sem data: um **app para Windows e Mac** com tudo incluso (o mesmo painel numa
casca), webcam em círculo, mais estilos de legenda e dublagem. A lista está em
[docs/ROADMAP.md](docs/ROADMAP.md#depois-da-10); o que já saiu, no [CHANGELOG](CHANGELOG.md).

## Contribuindo

Bug e PR são bem-vindos. Veja o [CONTRIBUTING.md](CONTRIBUTING.md) para o setup, o que
rodar antes do PR e o formato dos commits.

## Origem e licença

O lance é um fork do [cortai](https://github.com/hadagalberto/cortai), que fez toda a base:
captura, gate, cascata de modelos, facecam, render e painel.

MIT, veja [LICENSE](LICENSE), que mantém o aviso de copyright original. A licença cobre
o código, não o que você clipa: o direito sobre a live é do streamer.
