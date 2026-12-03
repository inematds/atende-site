"""Encaminhamento ao grupo privado de vendedores (§16–§17).

Ações: Assumir · Encerrar (botões) e responder dando *reply* na mensagem do atendimento.
Só o grupo configurado e só vendedores autorizados. Mensagens do grupo que não sejam
resposta a um atendimento são ignoradas (nunca vão ao cliente).
"""
from __future__ import annotations

import hmac
import json

import httpx

from ..database import Banco


class Telegram:
    def __init__(self, cfg: dict, banco: Banco, cliente: httpx.Client | None = None, api: str | None = None):
        t = cfg.get("telegram", {})
        self.token = t.get("token") or ""
        self.grupo = int(t.get("grupo_id") or 0)
        self.alertas = int(t.get("alertas_chat_id") or 0) if str(t.get("alertas_chat_id") or "").lstrip("-").isdigit() else 0
        self.segredo = t.get("segredo_webhook") or ""
        self.b = banco
        self.cliente = cliente or httpx.Client(timeout=15)
        self.api = api or f"https://api.telegram.org/bot{self.token}"

    def chamar(self, metodo: str, dados: dict) -> dict:
        r = self.cliente.post(f"{self.api}/{metodo}", json=dados)
        corpo = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code >= 300 or not corpo.get("ok"):
            raise RuntimeError(f"Telegram {metodo}: HTTP {r.status_code} {corpo.get('description', '')}")
        return corpo["result"]

    # --- Notificador ------------------------------------------------------
    def encaminhar(self, enc: dict, conversa: dict, contexto: list[dict]) -> int:
        if not self.token or not self.grupo:
            raise RuntimeError("Telegram não configurado")
        origem = {"site": "Site", "whatsapp": "WhatsApp", "teste": "Teste"}.get(conversa["canal"], conversa["canal"])
        quem = conversa.get("nome") or "Cliente"
        contato = conversa.get("contato") or ""
        if conversa["canal"] == "whatsapp":
            contato = "WhatsApp …" + conversa["cliente_ref"][-4:]
        hist = "\n".join(f"• {m['autor']}: {m['texto'][:160]}" for m in contexto[-4:])
        texto = (f"🔔 Atendimento #{enc['id']} · {enc['criado_em'][11:16]} UTC · {origem}\n"
                 f"Cliente: {quem}{(' · ' + contato) if contato else ''}\n\n"
                 f"Pergunta: {enc['pergunta']}\nMotivo: {enc['motivo']}\n\nContexto:\n{hist}\n\n"
                 f"Status: aguardando vendedor. Para responder, dê *reply* nesta mensagem.")
        res = self.chamar("sendMessage", {"chat_id": self.grupo, "text": texto[:4000], "reply_markup": json.dumps({"inline_keyboard": [[
            {"text": "✋ Assumir", "callback_data": f"assumir:{enc['id']}"},
            {"text": "✅ Encerrar", "callback_data": f"encerrar:{enc['id']}"}]]})})
        return res["message_id"]

    def avisar(self, enc: dict, texto: str) -> None:
        dados = {"chat_id": self.grupo, "text": f"#{enc['id']} · {texto}"[:4000]}
        if enc.get("telegram_msg_id"):
            dados["reply_to_message_id"] = enc["telegram_msg_id"]
        self.chamar("sendMessage", dados)

    def alertar(self, texto: str) -> None:
        """Alertas operacionais vão a outro chat, nunca ao grupo comercial (§23)."""
        if self.alertas and self.token:
            self.chamar("sendMessage", {"chat_id": self.alertas, "text": f"⚠️ atende-site: {texto}"[:4000]})

    # --- Webhook -----------------------------------------------------------
    def autenticar(self, headers: dict) -> bool:
        dado = headers.get("x-telegram-bot-api-secret-token", "")
        return bool(self.segredo) and hmac.compare_digest(dado, self.segredo)

    def processar(self, update: dict, atendimento) -> str:
        if "callback_query" in update:
            q = update["callback_query"]
            msg = q.get("message") or {}
            if (msg.get("chat") or {}).get("id") != self.grupo:
                return "ignorado: outro chat"
            acao, _, enc_id = (q.get("data") or "").partition(":")
            if not enc_id.isdigit():
                return "ignorado"
            vend = q["from"]["id"]
            if acao == "assumir":
                ok, txt = atendimento.assumir(int(enc_id), vend)
            elif acao == "encerrar":
                ok, txt = atendimento.encerrar(int(enc_id), vend)
            else:
                return "ignorado"
            try:
                self.chamar("answerCallbackQuery", {"callback_query_id": q["id"], "text": txt})
                if ok:
                    nome = q["from"].get("first_name", "vendedor")
                    self.chamar("sendMessage", {"chat_id": self.grupo, "reply_to_message_id": msg.get("message_id"),
                                                "text": f"#{enc_id} {txt} por {nome}"})
            except Exception as e:
                self.b.falha("operacional", "telegram", f"resposta ao botão: {e}")
            return txt
        msg = update.get("message") or {}
        if (msg.get("chat") or {}).get("id") != self.grupo:
            return "ignorado: outro chat"
        alvo = (msg.get("reply_to_message") or {}).get("message_id")
        texto = msg.get("text") or ""
        if not alvo or not texto:
            return "ignorado: mensagem interna"
        enc = self.b.um("SELECT id FROM encaminhamentos WHERE telegram_msg_id=?", (alvo,))
        if not enc:
            return "ignorado: não é resposta a um atendimento"
        ok, txt = atendimento.responder_humano(enc["id"], msg["from"]["id"], texto)
        if not ok:
            try:
                self.chamar("sendMessage", {"chat_id": self.grupo, "reply_to_message_id": msg["message_id"], "text": f"Não enviado: {txt}"})
            except Exception:
                pass
        return txt
