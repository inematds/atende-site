"""Auditoria diária (§24), melhoria semanal (§25), perguntas frequentes e informações ausentes (adendo).

Nada aqui altera a base ou o site: só relata e propõe.
"""
from __future__ import annotations

import csv
import io
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from ..database import Banco
from ..pesquisa import sem_acento

TEMAS = [
    ("Preço", r"preco|valor|custa|quanto|investimento|mensalidade"),
    ("Desconto", r"desconto|promoc|cupom"),
    ("Formas de pagamento", r"pagamento|parcel|cartao|pix|boleto"),
    ("Certificado", r"certificad"),
    ("Duração e carga horária", r"duracao|carga|horas|quanto tempo|dura"),
    ("Prazo e acesso", r"prazo|entrega|acesso|liberad"),
    ("Contato e suporte", r"contato|telefone|whatsapp|email|suporte|falar com"),
    ("Endereço e presencial", r"endereco|presencial|onde fica|localiza"),
    ("Inscrição", r"inscri|matricul|comprar|adquirir"),
    ("Conteúdo", r"conteudo|modulo|aula|ementa|programa|aprende"),
    ("Cancelamento e garantia", r"cancel|reembolso|garantia|devolu"),
    ("Empresas e turmas", r"empresa|turma|corporativ|exclusiv|personaliz"),
]
ROTULOS = ["correta", "incorreta", "incompleta", "inventada", "encaminhamento_desnecessario", "interpretacao", "recuperacao"]


def classificar_tema(pergunta: str) -> str:
    t = sem_acento(pergunta.lower())
    for nome, rx in TEMAS:
        if re.search(rx, t):
            return nome
    return "Outros"


def _desde(dias: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=dias)).isoformat(timespec="seconds")


def indicadores(b: Banco, dias: int = 1) -> dict:
    d = _desde(dias)
    total = b.um("SELECT count(*) n FROM respostas WHERE criada_em>=?", (d,))["n"]
    por = {r["status"]: r["n"] for r in b.todos("SELECT status, count(*) n FROM respostas WHERE criada_em>=? GROUP BY status", (d,))}
    lat = b.um("SELECT avg(latencia_ms) m, max(latencia_ms) x, sum(tokens_in) ti, sum(tokens_out) tout, sum(custo) c, sum(cache) h "
               "FROM respostas WHERE criada_em>=?", (d,))
    falhas = {r["tipo"]: r["n"] for r in b.todos("SELECT tipo, count(*) n FROM falhas WHERE criada_em>=? GROUP BY tipo", (d,))}
    conversas = b.um("SELECT count(*) n FROM conversas WHERE atualizada_em>=?", (d,))["n"]
    pend = b.um("SELECT count(*) n FROM encaminhamentos WHERE status IN ('pendente','notificado','assumido')")["n"]
    ult = b.um("SELECT fim, status FROM atualizacoes ORDER BY id DESC LIMIT 1")
    resp = por.get("respondido", 0)
    return {
        "conversas": conversas, "perguntas": total, "respondidas": resp, "esclarecer": por.get("esclarecer", 0),
        "encaminhadas": por.get("encaminhar", 0), "erros": por.get("erro", 0),
        "resolucao_automatica": round(100 * resp / total, 1) if total else 0.0,
        "latencia_media_ms": int(lat["m"] or 0), "latencia_max_ms": int(lat["x"] or 0),
        "tokens_in": int(lat["ti"] or 0), "tokens_out": int(lat["tout"] or 0), "custo": round(lat["c"] or 0, 4),
        "cache": int(lat["h"] or 0), "falhas_operacionais": falhas.get("operacional", 0), "reprovacoes": falhas.get("qualidade", 0),
        "pendentes": pend, "ultima_atualizacao": ult,
    }


def frequentes(b: Banco, dias: int = 7) -> list[tuple[str, int]]:
    c = Counter(r["tema"] or "Outros" for r in b.todos("SELECT tema FROM respostas WHERE criada_em>=?", (_desde(dias),)))
    return c.most_common()


def ausentes(b: Banco, dias: int = 7) -> list[dict]:
    """Perguntas encaminhadas por falta de informação (não por falha), agrupadas por tema."""
    grupos: dict[str, list[str]] = defaultdict(list)
    for r in b.todos("SELECT r.tema, r.motivo, m.texto FROM respostas r JOIN mensagens m ON m.id=r.mensagem_cliente_id "
                     "WHERE r.status='encaminhar' AND r.criada_em>=? AND (r.motivo IS NULL OR r.motivo NOT LIKE 'falha operacional%')", (_desde(dias),)):
        grupos[r["tema"] or "Outros"].append(_anon(r["texto"]))
    return sorted(({"tema": t, "perguntas": len(v), "exemplos": v[:3]} for t, v in grupos.items()), key=lambda x: -x["perguntas"])


def _anon(t: str) -> str:
    t = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[e-mail]", t)
    t = re.sub(r"\+?\d[\d\s().-]{7,}\d", "[telefone]", t)
    return t[:200]


def relatorio_diario(b: Banco) -> str:
    i = indicadores(b, 1)
    linhas = [f"# Auditoria diária — {datetime.now(timezone.utc).date()}", "",
              f"- Conversas: {i['conversas']} · perguntas: {i['perguntas']}",
              f"- Respondidas automaticamente: {i['respondidas']} ({i['resolucao_automatica']}%) · esclarecimentos: {i['esclarecer']}",
              f"- Encaminhadas: {i['encaminhadas']} · pendentes agora: {i['pendentes']}",
              f"- Falhas operacionais: {i['falhas_operacionais']} · reprovações de qualidade: {i['reprovacoes']}",
              f"- Latência média: {i['latencia_media_ms']} ms (máx. {i['latencia_max_ms']} ms) · tokens: {i['tokens_in']}+{i['tokens_out']} · respostas do cache: {i['cache']}",
              f"- Última atualização do site: {i['ultima_atualizacao']}", "", "## Informações ausentes no site (sugestões, o site não é alterado)"]
    for a in ausentes(b, 1):
        linhas.append(f"- {a['tema']}: {a['perguntas']} pergunta(s). Ex.: " + " / ".join(a["exemplos"]))
    linhas += ["", "## Falhas (operacionais, não incluem falta de informação)"]
    for f in b.todos("SELECT componente, count(*) n FROM falhas WHERE tipo='operacional' AND criada_em>=? GROUP BY componente", (_desde(1),)):
        linhas.append(f"- {f['componente']}: {f['n']}")
    return "\n".join(linhas) + "\n"


def melhoria_semanal(b: Banco) -> str:
    """Propostas com problema, exemplos anonimizados, frequência, impacto, solução e critério (§25). Não aplica nada."""
    props = []
    for a in ausentes(b, 7):
        props.append({"problema": f"Informação ausente no site: {a['tema']}", "exemplos": a["exemplos"], "frequencia": a["perguntas"],
                      "impacto": "cliente encaminhado ao humano", "solucao": f"Publicar no site a informação sobre {a['tema'].lower()}.",
                      "criterio": f"Na semana seguinte, perguntas de '{a['tema']}' respondidas automaticamente com fonte."})
    rotulos = Counter(r["rotulo"] for r in b.todos("SELECT rotulo FROM avaliacoes WHERE criada_em>=?", (_desde(7),)))
    for rot, n in rotulos.items():
        if rot == "correta":
            continue
        ex = [_anon(r["texto"]) for r in b.todos(
            "SELECT m.texto FROM avaliacoes a JOIN respostas r ON r.id=a.resposta_id JOIN mensagens m ON m.id=r.mensagem_cliente_id "
            "WHERE a.rotulo=? AND a.criada_em>=? LIMIT 3", (rot, _desde(7)))]
        props.append({"problema": f"Avaliação humana: {rot}", "exemplos": ex, "frequencia": n, "impacto": "qualidade da resposta",
                      "solucao": "Revisar recuperação/prompt em ambiente de teste; mudança entra pela quarentena.",
                      "criterio": "Os exemplos passam no Testar IA e o conjunto congelado não piora."})
    reprov = b.todos("SELECT detalhe FROM falhas WHERE tipo='qualidade' AND criada_em>=? LIMIT 5", (_desde(7),))
    if reprov:
        props.append({"problema": "Respostas reprovadas pelo verificador", "exemplos": [_anon(r["detalhe"]) for r in reprov[:3]],
                      "frequencia": len(reprov), "impacto": "encaminhamento extra", "solucao": "Ver se a fonte é ambígua ou se o prompt induz extrapolação.",
                      "criterio": "Reprovações caem sem aumentar afirmações sem fonte."})
    linhas = [f"# Melhoria semanal — {datetime.now(timezone.utc).date()}", "", "Propostas (nenhuma é aplicada automaticamente em produção):", ""]
    for n, p in enumerate(props, 1):
        linhas += [f"## {n}. {p['problema']}", f"- Frequência: {p['frequencia']}", f"- Impacto: {p['impacto']}",
                   "- Exemplos: " + (" / ".join(p["exemplos"]) or "—"), f"- Solução proposta: {p['solucao']}", f"- Critério de validação: {p['criterio']}", ""]
    if not props:
        linhas.append("Sem propostas nesta semana.")
    return "\n".join(linhas) + "\n"


def conversas_csv(b: Banco, dias: int = 30) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["conversa_id", "canal", "estado", "autor", "texto", "data"])
    for r in b.todos("SELECT c.id, c.canal, c.estado, m.autor, m.texto, m.criada_em FROM mensagens m JOIN conversas c ON c.id=m.conversa_id "
                     "WHERE m.criada_em>=? ORDER BY c.id, m.id", (_desde(dias),)):
        texto = r["texto"]
        if texto[:1] in "=+-@":
            texto = "'" + texto
        w.writerow([r["id"], r["canal"], r["estado"], r["autor"], texto, r["criada_em"]])
    return buf.getvalue()


def json_indicadores(b: Banco) -> str:
    return json.dumps(indicadores(b), ensure_ascii=False)


def aplicar_retencao(b: Banco, dias: int) -> int:
    """Apaga mensagens e conversas encerradas além da retenção (LGPD). Mantém métricas agregadas."""
    limite = _desde(dias)
    velhas = [r["id"] for r in b.todos("SELECT id FROM conversas WHERE atualizada_em<? AND estado IN ('automatico','encerrado','falha')", (limite,))]
    for cid in velhas:
        ids = [r["id"] for r in b.todos("SELECT id FROM mensagens WHERE conversa_id=?", (cid,))]
        for mid in ids:
            b.x("DELETE FROM mensagens_fts WHERE id=?", (mid,))
        b.x("UPDATE respostas SET mensagem_cliente_id=NULL, mensagem_ia_id=NULL WHERE conversa_id=?", (cid,))
        b.x("DELETE FROM mensagens WHERE conversa_id=?", (cid,))
        b.x("UPDATE conversas SET nome=NULL, contato=NULL, cliente_ref='apagado-'||id, token=NULL WHERE id=?", (cid,))
    return len(velhas)
