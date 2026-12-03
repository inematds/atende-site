# FALHAS

| data | o que quebrou | menor correção | prompt \| infra |
|---|---|---|---|
| 2026-12-03 | Widget: aba aberta com sessão que o servidor não conhece mais (dados zerados) repetia o erro de eventos a cada 4 s para sempre | no erro do SSE, conferir a sessão; 401/403/404 → abre sessão nova | prompt |
| 2026-12-03 | demo.sh: o servidor esperava o chat aberto fechar e o script não terminava (e por tempo, deixava o site ligado) | desligar em qualquer saída e forçar após 2 s | infra |
| 2026-12-02 | Painel: a visão geral mostrava "Nenhuma conversa" (rota passava `recentes=`, o template lê `lista`) | passar `lista=` + assert no teste do painel | prompt |
| 2026-12-02 | Com Telegram desligado, o reenvio do outbox registrava a mesma falha a cada minuto | `reenviar_pendentes` sai cedo com `SemNotificador` | prompt |
| 2026-12-02 | Widget repetia o mesmo link de fonte (uma linha por trecho, não por página) | dedup por URL no `chat.js` | prompt |
| 2026-12-02 | Guia: botão do topo "Copiar o pedido" só rolava a página, não copiava (achado pelo revisor) | listener de cópia também no botão do topo | prompt |
| 2026-12-02 | tabela de 2 colunas virava "Item: Preço \| Detalhe: R$ 497" e o teste de evidência literal falhava | tabela de 2 colunas vira "chave: valor" no extrator | infra |
