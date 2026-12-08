# Política de segurança

## Como relatar uma vulnerabilidade

**Não abra issue pública.** Use a aba **Security** do repositório e clique em
**Report a vulnerability**.

Inclua:

- a descrição do problema;
- os passos para reproduzir;
- a versão (a tag, ou o commit se rodar da `main`) e o sistema;
- um contorno ou mitigação, se você conhecer.

## O que acontece depois

1. Confirmamos o recebimento assim que possível.
2. Avaliamos e confirmamos o problema.
3. Mandamos atualizações sobre a correção.
4. Publicamos a correção numa versão nova e creditamos quem relatou, se quiser.

Por favor, não divulgue a vulnerabilidade antes de a correção estar disponível.

## O que está no escopo

O lance roda na sua máquina ou na sua VPS. O que mais importa:

- **Painel** (`lance/server.py`): sem senha, só responde a `127.0.0.1`, `localhost` e
  `::1`; com `--host`, exige senha, sessão em cookie `HttpOnly; SameSite=Strict` e bloqueia
  o IP depois de cinco erros. Toda ação que muda algo exige JSON e origem do próprio painel.
  Qualquer jeito de um site externo ler ou mudar o painel é vulnerabilidade.
- **Segredos**: as chaves ficam no `.env` e o token do YouTube em `work/`. O painel não
  devolve nenhum deles, nem o caminho dos arquivos. Vazamento de chave por resposta, log ou
  arquivo gerado é vulnerabilidade.
- **Configuração pelo painel**: o painel não deixa trocar endpoints de IA nem as pastas de
  trabalho. Um jeito de contornar isso também é.

Fora do escopo: o que você clipa e publica (o direito sobre a live é do streamer), e
problemas das dependências que já têm correção publicada e só precisam de atualização.

## Versões com suporte

Só a versão mais recente recebe correção de segurança.
