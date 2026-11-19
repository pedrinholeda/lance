# Roadmap do lance

Plano de melhorias sobre o cortai original. Cada item vira um ou mais commits e uma
entrada no [CHANGELOG](../CHANGELOG.md). A ordem prioriza: primeiro o que está quebrado,
depois o que baixa custo, depois o que melhora o clipe, por último o que faz o sistema
aprender.

Legenda: `[ ]` pendente · `[x]` feito

## Fase 0 — fork

- [x] Repositório próprio, nome `lance`, crédito ao original

## Fase 1 — correções e base de testes

- [ ] Testes unitários (pytest) para o que não precisa de ffmpeg + CI no GitHub Actions
- [ ] **Painel seguro contra CSRF / DNS rebinding**: checar `Host`, exigir JSON e `Origin`
      igual ao `Host` em POST/DELETE, travar `base_url`/`key_env` no salvar config
- [ ] **Não perder picos quando o ciclo atrasa**: analisar desde o último ponto varrido,
      não uma faixa fixa do fim da janela
- [ ] **Sem anúncio da Twitch no buffer**: `streamlink --twitch-disable-ads --stdout | ffmpeg`
- [ ] **Salvar config funcionando no Docker**: pasta montada + escrita atômica
- [ ] Menores: fallback de corte em volta do pico, validar `keep`, job preso em
      `uploading`, `faster-whisper` opcional documentado, caminho `Python315` fixo,
      `Range` no serviço de vídeo

## Fase 2 — custo menor

- [ ] Transcrição em dois níveis: Groq barato na triagem, Scribe só no clipe aprovado
- [ ] Média de comparação longa (10–30 min por live) no z-score dos picos

## Fase 3 — sinais melhores

- [ ] Energia na faixa de voz + detector de fala local (separar reação de som do jogo)
- [ ] Chat: pessoas únicas, reações BR/Twitch, compensação de atraso
- [ ] Clipes criados por espectadores na Twitch como sinal forte

## Fase 4 — clipe melhor

- [ ] Frames em volta do pico para o juiz, não espaçados uniformes
- [ ] `loudnorm` no áudio, gancho desde o primeiro frame
- [ ] Revisão da legenda pelo LLM só nos aprovados
- [ ] Prompt por canal/jogo no template (sem GTA fixo)

## Fase 5 — aprender com o resultado

- [ ] Calibrar limiares com os votos 👍/👎
- [ ] Loop de views do YouTube (score × views)
