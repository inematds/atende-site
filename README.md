# atende-site

[![atende-site](guia/assets/banner.jpg)](https://inematds.github.io/atende-site/guia/)

**🇧🇷 Português · 🇺🇸 [English](README.en.md) · 🇪🇸 [Español](README.es.md)**

## O que é

Seu cliente pergunta no chat do site ou no WhatsApp e recebe a resposta na hora, **tirada só do que está escrito no seu site**, com o link da página que prova. Quando o site não tem a resposta, o atende-site não inventa: passa a dúvida para o grupo dos vendedores no Telegram, e a resposta do vendedor volta para o cliente no mesmo canal. Um painel mostra as conversas, o que faltou no site e deixa você avaliar cada resposta antes de soltar o atendimento sozinho. Roda no seu servidor (Python, SQLite, Docker opcional); a IA é qualquer CLI de assinatura, como `claude -p`.

📖 Guia: **https://inematds.github.io/atende-site/guia/** · 🛠️ Construir do zero: [PLAYBOOK.md](PLAYBOOK.md)

🎬 Vídeo: https://www.youtube.com/watch?v=9xVqYbea6P0 · Short: https://youtube.com/shorts/AVKWa2ZjYEo
<!-- VIDEO: entra aqui o link do vídeo explicativo -->

## Comece por aqui (sem programar)

Abra o Claude Code ou o Codex numa pasta vazia e cole este pedido. A IA instala, testa com o seu site em modo teste e mostra o resultado antes de ligar qualquer coisa:

```text
Leia o repositório https://github.com/inematds/atende-site (o README, o PLAYBOOK.md e a pasta docs). Me pergunte o endereço do site da minha empresa e se quero testar só no meu computador ou numa VPS. Instale numa pasta nova, rode os testes e me mostre o resultado. Depois colete o meu site em modo teste (nada é enviado a cliente nenhum), faça 10 perguntas que um cliente meu faria e me mostre, em linguagem simples, o que ele respondeu, com a página de cada resposta, e o que ele mandaria para o vendedor por falta de informação no site. Não ligue WhatsApp, Telegram nem o modo produção, e não mude nada no meu site, antes do meu sim.
```

## Quanto custa

O guia e o kit são grátis. Você precisa de Claude Pro (ou maior) ou ChatGPT pago, e as respostas da IA gastam o limite do plano. Para atender de verdade, some um servidor, a partir de ~US$ 5/mês (valor de 02/12/2026), e um domínio. O WhatsApp oficial cobra por conversa.

- **🧠 IA:** Instala o sistema, escreve as respostas e confere cada uma. São cerca de 2 chamadas por pergunta, e todas gastam o limite do seu plano.
- **⚙️ Programa, sem IA:** Lê o site a cada hora, busca os trechos, faz a primeira conferência, mostra o painel e monta os relatórios. Nada disso gasta IA.
- **🔌 Serviço externo:** Telegram: grátis. WhatsApp oficial: a Meta cobra por conversa, confira o preço no site oficial. Os dois são opcionais e vêm desligados.

## O que vem no kit

Este kit serve para colocar no seu site e no WhatsApp um atendente que responde só com o que está escrito nas suas páginas e passa o resto ao vendedor. Para isso, você recebe:

**O que o atendente faz**

- **[Leitor do site](app/coletor/coletor.py)**: relê as páginas a cada hora, guarda o texto e atualiza só o que mudou.
- **[Resposta com conferência](app/verificador/__init__.py)**: confere se o trecho citado e os números estão na página; se não estiverem, passa a dúvida ao vendedor.
- **[Chat para o seu site](widget/chat.js)**: abre uma janela de conversa no site, com o link da página usada na resposta; entra com uma linha de código.
- **[Ligação com o WhatsApp](app/whatsapp/__init__.py)**: recebe e responde mensagens de texto, por um número de teste ou pelo serviço oficial da Meta.
- **[Grupo dos vendedores no Telegram](app/telegram/__init__.py)**: leva a dúvida ao grupo, com botões de assumir e encerrar, e devolve a resposta do vendedor ao cliente.
- **[Painel de controle](app/admin/templates)**: mostra as conversas e o que faltou no site, e deixa você testar perguntas e avaliar respostas.
- **[Relatórios do dia e da semana](app/auditoria/__init__.py)**: resume os atendimentos e propõe o que publicar no site, sem mudar nada sozinho.
- **[Instruções da IA e sinônimos](prompts)**: traz as regras de quem responde e de quem confere, e uma lista de palavras parecidas para a busca.

**O que vem junto**

- **[Demonstração com escola inventada](exemplos/demo.sh)**: liga um site de exemplo, o chat e o painel em modo teste, sem enviar nada a clientes; pede o sistema já instalado.
- **[Testes e prova de 40 perguntas](scripts/avaliar.py)**: confere as regras do sistema e mede os acertos da IA no site de exemplo; a prova gasta a cota da sua assinatura.
- **[Playbook de construção](PLAYBOOK.md)**: ensina a montar o sistema da pasta vazia ao ar, com pedidos prontos para a IA e uma conferência por passo.
- **[Manuais e arquivos para o servidor](docs)**: explica instalação, canais e segurança, e traz arquivos que ligam o serviço e fazem a cópia diária dos dados.

---

## Instalação técnica

### O que faz

- **Lê o site sozinho** a cada 60 minutos (sitemap, links internos, `robots.txt`), guarda o texto original e as versões, e só reprocessa o que mudou. Página fora do ar por um momento não some da base; página apagada (404/410) sai.
- **Responde só com fonte.** A IA devolve um JSON com a resposta e o trecho exato de cada fonte. O código confere: a fonte existe, foi recuperada agora, está vigente, o trecho está no texto da página e todo número citado aparece nela. Depois um segundo modelo confere de novo. Reprovou → vai para o humano.
- **Não inventa preço, desconto nem condição.** Perguntou o que o site não diz → *"Não encontrei essa informação em nosso site. Encaminhei sua dúvida para nossa equipe."* (só depois de o Telegram confirmar o envio).
- **Telegram dos vendedores:** botões **Assumir** e **Encerrar**, resposta por *reply*. Um vendedor por vez, só os autorizados; a IA fica quieta enquanto o humano atende e volta quando ele encerra.
- **WhatsApp com provedor trocável:** Evolution para testes (número separado), Cloud API oficial da Meta para produção. Mensagens duplicadas são ignoradas; envio com retentativa e aviso ao vendedor se não entregar.
- **Widget de uma linha** no site, com histórico, fontes clicáveis, reconexão e sessão isolada por cliente.
- **Painel `/admin`:** visão geral, conversas ao vivo, pesquisa no histórico, encaminhados, sem resposta, base de conhecimento, páginas, **Testar IA**, configurações (mudança no motor passa por quarentena), auditoria com avaliação manual, logs e exportação CSV.
- **Relatórios:** perguntas mais frequentes e **informações ausentes no site** — o que publicar para o atendimento resolver sozinho.
- **Três modos:** TESTE (nada sai), HOMOLOGAÇÃO (número e chat de teste), PRODUÇÃO (só com a aprovação AL4 registrada).

### O processo, do início ao fim

| # | Passo | Comando | Quem |
|---|---|---|---|
| 1 | Instalar | `python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt` | 🧠 você |
| 2 | Configurar o site e os segredos | editar `config.yaml` (`empresa.url`) e `cp .env.example .env` | 🧠 você |
| 3 | Rodar os testes | `.venv/bin/pytest -q` | ⚙️ script |
| 4 | Coletar o site | `./atende coletar` | ⚙️ script |
| 5 | Perguntar pelo terminal | `./atende perguntar "quanto custa o curso X?"` | 🤖 `claude -p` |
| 6 | Medir a qualidade (§30) | `.venv/bin/python scripts/avaliar.py` → `docs/AVALIACAO.md` | 🤖 `claude -p` |
| 7 | Subir o serviço | `./atende serve` (ou `docker compose up -d --build`) | ⚙️ serviço |
| 8 | Ligar o widget no site | `<script src="https://SEU-DOMINIO/widget/chat.js" async></script>` | 🧠 você |
| 9 | Ligar Telegram e WhatsApp de teste | `.env` + `telegram.enabled` / `whatsapp.enabled`, modo `homologacao` | 🧠 você |
| 10 | Homologar (AL4) | conversar, avaliar no painel, ler Auditoria e Sem resposta | 🧠 você |
| 11 | Aprovar e ir para produção | painel → Configurações → Registrar AL4 → modo `producao` | 🧠 você |
| 12 | Rotina | atualização do site a cada 60 min, fila de envio, reenvio ao Telegram, backup diário | ⚙️ serviço/timer |

### Demonstração

Sobe o site de teste (Escola Exemplo, inventada, em `tests/site_teste`) e o atendimento em **modo teste**: nada é enviado a cliente nenhum, WhatsApp e Telegram ficam desligados. Precisa da instalação feita (`.venv` e o motor de IA configurado).

```bash
./exemplos/demo.sh                  # só nesta máquina
./exemplos/demo.sh --rede           # também na rede local (ou na internet, numa VPS)
./exemplos/demo.sh --rede --ip 192.168.1.50   # escolhe o IP quando a máquina tem mais de uma rede
ADMIN_SENHA='uma-senha-forte' ./exemplos/demo.sh --rede   # numa VPS: troque a senha do painel
```

Ele imprime os links: chat `http://<IP>:18080/demo`, painel `http://<IP>:18080/admin` (senha `demo-local`, ou a de `ADMIN_SENHA`) e site de teste `http://<IP>:18765/`. Ctrl+C desliga os dois. Os dados ficam em `.demo/` (fora do git, pode apagar). Portas: `PORTA_APP` e `PORTA_SITE`. Numa VPS, a demonstração fica aberta na internet enquanto estiver ligada: desligue quando terminar.

### Instalar numa VPS limpa

```bash
git clone https://github.com/inematds/atende-site.git && cd atende-site
cp .env.example .env && chmod 600 .env     # preencha ADMIN_SENHA e SESSAO_SEGREDO
nano config.yaml                           # empresa.nome, empresa.url, modo
docker compose up -d --build               # porta 127.0.0.1:8080
curl -s 127.0.0.1:8080/pronto              # depois da primeira coleta: {"pronto": true, ...}
```

Publique por um proxy HTTPS (Nginx/Caddy) apontando para `127.0.0.1:8080`, incluindo `/api/`, `/widget/`, `/webhook/` e `/admin`. Sem Docker: `services/atende-site.service` (systemd) e `services/atende-site-backup.timer`. Detalhes: [docs/INSTALACAO.md](docs/INSTALACAO.md).

### Operação

| Quero… | Como |
|---|---|
| Trocar o site atendido | `empresa.url` no `config.yaml` e reiniciar; depois `./atende coletar` |
| Atualizar a base agora | `./atende coletar` ou painel → Páginas → Atualizar agora |
| Ver as páginas coletadas | `./atende paginas` ou painel → Páginas |
| Testar perguntas sem cliente | `./atende perguntar "..."` ou painel → Testar IA |
| Autorizar um vendedor | `telegram.vendedores` no `config.yaml` ou `./atende vendedor add <telegram_id> --nome Ana` |
| Trocar o modelo de IA | painel → Configurações (`ia.comando`, entra em quarentena) ou `config.yaml` |
| Reiniciar | `docker compose restart` ou `systemctl restart atende-site` |
| Ver logs e filas | painel → Logs; `./atende fila`; `docker compose logs -f` |
| Recuperar depois de queda | nada: estados, fila de envio e encaminhamentos ficam no banco e são retomados |
| Backup / restaurar | `./atende backup` · `./atende restaurar <arquivo>` (com o serviço parado) |
| Relatórios | `./atende auditoria` (diário) · `./atende semanal` (propostas) |

### Documentação

[Especificação](docs/ESPECIFICACAO.md) · [Instalação](docs/INSTALACAO.md) · [WhatsApp](docs/WHATSAPP.md) · [Telegram](docs/TELEGRAM.md) · [Segurança e LGPD](docs/SEGURANCA.md) · [Monitoramento](docs/MONITORAMENTO.md) · [Avaliação medida](docs/AVALIACAO.md) · [Playbook](PLAYBOOK.md)

### Limites desta versão

- WhatsApp só texto (áudio, imagem e documento recebem aviso de limitação).
- Banco SQLite: bom para um site e algumas centenas de conversas por dia. Volume maior → Postgres + pgvector.
- Sem embeddings por padrão: a busca é textual com sinônimos. Ligue embeddings locais quando tiver o modelo no servidor.
- Páginas que só existem com JavaScript não são lidas (Playwright não vem instalado).
- Testes passando não garantem comportamento futuro: homologue com o seu site antes da produção.

## Licença

MIT.
