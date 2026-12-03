"""Fila de saída persistente (§22): idempotente, retentativas com espera progressiva, nada de loop infinito.

No modo `teste` nada sai de verdade: tudo fica `simulado` (real=0).
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Callable

from ..database import Banco, agora

MAX_TENTATIVAS = 5
ESPERAS_S = [10, 60, 300, 900, 3600]


def enfileirar(b: Banco, destino: str, alvo: str, payload: dict, chave: str | None = None, ref: str | None = None) -> int | None:
    if chave and b.um("SELECT id FROM saida WHERE chave=?", (chave,)):
        return None
    return b.inserir("saida", {"destino": destino, "alvo": alvo, "payload": json.dumps(payload, ensure_ascii=False),
                               "chave": chave, "status": "pendente", "criada_em": agora(), "proxima_em": agora(), "ref": ref})


def processar(b: Banco, modo: str, enviadores: dict[str, Callable[[str, dict], None]], limite: int = 50,
              ao_falhar: Callable[[dict], None] | None = None) -> dict:
    """Envia o que está pendente. `enviadores[destino](alvo, payload)` levanta exceção em falha."""
    feitos = {"enviado": 0, "simulado": 0, "falha": 0, "adiado": 0}
    for item in b.todos("SELECT * FROM saida WHERE status='pendente' AND (proxima_em IS NULL OR proxima_em<=?) ORDER BY id LIMIT ?", (agora(), limite)):
        payload = json.loads(item["payload"])
        envia = enviadores.get(item["destino"])
        if modo == "teste" or envia is None:
            b.x("UPDATE saida SET status='simulado', real=0 WHERE id=?", (item["id"],))
            feitos["simulado"] += 1
            _marcar_entrega(b, item, True)
            continue
        try:
            envia(item["alvo"], payload)
            b.x("UPDATE saida SET status='enviado', real=1, tentativas=tentativas+1, erro=NULL WHERE id=?", (item["id"],))
            feitos["enviado"] += 1
            _marcar_entrega(b, item, True)
        except Exception as e:
            n = item["tentativas"] + 1
            if n >= MAX_TENTATIVAS:
                b.x("UPDATE saida SET status='falha', tentativas=?, erro=? WHERE id=?", (n, str(e)[:300], item["id"]))
                b.falha("operacional", f"envio:{item['destino']}", f"{item['alvo']}: {e}")
                _marcar_entrega(b, item, False)
                if ao_falhar:
                    ao_falhar(item)
                feitos["falha"] += 1
            else:
                prox = (datetime.now(timezone.utc) + timedelta(seconds=ESPERAS_S[n - 1])).isoformat(timespec="seconds")
                b.x("UPDATE saida SET tentativas=?, erro=?, proxima_em=? WHERE id=?", (n, str(e)[:300], prox, item["id"]))
                feitos["adiado"] += 1
    return feitos


def _marcar_entrega(b: Banco, item: dict, ok: bool) -> None:
    ref = item.get("ref") or ""
    if ref.startswith("msg:"):
        b.x("UPDATE mensagens SET entregue=? WHERE id=?", (1 if ok else 0, int(ref[4:])))
        b.evento("entrega", {"mensagem_id": int(ref[4:]), "ok": ok})
