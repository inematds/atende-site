"""Monta as peças a partir da configuração (usado pela API, pelo CLI e pelos testes)."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from . import config as cfgmod
from .atendimento.ia import Motor, criar as criar_motor
from .atendimento.motor import Atendimento, SemNotificador
from .database import Banco, agora


@dataclass
class Servico:
    cfg: dict
    banco: Banco
    atendimento: Atendimento
    telegram: object | None = None
    whatsapp: object | None = None
    gerador: Motor | None = None
    verificador: Motor | None = None
    extras: dict = field(default_factory=dict)

    # --- configuração alterada pelo painel (com quarentena) ----------------
    def overrides(self, incluir_quarentena: bool = False) -> dict:
        estados = ("ativa", "aprovada", "quarentena") if incluir_quarentena else ("ativa", "aprovada")
        out = {}
        for r in self.banco.todos("SELECT campo, valor, status FROM config_mudancas ORDER BY id"):
            if r["status"] in estados:
                out[r["campo"]] = json.loads(r["valor"])
        return out

    def aplicar_overrides(self) -> None:
        for caminho, valor in self.overrides().items():
            cfgmod.definir(self.cfg, caminho, valor)

    def mudar(self, campo: str, valor) -> str:
        status = "quarentena" if campo in cfgmod.CAMPOS_MOTOR else "ativa"
        if campo == "modo" and valor == "producao" and not self.banco.um("SELECT id FROM aprovacoes WHERE nivel='AL4'"):
            raise PermissionError("produção exige a aprovação AL4 registrada")
        self.banco.x("UPDATE config_mudancas SET status='substituida' WHERE campo=? AND status IN ('ativa','quarentena','aprovada')", (campo,))
        self.banco.inserir("config_mudancas", {"campo": campo, "valor": json.dumps(valor, ensure_ascii=False), "status": status, "criada_em": agora()})
        if status == "ativa":
            cfgmod.definir(self.cfg, campo, valor)
        return status

    def decidir(self, mudanca_id: int, aprovar: bool) -> None:
        r = self.banco.um("SELECT * FROM config_mudancas WHERE id=? AND status='quarentena'", (mudanca_id,))
        if not r:
            raise ValueError("mudança não está em quarentena")
        self.banco.x("UPDATE config_mudancas SET status=?, decidida_em=? WHERE id=?", ("aprovada" if aprovar else "recusada", agora(), mudanca_id))
        if aprovar:
            cfgmod.definir(self.cfg, r["campo"], json.loads(r["valor"]))


def montar(cfg: dict | None = None, banco: Banco | None = None, gerador: Motor | None = None, verificador: Motor | None = None,
           telegram=None, whatsapp=None) -> Servico:
    cfg = cfg or cfgmod.carregar()
    banco = banco or Banco(Path(cfg["_dados"]) / "atende.db")
    s = Servico(cfg=cfg, banco=banco, atendimento=None, telegram=telegram, whatsapp=whatsapp)  # type: ignore[arg-type]
    s.aplicar_overrides()
    if gerador is None:
        gerador = criar_motor(cfg, "gerador")
    if verificador is None and cfg.get("ia", {}).get("verificador_ia", True):
        verificador = criar_motor(cfg, "verificador")
    if telegram is None and cfg.get("telegram", {}).get("enabled"):
        from .telegram import Telegram
        telegram = Telegram(cfg, banco)
    if whatsapp is None and cfg.get("whatsapp", {}).get("enabled"):
        from .whatsapp import criar as criar_wa
        whatsapp = criar_wa(cfg, os.environ.get("WHATSAPP_SEGREDO_WEBHOOK", ""))
    s.gerador, s.verificador, s.telegram, s.whatsapp = gerador, verificador, telegram, whatsapp
    s.atendimento = Atendimento(banco, cfg, gerador, verificador, telegram or SemNotificador())
    return s
