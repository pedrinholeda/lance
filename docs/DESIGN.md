# Design do painel

A referência para o painel novo do lance: a ideia, o visual, as telas e as decisões que o
código precisa respeitar. O protótipo navegável está em [design/prototipo/](design/prototipo/)
(cópia do canvas "lance — painel" no claude.ai).

Inspirado nos projetos do [Luciano dii Souza](https://github.com/lucianodiisouza): a mesa de
som do Voulum, a barra de comandos e o cuidado com acabamento do Flecha, o editor e a stack
do PrimeClip.

## A ideia: mesa de cortes

O lance já funciona como uma mesa de som: ouve o nível de cada live e corta no pico. O
painel mostra isso do jeito que o sistema pensa.

- **Cada live é um canal**, com medidor do sinal (áudio + chat) e a **linha do gate**
  desenhada em cima. Barra acima da linha acende; candidato aparece como um ponto.
- **O sistema mostra o raciocínio.** Todo candidato, aprovado ou não, aparece com a nota,
  quem decidiu (juiz ou juiz → LLM) e o motivo.
- **Humano no meio.** O modelo aprova; a pessoa decide se vai ao ar. Cada decisão vira dado
  para calibrar o gate (fase 5 do [roadmap](ROADMAP.md)).

## Princípios

1. **Acabamento é parte de estar correto.** Espaçamento, alinhamento, claro e escuro e
   estados vazios são revisados como bug. PR que muda algo visível leva print nos dois temas.
2. **Nome no lugar de número.** "Sensibilidade: seca / normal / agressiva" em vez de
   `peak_z = 1.3`. O número exato fica visível para quem quiser, nunca é o rótulo.
3. **Toda opção explica o efeito** numa frase embaixo, inclusive o custo quando houver.
4. **Segredo é só de escrita.** Chave de API é colada, testada e salva; depois aparece só
   como "termina em a91f". O painel nunca devolve a chave inteira, nem para quem está logado.
5. **Nada de pegadinha de custo.** Toda ação que gasta API diz que gasta; as que não gastam
   (prévia de template, re-render) dizem que não gastam.
6. **Funciona no celular.** Revisar clipe pelo telefone é um caso de uso real: menus
   empilham, tabelas largas rolam dentro da caixa, alvos de toque com 44px ou mais.

## Visual

### Marca

O logo é o **Pico**: barras de som, e a do pico (a que vira clipe) em destaque, o mesmo
medidor da tela Lives. Arquivos em [`assets/brand/`](../assets/brand/):

- `lance-icone.svg` (fundo preto, pico amarelo) e `lance-icone-amarelo.svg` (fundo amarelo,
  barras pretas, o usado na barra lateral);
- `lance-favicon.svg`, com 3 barras só, para 32 e 16 px (o ícone da aba, `web/public/favicon.svg`);
- PNG em 512, 192 e 32 px.

O painel inteiro usa **Inter** (OFL, empacotada no build pelo `@fontsource-variable/inter`, sem
buscar nada de fora), inclusive a palavra "lance". As três propostas de marca estão na página
"Identidade visual" do canvas.

### Cores

Versão clean (novembro de 2026): mais espaço, menos borda e o claro mais limpo. O tema segue o
sistema; o rodapé da barra lateral tem **Sistema / Claro / Escuro**, guardado no navegador
(`web/src/theme.ts`). O protótipo da versão clean está na página "Versão clean" do canvas.

Menu da versão clean, 6 abas: **Início** (primeiro o que precisa de você: os clipes para revisar,
com o tempo estimado e "Começar revisão"; depois o resumo numa linha: canal hoje, fila em dias
(ponto laranja acima de 7), lives e gasto; primeiros passos só enquanto falta algum
obrigatório; atalhos para Lives; os próximos no canal; os últimos clipes), **Lives** (Ao vivo, vídeos antigos,
atividade), **Clipes** (Revisão + Clipes: abas por situação, seleção e ações em lote, clipe
aberto), **Estilo do vídeo** (Montagem, em abas), **Canal** (Publicação: os próximos a sair com o
horário de cada um, os outros aprovados recolhidos) e **Ajustes** (Configurações em essencial e
todos, Gastos, Armazenamento). Na tela estreita as 6 abas ficam lado a lado, com rótulo curto.
Os endereços antigos (`#/revisao`, `#/custos`) e os nomes novos (`#/lives`, `#/canal`,
`#/ajustes`, `#/estilo`) abrem a tela certa; `#/ao-vivo?add` e `#/ao-vivo?vod` já abrem o
pedaço da tela.

Visual novo (dezembro de 2026, issue #162): o jeito dos apps da Apple. Fundo preto ou cinza-claro,
superfícies sem borda separadas por espaço, cinzas do macOS e **uma cor de destaque só: o
amarelo da legenda karaokê**, na ação principal de cada tela. A cor que marca a palavra falada
no clipe é a cor do produto. O mockup aprovado (Início e revisão de clipe) é o ponto de partida
das telas.

| token | escuro | claro | uso |
|---|---|---|---|
| `bg` | `#000000` | `#f5f5f7` | fundo da página |
| `sidebar` | `#0e0e10` | `#fbfbfd` | barra lateral |
| `surface` | `#1c1c1e` | `#ffffff` | cartões e listas agrupadas |
| `muted` | `#2c2c2e` | `#e9e9ee` | campos, item ativo, segmentados |
| `border` | `#2c2c2e` | `#e5e5ea` | separador entre linhas de uma lista |
| `fg` | `#f5f5f7` | `#1d1d1f` | texto |
| `fg-muted` | `#a1a1a6` | `#6e6e73` | texto secundário |
| `fg-subtle` | `#98989d` | `#6e6e73` | rótulos pequenos (passa 4,5:1) |
| `accent` | `#FFD60A` | `#FFD60A` | destaque, sempre com texto `#141414` por cima |
| `accent-text` | `#FFD60A` | `#8a6100` | destaque usado como cor de texto |
| `live` / ok | `#30d158` | `#248a3d` | no ar, sucesso |
| `warn` | `#ff9f0a` | `#c93400` | atenção (token vencendo, fila longa) |
| `danger` | `#ff6961` | `#d70015` | falha definitiva, rejeitar |
| `info` | `#64d2ff` | `#0071a4` | enviando, marca "novo" |

Escuro é o padrão; o tema segue o sistema, com troca manual em Configurações. Amarelo
nunca é texto sobre fundo claro: no tema claro, texto de destaque usa `accent-text`.

### Tipografia

Inter, tamanho base de 15px, números com largura fixa (`tnum`). Só oito tamanhos, como
classes do Tailwind definidas em `web/src/index.css` (nunca `text-[13px]`):

| classe | tamanho | uso |
|---|---|---|
| `text-display` | 56px | só o número grande do Início (clipes para revisar) |
| `text-title1` | 34px | título da tela, peso 700 |
| `text-title2` | 28px | título do clipe aberto, número grande |
| `text-title3` | 22px | título de seção |
| `text-headline` | 17px | título de cartão, peso 600 |
| `text-body` | 15px | texto |
| `text-footnote` | 13px | texto secundário, rótulos |
| `text-caption` | 12px | selos e contadores |

### Forma

Cartões com raio de 20px, sem borda e sem sombra: o espaço separa os grupos. Listas
agrupadas (como os Ajustes do iOS) para filas e opções, com separador fino entre as linhas.
Botões em pílula, com pelo menos 44px na ação principal.
Segmentados (`Todos / Aprovados / Reprovados`) para escolhas curtas e excludentes. Ícones
em traço, 16px, nunca emoji.

## Estrutura

- **Barra lateral fixa**: Ao vivo · Revisão (com contador) · Clipes · Publicação · Custos ·
  Configurações. No rodapé, estado do supervisor e versão.
- **Barra de comandos `⌘K`**: `add twitch.tv/x`, `pausar canal1`, `publicar #15`, ir para
  qualquer clipe ou configuração.
- **Atalhos na Revisão**: `A` aprovar, `R` rejeitar, `J K L` player, `[ ]` início e fim.

## Telas

| tela | para quê | o que ela precisa do backend |
|---|---|---|
| **Ao vivo** | ver cada live como um canal: preview, sinal, gate, candidatos | série do sinal por live; candidatos estruturados (hoje saem do texto do log) |
| **Revisão** | aprovar ou rejeitar o que o modelo aprovou; ajustar corte, layout e texto | status de revisão no clipe; rota para editar e re-renderizar |
| **Clipes** | tudo o que saiu, por status, com voto positivo/negativo e precisão | existe quase tudo (`clips`, `feedback`) |
| **Publicação** | conta e cota do YouTube, publicar sozinho, horários, fila com cada estado | existe (fila, retry, fila de aprovados: um por horário de `schedule_hours`, até `daily_max`) |
| **Custos** | total, por clipe aprovado, por etapa, por live, por dia; aviso de gasto | existe (`usage`); falta o aviso de gasto diário |
| **Configurações** | chaves e contas, detecção, vídeo e marca, limpeza, acesso | salvar chave só de escrita; ler e gravar config com segurança (fase 1) |
| **Montagem do corte** | como o clipe é montado: webcam, legenda, gancho, marca, com prévia | existe a prévia de 1 frame (`template_preview.py`); itens "novo" abaixo |
| **Onboarding** | primeiro uso: ambiente, chave, primeira live, marca, publicação | rota de teste da chave; `doctor` em JSON |

### Montagem do corte: o que o render já faz e o que é novo

Já existe no `render.py` (só precisa de interface): layouts **empilhado** (padrão para
"jogo + reação", com divisão ajustável e legenda na divisão), `pip`, `face` e `game`; webcam
nos 4 cantos com tamanho, deslocamento e borda; barras desfocadas ou zoom que segue o
movimento; legenda karaokê com palavras por vez, tamanho, altura, cor e fonte; gancho com
contorno e tamanho; @, logo e chamada.

Marcado como **novo** no protótipo, e que vira trabalho no render:

- webcam em **círculo**;
- estilos de legenda **caixa**, **contorno grosso** e **discreta**;
- gancho em **caixa** ou **faixa**, e a **duração** do gancho (hoje fixa em 6s);
- **barra de progresso** no rodapé e **chamada só no fim**.

A marcação de **área coberta** (onde os botões do Shorts e do TikTok cobrem o vídeo) é só
guia na prévia: não vai para o render.

Template inicial proposto: empilhado com 40% de webcam, legenda na divisão, gancho por 3s e
barra de progresso.

## Decisões

**Painel web primeiro, app depois, com o mesmo código.** O lance precisa rodar 24h numa VPS,
onde não existe app. O painel é web, servido pelo próprio Python. O app para Windows e Mac
vem depois como uma casca Tauri em volta do mesmo painel, com Python e ffmpeg dentro (o
caminho do PrimeClip). No app, o primeiro passo do onboarding só confirma que está tudo
incluso e a chave vai para o cofre do sistema em vez do `.env`.

**Stack.** React + Vite + TypeScript + Tailwind + TanStack Query numa pasta `web/`. O build
vira arquivos estáticos que o `server.py` serve; no Docker, um estágio Node faz o build e a
imagem final continua só Python. Tempo real por SSE (eventos do servidor, que a biblioteca
padrão consegue servir), no lugar de recarregar o estado a cada poucos segundos.

**Segurança antes da API nova.** Uma API maior com o buraco de CSRF atual aumenta o risco: a
fase 1 do roadmap vem antes.

**O painel antigo fica no ar** até o novo fazer tudo o que ele faz.

## Como evoluir o design

1. Mude no canvas (ou peça a mudança lá).
2. Aprovada a direção, atualize `docs/design/prototipo/` e este arquivo no mesmo PR.
3. Telas são implementadas uma por PR, com print no claro e no escuro.
