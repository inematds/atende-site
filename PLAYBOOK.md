# PLAYBOOK — atende-site, da pasta vazia ao atendimento no ar

Este manual mostra como construir o atende-site do zero, peça por peça, com o Claude Code ou o Codex fazendo o código e você conferindo cada passo. Se você só quer usar, pule para o passo 0 (atalho) e depois para o passo 11.

## 1. O que você vai construir

Um serviço que atende o cliente pelo chat do site e pelo WhatsApp **só com o que está escrito no site da empresa**. Toda resposta cita a página que prova. O que o site não diz vai para o grupo dos vendedores no Telegram, e a resposta do vendedor volta ao cliente pelo mesmo canal. Um painel mostra as conversas, o que faltou no site e deixa você avaliar as respostas.

```mermaid
flowchart LR
  S[Site da empresa] -->|a cada 60 min| C[Coletor]
  C --> B[(Base: páginas, versões, blocos)]
  W[Chat do site] --> M[Motor]
  Z[WhatsApp] --> M
  M -->|busca| B
  M -->|JSON com fontes| IA[IA pela assinatura]
  IA --> V{Verificador: código + IA}
  V -->|aprovado| R[Resposta com o link]
  V -->|reprovado ou sem fonte| T[Telegram dos vendedores]
  T -->|vendedor responde| R
  M --> P[Painel /admin]
```

Resultado final: `./atende serve` na porta 8080, o widget de uma linha no site, o webhook do WhatsApp e do Telegram, a coleta a cada 60 minutos e o backup diário às 03:30.

## 2. Antes de começar

| Precisa | Versão testada | Custo (02/12/2026) |
|---|---|---|
| Linux ou macOS com Python | 3.12 | grátis |
| Uma IA de linha de comando pela assinatura | `claude -p` (Claude Pro ou maior) ou `codex exec` (ChatGPT pago) | a sua assinatura; nenhuma chave de API |
| Git | qualquer | grátis |
| Docker (opcional, para a VPS) | 24+ | grátis |
| Para produção: VPS pequena, domínio com HTTPS, bot do Telegram, número de WhatsApp | — | VPS a partir de ~US$ 5/mês; WhatsApp oficial cobra por conversa na Meta |

Testado em Ubuntu (ARM64), Python 3.12, FastAPI 0.115+, com `claude -p --model claude-sonnet-5-5`.

## 3. A árvore final

```
atende-site/
├── atende                      # lançador: ./atende <comando> (usa o .venv)
├── config.yaml                 # configuração central (sem segredos)
├── .env.example                # segredos: senha do painel, WhatsApp, Telegram
├── migrations/001_inicial.sql  # tabelas: páginas, versões, blocos (+FTS5), conversas, mensagens, respostas, fila, avaliações…
├── prompts/
│   ├── gerador.md              # regras da IA + formato JSON obrigatório
│   ├── verificador.md          # segundo modelo: aprova ou reprova
│   └── sinonimos.yaml          # "valor" = "preço" = "quanto custa"…
├── app/
│   ├── config.py               # lê config.yaml + .env, ${VAR}, campos que vão para quarentena
│   ├── database.py             # SQLite WAL, migrações, transação, backup/restauração
│   ├── coletor/                # seguranca.py (anti-SSRF), extrator.py (HTML→texto), coletor.py (sitemap, robots, links)
│   ├── conhecimento/           # blocos.py (divide sem separar produto e preço), base.py (atualização incremental)
│   ├── embeddings/             # opcional, desligado por padrão
│   ├── pesquisa/               # busca híbrida: texto, sinônimos, números, títulos, contexto
│   ├── atendimento/            # ia.py (chama a IA pelo stdin), motor.py (o fluxo inteiro e os estados)
│   ├── verificador/            # conferência determinística + verificador de IA
│   ├── filas/                  # fila de saída com retentativa (10 s → 1 h, máx. 5)
│   ├── whatsapp/               # Evolution (teste) e Cloud API da Meta (produção)
│   ├── telegram/               # grupo dos vendedores: Assumir, Encerrar, resposta por reply
│   ├── auditoria/              # relatório diário, melhoria semanal, CSV, retenção (LGPD)
│   ├── admin/                  # painel: 11 telas Jinja2 + CSS
│   ├── api.py                  # FastAPI: widget, webhooks, painel, SSE, laços de fundo
│   └── cli.py                  # comandos: serve, coletar, perguntar, fila, backup…
├── widget/chat.js · chat.css   # o chat que entra no site com uma linha
├── scripts/avaliar.py          # mede os critérios de aceitação com o modelo real
├── tests/                      # 46 testes; site_teste/ é um site falso da "Escola Exemplo"
├── services/                   # systemd: serviço + timer de backup
└── Dockerfile · docker-compose.yml
```

## 4. Passos

### Passo 0 — Atalho: usar o kit pronto
🧠 você
```bash
git clone https://github.com/inematds/atende-site.git && cd atende-site
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest -q
```
Conferência: `.venv/bin/pytest -q` → `46 passed`.

Daqui para a frente, os passos 1 a 10 mostram como cada peça foi construída. Siga-os se quer construir o seu do zero ou entender o que mudar.

### Passo 1 — A especificação e o esqueleto
Objetivo: fixar o que o sistema pode e não pode fazer antes de escrever código.
Quem: 🧠 você + 🤖 Claude Code/Codex
```bash
mkdir atende-site && cd atende-site && git init
python3 -m venv .venv && .venv/bin/pip install fastapi uvicorn jinja2 httpx pyyaml beautifulsoup4 python-multipart pytest
```
Prompt:
```text
Crie docs/ESPECIFICACAO.md para um motor de atendimento que responde clientes do chat do site e do WhatsApp
usando SOMENTE o conteúdo do site da empresa. Regras: nunca inventar preço, desconto ou condição; sem fonte →
encaminhar ao grupo de vendedores no Telegram; resposta do vendedor volta ao canal de origem. Liste os 30 casos
de teste obrigatórios (resposta explícita, sinônimos, contexto anterior, informação inexistente, desconto não
publicado, produto inexistente, ambiguidade, pergunta múltipla, fontes contraditórias, alteração de preço, página
excluída, página nova, falha temporária, prompt injection, isolamento entre clientes, WhatsApp duplicado,
notificação no Telegram, vendedor assume, dois vendedores ao mesmo tempo, resposta humana no WhatsApp e no widget,
encerramento volta para a IA, reinício com pendência, falha do modelo, falha do Telegram, falha de entrega no
WhatsApp, reabertura do chat, vendedor não autorizado, atualização durante atendimento, invalidação de cache).
Depois crie config.yaml (sem segredos), .env.example, app/config.py que expande ${VAR} do .env, e o lançador ./atende.
Não escreva o motor ainda.
```
Conferência: `./atende --help` → lista os comandos.

### Passo 2 — Banco com migrações
🤖 Prompt:
```text
Crie migrations/001_inicial.sql e app/database.py (SQLite em modo WAL, migrações numeradas, transação com
BEGIN IMMEDIATE, backup e restauração). Tabelas: paginas, versoes (texto original e hash), blocos + blocos_fts (FTS5),
conversas (UNIQUE canal+cliente_ref, estado), mensagens (externo_id único para deduplicar), respostas, fontes,
vendedores, encaminhamentos, saida (fila), falhas, cache_respostas, avaliacoes, config_mudancas, aprovacoes, eventos.
```
Conferência: `./atende migrar` → `migrações em dia`.

### Passo 3 — Coletor seguro
🤖 Prompt:
```text
Crie app/coletor/: seguranca.py recusa file://, usuário:senha na URL, IP interno (127.*, 10.*, 169.254.*, ::1)
e domínio fora da lista, conferindo a cada redirecionamento (máx. 5). extrator.py tira texto do HTML mantendo
títulos (#), listas (-) e tabelas (2 colunas = "chave: valor"); remove script, nav, aside e propaganda.
coletor.py lê robots.txt, sitemap (inclusive aninhado) e links internos, respeita max_paginas e intervalo.
404/410 = página excluída; outros erros = falha temporária (a página NÃO some da base). Sem IA na coleta.
```
Conferência: `.venv/bin/pytest -q -k ssrf` → `1 passed`.

### Passo 4 — Blocos e atualização incremental
🤖 Prompt:
```text
Crie app/conhecimento/blocos.py: divide o texto em blocos de 300–600 tokens com 60 de sobreposição, sem separar
produto do preço, pergunta da resposta, nem linhas de uma tabela; cada bloco leva o caminho de títulos no começo.
Crie app/conhecimento/base.py: atualizar() grava versão nova só quando o hash muda, publica blocos no FTS, invalida
o cache das respostas que citavam a página, conta falhas seguidas sem apagar e marca a atualização como "falha"
se o site inteiro cair.
```
Conferência: `./atende coletar` com o site de teste no ar → JSON com `"status": "ok"` e páginas novas.

### Passo 5 — Busca híbrida
🤖 Prompt:
```text
Crie app/pesquisa/__init__.py: buscar(banco, cfg, pergunta, contexto) junta por RRF cinco listas: FTS bm25,
FTS com sinônimos de prompts/sinonimos.yaml, prefixo do termo (parcelar → parcel*), números exatos citados, e
reforço para título/seção. Se a pergunta não cita produto mas a conversa citou, use o produto do contexto.
Respeite pesquisa.trechos e max_contexto_tokens.
```
Conferência: `.venv/bin/pytest -q -k "sinonimos or contexto_anterior"` → `2 passed`.

### Passo 6 — IA com JSON e verificador
🤖 Prompt:
```text
Crie prompts/gerador.md e prompts/verificador.md (o gerador só responde com JSON: status respondido|esclarecer|
encaminhar, resposta, fontes com bloco_id, url e evidência COPIADA LITERALMENTE, motivo). Crie app/atendimento/ia.py:
MotorCLI manda o prompt pelo stdin para o comando de ia.comando (ex.: claude -p) com timeout, extrai e valida o JSON.
Crie app/verificador/__init__.py: deterministico() reprova se a fonte não foi recuperada nesta execução, não está
ativa, a URL não bate, a evidência não está no texto do bloco, ou algum número da resposta não aparece nas fontes;
"esclarecer" com número ou termo comercial também é reprovado. por_ia() pede a segunda opinião. Reprovado = encaminhar.
```
Conferência: `.venv/bin/pytest -q -k "desconto_nao_publicado or prompt_injection or alteracao_de_preco"` → `3 passed`.

### Passo 7 — O motor e os estados da conversa
🤖 Prompt:
```text
Crie app/atendimento/motor.py com a classe Atendimento. Estados persistidos: automatico, aguardando_vendedor,
assumido, atendimento_humano, resposta_pendente, encerrado, falha. receber(): deduplica por externo_id, mídia recebe
aviso de limitação, conversa com humano não passa pela IA. Pergunta sensível (preço, desconto) com base vencida vai
ao humano. Cache só para a primeira mensagem sem contexto. Falha do modelo nunca vira "não sei": vira encaminhamento
com motivo "falha operacional". A mensagem "encaminhei sua dúvida" só sai depois que o Telegram confirmou; senão
mensagem_fila. assumir() é atômico (UPDATE … WHERE vendedor_id IS NULL).
```
Conferência: `.venv/bin/pytest -q -k "test_caso_1 or test_caso_2"` → todos passam.

### Passo 8 — Canais: fila, WhatsApp e Telegram
🤖 Prompt:
```text
Crie app/filas (enfileirar com chave idempotente; processar com espera 10 s, 60 s, 300 s, 900 s, 3600 s, máx. 5;
em modo teste nada sai de verdade e o registro fica "simulado"). app/whatsapp: Evolution (segredo na URL do webhook,
ignora fromMe e grupos) e Meta Cloud API (assinatura HMAC X-Hub-Signature-256, hub.challenge). app/telegram: ticket
no grupo com botões Assumir/Encerrar; o vendedor responde com reply; só vendedores autorizados; contato do cliente
aparece só com os 4 últimos dígitos; alertas operacionais vão para outro chat.
```
Conferência: `.venv/bin/pytest -q -k "whatsapp or telegram or vendedor"` → todos passam.

### Passo 9 — API, widget e painel
🤖 Prompt:
```text
Crie app/api.py (FastAPI): /saude, /pronto (503 com base vazia), /api/chat/* para o widget (sessão por token,
SSE, CORS, 20 mensagens por minuto), /webhook/whatsapp e /webhook/telegram, e /admin com login por cookie HMAC e
CSRF. Telas: Visão geral, Conversas (busca), Em andamento, Encaminhados, Sem resposta, Base de conhecimento, Páginas
(atualizar agora), Testar IA (nunca envia nada ao cliente nem ao Telegram), Configurações (campos do motor entram em
quarentena e valem só no Testar IA até aprovar; modo produção só com aprovação AL4 registrada), Auditoria (avaliação
com 7 rótulos), Logs e exportação CSV. Crie widget/chat.js (uma linha no site, texto só por textContent, fontes
clicáveis, reconexão). Laços de fundo: fila a cada 3 s, coleta a cada frequencia_min, reenvio ao Telegram a cada 60 s.
```
Conferência: `.venv/bin/pytest -q tests/test_painel.py` → `15 passed`.

### Passo 10 — Medir com o modelo real
⚙️ + 🤖 (usa a sua assinatura: ~2 chamadas de IA por pergunta)
```bash
.venv/bin/python scripts/avaliar.py
```
O script sobe o site de teste, coleta, faz as 40 perguntas congeladas de `tests/perguntas.yaml` com o modelo real e escreve `docs/AVALIACAO.md`.
Conferência: última linha `APROVADO → …/docs/AVALIACAO.md`. Medido em 02/12/2026: 0 afirmações sem fonte, 100% dos casos sem informação encaminhados, 95,5% de acerto nas respondíveis, 5,2 s de média.

### Passo 11 — Ligar no seu site
🧠 você
```bash
cp .env.example .env && chmod 600 .env      # ADMIN_SENHA e SESSAO_SEGREDO
nano config.yaml                            # empresa.nome, empresa.url
./atende coletar && ./atende paginas
./atende perguntar "quanto custa o produto X?"
./atende serve                              # painel em http://127.0.0.1:8080/admin
```
No site, antes do `</body>`:
```html
<script src="https://SEU-DOMINIO/widget/chat.js" async></script>
```
Conferência: `/pronto` → `{"pronto": true, "blocos_ativos": N}`; o chat aparece no canto do site.

### Passo 12 — Telegram, WhatsApp e produção
🧠 você — detalhes em [docs/TELEGRAM.md](docs/TELEGRAM.md) e [docs/WHATSAPP.md](docs/WHATSAPP.md).
1. Crie o bot no @BotFather, ponha no grupo privado dos vendedores, preencha `TELEGRAM_*` no `.env` e `telegram.enabled: true`.
2. Autorize cada vendedor: `./atende vendedor add <telegram_id> --nome Ana`.
3. WhatsApp de teste pela Evolution com **número separado do comercial**; produção pela Cloud API oficial da Meta.
4. Modo `homologacao`: converse, avalie no painel, leia Auditoria e Sem resposta.
5. Painel → Configurações → Registrar AL4 → modo `producao`.

Conferência: pergunta sem resposta no site → ticket chega no grupo; vendedor responde por reply → a resposta chega no chat do cliente.

## 5. Agendamento e monitoramento

| O quê | Quando | Onde |
|---|---|---|
| Coleta do site | a cada `coleta.frequencia_min` (60) | laço dentro do serviço |
| Fila de saída e reenvio ao Telegram | 3 s / 60 s | laço dentro do serviço |
| Retenção (LGPD, 180 dias) | 1×/dia | laço dentro do serviço; manual: `./atende retencao` |
| Backup | 03:30 | `services/atende-site-backup.timer` |

```bash
sudo cp services/* /etc/systemd/system/ && sudo systemctl daemon-reload
sudo systemctl enable --now atende-site atende-site-backup.timer
journalctl -u atende-site -f          # logs
./atende fila                         # fila e encaminhamentos
./atende auditoria                    # relatório do dia
```
Como saber se rodou: painel → Visão geral (última atualização do site) e `/pronto`. Parar: `systemctl stop atende-site` ou `docker compose down`.

## 6. Quando der errado

| Sintoma | Causa real | Correção |
|---|---|---|
| Resposta certa reprovada por "evidência não está no bloco" | tabela de 2 colunas virava "Item: Preço \| Detalhe: R$ 497" | o extrator transforma tabela de 2 colunas em "chave: valor" |
| "Posso parcelar?" não achava a página de pagamento | busca só por palavra inteira | prefixo (`parcel*`), reforço de título e sinônimos de pagamento |
| Mensagem aparecia duas vezes no chat | SSE e a resposta do POST traziam a mesma mensagem | o widget guarda `mensagem_id` e marca a pendente |
| `/pronto` responde 503 | base vazia | `./atende coletar` e conferir `./atende paginas` |
| Nada chega no Telegram | modo `teste` (nada sai) ou bot fora do grupo | modo `homologacao` e `TELEGRAM_GRUPO_ID` certo |

## 7. Próximos passos

- Outro site: troque `empresa.url` e rode `./atende coletar`. Nada mais muda.
- Mais volume: troque o SQLite por Postgres + pgvector (o código fala com o banco só por `app/database.py`).
- Busca por sentido: ligue `embeddings.provedor: ollama` com um modelo local aprovado no servidor.
- Outro modelo: `ia.comando` (ex.: `["codex","exec","-"]`), pelo painel; a mudança entra em quarentena até você aprovar.
