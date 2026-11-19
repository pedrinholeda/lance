# Changelog

Mudanças do lance em relação ao [cortai](https://github.com/hadagalberto/cortai) original,
do mais novo para o mais antigo.

A partir da primeira release, as entradas são geradas pelo
[release-please](https://github.com/googleapis/release-please) a partir dos commits
(veja [CONTRIBUTING.md](CONTRIBUTING.md#commits)). Não edite à mão.

## Fork — renomeado para lance

**Quebra compatibilidade com uma instalação existente do cortai:**

| antes | agora |
|---|---|
| `python cortai.py ...` | `python lance.py ...` |
| pacote `cortai/` | pacote `lance/` |
| variáveis `CORTAI_<SECAO>__<CHAVE>` | `LANCE_<SECAO>__<CHAVE>` |
| `work/cortai.db` | `work/lance.db` (migrado sozinho na primeira execução) |
| cookie `cortai_session` | `lance_session` (precisa logar de novo no painel) |
| imagem Docker `cortai:latest` | `lance:latest` |

Também:

- README: crédito ao projeto original, estrutura de pastas corrigida (`lance/`, não
  `live/`) e módulos que faltavam na lista.
- `LICENSE`: mantém o aviso original e acrescenta o do fork.
- Novos `docs/ROADMAP.md` e este `CHANGELOG.md`.

## Base

- Importação do cortai original, sem alterações.
