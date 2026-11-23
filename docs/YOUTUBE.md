# Publicar no YouTube

Seis passos, uma vez só. Uns 10 minutos.

## 1. Criar o projeto

1. https://console.cloud.google.com/projectcreate
2. Nome: `cortes` (qualquer um) → **Criar**
3. Confirme que o projeto novo está selecionado no topo da página

## 2. Ativar a API do YouTube

1. https://console.cloud.google.com/apis/library/youtube.googleapis.com
2. **Ativar**

Sem isso o upload responde `403` com "API não foi habilitada".

## 3. Tela de consentimento

1. https://console.cloud.google.com/apis/credentials/consent
2. Tipo de usuário: **Externo** → **Criar**
3. Preencha só o obrigatório (nome do app, e-mail de suporte, seu e-mail) e salve
4. Em **Usuários de teste**, adicione o e-mail da conta que vai postar. Sem isso a
   autorização falha com "acesso bloqueado".

## 4. Criar a credencial

1. https://console.cloud.google.com/apis/credentials
2. **Criar credenciais** → **ID do cliente OAuth** → tipo **App para computador**
3. **Baixar JSON**, renomeie para `client_secret.json` e ponha na raiz do projeto
   (ao lado do `lance.py`)

## 5. Autorizar

```bash
python lance.py youtube auth
python lance.py youtube status
```

Abre o navegador, você escolhe a conta e aceita. O token fica em `work/youtube_token.json`.

## 6. Publicar

```bash
python lance.py publish --clip 15 --privacy unlisted
```

Ou **publicar no YouTube** no card do clipe, no painel. O envio roda em segundo plano e o
card mostra o progresso e depois o link.

## Publicar sozinho

```json
"publish": {
  "auto": true,
  "auto_min_score": 7.5,
  "privacy": "unlisted",
  "category_id": "20"
}
```

`auto_min_score` é o termômetro: com `7.5`, só sai sozinho clipe de nota 7,5 para cima.
O painel mostra o limiar ativo no topo (`auto ≥7.5`).

## Fila, retry e horário

Publicar não é imediato: vai para uma fila que o supervisor processa a cada 30s.

```json
"publish": {
  "schedule_hours": [19, 20],
  "max_attempts": 5,
  "retry_minutes": 5
}
```

- `schedule_hours` vazio = publica assim que sair. Com `[19, 20]`, o upload é agendado
  para a próxima 19h ou 20h (`publishAt` do YouTube, que exige o vídeo `private` até a hora).
- Se o upload falha (rede, cota, token), volta para a fila com espera crescente: 5, 10,
  20, 40, 80 minutos, até `max_attempts`. Depois o clipe fica em `error` com o motivo e
  o botão **reenviar** no painel.

```bash
python lance.py queue            # o que está na fila
python lance.py queue --drain    # processa os vencidos agora
```

No painel novo, a tela **Publicação** (`/app/#/publicacao`) mostra a fila: dá para
cancelar um envio que ainda não começou e devolver para a fila um que desistiu (as
tentativas zeram). Ela também lista os aprovados na Revisão que ainda não foram
publicados e conta os envios do dia contra a cota padrão do Google (10.000 unidades,
1.600 por envio: uns 6 por dia).

## Várias contas

Cada live pode publicar por uma conta (canal) diferente. Na tela **Publicação**, em "Contas
do YouTube":

1. **+ nova conta** cria a conta no lance (nome em minúsculas, números e hífen; o nome que
   aparece é opcional). A conta `principal` usa o token de sempre, `work/youtube_token.json`.
2. **Conectar** abre a autorização do Google no navegador deste computador. Escolha o canal
   certo lá. O token fica em `work/youtube/<conta>.json`. Só com o painel local: aberto na
   rede, rode no servidor `python lance.py youtube auth --conta <conta>`.
3. Em "Por qual conta cada live publica", escolha a conta de cada live. Sem escolha, vale a
   principal.

O envio usa a conta da live, e as views de cada clipe são lidas pela conta que o publicou.
**Desconectar** apaga o token local; para revogar o acesso no Google, use
myaccount.google.com → Segurança → Apps com acesso.

### Identidade de cada conta

Em "Contas do YouTube", **identidade** abre o editor da conta: foto de perfil, nome e @.
Eles aparecem na tela final dos clipes das lives daquela conta (foto redonda com aro
branco, nome, a frase do fim e o @), então cada canal fica com a sua cara. A foto é
recortada em quadrado e regravada em PNG (`work/avatars/<conta>.png`; JPG, PNG ou WebP até
3 MB). O @ vazio usa o de Configurações → Marca. Vale para os próximos clipes.

## Views voltam para a nota

A cada 6 horas o supervisor lê as views dos clipes publicados nos últimos 30 dias (1
unidade de cota a cada 50 vídeos) e mostra na tela Publicação. Clipe publicado há mais de
48 horas entra na calibração da nota mínima (`lance.py calibrar`, e a sugestão do painel):
o terço com mais views conta como 👍 e o terço com menos como 👎. Voto feito à mão na
Revisão sempre vence. Precisa de pelo menos 6 clipes maduros.

Ler views pede a permissão `youtube.readonly`. Token autorizado antes desta versão só tem
`youtube.upload`: o envio continua funcionando, mas para as views rode de novo:

```bash
python lance.py youtube auth
```

## Numa VPS / Docker

O token fica em `work/`, que é volume do container. **Autorizar na sua máquina basta**:

```bash
scp work/youtube_token.json usuario@vps:/caminho/lance/work/
docker compose restart painel
```

O token carrega o `client_id`/`client_secret`; o `client_secret.json` só é necessário
para autorizar de novo. Para autorizar de dentro do container, ponha o
`client_secret.json` em `work/` e libere a porta do retorno do OAuth:

```bash
docker compose run --rm -p 8080:8080 painel python lance.py youtube auth --port 8080
```

Não monte o `client_secret.json` na raiz: ele não é necessário lá e sobe junto no build.

## Quatro coisas que vão te morder

| problema | causa | saída |
|---|---|---|
| vídeo enviado fica **privado e travado** | projeto do Google Cloud criado depois de 28/07/2020 e sem auditoria: todo `videos.insert` sai privado, e não dá para tornar público depois | peça a auditoria no [formulário da API do YouTube](https://support.google.com/youtube/contact/yt_api_form) antes de ligar "publicar sozinho" ([guia](https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits)); enquanto isso, suba pelo app do YouTube o `.mp4` da pasta `out/` |
| token morre em ~7 dias | app em modo **Teste** expira o refresh token | publique o app (verificação) ou reautorize |
| `quotaExceeded` | desde jun/2026 o upload tem balde próprio: **100 envios/dia por projeto** | espere o reset (meia-noite de Los Angeles) ou divida em mais projetos |
| `403` na primeira tentativa | API não ativada, ou seu e-mail fora dos usuários de teste | refaça os passos 2 e 3 |

Há relatos de canais novos batendo em `429` por volta de 7 envios/dia mesmo com cota
sobrando (anti-spam de conta nova). Se acontecer, verifique o canal e poste em ritmo
humano por alguns dias.
