# Protótipo do painel

Cópia das telas do protótipo navegável, para o design ter histórico no git ao lado do
código que vai implementá-lo. O original, editável, é um canvas privado no claude.ai
("lance — painel"); quando ele mudar e a mudança for aprovada, esta pasta é atualizada no
mesmo PR.

Cada `.dc.html` é uma tela (Design Component: HTML com uma classe de lógica no fim) e
`canvas.json` guarda a posição delas no canvas. Os dados são de exemplo: nomes de live
genéricos e números só para mostrar o desenho.

| arquivo | tela |
|---|---|
| `Main.dc.html` | Ao vivo |
| `Revisao.dc.html` | Revisão |
| `Clipes.dc.html` | Clipes |
| `Publicacao.dc.html` | Publicação |
| `Custos.dc.html` | Custos |
| `Configuracoes.dc.html` | Configurações (chaves e contas, detecção, vídeo, limpeza, acesso) |
| `Montagem.dc.html` | Montagem do corte |
| `Onboarding.dc.html` | Primeiro uso |

A direção visual, os componentes e as decisões estão em [../../DESIGN.md](../../DESIGN.md).
