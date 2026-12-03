# Especificação — atende-site

Fonte única do projeto. Junta a especificação base (motor de atendimento) e o adendo (WhatsApp por Evolution, painel administrativo, avaliação e modos). Quando os dois divergem, a decisão está na seção 3.

## 1. Missão
Atender clientes 24 horas pelo **chat do site** e pelo **WhatsApp** usando **somente** as informações do site da empresa. Quando a base não tiver a resposta, encaminhar a dúvida ao **grupo de vendedores no Telegram**; a resposta do vendedor volta ao canal de origem. Entregar código, instalação, configuração, testes e documentação.

**Fora do escopo:** pesquisar outros sites; inventar preço, desconto ou condição; completar resposta comercial com conhecimento geral da IA; aprender sozinho com os vendedores; CRM, campanhas, prospecção, pagamentos, vendas ou alterações no site.

## 2. Requisitos (resumo por seção da especificação base)
| § | Requisito | Onde está |
|---|---|---|
| 3 | Um motor para os dois canais: pesquisa → geração → verificação → resposta ou encaminhamento | `app/atendimento/motor.py` |
| 4 | `config.yaml` central; segredos só no `.env` | `config.yaml`, `.env.example`, `app/config.py` |
| 5 | Coleta: sitemap, links internos, robots.txt, domínios autorizados, limites, anti-SSRF, sem IA | `app/coletor/` |
| 6 | Texto original, versões, hash, datas, status | tabelas `paginas`, `versoes` |
| 7 | RAG sem treino; blocos de 300–600 tokens sem separar produto/preço, pergunta/resposta, linhas de tabela | `app/conhecimento/blocos.py` |
| 8 | Banco com migrações, índices, backup e restauração (SQLite; Postgres+pgvector como evolução) | `app/database.py`, `migrations/` |
| 9 | Busca híbrida: texto, sinônimos, nomes, números, embeddings opcionais; referência ao item anterior | `app/pesquisa/` |
| 10–11 | Prompt interno fixo e resposta em JSON validado (respondido, esclarecer, encaminhar, erro) | `prompts/`, `app/atendimento/ia.py` |
| 12 | Verificação determinística + verificador de IA independente; reprovado → encaminha | `app/verificador/` |
| 13 | Atualização a cada 60 min, incremental, sem confundir falha temporária com exclusão; base vencida → preço vai ao humano | `app/conhecimento/base.py` |
| 14 | Widget de uma linha, sessão isolada, reconexão, anti-XSS e anti-spam | `widget/`, `app/api.py` |
| 15 | WhatsApp: webhook autenticado, deduplicação, retentativas; só texto; Cloud API oficial em produção | `app/whatsapp/` |
| 16–17 | Telegram: grupo privado, assumir/responder/encerrar, um vendedor por vez, IA suspensa no atendimento humano | `app/telegram/`, `motor.py` |
| 18 | Mensagem de encaminhamento só depois de confirmar o envio; fila se o Telegram cair | `motor.py` (`mensagem_fila`) |
| 19 | Estados persistentes: automatico, aguardando_vendedor, assumido, atendimento_humano, resposta_pendente, encerrado, falha | tabela `conversas` |
| 20 | Código para o que é determinístico; cache só de respostas sem contexto individual, invalidado quando a fonte muda | `motor.py`, `base.py` |
| 21 | Reaproveitar a infraestrutura existente (roteador de motores, quarentena, monitoramento) sem reconstruir | `ia.comando`/`campo_saida`, `config_mudancas` |
| 22 | Falhas com retentativa limitada e espera progressiva; nunca loop infinito; falha ≠ ausência de conhecimento | `app/filas/`, tabela `falhas` |
| 23 | Logs, `/saude` e `/pronto`; alertas operacionais fora do grupo comercial | `app/api.py`, `Telegram.alertar` |
| 24–25 | Auditoria diária e melhoria semanal (propostas, nada aplicado sozinho) | `app/auditoria/` |
| 26 | Segurança e LGPD | `docs/SEGURANCA.md` |
| 29 | 30 testes obrigatórios | `tests/test_obrigatorios.py` |
| 30 | Critérios de aceitação medidos | `scripts/avaliar.py` → `docs/AVALIACAO.md` |
| 31 | Escada AL3 → AL4 → AL5; mudanças de modelo/prompt/comportamento passam por quarentena | modos + `config_mudancas` + `aprovacoes` |

## 3. Adendo e decisões
| Tema | Decisão |
|---|---|
| WhatsApp | Camada independente do provedor. **Evolution** (não oficial, Baileys) só em homologação, com número separado do comercial. **Cloud API da Meta** em produção. Trocar = mudar `whatsapp.provider`. |
| Painel | FastAPI + Jinja2 + SSE, mesmo banco. Menus: Visão geral, Conversas, Em andamento, Encaminhados, Sem resposta, Base de conhecimento, Páginas, Testar IA, Configurações, Auditoria, Logs. |
| Configuração pelo painel | Campos simples (saudação, mensagens, frequência) valem na hora. Campos que mudam o motor (modelo, estilo, verificação, trechos) entram em **quarentena**: valem só no Testar IA até serem aprovados. |
| Avaliação | Correta, incorreta, incompleta, informação inventada, encaminhamento desnecessário, problema de interpretação, problema de recuperação + resposta esperada. Alimenta auditoria e melhoria semanal; **não muda a base**. |
| Relatórios | Perguntas mais frequentes (por tema) e informações ausentes no site; exportação de conversas em CSV. |
| Modos | **TESTE** (nada sai; equivale a AL3) · **HOMOLOGAÇÃO** (número e chat de teste; AL4) · **PRODUÇÃO** (só depois da aprovação AL4 registrada no painel; AL5). |
| Banco | SQLite com FTS5 nesta versão (instalação pequena, prevista no §8). Postgres+pgvector fica para quando o volume pedir. |
| Embeddings | Opcionais (`embeddings.provedor`). Sem eles a busca é textual + sinônimos + números. Embeddings locais exigem o modelo aprovado no servidor; por API, autorização e custo documentado. |
| IA | Qualquer CLI que leia o prompt pelo stdin (`claude -p`, `codex exec -`, ou um roteador de motores com envelope JSON). Nenhuma chave de API no código. |

## 4. Critérios de aceitação (§30)
Zero afirmação comercial sem fundamento; 100% dos casos sem informação encaminhados; 100% das respostas comerciais rastreáveis; ≥ 95% de acerto nas respondíveis; sem duplicação, vazamento entre sessões ou encaminhamento de mensagem interna; recuperação após reinício e entrega ao canal certo comprovadas; latência e custo medidos. Falha crítica impede produção.
