"""Divisão do texto em blocos coerentes (§7).

Regras: nunca corta uma linha/parágrafo (produto e preço, linha de tabela, pergunta
e resposta ficam juntos); seções pequenas se juntam; seção grande quebra entre
unidades, repetindo o caminho de títulos e uma sobreposição no início do bloco seguinte.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

TITULO = re.compile(r"^(#{1,6})\s+(.*)$")


def tokens(texto: str) -> int:
    return int(len(texto.split()) * 1.3) + 1


@dataclass
class Bloco:
    titulo: str
    secao: str
    texto: str


def _secoes(texto: str) -> list[tuple[list[str], list[str]]]:
    caminho: list[str] = []
    secoes: list[tuple[list[str], list[str]]] = []
    unidades: list[str] = []
    atual = None
    for linha in texto.split("\n"):
        m = TITULO.match(linha)
        if m:
            if unidades or atual is not None:
                secoes.append((list(caminho), unidades))
            nivel = len(m.group(1))
            caminho = caminho[: nivel - 1] + [m.group(2).strip()]
            unidades, atual = [], True
            continue
        if linha.strip():
            unidades.append(linha.strip())
    if unidades:
        secoes.append((list(caminho), unidades))
    # junta pergunta curta seguida da resposta (linha terminando em "?")
    for _, us in secoes:
        i = 0
        while i < len(us) - 1:
            if us[i].endswith("?") and not us[i + 1].endswith("?"):
                us[i : i + 2] = [us[i] + "\n" + us[i + 1]]
            i += 1
    return secoes


def dividir(texto: str, titulo_pagina: str = "", minimo: int = 300, maximo: int = 600, sobreposicao: int = 60) -> list[Bloco]:
    blocos: list[Bloco] = []
    buf: list[str] = []
    buf_tok = 0
    buf_caminho: list[str] = []

    def fechar():
        nonlocal buf, buf_tok
        if buf:
            sec = " > ".join(buf_caminho) or titulo_pagina
            cab = ("# " + sec + "\n") if sec else ""
            blocos.append(Bloco(titulo=(buf_caminho[-1] if buf_caminho else titulo_pagina), secao=sec, texto=cab + "\n".join(buf)))
        buf, buf_tok = [], 0

    for caminho, unidades in _secoes(texto):
        sec_tok = sum(tokens(u) for u in unidades)
        if buf and buf_tok + sec_tok > maximo:
            fechar()
        if not buf:
            buf_caminho = caminho
        elif caminho and caminho != buf_caminho:
            # várias seções num bloco: o título da seção vai junto da unidade
            unidades = ["## " + caminho[-1]] + unidades
        for u in unidades:
            t = tokens(u)
            if buf and buf_tok + t > maximo:
                cauda, cauda_tok = [], 0
                for anterior in reversed(buf):
                    if cauda_tok + tokens(anterior) > sobreposicao or anterior.startswith("## "):
                        break
                    cauda.insert(0, anterior)
                    cauda_tok += tokens(anterior)
                fechar()
                buf_caminho = caminho
                buf, buf_tok = cauda, cauda_tok
            buf.append(u)
            buf_tok += t
        if buf_tok >= minimo:
            fechar()
    fechar()
    return blocos
