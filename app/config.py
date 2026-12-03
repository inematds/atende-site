"""Configuração central: config.yaml + variáveis de ambiente (${VAR}) + sobreposição aprovada no painel."""
from __future__ import annotations

import copy
import json
import os
import re
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent.parent
_VAR = re.compile(r"\$\{([A-Z0-9_]+)\}")

# Campos que mudam o comportamento do motor: alteração pelo painel passa pela quarentena (§31).
CAMPOS_MOTOR = {
    "ia.motor", "ia.comando", "ia.verificador_comando", "ia.verificador_ia",
    "embeddings.provedor", "embeddings.modelo", "pesquisa.trechos",
    "atendimento.estilo", "atendimento.verificar_antes", "atendimento.encaminhar_sem_resposta",
}


def _ler_env(arq: Path) -> None:
    if not arq.exists():
        return
    for linha in arq.read_text().splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        k, v = linha.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _expandir(v):
    if isinstance(v, str):
        return _VAR.sub(lambda m: os.environ.get(m.group(1), ""), v)
    if isinstance(v, list):
        return [_expandir(x) for x in v]
    if isinstance(v, dict):
        return {k: _expandir(x) for k, x in v.items()}
    return v


def obter(cfg: dict, caminho: str, padrao=None):
    atual = cfg
    for parte in caminho.split("."):
        if not isinstance(atual, dict) or parte not in atual:
            return padrao
        atual = atual[parte]
    return atual


def definir(cfg: dict, caminho: str, valor) -> None:
    partes = caminho.split(".")
    atual = cfg
    for p in partes[:-1]:
        atual = atual.setdefault(p, {})
    atual[partes[-1]] = valor


def carregar(arquivo: str | Path | None = None, sobrepor: dict | None = None) -> dict:
    arquivo = Path(arquivo or os.environ.get("ATENDE_CONFIG", RAIZ / "config.yaml"))
    _ler_env(arquivo.parent / ".env")
    cfg = yaml.safe_load(arquivo.read_text()) or {}
    cfg = _expandir(cfg)
    for caminho, valor in (sobrepor or {}).items():
        definir(cfg, caminho, valor)
    cfg.setdefault("_dados", os.environ.get("ATENDE_DADOS", str(RAIZ / "dados")))
    return cfg


def com_overrides(cfg: dict, overrides: dict) -> dict:
    novo = copy.deepcopy(cfg)
    for caminho, valor in overrides.items():
        definir(novo, caminho, valor)
    return novo


def publico(cfg: dict) -> dict:
    """Versão sem segredos, para mostrar no painel."""
    def limpa(d):
        if isinstance(d, dict):
            return {k: ("••••" if any(s in k for s in ("token", "key", "senha", "segredo", "secret")) and v else limpa(v))
                    for k, v in d.items() if not k.startswith("_")}
        return d
    return limpa(cfg)


def dumps(v) -> str:
    return json.dumps(v, ensure_ascii=False)
