# WhatsApp

O motor não conhece o provedor: troque em `whatsapp.provider`.

## Evolution (homologação)
⚠️ Integração **não oficial** (Baileys): há risco de restrição ou bloqueio do número. Use um **número separado** do comercial.
1. Suba a Evolution API e crie a instância `atendimento` (nome em `whatsapp.evolution.instance`).
2. `.env`: `EVOLUTION_URL`, `EVOLUTION_API_KEY`, `WHATSAPP_SEGREDO_WEBHOOK`.
3. Webhook da instância: `https://SEU-DOMINIO/webhook/whatsapp?segredo=<WHATSAPP_SEGREDO_WEBHOOK>`, evento `MESSAGES_UPSERT`.
4. `config.yaml`: `whatsapp.enabled: true`, `provider: evolution`, `modo: homologacao`.

## Cloud API da Meta (produção)
1. App em developers.facebook.com → produto WhatsApp → número de telefone (anote o *Phone number ID*) e token permanente de usuário de sistema.
2. Webhook: URL `https://SEU-DOMINIO/webhook/whatsapp`, *verify token* = `META_VERIFY_TOKEN`; assine o campo `messages`.
3. `.env`: `META_PHONE_ID`, `META_TOKEN`, `META_APP_SECRET` (valida a assinatura `X-Hub-Signature-256`), `META_VERIFY_TOKEN`.
4. `whatsapp.provider: meta`.

## Regras atendidas
- Webhook autenticado (segredo na URL na Evolution; HMAC da Meta).
- Deduplicação pelo id da mensagem; mensagens de grupo e enviadas por nós são ignoradas.
- Só texto: áudio, imagem e documento recebem a mensagem `atendimento.mensagem_midia`.
- Envio pela fila com até 5 tentativas (10 s, 1 min, 5 min, 15 min, 1 h). Falha definitiva de resposta humana → conversa em `resposta_pendente` e aviso ao vendedor.
- Janela de 24 h da Meta: fora dela só com template aprovado. Esta versão não envia templates; respostas humanas fora da janela falham e o vendedor é avisado.
