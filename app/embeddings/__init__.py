"""Embeddings opcionais (§7). Padrão: nenhum (busca só textual).

Provedores: 'nenhum'; 'ollama' (local, só com o modelo aprovado pelo dono da máquina);
'openai_compat' (API externa, só com autorização explícita e custo documentado).
"""
from __future__ import annotations

import array
import math

import httpx


class Embeddings:
    def __init__(self, cfg: dict):
        e = cfg.get("embeddings", {})
        self.provedor = e.get("provedor", "nenhum")
        self.modelo = e.get("modelo", "")
        self.url = e.get("url", "")

    @property
    def ativo(self) -> bool:
        return self.provedor not in ("", "nenhum", None)

    def gerar(self, textos: list[str]) -> list[list[float]]:
        if not self.ativo:
            return []
        if self.provedor == "ollama":
            r = httpx.post(self.url.rstrip("/") + "/api/embed", json={"model": self.modelo, "input": textos}, timeout=120)
            r.raise_for_status()
            return r.json()["embeddings"]
        if self.provedor == "openai_compat":
            r = httpx.post(self.url.rstrip("/") + "/embeddings", json={"model": self.modelo, "input": textos}, timeout=120)
            r.raise_for_status()
            return [d["embedding"] for d in r.json()["data"]]
        raise ValueError(f"provedor de embeddings desconhecido: {self.provedor}")


def para_blob(v: list[float]) -> bytes:
    return array.array("f", v).tobytes()


def de_blob(b: bytes) -> list[float]:
    a = array.array("f")
    a.frombytes(b)
    return a.tolist()


def cosseno(a: list[float], b: list[float]) -> float:
    num = sum(x * y for x, y in zip(a, b))
    den = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return num / den if den else 0.0
