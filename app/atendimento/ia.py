"""Motores de IA. O código controla as ações; a IA só devolve JSON (§11).

- cli: CLI da assinatura (ex.: `claude -p`), prompt pelo stdin. Pode apontar para o EngineBridge.
- fake: função Python, para testes.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
from dataclasses import dataclass
from typing import Callable

ESTADOS = {"respondido", "esclarecer", "encaminhar", "erro"}


class FalhaIA(Exception):
    pass


@dataclass
class Saida:
    texto: str
    latencia_ms: int
    tokens_in: int
    tokens_out: int
    modelo: str


class Motor:
    nome = "base"

    def chamar(self, prompt: str) -> Saida:  # pragma: no cover
        raise NotImplementedError


class MotorCLI(Motor):
    def __init__(self, comando: list[str], timeout: int = 90, campo: str = ""):
        if not comando:
            raise ValueError("comando do motor vazio")
        self.comando = comando
        self.timeout = timeout
        self.campo = campo  # ex.: "texto" quando o comando devolve um envelope JSON (EngineBridge)
        self.nome = " ".join(comando[:4])

    def chamar(self, prompt: str) -> Saida:
        t0 = time.monotonic()
        try:
            r = subprocess.run(self.comando, input=prompt, capture_output=True, text=True, timeout=self.timeout)
        except subprocess.TimeoutExpired as e:
            raise FalhaIA("timeout do modelo") from e
        except FileNotFoundError as e:
            raise FalhaIA(f"motor indisponível: {self.comando[0]}") from e
        if r.returncode != 0:
            raise FalhaIA(f"motor saiu com {r.returncode}: {r.stderr[-300:]}")
        ms = int((time.monotonic() - t0) * 1000)
        texto = r.stdout
        if self.campo:
            try:
                env = json.loads(texto)
            except json.JSONDecodeError as e:
                raise FalhaIA("envelope do motor não é JSON") from e
            if env.get("status") not in (None, "ok"):
                raise FalhaIA(f"motor recusou: {env.get('status')}")
            texto = str(env.get(self.campo) or "")
        return Saida(texto, ms, len(prompt) // 4, len(texto) // 4, self.nome)


class MotorFake(Motor):
    nome = "fake"

    def __init__(self, funcao: Callable[[str], str]):
        self.funcao = funcao

    def chamar(self, prompt: str) -> Saida:
        t0 = time.monotonic()
        texto = self.funcao(prompt)
        return Saida(texto, int((time.monotonic() - t0) * 1000), len(prompt) // 4, len(texto) // 4, "fake")


def criar(cfg: dict, papel: str = "gerador") -> Motor:
    ia = cfg.get("ia", {})
    if ia.get("motor") == "fake":
        raise ValueError("motor fake só é criado pelos testes")
    comando = ia.get("comando") or []
    if papel == "verificador" and ia.get("verificador_comando"):
        comando = ia["verificador_comando"]
    return MotorCLI(list(comando), int(ia.get("timeout_s", 90)), ia.get("campo_saida", ""))


def extrair_json(texto: str) -> dict:
    t = texto.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    ini, fim = t.find("{"), t.rfind("}")
    if ini < 0 or fim < 0:
        raise FalhaIA("resposta sem JSON")
    try:
        return json.loads(t[ini : fim + 1])
    except json.JSONDecodeError as e:
        raise FalhaIA(f"JSON inválido: {e}") from e


def validar_schema(d: dict) -> list[str]:
    """Valida o formato obrigatório (§11). Devolve a lista de erros."""
    erros = []
    if not isinstance(d, dict):
        return ["não é objeto"]
    if d.get("status") not in ESTADOS:
        erros.append("status inválido")
    if d.get("status") == "respondido" and not (isinstance(d.get("resposta"), str) and d["resposta"].strip()):
        erros.append("respondido sem resposta")
    if d.get("status") == "esclarecer" and not isinstance(d.get("resposta"), str):
        erros.append("esclarecer sem pergunta")
    fontes = d.get("fontes", [])
    if not isinstance(fontes, list):
        erros.append("fontes não é lista")
    else:
        for f in fontes:
            if not isinstance(f, dict) or not all(isinstance(f.get(k), str) and f.get(k) for k in ("bloco_id", "url", "evidencia")):
                erros.append("fonte incompleta")
                break
    if "motivo" in d and d["motivo"] is not None and not isinstance(d["motivo"], str):
        erros.append("motivo inválido")
    return erros
