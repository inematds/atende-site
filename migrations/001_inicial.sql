-- atende-site: esquema inicial (§6, §8, §19)
CREATE TABLE IF NOT EXISTS paginas (
  id INTEGER PRIMARY KEY,
  url TEXT UNIQUE NOT NULL,
  canonica TEXT,
  titulo TEXT,
  status TEXT NOT NULL DEFAULT 'ativa',       -- ativa | excluida | erro | ignorada
  hash TEXT,
  versao INTEGER NOT NULL DEFAULT 0,
  primeira_coleta TEXT,
  ultima_verificacao TEXT,
  ultima_alteracao TEXT,
  falhas_seguidas INTEGER NOT NULL DEFAULT 0,
  motivo TEXT
);
CREATE TABLE IF NOT EXISTS versoes (
  id INTEGER PRIMARY KEY,
  pagina_id INTEGER NOT NULL REFERENCES paginas(id),
  versao INTEGER NOT NULL,
  hash TEXT NOT NULL,
  titulo TEXT,
  texto TEXT NOT NULL,                        -- texto original extraído (não é resumo)
  coletada_em TEXT NOT NULL,
  ativa INTEGER NOT NULL DEFAULT 1,
  UNIQUE(pagina_id, versao)
);
CREATE TABLE IF NOT EXISTS blocos (
  id TEXT PRIMARY KEY,                        -- bloco_<pagina>_<versao>_<n>
  pagina_id INTEGER NOT NULL REFERENCES paginas(id),
  versao INTEGER NOT NULL,
  titulo TEXT,
  secao TEXT,
  texto TEXT NOT NULL,
  url TEXT NOT NULL,
  hash TEXT NOT NULL,
  criado_em TEXT NOT NULL,
  ativo INTEGER NOT NULL DEFAULT 1,
  meta TEXT
);
CREATE INDEX IF NOT EXISTS ix_blocos_ativo ON blocos(ativo, pagina_id);
CREATE VIRTUAL TABLE IF NOT EXISTS blocos_fts USING fts5(id UNINDEXED, titulo, secao, texto, tokenize='unicode61 remove_diacritics 2');
CREATE TABLE IF NOT EXISTS embeddings (
  bloco_id TEXT PRIMARY KEY REFERENCES blocos(id),
  modelo TEXT NOT NULL,
  vetor BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS atualizacoes (
  id INTEGER PRIMARY KEY,
  inicio TEXT NOT NULL,
  fim TEXT,
  origem TEXT,                                -- agendada | manual
  paginas_vistas INTEGER DEFAULT 0,
  novas INTEGER DEFAULT 0,
  alteradas INTEGER DEFAULT 0,
  excluidas INTEGER DEFAULT 0,
  erros INTEGER DEFAULT 0,
  status TEXT,
  detalhe TEXT
);
CREATE TABLE IF NOT EXISTS conversas (
  id INTEGER PRIMARY KEY,
  canal TEXT NOT NULL,                        -- site | whatsapp | teste
  cliente_ref TEXT NOT NULL,                  -- sessão do widget ou número
  token TEXT,                                 -- segredo da sessão do widget
  nome TEXT,
  contato TEXT,
  estado TEXT NOT NULL DEFAULT 'automatico',  -- automatico|aguardando_vendedor|assumido|atendimento_humano|resposta_pendente|encerrado|falha
  produto_contexto TEXT,
  criada_em TEXT NOT NULL,
  atualizada_em TEXT NOT NULL,
  UNIQUE(canal, cliente_ref)
);
CREATE TABLE IF NOT EXISTS mensagens (
  id INTEGER PRIMARY KEY,
  conversa_id INTEGER NOT NULL REFERENCES conversas(id),
  autor TEXT NOT NULL,                        -- cliente | ia | vendedor | sistema
  texto TEXT NOT NULL,
  externo_id TEXT,                            -- id do provedor (deduplicação)
  criada_em TEXT NOT NULL,
  entregue INTEGER DEFAULT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_msg_externo ON mensagens(conversa_id, externo_id) WHERE externo_id IS NOT NULL;
CREATE VIRTUAL TABLE IF NOT EXISTS mensagens_fts USING fts5(id UNINDEXED, texto, tokenize='unicode61 remove_diacritics 2');
CREATE TABLE IF NOT EXISTS respostas (
  id INTEGER PRIMARY KEY,
  conversa_id INTEGER NOT NULL REFERENCES conversas(id),
  mensagem_cliente_id INTEGER REFERENCES mensagens(id),
  mensagem_ia_id INTEGER REFERENCES mensagens(id),
  status TEXT NOT NULL,                       -- respondido | esclarecer | encaminhar | erro
  motivo TEXT,
  tema TEXT,
  blocos TEXT,                                -- ids recuperados (json)
  modelo TEXT,
  verificacao TEXT,                           -- aprovado | reprovado:<motivo> | n/a
  tentativas INTEGER DEFAULT 1,
  latencia_ms INTEGER,
  tokens_in INTEGER DEFAULT 0,
  tokens_out INTEGER DEFAULT 0,
  custo REAL DEFAULT 0,
  cache INTEGER DEFAULT 0,
  criada_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS fontes (
  id INTEGER PRIMARY KEY,
  resposta_id INTEGER NOT NULL REFERENCES respostas(id),
  bloco_id TEXT NOT NULL,
  url TEXT NOT NULL,
  evidencia TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS vendedores (
  telegram_id INTEGER PRIMARY KEY,
  nome TEXT,
  ativo INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS encaminhamentos (
  id INTEGER PRIMARY KEY,
  conversa_id INTEGER NOT NULL REFERENCES conversas(id),
  resposta_id INTEGER REFERENCES respostas(id),
  pergunta TEXT NOT NULL,
  motivo TEXT,
  status TEXT NOT NULL DEFAULT 'pendente',    -- pendente | notificado | assumido | respondido | encerrado | falha
  telegram_msg_id INTEGER,
  vendedor_id INTEGER,
  criado_em TEXT NOT NULL,
  atualizado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS saida (
  id INTEGER PRIMARY KEY,
  destino TEXT NOT NULL,                      -- whatsapp | telegram | site
  alvo TEXT NOT NULL,
  payload TEXT NOT NULL,
  chave TEXT UNIQUE,                          -- idempotência
  status TEXT NOT NULL DEFAULT 'pendente',    -- pendente | enviado | simulado | falha
  real INTEGER NOT NULL DEFAULT 0,
  tentativas INTEGER NOT NULL DEFAULT 0,
  proxima_em TEXT,
  erro TEXT,
  ref TEXT,
  criada_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS falhas (
  id INTEGER PRIMARY KEY,
  tipo TEXT NOT NULL,                         -- operacional | qualidade
  componente TEXT NOT NULL,
  detalhe TEXT,
  criada_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cache_respostas (
  chave TEXT PRIMARY KEY,
  resposta TEXT NOT NULL,
  blocos TEXT NOT NULL,
  criada_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS avaliacoes (
  id INTEGER PRIMARY KEY,
  resposta_id INTEGER NOT NULL REFERENCES respostas(id),
  rotulo TEXT NOT NULL,
  esperada TEXT,
  nota TEXT,
  criada_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS config_mudancas (
  id INTEGER PRIMARY KEY,
  campo TEXT NOT NULL,
  valor TEXT NOT NULL,
  status TEXT NOT NULL,                       -- ativa | quarentena | aprovada | recusada
  criada_em TEXT NOT NULL,
  decidida_em TEXT
);
CREATE TABLE IF NOT EXISTS eventos (
  id INTEGER PRIMARY KEY,
  tipo TEXT NOT NULL,
  dados TEXT,
  criado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS aprovacoes (
  id INTEGER PRIMARY KEY,
  nivel TEXT NOT NULL,                        -- AL4 | AL5
  quem TEXT,
  nota TEXT,
  criada_em TEXT NOT NULL
);
