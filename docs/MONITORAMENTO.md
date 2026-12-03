# Monitoramento

- `GET /saude` → `{"ok": true}` (processo vivo).
- `GET /pronto` → 200 quando há base ativa; traz modo, blocos ativos, última atualização, fila de saída, encaminhamentos sem notificar, Telegram e WhatsApp ligados. 503 se não estiver pronto.
- Painel → **Logs**: falhas separadas em *operacional* (site, modelo, Telegram, envio) e *qualidade* (reprovação do verificador). Ausência de informação no site **não** é falha.
- Painel → **Visão geral**: conversas, respondidas, encaminhadas, resolução automática, pendentes, latência, falhas.
- Alertas operacionais vão para `TELEGRAM_ALERTAS_ID`, nunca para o grupo comercial.
- Página com 3 falhas seguidas gera falha operacional; site inteiro fora numa atualização marca a atualização como `falha` sem apagar a base.
- `./atende auditoria` (diário) e `./atende semanal` (propostas com problema, exemplos anonimizados, frequência, impacto, solução e critério de validação). Nada é aplicado sozinho.
