"""Camada de WhatsApp independente do provedor (adendo §1, original §15).

- evolution: desenvolvimento/homologação (integração NÃO oficial via Baileys: use número separado do comercial).
- meta: WhatsApp Cloud API oficial (produção depois do AL4).
O motor de atendimento não conhece o provedor: recebe `Entrada` e enfileira texto.
"""
from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass

import httpx


@dataclass
class Entrada:
    numero: str
    texto: str
    externo_id: str
    nome: str | None = None
    midia: bool = False


@dataclass
class Status:
    externo_id: str
    status: str


class Provedor:
    nome = "base"

    def autenticar(self, headers: dict, corpo: bytes, query: dict) -> bool:  # pragma: no cover
        raise NotImplementedError

    def entradas(self, dados: dict) -> list[Entrada]:  # pragma: no cover
        raise NotImplementedError

    def status(self, dados: dict) -> list[Status]:
        return []

    def enviar(self, numero: str, texto: str) -> None:  # pragma: no cover
        raise NotImplementedError


class Evolution(Provedor):
    nome = "evolution"

    def __init__(self, cfg: dict, segredo_webhook: str, cliente: httpx.Client | None = None):
        e = cfg["whatsapp"]["evolution"]
        self.base = (e.get("base_url") or "").rstrip("/")
        self.key = e.get("api_key") or ""
        self.instancia = e.get("instance") or "atendimento"
        self.segredo = segredo_webhook
        self.cliente = cliente or httpx.Client(timeout=20)

    def autenticar(self, headers, corpo, query):
        dado = query.get("segredo") or headers.get("x-webhook-secret") or ""
        return bool(self.segredo) and hmac.compare_digest(dado, self.segredo)

    def entradas(self, dados):
        if dados.get("event") not in ("messages.upsert", "MESSAGES_UPSERT"):
            return []
        itens = dados.get("data")
        itens = itens if isinstance(itens, list) else [itens]
        out = []
        for d in itens:
            if not isinstance(d, dict):
                continue
            k = d.get("key", {})
            jid = k.get("remoteJid", "")
            if k.get("fromMe") or not jid.endswith("@s.whatsapp.net"):
                continue  # ignora grupos, status e mensagens enviadas por nós
            m = d.get("message") or {}
            texto = m.get("conversation") or (m.get("extendedTextMessage") or {}).get("text") or ""
            midia = not texto and any(x in m for x in ("imageMessage", "audioMessage", "videoMessage", "documentMessage", "stickerMessage"))
            out.append(Entrada(jid.split("@")[0], texto, k.get("id", ""), d.get("pushName"), midia))
        return out

    def enviar(self, numero, texto):
        if not self.base:
            raise RuntimeError("Evolution sem base_url")
        r = self.cliente.post(f"{self.base}/message/sendText/{self.instancia}", headers={"apikey": self.key},
                              json={"number": numero, "text": texto})
        if r.status_code >= 300:
            raise RuntimeError(f"Evolution HTTP {r.status_code}")


class Meta(Provedor):
    nome = "meta"
    API = "https://graph.facebook.com/v21.0"

    def __init__(self, cfg: dict, cliente: httpx.Client | None = None, api: str | None = None):
        m = cfg["whatsapp"]["meta"]
        self.phone_id = m.get("phone_number_id") or ""
        self.token = m.get("access_token") or ""
        self.app_secret = m.get("app_secret") or ""
        self.verify_token = m.get("verify_token") or ""
        self.cliente = cliente or httpx.Client(timeout=20)
        self.api = api or self.API

    def autenticar(self, headers, corpo, query):
        assinatura = headers.get("x-hub-signature-256", "")
        if not self.app_secret or not assinatura.startswith("sha256="):
            return False
        esperado = hmac.new(self.app_secret.encode(), corpo, hashlib.sha256).hexdigest()
        return hmac.compare_digest(assinatura[7:], esperado)

    def verificar_assinatura_webhook(self, query: dict) -> str | None:
        if query.get("hub.mode") == "subscribe" and self.verify_token and hmac.compare_digest(query.get("hub.verify_token", ""), self.verify_token):
            return query.get("hub.challenge")
        return None

    def _valores(self, dados):
        for e in dados.get("entry", []):
            for ch in e.get("changes", []):
                yield ch.get("value", {})

    def entradas(self, dados):
        out = []
        for v in self._valores(dados):
            nomes = {c.get("wa_id"): (c.get("profile") or {}).get("name") for c in v.get("contacts", [])}
            for m in v.get("messages", []):
                texto = (m.get("text") or {}).get("body", "") if m.get("type") == "text" else ""
                out.append(Entrada(m.get("from", ""), texto, m.get("id", ""), nomes.get(m.get("from")), m.get("type") != "text"))
        return out

    def status(self, dados):
        return [Status(s.get("id", ""), s.get("status", "")) for v in self._valores(dados) for s in v.get("statuses", [])]

    def enviar(self, numero, texto):
        r = self.cliente.post(f"{self.api}/{self.phone_id}/messages", headers={"Authorization": f"Bearer {self.token}"},
                              json={"messaging_product": "whatsapp", "to": numero, "type": "text",
                                    "text": {"body": texto, "preview_url": True}})
        if r.status_code >= 300:
            raise RuntimeError(f"Meta HTTP {r.status_code}")


def criar(cfg: dict, segredo_webhook: str = "", cliente: httpx.Client | None = None) -> Provedor:
    p = cfg["whatsapp"].get("provider", "evolution")
    if p == "evolution":
        return Evolution(cfg, segredo_webhook, cliente)
    if p == "meta":
        return Meta(cfg, cliente)
    raise ValueError(f"provedor de WhatsApp desconhecido: {p}")
