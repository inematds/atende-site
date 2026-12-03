"""Motor único de atendimento (§3, §10–§19): mesma lógica para widget e WhatsApp.

cliente → canal → pesquisa → geração (JSON) → verificação → resposta fundamentada
ou encaminhamento ao Telegram → resposta humana → canal de origem.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from .. import filas
from ..conhecimento.base import ultima_atualizacao_ok
from ..database import Banco, agora
from ..pesquisa import buscar, entidade_citada, sem_acento
from ..verificador import deterministico, norm, por_ia
from .ia import FalhaIA, Motor, extrair_json, validar_schema

PROMPTS = Path(__file__).resolve().parent.parent.parent / "prompts"
HUMANOS = {"assumido", "atendimento_humano", "resposta_pendente"}
SENSIVEL = re.compile(r"preco|valor|custa|quanto|desconto|promoc|parcel|pagamento|prazo|vaga|data|inicio|turma", re.I)
SAUDACAO = re.compile(r"^(oi|ola|bom dia|boa tarde|boa noite|obrigad[oa]|valeu|tchau|ok|certo|blz|beleza)[!. ]*$", re.I)


class Notificador(Protocol):
    def encaminhar(self, enc: dict, conversa: dict, contexto: list[dict]) -> int: ...
    def avisar(self, enc: dict, texto: str) -> None: ...


class SemNotificador:
    """Telegram desligado: a fila fica persistida e nada é afirmado ao cliente."""

    def encaminhar(self, enc, conversa, contexto):
        raise RuntimeError("Telegram não configurado")

    def avisar(self, enc, texto):
        raise RuntimeError("Telegram não configurado")


class Atendimento:
    def __init__(self, banco: Banco, cfg: dict, gerador: Motor, verificador: Motor | None = None,
                 notificador: Notificador | None = None):
        self.b = banco
        self.cfg = cfg
        self.gerador = gerador
        self.verificador = verificador
        self.notif = notificador or SemNotificador()
        self.p_gerador = (PROMPTS / "gerador.md").read_text()
        self.p_verificador = (PROMPTS / "verificador.md").read_text()

    # --- conversas --------------------------------------------------------
    def conversa(self, canal: str, cliente_ref: str, nome: str | None = None) -> dict:
        c = self.b.um("SELECT * FROM conversas WHERE canal=? AND cliente_ref=?", (canal, cliente_ref))
        if c:
            return c
        token = secrets.token_urlsafe(24) if canal in ("site", "teste") else None
        cid = self.b.inserir("conversas", {"canal": canal, "cliente_ref": cliente_ref, "token": token, "nome": nome,
                                           "estado": "automatico", "criada_em": agora(), "atualizada_em": agora()})
        return self.b.um("SELECT * FROM conversas WHERE id=?", (cid,))

    def _estado(self, cid: int, estado: str) -> None:
        self.b.x("UPDATE conversas SET estado=?, atualizada_em=? WHERE id=?", (estado, agora(), cid))
        self.b.evento("estado", {"conversa_id": cid, "estado": estado})

    def _msg(self, cid: int, autor: str, texto: str, externo_id: str | None = None) -> int:
        mid = self.b.inserir("mensagens", {"conversa_id": cid, "autor": autor, "texto": texto, "externo_id": externo_id, "criada_em": agora()})
        self.b.x("INSERT INTO mensagens_fts (id, texto) VALUES (?,?)", (mid, texto))
        self.b.x("UPDATE conversas SET atualizada_em=? WHERE id=?", (agora(), cid))
        self.b.evento("mensagem", {"conversa_id": cid, "mensagem_id": mid, "autor": autor})
        return mid

    def _entregar(self, c: dict, texto: str, mid: int) -> None:
        """Site: a mensagem fica no banco e o widget busca (SSE/poll). WhatsApp: fila de saída."""
        if c["canal"] == "whatsapp":
            filas.enfileirar(self.b, "whatsapp", c["cliente_ref"], {"texto": texto}, chave=f"msg:{mid}", ref=f"msg:{mid}")
        else:
            self.b.x("UPDATE mensagens SET entregue=1 WHERE id=?", (mid,))

    def historico(self, cid: int, n: int = 6) -> list[dict]:
        rows = self.b.todos("SELECT autor, texto FROM mensagens WHERE conversa_id=? ORDER BY id DESC LIMIT ?", (cid, n))
        return list(reversed(rows))

    # --- entrada do cliente ------------------------------------------------
    def receber(self, canal: str, cliente_ref: str, texto: str, externo_id: str | None = None,
                nome: str | None = None, midia: bool = False) -> dict:
        c = self.conversa(canal, cliente_ref, nome)
        if externo_id and self.b.um("SELECT id FROM mensagens WHERE conversa_id=? AND externo_id=?", (c["id"], externo_id)):
            return {"duplicada": True, "conversa_id": c["id"]}
        texto = (texto or "").strip()[:4000]
        mid = self._msg(c["id"], "cliente", texto or "[mídia]", externo_id)
        if midia or not texto:
            return self._responder(c, self.cfg["atendimento"]["mensagem_midia"], "respondido", [], "mídia não suportada", mid)
        if c["estado"] in HUMANOS:
            enc = self._enc_aberto(c["id"])
            if enc and enc["vendedor_id"]:
                try:
                    self.notif.avisar(enc, f"Cliente: {texto}")
                except Exception as e:
                    self.b.falha("operacional", "telegram", f"avisar vendedor: {e}")
            return {"conversa_id": c["id"], "status": "humano", "resposta": None}
        if c["estado"] in ("encerrado", "falha"):
            self._estado(c["id"], "automatico")
        return self._atender(c, texto, mid)

    def _enc_aberto(self, cid: int) -> dict | None:
        return self.b.um("SELECT * FROM encaminhamentos WHERE conversa_id=? AND status IN ('pendente','notificado','assumido','respondido') ORDER BY id DESC LIMIT 1", (cid,))

    def _base_vencida(self) -> bool:
        ult = ultima_atualizacao_ok(self.b)
        if not ult:
            return True
        horas = (datetime.now(timezone.utc) - datetime.fromisoformat(ult)).total_seconds() / 3600
        return horas > float(self.cfg["atendimento"].get("base_vencida_horas", 6))

    def _prompt(self, pergunta: str, recuperados: list[dict], hist: list[dict]) -> str:
        fontes = "\n\n".join(f"[bloco_id={r['id']}] [url={r['url']}]\n{r['texto']}" for r in recuperados) or "(nenhuma fonte encontrada)"
        ctx = ""
        if hist:
            linhas = "\n".join(f"{h['autor']}: {h['texto'][:300]}" for h in hist)
            ctx = ("HISTÓRICO DA CONVERSA (só para entender a que item o cliente se refere; NÃO é fonte de informação comercial):\n"
                   f"<<<\n{linhas}\n>>>\n")
        a = self.cfg["atendimento"]
        return self.p_gerador.format(empresa=self.cfg["empresa"]["nome"], estilo=a.get("estilo", ""), contexto_conversa=ctx,
                                     fontes=fontes, pergunta=pergunta.replace(">>>", "> > >"))

    def _gerar(self, pergunta: str, recuperados: list[dict], hist: list[dict], uso: dict) -> dict:
        tentativas = int(self.cfg["ia"].get("retentativas", 1)) + 1
        ultimo_erro = ""
        for n in range(1, tentativas + 1):
            uso["tentativas"] = n
            try:
                s = self.gerador.chamar(self._prompt(pergunta, recuperados, hist))
            except FalhaIA as e:
                self.b.falha("operacional", "modelo", str(e))
                ultimo_erro = str(e)
                continue
            uso["latencia_ms"] += s.latencia_ms
            uso["tokens_in"] += s.tokens_in
            uso["tokens_out"] += s.tokens_out
            uso["modelo"] = s.modelo
            try:
                d = extrair_json(s.texto)
            except FalhaIA as e:
                self.b.falha("operacional", "modelo", f"JSON: {e}")
                ultimo_erro = str(e)
                continue
            erros = validar_schema(d)
            if erros:
                self.b.falha("operacional", "modelo", "schema: " + ", ".join(erros))
                ultimo_erro = "schema: " + ", ".join(erros)
                continue
            v = deterministico(self.b, d, recuperados)
            if v.aprovado and d["status"] == "respondido" and d.get("fontes") and self.verificador and self.cfg["ia"].get("verificador_ia", True) \
                    and self.cfg["atendimento"].get("verificar_antes", True):
                v = por_ia(self.verificador, self.p_verificador, pergunta, d["resposta"], recuperados)
            uso["verificacao"] = "aprovado" if v.aprovado else f"reprovado:{v.motivo}"
            if v.aprovado:
                return d
            self.b.falha("qualidade", "verificador", f"{v.motivo} | pergunta: {pergunta[:200]}")
            ultimo_erro = f"reprovado na verificação: {v.motivo}"
        if "reprovado" in ultimo_erro:
            return {"status": "encaminhar", "resposta": None, "fontes": [], "motivo": ultimo_erro}
        return {"status": "erro", "resposta": None, "fontes": [], "motivo": ultimo_erro or "falha do modelo"}

    def _atender(self, c: dict, texto: str, mid: int) -> dict:
        uso = {"latencia_ms": 0, "tokens_in": 0, "tokens_out": 0, "modelo": self.gerador.nome, "verificacao": "n/a", "tentativas": 0}
        ent = entidade_citada(self.b, texto)
        if ent and ent != c.get("produto_contexto"):
            self.b.x("UPDATE conversas SET produto_contexto=? WHERE id=?", (ent, c["id"]))
        contexto = None if ent else c.get("produto_contexto")
        recuperados = buscar(self.b, self.cfg, texto, contexto)
        ids = [r["id"] for r in recuperados]
        sensivel = bool(SENSIVEL.search(sem_acento(texto.lower())))
        if sensivel and self._base_vencida() and not SAUDACAO.match(norm(texto)):
            d = {"status": "encaminhar", "resposta": None, "fontes": [], "motivo": "Base desatualizada para informação sensível a mudanças"}
            return self._concluir(c, texto, mid, d, ids, uso)
        chave = None
        if contexto is None and not self.historico(c["id"], 3)[:-1]:
            chave = hashlib.sha256((norm(texto) + "|" + ",".join(ids)).encode()).hexdigest()
            hit = self.b.um("SELECT * FROM cache_respostas WHERE chave=?", (chave,))
            if hit:
                usados = json.loads(hit["blocos"])
                ativos = self.b.um(f"SELECT count(*) n FROM blocos WHERE ativo=1 AND id IN ({','.join('?' * len(usados))})", tuple(usados)) if usados else {"n": 0}
                if ativos["n"] == len(usados):
                    uso["cache"] = 1
                    return self._concluir(c, texto, mid, json.loads(hit["resposta"]), ids, uso)
        hist = self.historico(c["id"], 7)[:-1]
        d = self._gerar(texto, recuperados, hist, uso)
        if chave and d["status"] == "respondido" and d.get("fontes"):
            self.b.x("INSERT OR REPLACE INTO cache_respostas VALUES (?,?,?,?)",
                     (chave, json.dumps(d, ensure_ascii=False), json.dumps([f["bloco_id"] for f in d["fontes"]]), agora()))
        return self._concluir(c, texto, mid, d, ids, uso)

    def _concluir(self, c: dict, pergunta: str, mid: int, d: dict, ids: list[str], uso: dict) -> dict:
        a = self.cfg["atendimento"]
        status = d["status"]
        if status == "erro":
            # falha operacional: não inventa; leva a dúvida para um humano
            status_final, motivo = "encaminhar", f"falha operacional: {d.get('motivo')}"
        else:
            status_final, motivo = status, d.get("motivo")
        rid = self.b.inserir("respostas", {
            "conversa_id": c["id"], "mensagem_cliente_id": mid, "status": status, "motivo": motivo, "tema": _tema(pergunta),
            "blocos": json.dumps(ids), "modelo": uso.get("modelo"), "verificacao": uso.get("verificacao"),
            "tentativas": uso.get("tentativas", 0), "latencia_ms": uso.get("latencia_ms", 0), "tokens_in": uso.get("tokens_in", 0),
            "tokens_out": uso.get("tokens_out", 0), "cache": uso.get("cache", 0), "criada_em": agora()})
        if status_final == "respondido":
            texto = d["resposta"]
            for f in d.get("fontes", []):
                self.b.inserir("fontes", {"resposta_id": rid, "bloco_id": f["bloco_id"], "url": f["url"], "evidencia": f["evidencia"]})
            return self._responder(c, texto, "respondido", d.get("fontes", []), motivo, None, rid)
        if status_final == "esclarecer":
            return self._responder(c, d["resposta"], "esclarecer", [], motivo, None, rid)
        if not a.get("encaminhar_sem_resposta", True):
            return self._responder(c, "Não encontrei essa informação em nosso site.", "encaminhar", [], motivo, None, rid)
        return self._encaminhar(c, pergunta, motivo or "Informação não encontrada nas fontes", rid)

    def _responder(self, c, texto, status, fontes, motivo, mid_cliente=None, rid=None) -> dict:
        mid = self._msg(c["id"], "ia", texto)
        if rid:
            self.b.x("UPDATE respostas SET mensagem_ia_id=? WHERE id=?", (mid, rid))
        self._entregar(c, texto + _rodape_fontes(c, fontes, self.cfg), mid)
        return {"conversa_id": c["id"], "status": status, "resposta": texto, "fontes": fontes, "motivo": motivo, "resposta_id": rid, "mensagem_id": mid}

    # --- encaminhamento e atendimento humano ----------------------------------
    def _encaminhar(self, c: dict, pergunta: str, motivo: str, rid: int | None) -> dict:
        a = self.cfg["atendimento"]
        enc_id = self.b.inserir("encaminhamentos", {"conversa_id": c["id"], "resposta_id": rid, "pergunta": pergunta, "motivo": motivo,
                                                    "status": "pendente", "criado_em": agora(), "atualizado_em": agora()})
        self._estado(c["id"], "aguardando_vendedor")
        enc = self.b.um("SELECT * FROM encaminhamentos WHERE id=?", (enc_id,))
        notificado = self.notificar(enc)
        texto = a["mensagem_encaminhamento"] if notificado else a["mensagem_fila"]
        out = self._responder(c, texto, "encaminhar", [], motivo, None, rid)
        out["encaminhamento_id"] = enc_id
        out["notificado"] = notificado
        return out

    def notificar(self, enc: dict) -> bool:
        c = self.b.um("SELECT * FROM conversas WHERE id=?", (enc["conversa_id"],))
        try:
            msg_id = self.notif.encaminhar(enc, c, self.historico(c["id"], 6))
        except Exception as e:
            self.b.falha("operacional", "telegram", f"encaminhamento {enc['id']}: {e}")
            return False
        self.b.x("UPDATE encaminhamentos SET status='notificado', telegram_msg_id=?, atualizado_em=? WHERE id=?", (msg_id, agora(), enc["id"]))
        self.b.evento("encaminhamento", {"id": enc["id"], "status": "notificado"})
        return True

    def reenviar_pendentes(self) -> int:
        """Encaminhamentos que não chegaram ao Telegram (fila persistida, §18)."""
        if isinstance(self.notif, SemNotificador):
            return 0          # Telegram desligado: a falha já foi registrada uma vez; não repetir a cada minuto
        n = 0
        for enc in self.b.todos("SELECT * FROM encaminhamentos WHERE status='pendente'"):
            if self.notificar(enc):
                n += 1
                c = self.b.um("SELECT * FROM conversas WHERE id=?", (enc["conversa_id"],))
                t = "Sua dúvida já foi enviada à nossa equipe de atendimento."
                self._entregar(c, t, self._msg(c["id"], "sistema", t))
        return n

    def vendedor_autorizado(self, telegram_id: int) -> bool:
        ids = {int(x) for x in self.cfg.get("telegram", {}).get("vendedores", []) or []}
        if telegram_id in ids:
            return True
        return bool(self.b.um("SELECT 1 FROM vendedores WHERE telegram_id=? AND ativo=1", (telegram_id,)))

    def assumir(self, enc_id: int, vendedor_id: int) -> tuple[bool, str]:
        if not self.vendedor_autorizado(vendedor_id):
            return False, "vendedor não autorizado"
        with self.b.transacao():
            cur = self.b.x("UPDATE encaminhamentos SET status='assumido', vendedor_id=?, atualizado_em=? "
                           "WHERE id=? AND vendedor_id IS NULL AND status IN ('pendente','notificado')", (vendedor_id, agora(), enc_id))
            if cur.rowcount != 1:
                enc = self.b.um("SELECT vendedor_id, status FROM encaminhamentos WHERE id=?", (enc_id,))
                return False, "já assumido por outro vendedor" if enc and enc["vendedor_id"] else "atendimento não está aberto"
            enc = self.b.um("SELECT * FROM encaminhamentos WHERE id=?", (enc_id,))
            self.b.x("UPDATE conversas SET estado='assumido', atualizada_em=? WHERE id=?", (agora(), enc["conversa_id"]))
        self.b.evento("estado", {"conversa_id": enc["conversa_id"], "estado": "assumido"})
        return True, "assumido"

    def responder_humano(self, enc_id: int, vendedor_id: int, texto: str) -> tuple[bool, str]:
        enc = self.b.um("SELECT * FROM encaminhamentos WHERE id=?", (enc_id,))
        if not enc:
            return False, "atendimento inexistente"
        if not self.vendedor_autorizado(vendedor_id):
            return False, "vendedor não autorizado"
        if enc["vendedor_id"] is None:
            ok, msg = self.assumir(enc_id, vendedor_id)
            if not ok:
                return False, msg
            enc = self.b.um("SELECT * FROM encaminhamentos WHERE id=?", (enc_id,))
        if enc["vendedor_id"] != vendedor_id:
            return False, "atendimento é de outro vendedor"
        if enc["status"] == "encerrado":
            return False, "atendimento encerrado"
        c = self.b.um("SELECT * FROM conversas WHERE id=?", (enc["conversa_id"],))
        mid = self._msg(c["id"], "vendedor", texto.strip()[:4000])
        self._entregar(c, texto.strip(), mid)
        self.b.x("UPDATE encaminhamentos SET status='respondido', atualizado_em=? WHERE id=?", (agora(), enc_id))
        self._estado(c["id"], "atendimento_humano")
        return True, "enviado"

    def falha_entrega(self, item: dict) -> None:
        """Chamado pela fila quando uma mensagem desiste (§17: informar falhas de entrega)."""
        ref = item.get("ref") or ""
        if not ref.startswith("msg:"):
            return
        m = self.b.um("SELECT * FROM mensagens WHERE id=?", (int(ref[4:]),))
        if not m or m["autor"] != "vendedor":
            return
        self._estado(m["conversa_id"], "resposta_pendente")
        enc = self._enc_aberto(m["conversa_id"])
        if enc:
            try:
                self.notif.avisar(enc, "⚠️ Não consegui entregar sua resposta ao cliente. Ela ficou pendente.")
            except Exception as e:
                self.b.falha("operacional", "telegram", f"aviso de falha de entrega: {e}")

    def encerrar(self, enc_id: int, vendedor_id: int) -> tuple[bool, str]:
        enc = self.b.um("SELECT * FROM encaminhamentos WHERE id=?", (enc_id,))
        if not enc:
            return False, "atendimento inexistente"
        if not self.vendedor_autorizado(vendedor_id) or (enc["vendedor_id"] and enc["vendedor_id"] != vendedor_id):
            return False, "sem permissão para encerrar"
        self.b.x("UPDATE encaminhamentos SET status='encerrado', atualizado_em=? WHERE id=?", (agora(), enc_id))
        c = self.b.um("SELECT * FROM conversas WHERE id=?", (enc["conversa_id"],))
        t = "Atendimento humano encerrado. Se tiver outra dúvida, é só perguntar."
        self._entregar(c, t, self._msg(c["id"], "sistema", t))
        self._estado(c["id"], "automatico")
        return True, "encerrado"

    # --- widget ----------------------------------------------------------------
    def mensagens_desde(self, cid: int, depois_de: int = 0) -> list[dict]:
        return self.b.todos("SELECT id, autor, texto, criada_em FROM mensagens WHERE conversa_id=? AND id>? ORDER BY id", (cid, depois_de))


def _tema(pergunta: str) -> str:
    from ..auditoria import classificar_tema
    return classificar_tema(pergunta)


def _rodape_fontes(c: dict, fontes: list[dict], cfg: dict) -> str:
    if c["canal"] != "whatsapp" or not fontes or not cfg["atendimento"].get("mostrar_fontes", True):
        return ""
    urls = list(dict.fromkeys(f["url"] for f in fontes))
    return "\n\nFonte: " + " ".join(urls[:2])
