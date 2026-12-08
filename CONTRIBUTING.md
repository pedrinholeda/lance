# Contribuindo com o lance

Vale ler antes de mandar qualquer coisa: o lance roda sozinho por horas em várias lives ao
mesmo tempo, então "não derrubar nada" e "não gastar API à toa" fazem parte de estar correto.

Usa um agente de IA (Claude Code, Codex, Cursor)? O [AGENTS.md](AGENTS.md) tem o resumo
do projeto, os comandos e as armadilhas que ele precisa saber.

## Reportar bug

Abra uma issue com o modelo **Bug**: o que você fez, o que esperava, o que aconteceu, a
saída do `python lance.py doctor` e o trecho do log. Para problema de corte, diga a live,
o horário e, se possível, mande o `.json` do clipe.

## Setup

Precisa de Python 3.10+ e, para o selftest e para rodar de verdade, ffmpeg com libass.

```bash
python -m venv .venv
.venv\Scripts\activate             # Windows   ·   source .venv/bin/activate no Linux/macOS
pip install -r requirements.txt -r requirements-dev.txt
```

## Antes de abrir o PR

```bash
ruff check .            # lint
ruff format .           # formatação
pytest                  # testes unitários, sem ffmpeg nem rede
python lance.py selftest  # E2E offline (precisa de ffmpeg)
```

O CI roda os quatro em todo PR. O selftest não testa captura real nem chat: se mexeu em
`capture.py`, `ring.py`, `chatlive.py` ou `twitch_irc.py`, teste numa live e diga no PR.

## Dois tipos de mudança

**Pipeline puro** (a maior parte de `pipeline/` e funções como as de `lance/classify.py`):
entrada e saída, sem processo externo. Toda mudança aqui vem com teste em `tests/`.

**Tempo real e integrações** (captura, chat, ASR, LLM, YouTube): dependem de rede ou ffmpeg.
Isole a parte testável numa função pura quando der (como `choose_bounds` em
`classify.py`) e teste essa parte.

## Estilo

- Siga o código em volta: nomes, estrutura, formatação. O `ruff` decide o resto.
- Comentário explica **por quê**, não o quê. Uma docstring curta por módulo e onde o
  motivo não é óbvio; nenhuma no óbvio.
- Código e comentários em português, sem acento nos identificadores. Docs com acento.
- Exceção em worker é engolida **de propósito** e logada: uma live com problema nunca
  derruba as outras. Fora do loop do worker, deixe a exceção subir.
- Custo é requisito: chamada nova de API passa pelo gate e registra o consumo em `usage`.
- Sem dependência nova sem motivo. O painel usa só a biblioteca padrão e deve continuar assim.
- Prompts ficam em `lance/prompts/*.txt`, não em string no código.

## Docs

Mudou comportamento ou config? Atualize no mesmo PR:

- `README.md` se muda o que o usuário vê ou faz;
- o arquivo certo em `docs/` (configuração, YouTube, desenvolvimento);
- `docs/ROADMAP.md`, marcando o item.

O `CHANGELOG.md` é gerado pelo release-please a partir dos commits; não edite à mão.

## Commits

Commits pequenos, uma ideia cada, no formato [Conventional Commits](https://www.conventionalcommits.org/pt-br/):

```
feat(gate): media longa de 20 min no z-score dos picos
fix(capture): streamlink filtra anuncio da Twitch
docs: README explica a transcricao em dois niveis
```

| tipo | quando | entra no changelog |
|---|---|---|
| `feat` | algo novo para quem usa | sim, sobe versão minor |
| `fix` | correção de bug | sim, sobe patch |
| `perf` | mais rápido ou mais barato, mesmo resultado | sim |
| `docs` | só documentação | sim |
| `refactor` | muda o código sem mudar o comportamento | sim |
| `test`, `chore`, `style`, `ci` | testes, manutenção, formatação, CI | não |

Escopos usados: `capture`, `ring`, `gate`, `chat`, `asr`, `classify`, `facecam`, `render`,
`painel`, `publish`, `config`, `docker`. Quebra de compatibilidade leva `!` (`feat(config)!:`)
e um parágrafo `BREAKING CHANGE:` explicando a migração.

## Branches e releases

- Uma branch por mudança: `feat/media-longa`, `fix/anuncio-twitch`, `docs/...`.
- PR para `main`; merge **só com o CI verde** (`python` e `selftest`). O repositório é
  privado no plano Free do GitHub, que não tem proteção de branch nem auto-merge: nada
  impede um merge no vermelho, então confira os checks antes.
- Merge com **merge commit**, não squash: assim cada commit convencional do PR chega à
  `main` e o release-please lista todos no changelog. A branch é apagada sozinha depois.
- **Corpo do merge vazio.** A mensagem padrão do GitHub repete o título do PR no corpo do
  commit de merge, e o release-please conta isso como mais um commit: o item sai
  duplicado no changelog. Pela linha de comando:

  ```bash
  gh pr merge N --merge --body ""
  ```

  Pelo site, apague o texto da caixa de descrição antes de confirmar o merge.
- O release-please mantém um PR de release aberto com o changelog acumulado. Fazer merge
  dele (também com corpo vazio) cria a tag `vX.Y.Z` e a Release no GitHub.
- Precisa corrigir o changelog antes de publicar? Edite o `CHANGELOG.md` na branch do PR
  de release, com commit `chore:`, para a correção não virar item da próxima versão, e
  arrume também a descrição do PR, que é de onde saem as notas da Release.

## Licença

Ao contribuir, você concorda que seu trabalho sai sob a [licença MIT](LICENSE).
