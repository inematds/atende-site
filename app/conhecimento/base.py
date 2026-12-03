"""Atualização incremental da base (§6, §13): hash por página, versões, blocos e embeddings só do que mudou."""
from __future__ import annotations

import hashlib
import json

from ..database import Banco, agora
from ..embeddings import Embeddings, para_blob
from ..coletor.coletor import Coletor
from .blocos import dividir

FALHAS_PARA_ALERTA = 3


def _hash(texto: str) -> str:
    return hashlib.sha256(texto.encode()).hexdigest()


def _desativar_pagina(b: Banco, pagina_id: int) -> list[str]:
    ids = [r["id"] for r in b.todos("SELECT id FROM blocos WHERE pagina_id=? AND ativo=1", (pagina_id,))]
    b.x("UPDATE blocos SET ativo=0 WHERE pagina_id=? AND ativo=1", (pagina_id,))
    b.x("UPDATE versoes SET ativa=0 WHERE pagina_id=? AND ativa=1", (pagina_id,))
    for i in ids:
        b.x("DELETE FROM blocos_fts WHERE id=?", (i,))
    return ids


def _invalidar_cache(b: Banco, blocos_ids: list[str]) -> int:
    if not blocos_ids:
        return 0
    alvo = set(blocos_ids)
    n = 0
    for r in b.todos("SELECT chave, blocos FROM cache_respostas"):
        if alvo & set(json.loads(r["blocos"])):
            b.x("DELETE FROM cache_respostas WHERE chave=?", (r["chave"],))
            n += 1
    return n


def _publicar(b: Banco, cfg: dict, emb: Embeddings, pagina_id: int, versao: int, url: str, titulo: str, texto: str) -> list[str]:
    k = cfg.get("conhecimento", {})
    blocos = dividir(texto, titulo, k.get("bloco_min_tokens", 300), k.get("bloco_max_tokens", 600), k.get("sobreposicao_tokens", 60))
    ids = []
    for n, bl in enumerate(blocos, 1):
        bid = f"bloco_{pagina_id}_{versao}_{n}"
        b.inserir("blocos", {"id": bid, "pagina_id": pagina_id, "versao": versao, "titulo": bl.titulo, "secao": bl.secao,
                             "texto": bl.texto, "url": url, "hash": _hash(bl.texto), "criado_em": agora(), "ativo": 1,
                             "meta": json.dumps({"pagina": titulo}, ensure_ascii=False)})
        b.x("INSERT INTO blocos_fts (id, titulo, secao, texto) VALUES (?,?,?,?)", (bid, bl.titulo, bl.secao, bl.texto))
        ids.append(bid)
    if emb.ativo and ids:
        textos = [b.um("SELECT texto FROM blocos WHERE id=?", (i,))["texto"] for i in ids]
        for bid, vet in zip(ids, emb.gerar(textos)):
            b.x("INSERT OR REPLACE INTO embeddings VALUES (?,?,?)", (bid, emb.modelo, para_blob(vet)))
    return ids


def atualizar(b: Banco, cfg: dict, coletor: Coletor | None = None, origem: str = "agendada") -> dict:
    coletor = coletor or Coletor(cfg)
    emb = Embeddings(cfg)
    at_id = b.inserir("atualizacoes", {"inicio": agora(), "origem": origem, "status": "rodando"})
    resumo = {"paginas_vistas": 0, "novas": 0, "alteradas": 0, "excluidas": 0, "erros": 0}
    invalidados: list[str] = []
    try:
        conhecidas = [r["url"] for r in b.todos("SELECT url FROM paginas WHERE status IN ('ativa','erro')")]
        coleta = coletor.coletar(conhecidas)
        for r in coleta.paginas:
            resumo["paginas_vistas"] += 1
            pag = b.um("SELECT * FROM paginas WHERE url=?", (r.url,))
            if r.situacao == "ok":
                if not r.texto.strip():
                    continue
                h = _hash(r.texto)
                with b.transacao():
                    if not pag:
                        pid = b.inserir("paginas", {"url": r.url, "canonica": r.canonica, "titulo": r.titulo, "status": "ativa",
                                                    "hash": h, "versao": 1, "primeira_coleta": agora(), "ultima_verificacao": agora(),
                                                    "ultima_alteracao": agora()})
                        b.inserir("versoes", {"pagina_id": pid, "versao": 1, "hash": h, "titulo": r.titulo, "texto": r.texto, "coletada_em": agora()})
                        _publicar(b, cfg, emb, pid, 1, r.url, r.titulo, r.texto)
                        resumo["novas"] += 1
                    elif pag["hash"] != h or pag["status"] != "ativa":
                        v = pag["versao"] + 1
                        invalidados += _desativar_pagina(b, pag["id"])
                        b.inserir("versoes", {"pagina_id": pag["id"], "versao": v, "hash": h, "titulo": r.titulo, "texto": r.texto, "coletada_em": agora()})
                        _publicar(b, cfg, emb, pag["id"], v, r.url, r.titulo, r.texto)
                        b.x("UPDATE paginas SET hash=?, versao=?, titulo=?, canonica=?, status='ativa', ultima_verificacao=?, ultima_alteracao=?, falhas_seguidas=0, motivo=NULL WHERE id=?",
                            (h, v, r.titulo, r.canonica, agora(), agora(), pag["id"]))
                        resumo["alteradas"] += 1
                    else:
                        b.x("UPDATE paginas SET ultima_verificacao=?, falhas_seguidas=0, motivo=NULL WHERE id=?", (agora(), pag["id"]))
            elif r.situacao == "nao_encontrada" and pag and pag["status"] != "excluida":
                with b.transacao():
                    invalidados += _desativar_pagina(b, pag["id"])
                    b.x("UPDATE paginas SET status='excluida', motivo=?, ultima_verificacao=? WHERE id=?", (r.motivo, agora(), pag["id"]))
                resumo["excluidas"] += 1
            elif r.situacao == "erro":
                resumo["erros"] += 1
                if pag:
                    # falha temporária: mantém a versão em vigor na busca (§13)
                    b.x("UPDATE paginas SET falhas_seguidas=falhas_seguidas+1, motivo=?, ultima_verificacao=? WHERE id=?", (r.motivo, agora(), pag["id"]))
                    if pag["falhas_seguidas"] + 1 >= FALHAS_PARA_ALERTA:
                        b.falha("operacional", "coletor", f"{r.url}: {r.motivo} ({pag['falhas_seguidas'] + 1} seguidas)")
        for r in coleta.nao_coletadas:
            if not b.um("SELECT id FROM paginas WHERE url=?", (r.url,)):
                b.inserir("paginas", {"url": r.url, "status": "ignorada", "motivo": f"{r.situacao}: {r.motivo}", "ultima_verificacao": agora()})
            else:
                b.x("UPDATE paginas SET motivo=? WHERE url=? AND status='ignorada'", (f"{r.situacao}: {r.motivo}", r.url))
        n_cache = _invalidar_cache(b, invalidados)
        status = "falha" if resumo["paginas_vistas"] and resumo["erros"] == resumo["paginas_vistas"] else "ok"
        b.x("UPDATE atualizacoes SET fim=?, status=?, paginas_vistas=?, novas=?, alteradas=?, excluidas=?, erros=?, detalhe=? WHERE id=?",
            (agora(), status, resumo["paginas_vistas"], resumo["novas"], resumo["alteradas"], resumo["excluidas"], resumo["erros"],
             json.dumps({"cache_invalidado": n_cache, "nao_coletadas": len(coleta.nao_coletadas)}), at_id))
        if status == "falha":
            b.falha("operacional", "coletor", "site inteiro indisponível na atualização")
        resumo["status"] = status
        return resumo
    except Exception as e:
        b.x("UPDATE atualizacoes SET fim=?, status='falha', detalhe=? WHERE id=?", (agora(), str(e)[:500], at_id))
        b.falha("operacional", "coletor", repr(e))
        raise


def ultima_atualizacao_ok(b: Banco) -> str | None:
    r = b.um("SELECT fim FROM atualizacoes WHERE status='ok' ORDER BY id DESC LIMIT 1")
    return r["fim"] if r else None
