# Configuração

Tudo que dá para ajustar no lance, e o que cada ajuste custa ou muda.

## Onde fica cada configuração

| arquivo | o que guarda | você edita? |
|---|---|---|
| `.env` | chaves de API e senha do painel | sim |
| `config.json` (ou o caminho em `LANCE_CONFIG`; no Docker, `config/config.json`) | captura, corte, vídeo, marca, publicação, templates | pelo painel ou à mão |
| `lance/prompts/` | prompt do LLM e perguntas do juiz Jev | à mão, com cuidado |
| `work/lance.db` | lives cadastradas, clipes, custo, log | não |
| `work/panel_auth.json` | hash da senha, segredo da sessão | não |
| `work/youtube_token.json` | token do OAuth do YouTube | não |
| `work/<live>/facecam.json` | retângulo da facecam detectado | não |

**Por que não tudo no `.env`:** o `.env` é plano (`CHAVE=valor`) e o config é uma árvore,
com templates por canal, listas e objetos aninhados. Além disso o painel **escreve** no
`config.json`, e reescrever o `.env` de dentro do app corromperia comentários e aspas.

**Um arquivo para todos.** Worker, supervisor e painel leem e gravam o mesmo arquivo:
`LANCE_CONFIG` se estiver definido (o `--config` da linha de comando o define), senão o
`config.json` da raiz. O painel grava de forma atômica (escreve num `.tmp` e troca), então
ninguém lê o arquivo pela metade, e a versão anterior fica em `config.json.bak`. Se o JSON
estiver quebrado, quem já está rodando segue com a última config boa e o erro aparece no
log, em vez de cair calado nos valores padrão.

### Override por ambiente

Qualquer caminho do config aceita override por variável de ambiente, com `LANCE_` na
frente e `__` separando os níveis:

```bash
LANCE_RENDER__MODE=crop
LANCE_RENDER__KARAOKE_SIZE=110
LANCE_MOMENTS__PEAK_Z=1.7
LANCE_PUBLISH__AUTO=true
LANCE_PUBLISH__AUTO_MIN_SCORE=8
LANCE_ASR__KEYTERMS=GTA,Trevor,Franklin
```

Booleano aceita `true/1/on/sim`, lista aceita `a,b,c`, número é convertido sozinho.
**O que estiver no ambiente vence o `config.json`**, inclusive mudanças salvas pelo painel.
Use para testes e valores fixos; deixe o resto no painel.

### O que o painel não muda

`llm` (provedores, endpoints e `key_env`), `asr.base_urls`, `work_dir` e `out_dir` só mudam
editando o `config.json` à mão. Pelo painel, o salvar responde 400 se algum deles vier
diferente do atual. Motivo: quem chegasse no painel poderia mandar a chave de API para outro
servidor, ou apontar a limpeza de arquivos órfãos para qualquer pasta do disco.

Números fora da faixa e opções desconhecidas são corrigidos ao salvar (o número vai para o
limite mais próximo). A tela Ajustes do painel (`/app/#/configuracoes`) manda só
os campos que mudaram; templates e a prévia ficam em Estilo do vídeo, e as opções de cada live
em Lives (editar). Ela abre só com o essencial (publicar sozinho, custos, nota mínima, termos da
transcrição, disco); **Mostrar todos os ajustes** mostra o resto, e o painel lembra a escolha.

### O que vale sem reiniciar

Limiares, vídeo, marca e publicação valem no próximo ciclo. Modelo de ASR ou de copy
**exige reiniciar o supervisor**: os clientes são criados uma vez.

## Detecção do momento

| chave | padrão | efeito |
|---|---|---|
| `moments.peak_z` | 1.3 | limiar do gate. Mais alto = menos candidatos (e menos custo) |
| `moments.min_sep_s` | 45 | distância mínima entre dois candidatos |
| `moments.baseline_s` | 1200 | quanto da live serve de referência para o z dos picos (20 min) |
| `moments.baseline_min_s` | 180 | antes disso, a referência é só a janela de 90s |
| `moments.loud_min_scale_db` | 1.5 | variação de volume menor que isso conta como ruído |
| `moments.weights` | loudness 1.0, flux 0.7, chat 1.3, contrast 0.4 | peso de cada sinal no score; `contrast` é o silêncio → explosão: o volume acima da média dos 2 a 8s anteriores, só quando esse trecho estava calmo |
| `live.window_s` | 90 | janela de análise. Não desça de `context_pre + context_post + cycle` |
| `live.cycle_s` | 20 | intervalo entre análises |
| `classify.min_score` | 7.0 | filtro final do LLM (0–10) |
| `classify.jev.min_score` | 5.5 | filtro do juiz barato, antes do LLM |
| `live.max_catchup_s` | 180 | atraso máximo que um ciclo recupera (abaixo) |

Com webcam, cada candidato ganha também o **movimento na câmera**: quanto o streamer se
mexe em volta do pico, comparado com a janela (z robusto). Microfone e jogo chegam
misturados numa trilha só, então pelo áudio a fala de um personagem parece reação; a
webcam separa, porque o diálogo do jogo não mexe a câmera. O juiz recebe o número e uma
dica ("se mexeu forte", "quase não se mexeu: áudio alto pode ser só o jogo"). Local,
~2s de CPU por candidato, sem custo de API.

O sinal de chat conta pessoas, não mensagens: cada espectador conta no máximo uma vez a
cada 10s. Quem manda o mesmo emote vinte vezes vale uma reação (numa live do Kai Cenat,
10% das mensagens eram repetição assim). O painel mostra quantas foram descartadas.

Onda de mensagem igual ("todo mundo manda W", copypasta) vale 30%: nos últimos 6s, com
pelo menos 8 mensagens, se a mesma mensagem é 60% delas, ela pesa menos. Um momento de
verdade traz reação variada ("KKKK", "MANO", "que isso") e continua forte; uma onda
pedida sozinha não vira pico.

Sorteio também: quando, nos últimos 20s, pelo menos 3 mensagens e 15% do chat falam de
sorteio, pix, cupom, código, promo ou "link na bio", o chat vale 30% pelos 90s seguintes.
O áudio continua valendo inteiro, então um grito de verdade no meio ainda vira candidato.
`!comandos` de bot não contam. Ideia do [livecut-ai](https://github.com/Teodorox/livecut-ai)
(MIT).

**Clipes dos espectadores (Twitch).** Com `TWITCH_CLIENT_ID` e `TWITCH_CLIENT_SECRET` no
`.env` (app grátis em dev.twitch.tv/console), cada live da Twitch consulta a API oficial de
clipes a cada 30s. Quando muita gente clipa o mesmo trecho (`twitch_clips.minimum` clipes,
6, em `window_s` 90s e `mult` 3 vezes o normal do canal), o worker pede o corte daquele
instante. A Twitch mostra os clipes com atraso, então a janela olhada é a que terminou
`age_s` (180s) atrás; o buffer de 10 min ainda guarda o momento. Os títulos dos clipes vão
ao juiz como contexto (texto de terceiros, limpo e curto), e o juiz decide como sempre: as
travas de gasto valem. Trecho que já virou clipe não é cortado de novo. Desliga com
`twitch_clips.enabled: false`.

**Ciclo lento não perde pico.** Cada ciclo procura picos a partir de onde o anterior
parou, não numa faixa fixa. Se transcrição, LLM e render demorarem, a janela seguinte cresce
para cobrir o buraco, até `live.max_catchup_s`. Atraso maior que isso, como uma live que
ficou parada, pula o trecho mais antigo e avisa no log, para não reprocessar buffer velho
nem gastar API com ele. Em live movimentada isso significa mais candidatos avaliados do que
antes, porque antes uma parte deles nunca era vista.

**Referência longa.** O z de cada segundo compara com os últimos 20 minutos da live, não
só com a janela de 90s. Antes, toda janela tinha "picos" relativos a ela mesma, e ruído de
live calma virava candidato (e custo de ASR e juiz). Nos 3 primeiros minutos de uma live
ainda não há histórico e vale a janela. Trocar de jogo ou de cena muda a média; ela se
ajusta em alguns minutos.

Ajuste fino para lançamento grande (o README original foi escrito pensando no GTA VI):

- `moments.peak_z`: baixe para `1.0` nos primeiros dias. Chat e áudio vão saturar; gate
  alto demais perde o pico, baixo demais gera lixo. Meça.
- `moments.min_sep_s`: suba para `90` se sair clipe repetido do mesmo evento.
- Clipe repetido: se um candidato divide mais da metade do tempo (do menor dos dois) com
  um clipe que já existe, fica o de maior nota. O repetido de nota igual ou menor nem é
  julgado de novo; o de nota maior substitui o antigo, a não ser que ele já tenha sido publicado.
- `classify.min_score`: 7 dá ~1 clipe a cada 20–30 min de live movimentada. 8+ é seco, 6 é spam.
- Calibrar com os votos: `python lance.py calibrar` mostra, para cada nota mínima, quantos
  👍/👎 ficariam, o acerto e quanto dos clipes bons sobra, e sugere a nota (F0.5: pesa mais
  acertar do que pegar tudo). `--aplicar` grava a sugestão. Com 20 votos ou mais, o painel
  mostra a sugestão ao passar o mouse na precisão. Só dá para ver se vale **subir**: o
  candidato reprovado não vira clipe e não recebe voto.
- O juiz julga com o seu gosto: cada pedido leva até 6 clipes que você aprovou e 6 que
  rejeitou na Revisão (os da própria live antes; `lance/taste.py`), e o prompt traz uma escala
  de nota (9-10 raro, 7 comum, 5-6 não vale). Antes ele dava 7 para quase tudo. Medido nos
  seus votos: 25% menos clipes na Revisão e 74% deles aprovados (antes 63%), perdendo uns 3
  de cada 26 bons. A Revisão continua decidindo: o juiz acerta uns 60% sozinho.
- LLM fora do ar e o Jev aprovou: o clipe sai sem título e com a nota mínima, não com a
  nota do Jev (que chegava a 9.7 e passava na frente na fila do canal).
- Calibrar o Jev (o filtro barato antes do LLM): o mesmo `calibrar` mostra, para cada
  `classify.jev.min_score`, quantas chamadas de LLM se poupam e quantos candidatos que o LLM
  aprovou se perderiam. Precisa de 30 candidatos que o Jev passou ao LLM com a nota dele
  gravada (desde a 0.16; antes ela não ficava salva).

## Duração do corte

O corte **não é fixo**. Para cada candidato, o modelo recebe uma janela de contexto
(`context_pre_s` 35s antes + `context_post_s` 25s depois do pico), vê três frames em volta
do pico (3s antes, no pico e 2,5s depois: a causa, o momento e a reação), a transcrição e
devolve `start_s`/`end_s` do trecho que vale a pena. O prompt pede o **setup** (o que o
streamer fazia, o que causou a reação) e o **payoff** (a reação inteira): quem não viu a
live precisa entender o clipe sozinho. E pede que os **2 primeiros segundos** já mostrem
algo acontecendo (o lance, o rosto reagindo ou a fala que importa): setup que abre em tela
parada, menu ou fala solta começa mais perto do momento, porque quem rola o feed decide em
~1,5s. Depois o código ancora os limites:

1. **snap em fala**: o início volta para o começo da frase e o fim avança até o término.
   Não corta palavra nem reação no meio.
2. **piso** `min_clip_s` (20s): se o modelo pedir menos, estende **para trás** primeiro
   (o que falta costuma ser o setup) e só estende o fim se não houver mais janela antes.
3. **teto** `max_clip_s` (45s): se pedir mais, corta.

Se o modelo não devolver limites (juiz Jev sozinho, ou o LLM fora do ar), o corte vai de
`pre_roll_s` (15s) antes a `post_roll_s` (20s) depois do pico, com os mesmos três ajustes.

Além da nota geral, o modelo dá uma nota para cada parte: **gancho** (os 2 primeiros
segundos seguram?), **momento** (vale um corte?), **visual** (dá para ver a causa?),
**energia** (a reação é forte?) e **ritmo** (sem enrolação?). Vem na mesma chamada, sem
custo extra que se veja, e aparece no cartão do clipe (verde de 7 para cima, vermelho
abaixo de 5): mostra por que o clipe ganhou aquela nota.

A resposta do modelo é conferida antes de usar: `"keep": "false"` em texto vale como
reprovado, nota com vírgula (`"8,5"`) é lida como número, nota fora de 0 a 10 é limitada, e
o que não dá para ler vira reprovado em vez de derrubar o ciclo.

## Enquadramento e facecam

`render.mode`: `pad_blur` (nada é cortado, barras desfocadas) ou `crop` (zoom 9:16 que
segue o centro de movimento dos frames).

O sistema acha o quadradinho do streamer sozinho:

1. amostra ~20 frames da janela e detecta rostos (YuNet, CPU, <1s)
2. agrupa detecções por proximidade: o rosto que aparece no mesmo lugar 20 vezes é a facecam
3. expande rosto → câmera (`facecam.pad`) e encosta na borda mais próxima
4. rejeita se não estiver num canto
5. cacheia em `work/<live>/facecam.json` e revalida a cada `facecam.refresh_s` (15 min)

| `facecam.provider` | como funciona | custo |
|---|---|---|
| `jev` (padrão) | pergunta ao Jev "tem facecam?" e "onde está?"; devolve a caixa da webcam | US$ 0,0001, ~600ms |
| `yunet` | YuNet local + heurística de canto e tamanho de rosto | grátis, ~2s |

**Todo clipe aprovado que vai usar a cam é verificado antes do render**: 3 frames do
trecho conferem se há rosto no retângulo. Se o streamer mudou a cam de lugar, ele
redetecta no próprio trecho. Se nem isso achar, sai como `game`, nunca `pip` no chão.

O LLM escolhe o layout por clipe:

| o modelo escolhe | quando | como fica |
|---|---|---|
| `pip` | jogada + reação importam (o mais comum) | conforme `render.cam_layout`, abaixo |
| `face` | a reação é o conteúdo | zoom na face, fundo desfocado dela mesma |
| `game` | rosto não acrescenta | só gameplay |

"Jogada + reação" vira um de dois formatos, escolhidos no template por `render.cam_layout`:

| `cam_layout` | como fica |
|---|---|
| `stack` (padrão) | **empilhado**: webcam em cima, jogo embaixo, cada um preenchendo a sua faixa, com uma faixa fina entre os dois e a legenda centrada na divisão |
| `pip` | gameplay cheio + facecam ampliada num canto |

Sem facecam confirmada no trecho, o clipe sai em `game`, qualquer que seja a escolha.

### Templates

Cada live pode usar um template (`templates` no `config.json`) que muda layout, legenda e
marca por cima do config. No painel novo, a tela **Estilo do vídeo** (`/app/#/montagem`) mostra uma
prévia que se refaz a cada ajuste, cria e apaga templates e aplica um template a cada
live. O template guarda só o que difere do config: mudar o config depois ainda vale nele.
Nomes: letras minúsculas, números e hífen; valores fora da faixa são corrigidos ao salvar.

#### Textos do clipe

Em Estilo do vídeo, cada template escolhe:

| chave | opções | efeito |
|---|---|---|
| `render.font` | Arial Black, Anton, Archivo Black, Bebas Neue, Bangers | fonte da legenda, do gancho, da chamada e do @. As quatro últimas vêm com o lance (`assets/fonts`, licença SIL OFL), então o clipe sai igual no Windows e no Docker |
| `render.hook_style` | destaque, classico | **destaque** (padrão): a frase do gancho em amarelo, em até 2 linhas, logo abaixo da webcam; um complemento entre parênteses no fim ("ALAN FICOU PRESO NA LINHA DO TREM (CENA DE FILME)") aparece menor, em branco, embaixo; a faixa do jogo escurece atrás (`render.hook_dim`, 0,5) e tudo sai num fade de `render.hook_fade_s` (0,45s). Fonte em `render.hook_font` (Archivo Black) e cor em `render.hook_destaque_color` (amarelo dourado). Sem webcam em cima, fica no alto e escurece a tela toda. Enquanto ele está na tela, a legenda da fala espera (`render.hook_hides_captions`). **classico**: o texto amarelo no alto, como antes; clipe feito antes desta versão refaz com ele |
| `render.hook_position` | top, middle, bottom | onde fica o gancho clássico; `render.hook_margin_v` (px) é a distância da borda |
| `render.hook_color` | cor | cor do gancho (padrão amarelo) |
| `render.karaoke_style` | contorno, caixa | legenda com borda preta ou com tarja escura atrás |
| `render.audio_censor` | off (padrão), distorcao, bipe, mudo | palavrão no áudio vira distorção na voz (grossa, tremida e abafada, a palavra fica irreconhecível, sem o agudo do bipe), bipe de 1 kHz ou silêncio, no tempo exato da palavra. O YouTube limita anúncio em vídeo com palavrão, principalmente no começo |
| `render.cam_switch` | ligado | no meio do clipe, reação forte (a pessoa se mexe na webcam com o áudio forte) vai para a webcam em tela cheia por ~2s, e um lance do jogo (o jogo mexe muito, a webcam parada) vai para o jogo em tela cheia; no máximo 2 de reação e 1 de jogo, longe do gancho e da tela final. Local, sem custo. Fica de fora com teaser ou corte de silêncio |
| `render.garbled_caption` | ligado | fala que ninguém entende (o streamer embolou ou engasgou, ou a transcrição saiu sem sentido) vira legenda cômica: uma frase em árabe ou interrogações, alternando. Os trechos vêm do juiz, na mesma chamada, e de uma regra local (palavra repetida três vezes, marca de inaudível) |
| `render.karaoke_color` / `karaoke_accent` | cor | cor do texto e da palavra falada |
| `branding.cta_size` / `handle_size` | 24 a 120 | tamanho da chamada e do @ |
| `branding.handle_style` | faixa, marca, logo | o @ numa faixa com tarja, como marca d'água translúcida o clipe inteiro, ou (logo) o **nome do canal embaixo da imagem do canto**, sem o @ (`logo_label_size`: 20 a 80) (`watermark_position`: centro, baixo, canto; `watermark_opacity`: 0,1 a 0,8) |
| `branding.logo_opacity` | 1.0 | opacidade da imagem do canto (0,1 a 1); o nome embaixo dela segue a mesma |
| `branding.logo_position` | tr | canto da imagem (tl, tr, bl, br) ou `bc`, embaixo no centro, entre a legenda e o crédito |
| `branding.logo_label_font` | vazio | fonte só do nome embaixo da imagem: Anton, Archivo Black, Bebas Neue ou Bangers; vazio usa a dos outros textos |
| `branding.credit` | false | crédito do streamer embaixo no centro, tirado do link da live (`twitch.tv/canal`, `kick.com/canal`, `youtube.com/@canal`); some quando o cartão final entra. `credit_size` (20 a 80) e `credit_offset` (distância do fundo, px) |

A chamada espera o gancho sair quando os dois ficam na mesma faixa da tela (em cima, no
meio ou embaixo).

### Câmera pelo rosto do streamer

A detecção acha "uma webcam". Em react, cutscene com rosto ou câmera trocada de lugar, ela
pode pegar a pessoa errada. Com fotos do streamer em `work/rostos/<live>/` (1 a 3, rosto
de frente; um print da própria live serve), cada clipe confere o rosto dele (OpenCV SFace,
local, sem custo) e, se a câmera escolhida não tem o streamer mas ele aparece em outro
lugar do trecho, a câmera vai para ele. Câmera certa continua com a mesma caixa.

Sem fotos, o clipe aberto em **Clipes** ensina: **Câmera errada? Escolher o rosto** mostra um frame do
clipe com os rostos achados; tocar no do streamer refaz o clipe com a câmera nele (sem
custo de API) e guarda esse rosto como referência do canal. Os próximos clipes já acham
sozinhos. As referências automáticas (`auto_*.jpg`) ficam nas 12 mais recentes.

O modelo SFace (~37 MB) é baixado do OpenCV Zoo na primeira vez e conferido por SHA-256.
Ideia do [livecut-ai](https://github.com/Teodorox/livecut-ai) (MIT).

Ajustes: `facecam.pad` se o recorte pegar jogo demais ou cortar a cabeça;
`facecam.min_frame_hits` (0.3) se a detecção falhar com o streamer pouco visível.
Empilhado: `render.stack_split` (0.4, de 0.25 a 0.6) é quanto da altura vai para a webcam,
`stack_border` (6px) a faixa entre as duas, `stack_caption_at_seam` (ligado) põe a legenda
na divisão e `stack_brand_top` (ligado) leva o @ e a chamada para o alto da webcam,
depois que o gancho sai, para não cobrir a legenda do próprio jogo. O topo usa a caixa
inteira da câmera que o Jev detectou (sem ela, o quadrado do rosto), apertada nas bordas
de verdade: a caixa do Jev é aproximada e levava junto um pedaço do chat, do jogo ou da
placa de "último sub". Nos frames que o Jev viu, o lance procura do rosto para fora a
primeira linha reta que fica parada e atravessa a câmera (só nos 30% de fora da caixa,
para não confundir com a quina da parede atrás do streamer) e corta nela; embaixo,
também a faixa de overlay que o streamer põe por cima da própria câmera. O recorte que
preenche a faixa de cima centraliza no rosto, não no meio da caixa.

A caixa fica estável: a cada 15 min o Jev é consultado de novo e devolve uma caixa um
pouco diferente para a mesma câmera (às vezes cortando um lado, às vezes pegando coisa
demais). O lance junta com a caixa que já tinha no mesmo lugar e aperta de novo, e só
troca o enquadramento quando a câmera muda de lugar de verdade; diferença de poucos
pixels é ignorada. A conferência de cada clipe também usa essa caixa, em vez de dar zoom
só no rosto. Janela: `render.pip_scale`, `pip_position` (`tr`,`tl`,`br`,`bl`) e
`pip_offset_y`.

```bash
python lance.py facecam canal1              # testa no buffer da live
python lance.py facecam --file gravacao.mp4 # ou num arquivo
```

## Legenda

Com timestamp por palavra (scribe-v2), a legenda sai no formato de clipe viral: 2–3
palavras por vez, grandes, e a palavra falada acende em amarelo. Anotações de som do ASR
(`[risos]`, `(música)`) saem da legenda; o juiz continua lendo, porque risada é sinal.
`render.caption_drop_events: false` mantém na legenda. `render.karaoke_size`
(96), `karaoke_words` (3) e `karaoke_accent` controlam isso. Sem timestamp por palavra,
cai para legenda por frase inteira.

Palavrão na legenda queimada vira primeira letra e asteriscos (`p****`, `C******`): a
plataforma não limita o alcance do clipe por isso, e o áudio continua como foi falado.
Lista curta em português, inglês e espanhol (`pipeline/censor.py`), com plural e as
variações de "caralhoooo" e "fucking"; palavras comuns como "cuidado", "rola" e "pica"
não entram. `render.caption_censor: false` (ou o botão em Ajustes) desliga.

`asr.keyterms` enviesa o reconhecimento para nomes e gírias ("GTA", "Trevor",
"Los Santos"). Se o provedor não aceitar, a chamada é refeita sem.

### Idioma e estilo de cada live

Ao cadastrar uma live no painel, antes de ela começar a ser analisada, abre uma janela com:

- **a live fala em**: português, inglês ou espanhol. É o idioma passado para a transcrição
  daquela live; vazio usa `asr.language`. Uma live em inglês e outra em português rodam
  juntas no mesmo processo.
- **legenda em**: "igual à live" ou outro idioma; diferente da live, a legenda sai
  traduzida (abaixo).
- **duração do clipe**: curto (15–25s, o juiz vê 20s antes do pico), padrão (o config,
  20–45s) ou longo (40–75s, 50s antes e 35s depois). O juiz recebe a duração alvo do canal
  e a janela da live cresce sozinha quando o contexto pede.
- **sobre o canal** (opcional): o que o juiz deve saber, ex.: "reage gritando, foco em
  clutch". O **jogo** vem sozinho: a categoria e o título da live na Twitch são lidos a cada
  10 min (o streamer troca de jogo) e vão junto de cada candidato. O juiz deixou de ser
  afinado para GTA: julga Rainbow Six, Fortnite ou Just Chatting pelo que vale em cada um.
- **estilo**: um dos templates (abaixo). Vêm quatro prontos: `default` (2–3 palavras, a
  falada em amarelo), `palavra-grande` (uma palavra por vez, grande), `destaque-verde` e
  `frase-inteira` (frase toda, menor, sem destaque).

O título, o gancho, o texto do post e as hashtags saem no idioma da legenda: uma live em
espanhol com legenda em espanhol ganha gancho em espanhol; o Speed com legenda em
português, gancho em português.

Dá para trocar depois no botão **opções** do cartão da live; vale no próximo ciclo. Pela
linha de comando:

```bash
python lance.py add --url https://www.twitch.tv/ishowspeed --idioma en --legenda pt --template palavra-grande --duracao longo
```

### Legenda num idioma só

A transcrição pega tudo o que se ouve: numa live em português de um jogo em inglês, a fala
do jogo entra em inglês no meio da legenda. No clipe aprovado, um passo final deixa a
legenda toda no idioma escolhido para a live:

- fala em outro idioma é **traduzida** (live do Speed em inglês com legenda em português,
  ou a fala do jogo no meio de uma live brasileira);
- ruído e fala do jogo que não acrescenta nada **saem**;
- fala que já estava no idioma fica igual, com o tempo de cada palavra.

É uma chamada ao LLM barato (o mesmo da copy) por clipe aprovado, e só quando precisa:
numa live brasileira sem fala estrangeira no trecho, não chama. Custou ~US$ 0,00006 num
clipe de 21s. Se o LLM falhar, o clipe sai com a legenda como veio. `render.caption_one_language:
false` desliga.

Fala traduzida não tem o tempo de cada palavra, porque a ordem muda: as palavras são
espalhadas pela duração da fala, e o destaque anda num ritmo regular dentro de cada frase.
Legenda queimada no próprio jogo (a do vídeo) continua lá.

### Fim do clipe

O clipe não acaba mais num corte seco:

| chave | padrão | o que faz |
|---|---|---|
| `moments.tail_s` | 1.0 | respiro depois da última fala, para não cortar a reação na última sílaba |
| `moments.speech_guard_s` | 2.5 | se ainda há voz no fim do corte (detector leve, sem modelo), estende até a frase acabar, no máximo isto; 0 desliga |
| `render.fade_out_s` | 0.35 | o vídeo escurece até o preto no fim (0 desliga) |
| `render.audio_fade_out_s` | 0.6 | o áudio abaixa no fim; no começo entra em 0,1s, sem estalo |
| `render.loudness_lufs` | -14 | volume do clipe no padrão de Shorts, TikTok e Reels; duas passadas (mede e corrige), pico até −1,5 dB. `null` desliga |
| `render.hook_s` | 3 | quanto tempo o gancho fica na tela (1 a 15s); a chamada do topo entra logo depois. Também em Ajustes |
| `render.cut_silence` | false | corta as pausas de silêncio entre falas: dentro de uma pausa de 0,8s ou mais (`silence_min_gap`), só sai o trecho em que o áudio da live inteira fica baixo por 0,6s; tiro, porta ou música no meio ficam. Cada corte deixa 0,25s. Muleta solta ("é", "hã") conta como pausa. Funciona junto com o teaser. Também em Ajustes |
| `render.teaser` | false | gancho teaser: `teaser_s` (2,5s) do clímax abrem o clipe, e depois ele volta ao começo com o contexto. O gancho fica na tela durante o teaser e a legenda começa depois. Só em clipe de 12s ou mais. Também em Ajustes |
| `render.progress_bar` | true | barra fina embaixo, na cor de destaque, que enche ao longo do clipe (`progress_bar_h`: 12 px). Também em Ajustes |
| `branding.end_card` | true | nos últimos segundos o vídeo escurece e a chamada aparece grande no meio, com o @ embaixo |
| `branding.end_card_s` | 1.8 | quanto tempo o cartão fica |
| `branding.end_card_text` | vazio | frase do cartão; vazio usa a chamada. Trocar a chamada não muda esta |
| `branding.end_card_font` / `end_card_size` | vazio / 84 | fonte e tamanho da frase do fim (Anton, Archivo Black, Bebas Neue, Bangers; vazio = a dos outros textos). O nome do canal no fim usa a fonte do nome embaixo da imagem (`logo_label_font`) |
| `branding.end_card_handle` | true | mostra o @ embaixo da frase do fim. Foto, nome e frase ficam num bloco centrado na tela; a imagem do canto some quando o fim entra |
| `branding.cta_position` | auto | onde fica a chamada pequena: `auto`, `top` (em cima, entra depois do gancho), `middle` (meio) ou `bottom` (embaixo) |

O cartão só aparece com frase: sem frase do final e sem chamada (ou com o cartão desligado
no editor), o clipe acaba só com o fade. Enquanto o cartão está na tela, o @ e a chamada pequenos saem, para não
repetir, e a legenda da fala para: a última palavra não fica por cima da chamada. Clipe com menos de 3s antes do cartão fica sem ele.

### Trocar o gancho e a chamada de um clipe

Cada clipe guarda ao lado do `.mp4` o trecho limpo, sem legenda nem marca (`.src.mp4`), e
o que o render usou. Dá para trocar o gancho, tirar ou pôr a chamada de baixo ("SEGUE
AÍ") e refazer o vídeo em segundos, sem gastar API:

```bash
python lance.py editar 15 --gancho "O NPC SURTOU"
python lance.py editar 15 --chamada "segue aí"   # liga e troca o texto
python lance.py editar 15 --sem-chamada          # tira
python lance.py editar 15 --sem-gancho
python lance.py editar 15 --posicao middle --frase-final "valeu, até a próxima"
python lance.py editar 15 --corrigir "luca=lucia"
```

No painel, o botão **editar frases** abre no próprio cartão do clipe os campos do gancho e
da chamada, cada um com um botão de mostrar ou esconder; **salvar e refazer** gera o vídeo de
novo e atualiza a miniatura. No mesmo editor dá para escolher onde fica a chamada e a
frase do final, separada da chamada.

O ASR às vezes erra um nome ou uma gíria ("Luca" no lugar de "Lucia"). No campo **corrigir
legenda** do editor, uma correção por linha (`luca = lucia`): a palavra troca em todo o
clipe, mantendo pontuação, maiúscula e o tempo do karaokê. A chamada escondida continua guardada, para ligar de novo sem
digitar.
Clipes que saíram antes de uma marca nova (imagem e nome do canal, crédito do streamer, chamada só no fim) ganham a marca de agora em **Clipes**: marque os clipes (ou **Marcar todos**) e use **Aplicar estilo → O estilo de cada live**, ou escolha outro estilo. Refaz em segundo plano, um por vez, sem custo de API; corte, gancho, layout e legenda ficam. A mesma barra aprova, rejeita, junta em compilado, baixa e apaga vários de uma vez. A estrela ⭐ marca os favoritos (um a um, em lote, ou com F no clipe aberto), e **Só favoritos** filtra qualquer aba; favoritar não muda a revisão. Ao refazer, o clipe mantém fonte, cores e posições de quando saiu, mas a censura (`render.audio_censor` e `render.caption_censor`) segue a configuração de agora: trocar o bipe pela distorção vale também para clipe antigo refeito. Clipe já publicado não é editado. No clipe aberto, **Ajustes do vídeo → Estilo deste clipe** troca o gancho (destaque ou clássico), a legenda (contorno ou tarja escura) e a fonte da legenda só naquele clipe; a escolha fica salva nele, e o padrão dos clipes novos continua na Montagem (Estilo do vídeo → Gancho). Em **Ajustes do vídeo → Legenda** lista as linhas com o tempo de cada uma: mudar o texto troca a linha (com o mesmo número de palavras, cada palavra fica no seu tempo; com outro, o tempo da linha é dividido igual) e apagar tudo tira a linha. No painel (`/app`, Clipes → abrir um clipe) dá também para **mover o início e o fim** do corte em
passos de 0,5s e **trocar o layout** (empilhado, janela, rosto, jogo; os três primeiros só
com facecam), refazendo o vídeo sem custo de API. A fonte guarda `render.source_pad_s` (10s)
antes e depois do corte, então o clipe pode crescer até 10s de cada lado (o fim, só até onde
a live tinha chegado quando o clipe saiu). O editor mostra quanto ainda dá e avisa no
limite. Clipes de antes da 0.18 guardaram 4s. O trecho que entra
não tem legenda, porque não foi transcrito. Clipe de antes dessa margem só pode ser apertado.

A fonte ocupa ~1 MB por segundo de clipe (mais a margem) e sai junto
com ele na limpeza automática. `render.keep_source: false` desliga, e aí não há edição.
A chamada padrão de todo clipe continua em `branding.cta` (vazio = sem chamada).

### Apagar um clipe e tirar uma live da lista

No painel, **apagar clipe** (no cartão do clipe) apaga o vídeo e tudo o que vive com ele
(miniatura, `.json`, `.txt`, legenda e a fonte para editar), tira da fila de publicação e
do banco. Não dá para desfazer; o painel pede confirmação. Clipe já no YouTube continua
lá: some só a cópia local. Durante o envio, não apaga.

**remover** (no cartão da live) tira a live da lista e para de acompanhar. Os clipes dela
ficam. Cadastrar a mesma live de novo traz de volta. **parar** só pausa e deixa na lista.

```bash
python lance.py apagar 15
python lance.py remover canal1
```

### Cortar uma live que já passou ou um vídeo do YouTube

No painel, **Clipes → Cortar live antiga ou vídeo**: cole o link de uma VOD da Twitch ou
da Kick, ou de um vídeo do YouTube. Pela linha de comando:

```bash
python lance.py vod https://www.twitch.tv/videos/123456789
```

O lance baixa o vídeo (yt-dlp, até `vod.max_height`, 720p, em `work/vod/files`) e passa por ele em janelas,
com um relógio virtual que anda 2 minutos por ciclo: o mesmo ciclo da live (picos, juiz,
transcrição, montagem, marca, crédito do streamer), sem esperar o tempo real. Numa VOD da
Twitch o chat gravado entra como sinal. Os clipes ficam numa "live" `vod-<canal>`, que o
supervisor não acompanha, e caem em Clipes, para revisar. Se o canal já está cadastrado, a VOD usa as
opções dele (template, idiomas, duração, "sobre o canal"). Os horários dos clipes contam
do início da live: importar o mesmo link de novo não repete clipe. Cada candidato custa
como na live (triagem, juiz, transcrição), e as travas de gasto valem.

Disco: antes de baixar, o lance lê o tamanho do vídeo e recusa se o disco ficaria com menos
de `vod.min_free_gb` (10 GB) livres. Faz **uma importação por vez** (as outras esperam "na
fila") e **apaga o vídeo baixado quando termina**, porque cada clipe já guardou o próprio
trecho para editar; download que falhou também é apagado. `vod.keep_source: true` guarda o
vídeo. As três opções ficam em Ajustes → Como o lance trabalha → Limpeza (a qualidade, em
**Mostrar todos os ajustes**).

O juiz da VOD julga como o da live: com os seus votos da Revisão e, na Twitch e no Kick, o
jogo. VOD do Kick e vídeo do YouTube não têm chat; o juiz recebe "chat indisponível" e não
conta isso como falta de reação (antes recebia "chat 0.00" e dava 3 para quase tudo). O
mesmo vale para a live com o chat fora do ar. Ao terminar, a importação diz o que houve:
"153 momentos julgados, 3 viraram clipe (melhor nota 7.2)", ou "15 momentos julgados, nenhum
passou da nota mínima 7 (melhor: 6.2)". Aí vale baixar `classify.min_score` ou desistir do
vídeo.

Na lista das importações, a que falhou tem **Tentar de novo** (mesmo link) e qualquer uma
que não esteja rodando tem **Remover** (tira da lista e apaga o vídeo baixado; os clipes
ficam). A que estava rodando quando o lance fechou aparece como falha ("parou quando o
lance fechou"), porque ela não volta sozinha.

### Rodar a partir de um VOD já baixado, no ritmo real

Com um VOD baixado, `--source` faz o worker ler o arquivo no lugar da live, no ritmo real:

```bash
python lance.py run --only canal --source caminho/do/vod.ts
```

O arquivo toca uma vez: no fim, o worker analisa o que sobrou no buffer e para, e o
supervisor encerra quando todos os VODs terminam. Antes ele recomeçava do zero e repetia
clipes, pagando de novo o juiz e a transcrição. Para simular uma live sem fim num teste,
use `--source loop:arquivo.mp4`.

## Modelos e como trocar

| papel | padrão | onde trocar |
|---|---|---|
| Transcrição | `elevenlabs/scribe-v2` (OpenRouter) | `asr.models.openrouter` |
| Transcrição reserva | `whisper-large-v3-turbo` (Groq) | `asr.models.groq` |
| Transcrição reserva | `whisper-1` (OpenAI) | `asr.models.openai` |
| Gate/juiz | `typesafe/jev-1.14` | `classify.jev.model` |
| Copy (título, gancho, hashtags) | `z-ai/glm-5.3-flash` | `llm.providers[0]` |
| Copy reserva | `anthropic/claude-haiku-5.5` | `llm.providers[1]` |
| Facecam | Jev, com YuNet local de reserva | `facecam.provider` |

**A cadeia de transcrição** (`asr.chain`) é tentada em ordem: sem chave ou com falha,
passa para a próxima.

**Transcrição em dois níveis.** Todo candidato tem a janela transcrita para o juiz, e a
maioria é descartada. Com `GROQ_API_KEY` no `.env`, essa triagem vai na
`asr.triage_chain` (padrão `["groq"]`, ~5x mais barata: US$ 0,04/hora contra ~US$ 0,22 do Scribe) e a `asr.chain` (Scribe) só
transcreve o trecho do clipe aprovado, para a legenda sair com timestamp por palavra. Sem
chave de triagem, tudo vai na `asr.chain`, como antes. Se o ASR final falhar no clipe, a
legenda usa a transcrição da triagem. `python lance.py doctor` mostra se a triagem está
ligada. **A cascata de copy** (`llm.providers`) aceita qualquer endpoint
OpenAI-compatible (OpenRouter, OpenAI, Groq, Ollama); `kind: "anthropic"` fala a API
nativa da Anthropic. A primeira que responder ganha; quando ela cai, fica `cooldown_s`
(180s) de fora.

```json
"llm": {
  "providers": [
    { "name": "barato", "kind": "openai",
      "base_url": "https://openrouter.ai/api/v1",
      "model": "google/gemini-2.5-flash", "key_env": "OPENROUTER_API_KEY" }
  ]
}
```

**Modelo com raciocínio** (o GLM 5.3 Flash do padrão é um): às vezes ele gasta todo o
limite de tokens pensando e devolve resposta vazia, e o lance cai para o próximo provedor.
O raciocínio do GLM não pode ser desligado, mas pode ser limitado no provedor:
`"reasoning": {"effort": "low"}` (é o padrão do `config.json`). No primeiro teste, sem isso
5 de 13 respostas falharam; com isso, todas as de diagnóstico vieram certas.

Medido no mesmo clipe (3 frames, ~1.700 tokens de entrada):

| modelo | tempo | custo/chamada | observação |
|---|---|---|---|
| `z-ai/glm-5.3-flash` | 2,7s | **US$ 0,00073** | escolhido |
| `google/gemini-2.5-flash` | 3,1s | US$ 0,00104 | |
| `qwen/qwen3.7-flash` | — | — | **400: data inspection**, recusou conteúdo de GTA |
| `deepseek/deepseek-v4.1-flash` | — | — | resposta vazia, não suporta `json_object` |

Alguns provedores **recusam conteúdo de GTA** (violência, nudez) no meio do lote, e
modelo pequeno sem `response_format` devolve texto vazio. Teste antes de trocar.

Transcrição, custo por minuto:

| modelo | US$/min | timestamp por palavra |
|---|---|---|
| `elevenlabs/scribe-v2` | 0,0037 | sim |
| `deepgram/nova-3` | 0,0043 | sim |
| `openai/whisper-large-v3` | 0,0015 | não |
| `whisper-1` (OpenAI direto) | 0,0060 | não |

`classify.copy_frames` (3) controla quantos frames vão para a copy. Zerar deixa a chamada
só texto: mais barata, título pior em momento sem fala.

## Custo

Cada chamada de ASR e de LLM registra o consumo real (segundos de áudio, tokens) na
tabela `usage`, e o painel mostra o acumulado do dia. O custo exibido vem do campo
`usage.cost` da resposta, não de tabela: imagem tem preço próprio por provedor.

Numa live calma de GTA V:

| etapa | consumo | custo |
|---|---|---|
| ASR `scribe-v2` | 22s de áudio | US$ 0,0014 |
| Juiz Jev | 2.400 tokens | US$ 0,0001 |
| Copy (só nos aprovados) | 1.600 in + 110 out | US$ 0,0008 |

~26 candidatos/hora numa live calma → **~US$ 1,80/dia em 5 lives**. O custo está na
triagem, não no clipe. Alavancas: triagem no Groq (`GROQ_API_KEY`, veja dois níveis
acima), `moments.peak_z` mais alto, modelo de visão mais barato. Preços em `config.json` → `pricing`.

A aba Gastos, em Ajustes (`/app/#/custos`), mostra o gasto por dia, etapa e live.
`pricing.daily_alert_usd` (padrão 0, desligado) acende um aviso nela quando o gasto do dia
passa desse valor em dólares.

**Travas de gasto** (as duas desligadas com 0, valem para todas as lives somadas):

| chave | efeito |
|---|---|
| `pricing.daily_budget_usd` | o gasto do dia (desde a meia-noite) passou disso: a triagem pausa até o dia virar |
| `pricing.max_candidates_per_hour` | candidatos julgados na última hora; passou, a triagem espera |

A trava entra antes da transcrição de cada candidato, então para de gastar de verdade. O
clipe que já estava sendo feito termina. O log avisa uma vez a cada 10 min por live, e a
aba Gastos mostra quando o orçamento foi atingido. Mudam em Ajustes → Custos.

Fora a API: 5 lives 1080p60 ≈ 20 Mbps ≈ 72 GB/dia de download e ~1,5 GB de buffer.

### Onde vai o CPU

| etapa | custo |
|---|---|
| concat do ring (cópia) | 0,11s |
| análise de áudio | 0,02s por minuto |
| enquadramento por movimento | 0,45s por clipe |
| confirmação de facecam | 0,35s por clipe |
| **render 1080x1920** | **3,8s (game) / 8,6s (pip) por 18s de clipe** |

O render domina, e o gargalo é o filtergraph (escala, blur, overlay, libass), que roda em
CPU: codificar em GPU (`h264_amf`) não ajuda. Em 5 lives com 1 clipe/hora cada, dá menos
de meia CPU.

## Limpeza automática

`out/` cresce ~15 MB por clipe. A limpeza roda a cada `maintenance.run_every_hours`, no
start do supervisor e no `lance.py enviar` (o que roda ao ligar o PC).

| chave | padrão | efeito |
|---|---|---|
| `clip_retention_days` | 30 | apaga arquivos de clipe **publicado** com mais de N dias |
| `rejected_days` | 7 | clipe **rejeitado** perde o vídeo depois de N dias; o registro e o voto ficam. `0` = nunca |
| `keep_unpublished_days` | 0 | clipe **não publicado** (aprovado ou na Revisão): `0` = nunca apaga |
| `db_retention_days` | 90 | apaga linhas de `log` e `usage` mais velhas que N dias |
| `run_every_hours` | 6 | intervalo entre limpezas |

**Clipe aprovado ou na Revisão nunca é apagado** por padrão: é o único artefato que não
dá para regenerar. O rejeitado perde só o vídeo depois de `rejected_days`, porque o voto é
o que ensina o gosto do juiz. A linha do banco fica (status `purged`), então histórico,
nota e custo continuam contando. Também apaga arquivos órfãos em `out/` e as capturas de
lives paradas há mais de 6 horas (o buffer de uma live no ar se renova sozinho).

```bash
python lance.py purge --dry-run   # mostra o que sairia
python lance.py purge
```

Também apaga sobras na pasta de downloads de VOD (`work/vod/files`) paradas há mais de 1 dia.

No painel: *configurações → limpeza de disco*.

### Armazenamento

Em **Ajustes → Armazenamento** o painel mostra o espaço livre no disco (fica vermelho abaixo
de 20 GB) e quanto ocupa cada tipo de arquivo, com um botão **Liberar** para cada um:

| tipo | o que sai |
|---|---|
| VODs baixados | vídeos inteiros de importações que já terminaram (o da importação rodando fica) |
| Clipes rejeitados | vídeo, fonte e registro dos clipes rejeitados |
| Fontes de clipes publicados | o `.src.mp4` de clipe já publicado (que não é mais editado) |
| Capturas antigas das lives | `.ts`/`.mp4`/`.wav` em `work/<live>` sem mudança há mais de 6h |

Clipe aprovado ou na revisão nunca sai por aí. Pelo terminal: `GET /api/storage` e
`POST /api/storage/clean` com `{"key": "vods"}` (ou `rejeitados`, `fontes`, `capturas`).

## Templates por canal

`templates` no `config.json` guarda variações de render e marca (logo, @, cores, posição
da facecam). Cada live usa o template escolhido no painel (opções da live); sem escolha, usa `default`.
Os quatro estilos prontos de legenda (`palavra-grande`, `destaque-verde`, `frase-inteira`)
são templates como os outros: dá para editar ou criar novos em Estilo do vídeo.
