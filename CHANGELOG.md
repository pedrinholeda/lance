# Changelog

## [0.1.1](https://github.com/pedrinholeda/lance/compare/v0.1.0...v0.1.1) (2026-11-19)


### Correções

* **ci:** pytest acha os pacotes da raiz ([a04e90f](https://github.com/pedrinholeda/lance/commit/a04e90fdf3ca03bf44f6b043f4e4a211783d2ff0))


### Documentação

* CONTRIBUTING e modelos de PR e de issue ([86af6bd](https://github.com/pedrinholeda/lance/commit/86af6bd0c91b9627511b891b5619143d65714577))
* CONTRIBUTING explica o merge sem protecao de branch ([e58deaa](https://github.com/pedrinholeda/lance/commit/e58deaaaa2ac208be30f2e7126b9207fec7e88bb))
* CONTRIBUTING explica o merge sem proteção de branch ([c96a568](https://github.com/pedrinholeda/lance/commit/c96a5684e07130425fd1c58122e7bcfa9eec9bc1))
* README de produto, detalhes em docs/ ([f198c52](https://github.com/pedrinholeda/lance/commit/f198c5274c94438eb19097a16c85d3d574785b7f))
* roadmap com a fase de workflow, changelog via release-please ([7262d36](https://github.com/pedrinholeda/lance/commit/7262d3668582f830252691c9653b6ea665caaaeb))


### Refatoração

* **classify:** prompts e perguntas do Jev em lance/prompts/ ([1b9a5bd](https://github.com/pedrinholeda/lance/commit/1b9a5bdd4780ed49b299cf105c4973fdaeea2a69))

## Changelog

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
