"""Comandos administrativos: ./atende <comando>."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from . import auditoria, config as cfgmod, filas
from .conhecimento.base import atualizar
from .database import Banco


def main(argv=None):
    ap = argparse.ArgumentParser(prog="atende", description="atende-site: atendimento fundamentado no site")
    ap.add_argument("--config", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sv = sub.add_parser("serve", help="sobe a API, o widget e o painel")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--porta", type=int, default=8080)
    sub.add_parser("migrar", help="aplica migrações do banco")
    sub.add_parser("coletar", help="atualiza a base a partir do site agora")
    pg = sub.add_parser("perguntar", help="pergunta pelo terminal (canal teste, nada é enviado)")
    pg.add_argument("texto")
    pg.add_argument("--sessao", default="terminal")
    sub.add_parser("paginas", help="lista páginas e status")
    sub.add_parser("fila", help="estado da fila de saída e encaminhamentos")
    sub.add_parser("auditoria", help="relatório diário")
    sub.add_parser("semanal", help="propostas de melhoria da semana")
    sub.add_parser("retencao", help="apaga conversas além de retencao.conversas_dias (LGPD)")
    bk = sub.add_parser("backup", help="cópia consistente do banco")
    bk.add_argument("destino", nargs="?")
    rs = sub.add_parser("restaurar", help="restaura um backup (pare o serviço antes)")
    rs.add_argument("origem")
    vd = sub.add_parser("vendedor", help="autoriza/desautoriza vendedor do Telegram")
    vd.add_argument("acao", choices=["add", "rm", "listar"])
    vd.add_argument("telegram_id", nargs="?", type=int)
    vd.add_argument("--nome", default="")
    a = ap.parse_args(argv)

    cfg = cfgmod.carregar(a.config)
    db_path = Path(cfg["_dados"]) / "atende.db"

    if a.cmd == "serve":
        import uvicorn
        from .api import criar_app
        print(f"PORTA={a.porta}", flush=True)
        uvicorn.run(criar_app(), host=a.host, port=a.porta, log_level="info", proxy_headers=True)
        return
    if a.cmd == "restaurar":
        Banco.restaurar(a.origem, db_path)
        print("restaurado:", db_path)
        return
    b = Banco(db_path)
    if a.cmd == "migrar":
        print("migrações em dia")
    elif a.cmd == "coletar":
        print(json.dumps(atualizar(b, cfg, None, "manual"), ensure_ascii=False))
    elif a.cmd == "perguntar":
        from .atendimento.motor import Atendimento, SemNotificador
        from .atendimento.ia import criar
        verif = criar(cfg, "verificador") if cfg["ia"].get("verificador_ia", True) else None
        at = Atendimento(b, cfg, criar(cfg, "gerador"), verif, SemNotificador())
        r = at.receber("teste", a.sessao, a.texto)
        print(json.dumps({k: r.get(k) for k in ("status", "resposta", "fontes", "motivo")}, ensure_ascii=False, indent=2))
    elif a.cmd == "paginas":
        for p in b.todos("SELECT status, versao, url, motivo FROM paginas ORDER BY status, url"):
            print(f"{p['status']:<10} v{p['versao']:<3} {p['url']}  {p['motivo'] or ''}")
    elif a.cmd == "fila":
        print(json.dumps({"saida": b.todos("SELECT status, count(*) n FROM saida GROUP BY status"),
                          "encaminhamentos": b.todos("SELECT status, count(*) n FROM encaminhamentos GROUP BY status")}, ensure_ascii=False))
    elif a.cmd == "auditoria":
        print(auditoria.relatorio_diario(b))
    elif a.cmd == "retencao":
        print("conversas anonimizadas:", auditoria.aplicar_retencao(b, int(cfg.get("retencao", {}).get("conversas_dias", 180))))
    elif a.cmd == "semanal":
        print(auditoria.melhoria_semanal(b))
    elif a.cmd == "backup":
        destino = a.destino or str(Path(cfg["_dados"]) / "backups" / f"atende-{datetime.now():%Y%m%d-%H%M%S}.db")
        print("backup:", b.backup(destino))
    elif a.cmd == "vendedor":
        if a.acao == "add":
            b.x("INSERT OR REPLACE INTO vendedores VALUES (?,?,1)", (a.telegram_id, a.nome))
        elif a.acao == "rm":
            b.x("UPDATE vendedores SET ativo=0 WHERE telegram_id=?", (a.telegram_id,))
        for v in b.todos("SELECT * FROM vendedores"):
            print(v)


if __name__ == "__main__":
    sys.exit(main())
