# atende-site

[![atende-site](guia/assets/banner-en.jpg)](https://inematds.github.io/atende-site/guia/en/)

**[🇧🇷 Português](README.md) · 🇺🇸 English · 🇪🇸 [Español](README.es.md)**

## What it is

Your customer asks a question in your website chat or on WhatsApp and gets an instant answer, **taken only from what is written on your site**, with a link to the page that proves it. When the site doesn't have the answer, atende-site doesn't make anything up: it passes the question to the salespeople's group on Telegram, and the salesperson's reply goes back to the customer on the same channel. A dashboard shows the conversations and what was missing from the site, and lets you rate each answer before you let the assistant run on its own. It runs on your server (Python, SQLite, optional Docker); the AI is any subscription CLI, such as `claude -p`.

📖 Guide: **https://inematds.github.io/atende-site/guia/en/** · 🛠️ Build from scratch: [PLAYBOOK.md](PLAYBOOK.md) (in Portuguese)

🎬 Video: https://www.youtube.com/watch?v=9xVqYbea6P0 · Short: https://youtube.com/shorts/AVKWa2ZjYEo · in Portuguese
<!-- VIDEO: entra aqui o link do vídeo explicativo -->

## Start here (no coding)

Open Claude Code or Codex in an empty folder and paste this request. The AI installs it, tests it with your website in test mode and shows you the result before turning anything on:

```text
Read the repository https://github.com/inematds/atende-site (the README, PLAYBOOK.md and the docs folder). Ask me for my company's website address and whether I want to test only on my computer or on a VPS. Install it in a new folder, run the tests and show me the result. Then collect my website in test mode (nothing is sent to any customer), ask 10 questions one of my customers would ask and show me, in plain language, what it answered, with the page behind each answer, and what it would send to a salesperson because the information is missing from the site. Do not turn on WhatsApp, Telegram or production mode, and do not change anything on my website, before I say yes.
```

## How much it costs

The guide and the kit are free. You need Claude Pro (or higher) or paid ChatGPT, and the AI's answers use up your plan quota. To serve real customers, add a server, starting at ~US$ 5/month (price as of 02/12/2026), and a domain. Official WhatsApp charges per conversation.

- **🧠 AI:** It installs the system, writes the answers and checks each one. That's about 2 calls per question, and all of them use up your plan quota.
- **⚙️ Software, no AI:** It reads the website every hour, finds the passages, runs the first check, shows the dashboard and builds the reports. None of this uses AI.
- **🔌 External service:** Telegram: free. Official WhatsApp: Meta charges per conversation, check the price on the official website. Both are optional and come turned off.

## What’s in the kit

This kit helps you set up an assistant in your website chat and on WhatsApp that answers using only what's written on your pages and sends any other questions to a salesperson. Here’s what you get:

**What the assistant does**

- **[Website reader](app/coletor/coletor.py)**: rereads the pages every hour, saves the text, and updates only what changed.
- **[Answer with proof](app/verificador/__init__.py)**: checks that the quoted text and any numbers appear on the page. If anything is missing, it sends the question to a salesperson.
- **[Website chat](widget/chat.js)**: opens a chat window on your website and links to the page used in the answer. It takes one line of code to add.
- **[WhatsApp integration](app/whatsapp/__init__.py)**: receives and replies to text messages using either a test number or Meta's official service.
- **[Salespeople's group on Telegram](app/telegram/__init__.py)**: sends the question to the group with Take over and Close buttons, then sends the salesperson's reply back to the customer.
- **[Dashboard](app/admin/templates)**: shows conversations and what's missing from your website, and lets you try out questions and review answers.
- **[Daily and weekly reports](app/auditoria/__init__.py)**: summarizes customer conversations and suggests what to publish on your website. You decide what to change.
- **[AI instructions and synonyms](prompts)**: includes rules for the AI that writes the answers and the checker that reviews them, plus a list of related words to help with search.

**What's included**

- **[Demo with a fictional school](exemplos/demo.sh)**: starts a sample website, chat, and dashboard in test mode without sending anything to customers. It requires the system to be installed first.
- **[Tests and a 40-question evaluation](scripts/avaliar.py)**: checks that the system follows its rules and measures how accurately the AI answers questions about the sample website. The evaluation counts toward your subscription's usage limit.
- **[Build playbook (in Portuguese)](PLAYBOOK.md)**: walks you through building and launching the system from an empty folder, with ready-to-use AI prompts and a check at each step.
- **[Manuals and server files](docs)**: covers installation, messaging channels, and security, and includes files that start the service and back up the data daily.

---

## Technical installation

### What it does

- **Reads the site on its own** every 60 minutes (sitemap, internal links, `robots.txt`), stores the original text and its versions, and only reprocesses what changed. A page that is briefly offline doesn't disappear from the knowledge base; a deleted page (404/410) is removed.
- **Answers only with a source.** The AI returns a JSON with the answer and the exact excerpt from each source. The code checks it: the source exists, was retrieved just now, is current, the excerpt is in the page text, and every number cited appears in it. Then a second model checks again. Rejected → goes to a human.
- **Doesn't invent prices, discounts or terms.** If asked something the site doesn't say → *"Não encontrei essa informação em nosso site. Encaminhei sua dúvida para nossa equipe."* (only after Telegram confirms the message was sent).
- **Salespeople's Telegram:** **Assumir** and **Encerrar** buttons, reply via *reply*. One salesperson at a time, authorized ones only; the AI stays quiet while the human is handling the chat and comes back when they close it.
- **WhatsApp with a swappable provider:** Evolution for testing (separate number), Meta's official Cloud API for production. Duplicate messages are ignored; sending has retries and notifies the salesperson if delivery fails.
- **One-line widget** for the site, with history, clickable sources, reconnection and a session isolated per customer.
- **`/admin` dashboard:** overview, live conversations, history search, forwarded, unanswered, knowledge base, pages, **Testar IA**, settings (changes to the engine go through quarantine), audit with manual rating, logs and CSV export.
- **Reports:** most frequent questions and **information missing from the site** — what to publish so the assistant can resolve things on its own.
- **Three modes:** TESTE (nothing goes out), HOMOLOGAÇÃO (test number and chat), PRODUÇÃO (only with the AL4 approval recorded).

### The process, from start to finish

| # | Step | Command | Who |
|---|---|---|---|
| 1 | Install | `python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt` | 🧠 you |
| 2 | Configure the site and secrets | edit `config.yaml` (`empresa.url`) and `cp .env.example .env` | 🧠 you |
| 3 | Run the tests | `.venv/bin/pytest -q` | ⚙️ script |
| 4 | Crawl the site | `./atende coletar` | ⚙️ script |
| 5 | Ask from the terminal | `./atende perguntar "quanto custa o curso X?"` | 🤖 `claude -p` |
| 6 | Measure quality (§30) | `.venv/bin/python scripts/avaliar.py` → `docs/AVALIACAO.md` | 🤖 `claude -p` |
| 7 | Start the service | `./atende serve` (or `docker compose up -d --build`) | ⚙️ service |
| 8 | Add the widget to the site | `<script src="https://SEU-DOMINIO/widget/chat.js" async></script>` | 🧠 you |
| 9 | Connect test Telegram and WhatsApp | `.env` + `telegram.enabled` / `whatsapp.enabled`, mode `homologacao` | 🧠 you |
| 10 | Validate (AL4) | chat, rate in the dashboard, read Auditoria and Sem resposta | 🧠 you |
| 11 | Approve and go to production | dashboard → Configurações → Registrar AL4 → mode `producao` | 🧠 you |
| 12 | Routine | site update every 60 min, send queue, resend to Telegram, daily backup | ⚙️ service/timer |

### Demo

Starts the test site (Example School, made up, in `tests/site_teste`) and the support in **test mode**: nothing is sent to any customer, and WhatsApp and Telegram stay off. It requires the installation to be done (`.venv` and the AI engine configured).

```bash
./exemplos/demo.sh                  # only on this machine
./exemplos/demo.sh --rede           # also on the local network (or on the internet, on a VPS)
./exemplos/demo.sh --rede --ip 192.168.1.50   # pick the IP when the machine has more than one network
ADMIN_SENHA='uma-senha-forte' ./exemplos/demo.sh --rede   # on a VPS: change the dashboard password
```

It prints the links: chat `http://<IP>:18080/demo`, dashboard `http://<IP>:18080/admin` (password `demo-local`, or the one in `ADMIN_SENHA`), and test site `http://<IP>:18765/`. Ctrl+C shuts down both. The data stays in `.demo/` (outside git, safe to delete). Ports: `PORTA_APP` and `PORTA_SITE`. On a VPS, the demo stays open on the internet while it is running: shut it down when you're done.

### Install on a clean VPS

```bash
git clone https://github.com/inematds/atende-site.git && cd atende-site
cp .env.example .env && chmod 600 .env     # preencha ADMIN_SENHA e SESSAO_SEGREDO
nano config.yaml                           # empresa.nome, empresa.url, modo
docker compose up -d --build               # porta 127.0.0.1:8080
curl -s 127.0.0.1:8080/pronto              # depois da primeira coleta: {"pronto": true, ...}
```

Publish behind an HTTPS proxy (Nginx/Caddy) pointing to `127.0.0.1:8080`, including `/api/`, `/widget/`, `/webhook/` and `/admin`. Without Docker: `services/atende-site.service` (systemd) and `services/atende-site-backup.timer`. Details: [docs/INSTALACAO.md](docs/INSTALACAO.md) (in Portuguese).

### Operation

| I want to… | How |
|---|---|
| Change the site being served | `empresa.url` in `config.yaml` and restart; then `./atende coletar` |
| Update the knowledge base now | `./atende coletar` or dashboard → Páginas → Atualizar agora |
| See the crawled pages | `./atende paginas` or dashboard → Páginas |
| Test questions without a customer | `./atende perguntar "..."` or dashboard → Testar IA |
| Authorize a salesperson | `telegram.vendedores` in `config.yaml` or `./atende vendedor add <telegram_id> --nome Ana` |
| Change the AI model | dashboard → Configurações (`ia.comando`, goes into quarantine) or `config.yaml` |
| Restart | `docker compose restart` or `systemctl restart atende-site` |
| See logs and queues | dashboard → Logs; `./atende fila`; `docker compose logs -f` |
| Recover after a crash | nothing: states, send queue and forwardings stay in the database and are resumed |
| Backup / restore | `./atende backup` · `./atende restaurar <arquivo>` (with the service stopped) |
| Reports | `./atende auditoria` (daily) · `./atende semanal` (proposals) |

### Documentation

[Specification](docs/ESPECIFICACAO.md) (in Portuguese) · [Installation](docs/INSTALACAO.md) (in Portuguese) · [WhatsApp](docs/WHATSAPP.md) (in Portuguese) · [Telegram](docs/TELEGRAM.md) (in Portuguese) · [Security and LGPD](docs/SEGURANCA.md) (in Portuguese) · [Monitoring](docs/MONITORAMENTO.md) (in Portuguese) · [Measured evaluation](docs/AVALIACAO.md) (in Portuguese) · [Playbook](PLAYBOOK.md) (in Portuguese)

### Limits of this version

- WhatsApp is text only (audio, image and document get a limitation notice).
- SQLite database: fine for one site and a few hundred conversations per day. Higher volume → Postgres + pgvector.
- No embeddings by default: search is textual with synonyms. Turn on local embeddings when you have the model on the server.
- Pages that only exist with JavaScript are not read (Playwright is not installed).
- Passing tests don't guarantee future behavior: validate with your own site before production.

## License

MIT.
