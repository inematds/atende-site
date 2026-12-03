# Telegram (grupo de vendedores)

1. Crie o bot no @BotFather e desligue o *privacy mode* só se quiser que o bot veja mensagens sem reply (não é necessário: ele só lê replies às suas mensagens).
2. Crie um **grupo privado**, adicione o bot e os vendedores. Pegue o id do grupo (começa com `-100`).
3. `.env`: `TELEGRAM_TOKEN`, `TELEGRAM_GRUPO_ID`, `TELEGRAM_SEGREDO`; opcional `TELEGRAM_ALERTAS_ID` (outro chat, para falhas).
4. Autorize os vendedores: `telegram.vendedores: [111, 222]` no `config.yaml` ou `./atende vendedor add <id> --nome Ana`.
5. Registre o webhook:
```bash
curl "https://api.telegram.org/bot$TELEGRAM_TOKEN/setWebhook" \
  -d url=https://SEU-DOMINIO/webhook/telegram -d secret_token=$TELEGRAM_SEGREDO
```
6. `telegram.enabled: true`.

## Como os vendedores usam
- Chega `🔔 Atendimento #12` com origem, pergunta, motivo e as últimas mensagens.
- **✋ Assumir**: o atendimento é seu; ninguém mais assume. A IA para de responder esse cliente.
- **Responder**: dê *reply* na mensagem do atendimento; o texto vai ao cliente no canal de origem.
- **✅ Encerrar**: o cliente é avisado e a IA volta a atender.
- Mensagens do grupo que não são reply a um atendimento nunca saem para clientes. Quem não está autorizado não assume nem responde.
- Se o Telegram estiver fora, o atendimento fica `pendente`, o cliente é informado de que a equipe ainda não foi avisada, e o sistema reenvia sozinho a cada minuto.
