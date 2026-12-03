# CONTINUAR — atende-site

**Objetivo:** cliente pergunta pelo site ou WhatsApp, recebe resposta fundamentada só no site; sem resposta → vendedor no Telegram. Nada além disso.

**Estado (0.1.0):** motor, coletor, busca, verificador, widget, WhatsApp (Evolution + Meta), Telegram, painel, auditoria, modos e quarentena prontos. 30 testes obrigatórios + testes do painel passando. Avaliação com modelo real em `docs/AVALIACAO.md`.

**Decisões:** SQLite+FTS5 (Postgres+pgvector depois); embeddings opcionais e desligados; IA por CLI da assinatura; Evolution só em homologação com número separado; produção só com AL4 registrado.

**Pendências / bloqueios (dependem do dono):**
1. URL do site real do piloto.
2. Instância Evolution + número de teste.
3. Bot e grupo do Telegram + ids dos vendedores.
4. Credenciais da Cloud API da Meta (produção).
5. Domínio público e servidor.
6. Embeddings locais (modelo aprovado) ou seguir só com busca textual.

**Próximas ações:** com 1–3 em mãos → modo `homologacao`, conversar, avaliar no painel, rodar `scripts/avaliar.py` com perguntas do site real, relatório de homologação, pedir AL4.

**Critério de conclusão:** §30 aprovado no site real + homologação AL4 aprovada.
