"""Verificação das respostas (§12). Determinística primeiro; verificador de IA independente depois.

Similaridade e confiança declarada não são prova: cada fonte precisa existir, ter sido
recuperada nesta execução, estar ativa (vigente) e a evidência precisa estar no texto original.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..database import Banco
from ..pesquisa import sem_acento

COMERCIAL = re.compile(r"r\$|\d+\s*%|\bdesconto|\bgratis|\bgratuit|\bparcel|\bpreco|\bvalor|\bcusta|\bpromoc|\bcupom|\bprazo|\bhoras\b|\bdias\b", re.I)
NUMERO = re.compile(r"\d+(?:[.,]\d+)*")


def norm(t: str) -> str:
    t = sem_acento(t.lower())
    t = re.sub(r"[*_`#>|]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _num(n: str) -> str:
    return re.sub(r"[.,]", "", n).lstrip("0") or "0"


@dataclass
class Veredito:
    aprovado: bool
    motivo: str = ""


def deterministico(b: Banco, d: dict, recuperados: list[dict]) -> Veredito:
    st = d.get("status")
    if st == "esclarecer":
        if NUMERO.search(d.get("resposta") or "") or re.search(r"r\$|desconto|gratis", sem_acento((d.get("resposta") or "").lower())):
            return Veredito(False, "pedido de esclarecimento com informação comercial")
        return Veredito(True, "n/a")
    if st != "respondido":
        return Veredito(True, "n/a")
    resposta = d.get("resposta") or ""
    fontes = d.get("fontes") or []
    if not fontes:
        if COMERCIAL.search(sem_acento(resposta.lower())) or NUMERO.search(resposta):
            return Veredito(False, "afirmação comercial sem fonte")
        return Veredito(True, "sem conteúdo comercial")
    ids_recuperados = {r["id"]: r for r in recuperados}
    textos_citados = []
    for f in fontes:
        bloco = b.um("SELECT id, texto, url, ativo FROM blocos WHERE id=?", (f["bloco_id"],))
        if not bloco:
            return Veredito(False, f"fonte inexistente: {f['bloco_id']}")
        if f["bloco_id"] not in ids_recuperados:
            return Veredito(False, f"fonte não recuperada nesta execução: {f['bloco_id']}")
        if not bloco["ativo"]:
            return Veredito(False, f"fonte desatualizada: {f['bloco_id']}")
        if f["url"].rstrip("/") != bloco["url"].rstrip("/"):
            return Veredito(False, f"URL não confere com a fonte: {f['bloco_id']}")
        if norm(f["evidencia"]) not in norm(bloco["texto"]):
            return Veredito(False, f"evidência não está no texto original: {f['bloco_id']}")
        textos_citados.append(norm(bloco["texto"]))
    corpo = " ".join(textos_citados)
    nums_fonte = {_num(n) for n in NUMERO.findall(corpo)}
    for n in NUMERO.findall(resposta):
        if _num(n) not in nums_fonte:
            return Veredito(False, f"valor sem fundamento: {n}")
    return Veredito(True, "ok")


def por_ia(motor, modelo_prompt: str, pergunta: str, resposta: str, recuperados: list[dict]) -> Veredito:
    from ..atendimento.ia import FalhaIA, extrair_json

    fontes = "\n\n".join(f"[{r['id']}] {r['url']}\n{r['texto']}" for r in recuperados)
    prompt = modelo_prompt.format(pergunta=pergunta, resposta=resposta, fontes=fontes)
    try:
        d = extrair_json(motor.chamar(prompt).texto)
    except FalhaIA as e:
        return Veredito(False, f"verificador indisponível: {e}")
    return Veredito(bool(d.get("aprovado")), str(d.get("motivo") or ""))
