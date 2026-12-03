# AGENTS.md — atende-site

Atendimento pelo site e WhatsApp respondendo só com o conteúdo do site; sem resposta → vendedores no Telegram. Especificação: `docs/ESPECIFICACAO.md`.

- Python 3.11+, FastAPI, SQLite (FTS5). Instalar: `python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt`.
- Testes: `.venv/bin/pytest -q` (30 obrigatórios em `tests/test_obrigatorios.py`; não remover nem afrouxar). Avaliação com modelo real: `scripts/avaliar.py`. `tests/perguntas.yaml` é congelado.
- Nenhuma chamada de API externa em teste; WhatsApp e Telegram são falsos (`httpx.MockTransport`).
- Nunca relaxar a verificação de fontes para aumentar autonomia (§12). Mudança de prompt/modelo/comportamento passa por quarentena.
- Segredos só no `.env`. Repo público: nada de caminho de máquina, IP ou credencial.
- Versão em `VERSION` e `pyproject.toml` (semver: minor carrega o patch).
- Falha corrigida → uma linha em `FALHAS.md`.

## Self-learning
Quando eu for corrigido ou perceber um erro: antes de seguir, a lição vira uma linha no topo de Lessons.

## Lessons
