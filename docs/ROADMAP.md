# Roadmap do lance

Plano de melhorias sobre o cortai original, com as ideias que ele deixou anotadas. Cada
item vira um ou mais commits e uma entrada no [CHANGELOG](../CHANGELOG.md). A ordem prioriza: primeiro o que está quebrado,
depois o que baixa custo, depois o que melhora o clipe, por último o que faz o sistema
aprender.

As fases abaixo da 1.0 são o histórico do que foi feito, na ordem em que foi planejado.

Legenda: `[ ]` pendente · `[x]` feito

## Versão 1.0

A 1.0 fecha o lance como ferramenta de uso diário, numa máquina Windows: assiste as lives,
corta, você revisa no painel e o canal publica sozinho os aprovados.

- [x] Captura, gate, transcrição, juiz e corte 9:16 com legenda, facecam e marca (fases 1 a 5)
- [x] Painel: Início, Lives, Clipes com Revisão, Estilo do vídeo, Canal e Ajustes, também em
      tela estreita (fase 6)
- [x] Publicar sozinho como fila de aprovados: um por horário, até 6 por dia, título pela IA
      quando o juiz não deu, views de volta para a nota
- [x] Lance sempre aberto nos horários: abre com o Windows e o PC não suspende (depois da
      1.0 dá para escolher só enviar e fechar)
- [x] Disco sob controle: VOD apagado depois de cortar, aba Armazenamento, limpeza automática
- [x] Juiz com o seu gosto: exemplos dos seus votos e escala de nota

## Depois da 1.0

Já saiu (vai na próxima versão):

- [x] Canal: editar e tirar da fila os próximos a sair; quantos dias a fila leva; ordem da
      fila (maior nota, mais novos ou mais antigos); publicados em páginas
- [x] Título com quem fez o quê; slogan que serve para qualquer clipe não entra na fila
- [x] Corte que já mostra algo acontecendo nos 2 primeiros segundos
- [x] Publicar com o PC desligado: a fila pública sobe já agendada no YouTube, e ao ligar
      o PC o lance pode só enviar e fechar (`lance.py enviar`)
- [x] Conectar a conta do YouTube de novo na hora (link para abrir em outro navegador) e
      views logo depois de autorizar
- [x] Ao ligar o PC: nada, só enviar a fila e fechar, ou abrir o lance (em Canal)
- [x] Assistir o clipe na lista dos próximos a sair, sem abrir a edição
- [x] Limpeza automática também de clipes rejeitados (7 dias) e capturas de lives paradas
- [x] Limpeza não leva mais a capa e os dados de edição de clipe não publicado
- [x] Horário perdido (PC desligado) vai para o próximo livre em vez de publicar na hora
- [x] Envio que parou no meio espera você conferir (Já subiu ou Tentar de novo), sem repetir

**Visual novo do painel** (em andamento, [#162](https://github.com/pedrinholeda/lance/issues/162),
um PR por etapa)
- [x] Base: cores, Inter, escala de texto, cartões sem borda, botões em pílula
- [x] Início começando pelo que precisa de você
- [ ] Revisão de clipe com motivo de rejeição, usado no gosto do juiz
- [ ] Grade de clipes, Canal e Lives
- [ ] Estilo do vídeo e Ajustes em listas agrupadas
- [ ] Textos: um nome por coisa, sem jargão, estados vazios
- [ ] Código: separar `server.py`, `worker.py` e `ClipParts.tsx` por área, sem mudar
      comportamento

O resto fica para quando o lance voltar a ser o projeto principal. Nada aqui é preciso
para usar.

**App de verdade** (fase 8: o mesmo painel numa casca, sem reescrever)
- [ ] Tauri em volta do painel web, com o Python empacotado (PyInstaller) como sidecar
- [ ] ffmpeg incluso; versão completa e versão leve, como no PrimeClip
- [ ] Chaves no cofre do sistema em vez do `.env` (substitui a chave "só de escrita" no painel)
- [ ] Instalador assinado e atualização automática

**Vídeo**
- [ ] Webcam em círculo
- [ ] Estilos de legenda: caixa, contorno grosso, discreta
- [ ] Gancho em caixa ou faixa
- [ ] Dublagem da fala traduzida com voz local (Clips Kitty); hoje só a legenda é traduzida
- [ ] Revisão da legenda pelo LLM só nos aprovados

**Sinais e juiz**
- [ ] Chat: pessoas únicas, reações BR/Twitch, compensação de atraso
- [ ] Juiz que ordena melhor: hoje acerta ~60% sozinho (medido nos votos); a Revisão decide
- [ ] Prompt por canal ou por jogo: o de hoje foi afinado para GTA
- [ ] Duas ou três opções de gancho e título por clipe, medidas pelas views (do cortai)

**Acesso**
- [ ] Painel fora de casa: guia com Tailscale (`iniciar --host` com senha já funciona na rede
      de casa)
- [ ] `faster-whisper` opcional documentado
- [ ] Enviar a fila num horário fixo (Agendador de Tarefas do Windows), além de ao ligar o PC

**Problema conhecido do ambiente**
- Antivírus ou rede que inspeciona HTTPS troca o certificado e a chamada ao openrouter.ai
  falha com "self-signed certificate in certificate chain". Não é o lance; libere o
  domínio no antivírus.

Os itens com nome entre parênteses vêm do levantamento de ferramentas parecidas no GitHub
(novembro de 2026): a ideia é daquele projeto, a implementação aqui é nossa.

## Fase 0 — fork

- [x] Repositório próprio, nome `lance`, crédito ao original

## Fase 0.5 — jeito de trabalhar

Inspirado nos projetos do [Luciano dii Souza](https://github.com/lucianodiisouza)
(PrimeClip, Voulum, Flecha, Semaphore).

- [x] Lint e formatação com `ruff`, configurados em `pyproject.toml`
- [x] Testes unitários (pytest) para o que não precisa de ffmpeg nem rede
- [x] CI no GitHub Actions: lint, formatação, testes e selftest com ffmpeg
- [x] Conventional Commits + release-please (changelog, versão e tag automáticos)
- [x] `CONTRIBUTING.md`, modelos de PR e de issue
- [x] Prompts fora do código, em `lance/prompts/`
- [x] README de produto; detalhes em `docs/CONFIGURACAO.md`, `docs/YOUTUBE.md` e
      `docs/DESENVOLVIMENTO.md` (arquitetura e papel de cada módulo)

## Fase 1 — correções

- [x] **Painel seguro contra CSRF / DNS rebinding**: checar `Host`, exigir JSON e `Origin`
      igual ao `Host` em POST/DELETE, travar `llm`, `asr.base_urls`, `work_dir` e `out_dir`
      no salvar config
- [x] Salvar com um template selecionado grava os valores dele na config base (achado
      revisando a página de configurações)
- [x] **Não perder picos quando o ciclo atrasa**: analisar desde o último ponto varrido,
      não uma faixa fixa do fim da janela; atraso recuperado até `live.max_catchup_s`
- [x] **Sem anúncio da Twitch no buffer**: `streamlink --stdout | ffmpeg`, com o par
      encerrado junto quando um dos dois cai
- [x] **Salvar config funcionando no Docker**: pasta montada + escrita atômica; de quebra,
      o `--config` passa a valer para worker, supervisor e painel, e `LANCE_PANEL_HOSTS` e
      `LANCE_CONFIG` deixam de virar chave dentro da config
- [x] Corte em volta do pico quando o modelo não dá limites (usava 0..30s do contexto, e
      o fallback recebia o contexto em vez de `pre_roll_s`/`post_roll_s`)
- [x] Veredito do LLM normalizado: `keep` em texto, nota com vírgula ou fora de 0–10 (uma
      nota `"8,5"` derrubava o ciclo e perdia todos os candidatos da janela)
- [x] Menores do painel e da publicação: job preso em `uploading` volta para a fila,
      `Range` no serviço de vídeo, caminho `Python315` fixo removido

## Achados do primeiro teste com conteúdo real (VOD, 30 min)

- [x] **Facecam nunca confirmada no Windows com acento no caminho**: o OpenCV não abre
      `C:\Users\Usuário\...`, então todo clipe saía em "só jogo". Leitura pelos bytes
      (`pipeline/cvio.py`)
- [x] GLM Flash devolveu JSON inválido em 5 de 13 chamadas: o raciocínio (obrigatório nele)
      gastava todo o limite. `reasoning: {"effort": "low"}` no provedor; 3/3 e 4/4 certas depois
- [x] "sem classificador" aparece quando o modelo responde sem justificativa
- [x] `doctor`: diz que sem Groq/OpenAI não há legenda (o OpenRouter basta) e estima o
      buffer em ~25 GB (o certo é ~1,5 GB para 5 lives)
- [x] Legenda abria com várias palavras piscando juntas em 0s: a fala de antes do início do
      corte ia para o zero. Agora sai da legenda
- [x] `[risos]` e `(música)` do ASR apareciam na legenda (`render.caption_drop_events`)
- [x] Dois cartões de legenda na tela ao mesmo tempo quando a fala era rápida

## Fase 2 — custo menor

- [x] Transcrição em dois níveis: Groq barato na triagem, Scribe só no clipe aprovado
      (liga com `GROQ_API_KEY`; sem ela, um nível só)
- [x] Travas de gasto: orçamento do dia e candidatos por hora pausam a triagem
      (`pricing.daily_budget_usd`, `pricing.max_candidates_per_hour`; livecut-ai)
- [x] Média de comparação longa (20 min por live, `moments.baseline_s`) no z-score dos
      picos, com piso de 1,5 dB na escala do volume: ruído de live calma não passa mais
      do `peak_z` (`test_ruido_de_janela_calma_nao_vira_candidato`)

## Fase 3 — sinais melhores

- [x] Separar reação de som do jogo pelo movimento na webcam (o áudio vem misturado numa
      trilha só; detector de voz não separa streamer de personagem)
- [x] Clipes criados por espectadores na Twitch como sinal: chuva de clipes pede o corte
      daquele instante e os títulos vão ao juiz (`twitch_clips`; livecut-ai)
- [x] Chat com anti-flood: um só espectador repetindo conta uma vez a cada 10s (HotClip)
- [x] Chat: onda de mensagem igual ("todo mundo manda W") vale 30% (ClipMint)
- [x] Chat: sorteio, pix e cupom dominando o chat derrubam o sinal de chat por 90s;
      `!comandos` não contam (livecut-ai)
- [x] Formato "silêncio → explosão" do áudio como sinal (`moments.weights.contrast`, Clips Kitty);
      em 10 fontes reais, aparece em 4% dos segundos

## Fase 4 — clipe melhor

- [x] Legenda num idioma só: traduz a live de outro idioma e a fala do jogo no meio
- [x] Idioma e estilo de legenda por live, escolhidos ao cadastrar (janela no painel)
- [x] Clipe com setup e payoff: o juiz vê 35s antes do pico, mínimo de 20s, o que falta
      entra antes do pico e não depois
- [x] Fim sem corte seco: respiro depois da fala, fade no vídeo e no áudio, cartão com a
      chamada nos últimos segundos
- [x] Editor de gancho e chamada no cartão do clipe, no lugar das janelas do navegador
- [x] Título, gancho e texto do post no idioma da legenda (português, inglês ou espanhol)
- [x] Frames em volta do pico para o juiz, não espaçados uniformes
- [x] `loudnorm` no áudio em −14 LUFS, o padrão de Shorts e TikTok (artbyjazi/autoclip)
- [x] Gancho desde o primeiro frame
- [x] Juiz sem GTA fixo: jogo lido da Twitch e nota "sobre o canal" por live
- [x] Gancho teaser: 2–3s do clímax no começo, depois o clipe volta ao início
      (opensource-clipping)
- [x] Fim da fala protegido por detector de voz: não corta enquanto ainda há voz (HotClip);
      detector leve em numpy (`pipeline/voice.py`), até `moments.speech_guard_s`
- [x] Cortar silêncio e "é..." mantendo tiro, explosão e a pausa antes do payoff (ClipMint)
- [x] Censurar palavrão na legenda queimada, com o áudio igual, para a plataforma não
      limitar o clipe (GTA-Auto-Clipper)
- [x] Corrigir uma palavra errada da legenda no editor do clipe (ClipMint)
- [x] Duração por live: curto, padrão, longo (HotClip)
- [x] Juntar clipes que se sobrepõem mais de 50% e ficar com o de maior nota
      (AI-Youtube-Shorts-Generator)
- [x] Rodar a partir de um VOD: parar no fim do arquivo, não recomeçar (no teste, o VOD do
      Speed recomeçou e repetiu clipes)
- [x] Cortar VOD da Twitch/Kick ou vídeo do YouTube pelo link (painel e `lance.py vod`), mais rápido
      que o tempo real, com o chat gravado da Twitch
- [x] Log do candidato diz `keep=True` mesmo quando a nota fica abaixo de `min_score`

## Fase 5 — aprender com o resultado

- [x] Calibrar a nota mínima com os votos 👍/👎 (`lance.py calibrar`, sugestão no painel)
- [x] Loop de views do YouTube (score × views): views lidas a cada 6h; depois de 48h o terço
      com mais views vira 👍 e o com menos 👎 na calibração da nota mínima (ClipMint)
- [x] Nota dividida em Gancho, Momento, Visual, Energia e Ritmo (no cartão do clipe)
      (ClipMint)
- [x] Juiz com o gosto do dono: exemplos dos votos da Revisão no pedido e escala de nota
      no prompt (antes, 7 para quase tudo)

## Fase 6 — painel novo

Direção, telas e decisões em [DESIGN.md](DESIGN.md); protótipo em [design/prototipo/](design/prototipo/).

- [x] Protótipo navegável das 8 telas e `docs/DESIGN.md`
- [x] Backend: candidatos em tabela própria (hoje o painel lê do texto do log)
- [x] Backend: eventos por SSE (`/api/events`), o painel novo atualiza na hora
- [x] Cortar agora no Ao vivo: o worker da live corta o fim do buffer no próximo ciclo,
      sem esperar pico (pedido expira em 5 min; livecut-ai)
- [x] Série do sinal por live: medidor no Ao vivo com a linha do gate e os candidatos
- [x] Editar gancho e chamada de um clipe pronto com re-render (`lance.py editar`, botão no
      painel atual), a partir da fonte limpa guardada ao lado do clipe
- [x] Apagar um clipe e tirar uma live da lista pelo painel (e por `apagar` e `remover`)
- [x] Backend: status de revisão no clipe (aprovar/rejeitar vira o voto que calibra a nota)
- [x] Editar layout e corte pela Revisão, com re-render sem custo (margem de 4s na fonte)
- [x] Editar título, legenda e hashtags do post pela Revisão (sem refazer o vídeo)
- [x] `web/` com React + Vite + TS + Tailwind + TanStack Query, servido pelo `server.py` em
      `/app` (barra lateral, Ao vivo e Clipes com dados reais; as outras telas apontam para o
      painel atual)
- [x] Tela Revisão: fila, player, por que o modelo aprovou, gancho e chamada, A/R/J/K/L
- [x] Revisão no celular: vídeo na tela, aprovar, rejeitar e baixar presos no rodapé; a fila mostra
      todo clipe esperando (antes, só os 40 mais novos)
- [x] Tela Custos: hoje, 7 dias, por clipe aprovado, por dia, por etapa e por live, com
      aviso de gasto diário (`pricing.daily_alert_usd`)
- [x] Tela Configurações: detecção, juiz, vídeo, legenda, marca, publicação, custos,
      limpeza e transcrição; salva só o que mudou (templates e prévia seguem no painel atual)
- [x] Tela Publicação: conta, envios do dia contra a cota, publicar sozinho e próximo
      horário; fila com cancelar e tentar de novo; prontos (aprovados) e publicados
- [x] Primeiros passos (onboarding): checklist do que falta (ffmpeg, chave de IA, transcrição,
      primeira live, orçamento; YouTube, Twitch e fotos como opcionais) e cadastrar live no
      painel novo, também no Ao vivo vazio
- [x] Tela Montagem: templates com prévia ao vivo, criar, apagar e aplicar a uma live; o
      template guarda só o que difere do config
- [x] Várias contas do YouTube: cada live publica pela sua; Conectar pelo painel (local)
- [x] Identidade por conta: foto, nome e @ na tela final dos clipes, editáveis no painel
- [x] Textos na Montagem: fonte (4 livres junto com o lance), posição e cor do gancho, estilo e
      cores da legenda, tamanho da chamada e do @
- [x] Guia de gancho no prompt: específico, lacuna de curiosidade, o que está em jogo, convite
      para compartilhar, formato variado; nada genérico (sem custo a mais)
- [x] Palavrão no áudio vira bipe (ou silêncio), no tempo exato da palavra (`render.audio_censor`)
- [x] Censura por distorção leve na voz (tremida e abafada), mais discreta que o bipe (`distorcao`)
- [x] @ como marca d'água translúcida e discreta, opção do template
- [x] Crédito do streamer (twitch.tv/canal) embaixo no centro, opção do template
- [x] Troca de câmera no meio do clipe: reação vai para a webcam, lance do jogo para zoom no jogo
- [x] Troca de câmera também em clipe emendado (teaser ou corte de silêncio): os tempos vão para o
      vídeo final, e o teaser repete a troca do lance
- [x] Fala embolada vira legenda cômica (árabe ou ???, alternando), sem custo a mais
- [x] Compilado temático: o juiz marca o tema de cada clipe (bug, acidente, susto, raiva, risada,
      jogada) e o compilado junta um tema, de vários dias e de todas as lives
- [x] Telas, uma por PR, nesta ordem: Revisão, Ao vivo, Configurações, Onboarding,
      Clipes, Publicação, Custos, Montagem do corte
- [x] Docker com estágio Node para o build; imagem final só Python (o CI monta a imagem)
- [x] Editar uma live no painel novo (Ao vivo → editar): idiomas, duração, template e "sobre o canal"
- [x] Remover o painel antigo: `/` e `/settings` levam ao `/app`; antes, o novo ganhou apagar
      clipe, o log e o "limpar agora"

## Fase 7 — render: montagem do corte

O que a tela Montagem do corte marca como "novo". O resto ela já liga ao que existe.

- [x] Layout empilhado (webcam em cima, jogo embaixo, divisão ajustável, legenda na
      divisão), padrão para "jogo + reação" por `render.cam_layout`
- [x] Duração do gancho configurável (`render.hook_s`, antes fixa em 6s)
- [x] Posição da chamada (auto, em cima, meio, embaixo) e frase do cartão final separada
      da chamada, no template e no editor do clipe
- [x] Barra de progresso; chamada só no fim já dá com `cta_position` e o cartão final
- [x] Template inicial: empilhado 40%, legenda na divisão, gancho por 3s, barra de progresso
      (o padrão; só o gancho mudou, de 6s para 3s)
- [x] Compilado "melhores da live" com os clipes do dia (Clips Kitty): `lance.py compilado` e
      botão em Clipes; capítulos para a descrição, sem a frase do fim no meio
- [x] Topo do empilhado só com a câmera: caixa apertada nas bordas de verdade (sem chat,
      jogo ou placa de sub junto) e recorte centralizado no rosto
- [x] Câmera pelo rosto do streamer: fotos de referência por live (SFace, local) e
      "Câmera errada?" na Revisão, que refaz o clipe e ensina o canal (livecut-ai)
- [x] Empilhado com a caixa inteira da câmera, não só o quadrado do rosto (no teste, a
      webcam de uma live 720p saiu ampliada demais e um pouco borrada)
- [x] Chamada final fora da área da legenda do próprio jogo (no teste, "SEGUE PRA MAIS"
      ficou em cima do diálogo do GTA)

A fase 8 (app para Windows e Mac) foi para [Depois da 1.0](#depois-da-10).
