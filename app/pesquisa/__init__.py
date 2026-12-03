"""Busca híbrida (§9): FTS5 (bm25) + sinônimos + nomes/números exatos + embeddings opcionais (RRF)."""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import yaml

from ..database import Banco
from ..embeddings import Embeddings, cosseno, de_blob

PARADAS = set("""a o as os um uma uns umas de da do das dos em no na nos nas para pra por com sem e ou que qual quais
quando como se é eh ser são sao tem têm tenho voce você vocês voces me meu minha seu sua isso esse essa este esta
aqui ai lá la ao aos à às mais muito pouco já ja ter vai vou gostaria queria quero saber sobre olá ola oi bom dia
tarde noite obrigado obrigada por favor pode podem poderia algum alguma ele ela eles elas nao não sim""".split())

_SIN = Path(__file__).resolve().parent.parent.parent / "prompts" / "sinonimos.yaml"


def sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


def termos(texto: str) -> list[str]:
    t = sem_acento(texto.lower())
    return [p for p in re.findall(r"[a-z0-9$]+(?:[.,][0-9]+)?", t) if p not in PARADAS and len(p) > 1]


def _grupos() -> list[set[str]]:
    try:
        return [set(sem_acento(x.lower()) for x in g) for g in yaml.safe_load(_SIN.read_text())]
    except Exception:
        return []


GRUPOS = _grupos()


def expandir(ts: list[str]) -> list[str]:
    out = list(ts)
    for t in ts:
        for g in GRUPOS:
            if t in g:
                out += [x for x in g if x not in out]
    return out


def entidades(b: Banco) -> list[str]:
    """Nomes de produtos/assuntos: títulos de seção e de página da base ativa."""
    nomes = set()
    for r in b.todos("SELECT DISTINCT titulo FROM blocos WHERE ativo=1"):
        if r["titulo"] and 2 < len(r["titulo"]) < 80:
            nomes.add(r["titulo"])
    return sorted(nomes, key=len, reverse=True)


def entidade_citada(b: Banco, texto: str) -> str | None:
    alvo = set(termos(texto))
    melhor, pontos = None, 0
    for nome in entidades(b):
        tn = [t for t in termos(nome) if t not in {"curso", "cursos", "plano", "planos", "produto"}]
        if not tn:
            continue
        comum = sum(1 for t in tn if t in alvo)
        if comum and comum / len(tn) >= 0.5 and comum > pontos:
            melhor, pontos = nome, comum
    return melhor


def _prefixo(t: str) -> str:
    """Radical simples: 'parcelar' casa 'parcelamento' e 'parcelas'."""
    if len(t) < 5 or not t.isalpha():
        return f'"{t}"'
    return f'"{t[: max(4, len(t) - 3)]}"*'


def _fts(b: Banco, ts: list[str], limite: int, colunas: str = "") -> list[str]:
    if not ts:
        return []
    consulta = " OR ".join(_prefixo(t) for t in dict.fromkeys(ts))
    if colunas:
        consulta = f"{{{colunas}}}: ({consulta})"
    try:
        rows = b.todos("SELECT f.id FROM blocos_fts f JOIN blocos bl ON bl.id=f.id WHERE blocos_fts MATCH ? AND bl.ativo=1 "
                       "ORDER BY bm25(blocos_fts, 0, 2.0, 1.5, 1.0) LIMIT ?", (consulta, limite))
    except Exception:
        return []
    return [r["id"] for r in rows]


def _exatos(b: Banco, texto: str, limite: int) -> list[str]:
    """Números, valores e códigos citados literalmente."""
    alvos = re.findall(r"\b[A-Z]{2,}[-_]?\d+\b|\d+[.,]?\d*", texto)
    if not alvos:
        return []
    ids = []
    for a in alvos[:5]:
        for r in b.todos("SELECT id FROM blocos WHERE ativo=1 AND texto LIKE ? LIMIT ?", (f"%{a}%", limite)):
            if r["id"] not in ids:
                ids.append(r["id"])
    return ids


def _vetorial(b: Banco, emb: Embeddings, texto: str, limite: int) -> list[str]:
    if not emb.ativo:
        return []
    try:
        q = emb.gerar([texto])[0]
    except Exception as e:
        b.falha("operacional", "embeddings", repr(e))
        return []
    pont = []
    for r in b.todos("SELECT e.bloco_id, e.vetor FROM embeddings e JOIN blocos bl ON bl.id=e.bloco_id WHERE bl.ativo=1"):
        pont.append((cosseno(q, de_blob(r["vetor"])), r["bloco_id"]))
    pont.sort(reverse=True)
    return [i for _, i in pont[:limite]]


def buscar(b: Banco, cfg: dict, pergunta: str, contexto: str | None = None) -> list[dict]:
    p = cfg.get("pesquisa", {})
    k = int(p.get("trechos", 6))
    teto = int(p.get("max_contexto_tokens", 3500))
    consulta = pergunta if not contexto else f"{pergunta} {contexto}"
    ts = termos(consulta)
    base = list(dict.fromkeys(termos(pergunta) + termos(contexto or "")))
    listas = [_fts(b, base, k * 3), _fts(b, expandir(ts), k * 3), _exatos(b, pergunta, k), _vetorial(b, Embeddings(cfg), consulta, k * 3),
              _fts(b, base, k * 2, "titulo secao")]
    if contexto:
        listas.append(_fts(b, termos(contexto), k * 2, "titulo secao"))
    pont: dict[str, float] = {}
    for peso, lista in zip([1.2, 1.0, 1.5, 1.0, 1.6, 1.4], listas):
        for pos, i in enumerate(lista):
            pont[i] = pont.get(i, 0) + peso / (60 + pos)
    ordem = sorted(pont, key=pont.get, reverse=True)[:k]
    out, usado = [], 0
    for i in ordem:
        r = b.um("SELECT id, titulo, secao, texto, url, versao, pagina_id FROM blocos WHERE id=?", (i,))
        t = int(len(r["texto"].split()) * 1.3)
        if usado + t > teto and out:
            break
        usado += t
        r["pontos"] = round(pont[i], 5)
        out.append(r)
    return out
