"""Banco SQLite (instalação pequena, §8) com migrações numeradas, backup e restauração."""
from __future__ import annotations

import json
import shutil
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

MIGRACOES = Path(__file__).resolve().parent.parent / "migrations"
_trava = threading.RLock()


def agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Banco:
    def __init__(self, caminho: str | Path):
        self.caminho = str(caminho)
        if self.caminho != ":memory:":
            Path(self.caminho).parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(self.caminho, check_same_thread=False, isolation_level=None)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA journal_mode=WAL")
        self.con.execute("PRAGMA foreign_keys=ON")
        self.con.execute("PRAGMA busy_timeout=5000")
        self.migrar()

    # --- básico -------------------------------------------------------
    def x(self, sql: str, params=()):
        with _trava:
            return self.con.execute(sql, params)

    def um(self, sql: str, params=()):
        r = self.x(sql, params).fetchone()
        return dict(r) if r else None

    def todos(self, sql: str, params=()):
        return [dict(r) for r in self.x(sql, params).fetchall()]

    def inserir(self, tabela: str, dados: dict) -> int:
        cols = ",".join(dados)
        marc = ",".join("?" for _ in dados)
        return self.x(f"INSERT INTO {tabela} ({cols}) VALUES ({marc})", tuple(dados.values())).lastrowid

    def transacao(self):
        return _Transacao(self)

    # --- migrações ------------------------------------------------------
    def migrar(self) -> list[str]:
        self.x("CREATE TABLE IF NOT EXISTS _migracoes (nome TEXT PRIMARY KEY, aplicada_em TEXT)")
        feitas = {r["nome"] for r in self.todos("SELECT nome FROM _migracoes")}
        novas = []
        for arq in sorted(MIGRACOES.glob("*.sql")):
            if arq.name in feitas:
                continue
            with _trava:
                self.con.executescript(arq.read_text())
            self.x("INSERT INTO _migracoes VALUES (?,?)", (arq.name, agora()))
            novas.append(arq.name)
        return novas

    def evento(self, tipo: str, dados: dict | None = None) -> int:
        return self.inserir("eventos", {"tipo": tipo, "dados": json.dumps(dados or {}, ensure_ascii=False), "criado_em": agora()})

    def falha(self, tipo: str, componente: str, detalhe: str) -> None:
        self.inserir("falhas", {"tipo": tipo, "componente": componente, "detalhe": detalhe[:2000], "criada_em": agora()})

    # --- backup ---------------------------------------------------------
    def backup(self, destino: str | Path) -> Path:
        destino = Path(destino)
        destino.parent.mkdir(parents=True, exist_ok=True)
        alvo = sqlite3.connect(str(destino))
        with _trava:
            self.con.backup(alvo)
        alvo.close()
        return destino

    @staticmethod
    def restaurar(origem: str | Path, caminho: str | Path) -> None:
        shutil.copyfile(origem, caminho)


class _Transacao:
    def __init__(self, banco: Banco):
        self.b = banco

    def __enter__(self):
        _trava.acquire()
        self.b.con.execute("BEGIN IMMEDIATE")
        return self.b

    def __exit__(self, tipo, *_):
        try:
            self.b.con.execute("ROLLBACK" if tipo else "COMMIT")
        finally:
            _trava.release()
        return False
