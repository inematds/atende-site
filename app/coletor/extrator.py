"""HTML público → texto estruturado (§5.3–5.4), sem IA.

Mantém títulos (#), listas (-) e tabelas linha a linha com o cabeçalho
("Curso: Python | Preço: R$ 497"), para não separar produto de preço.
"""
from __future__ import annotations

import re

from bs4 import BeautifulSoup, NavigableString, Tag

REMOVER = ["script", "style", "noscript", "iframe", "svg", "canvas", "template", "form", "button", "input", "select"]
RUIDO = re.compile(r"(^|[\s_-])(ad|ads|advert|banner|cookie|popup|modal|newsletter|share|social)([\s_-]|$)", re.I)
BLOCO = {"p", "div", "section", "article", "main", "li", "dd", "dt", "blockquote", "pre", "address", "figcaption", "summary", "details"}


def _limpo(t: str) -> str:
    return re.sub(r"[ \t ]+", " ", t).strip()


def _tabela(tab: Tag) -> list[str]:
    linhas = []
    cab: list[str] = []
    for tr in tab.find_all("tr"):
        cels = [_limpo(c.get_text(" ")) for c in tr.find_all(["th", "td"])]
        if not cels:
            continue
        if tr.find("th") and not tr.find("td") and not cab:
            cab = cels
            continue
        if len(cels) == 2 and (not cab or len(cab) == 2):
            linhas.append(f"{cels[0]}: {cels[1]}")
        elif cab and len(cab) == len(cels):
            linhas.append(" | ".join(f"{h}: {v}" for h, v in zip(cab, cels)))
        else:
            linhas.append(" | ".join(cels))
    return linhas


def _percorrer(no: Tag, out: list[str]) -> None:
    for filho in no.children:
        if isinstance(filho, NavigableString):
            t = _limpo(str(filho))
            if t:
                out.append(t if not out or out[-1] == "\n" else " " + t)
            continue
        if not isinstance(filho, Tag):
            continue
        nome = filho.name
        if nome in ("h1", "h2", "h3", "h4", "h5", "h6"):
            nivel = int(nome[1])
            out += ["\n", "#" * nivel + " " + _limpo(filho.get_text(" ")), "\n"]
        elif nome == "table":
            out.append("\n")
            for linha in _tabela(filho):
                out += [linha, "\n"]
        elif nome == "li":
            out += ["\n", "- "]
            _percorrer(filho, out)
            out.append("\n")
        elif nome == "br":
            out.append("\n")
        elif nome == "a":
            texto = _limpo(filho.get_text(" "))
            if texto:
                out.append(" " + texto)
        elif nome in BLOCO:
            out.append("\n")
            _percorrer(filho, out)
            out.append("\n")
        else:
            _percorrer(filho, out)


def extrair(html: str, com_rodape: bool = True) -> dict:
    sopa = BeautifulSoup(html, "html.parser")
    titulo = _limpo(sopa.title.get_text()) if sopa.title else ""
    canon = sopa.find("link", rel=lambda r: r and "canonical" in r)
    canonica = canon.get("href") if canon else None
    robots_meta = sopa.find("meta", attrs={"name": "robots"})
    noindex = bool(robots_meta and "noindex" in (robots_meta.get("content") or "").lower())
    links = [a.get("href") for a in sopa.find_all("a", href=True)]
    pdfs = [l for l in links if l.lower().split("?")[0].endswith(".pdf")]

    for t in sopa(REMOVER):
        t.decompose()
    for t in sopa.find_all(["nav", "aside"]):
        t.decompose()
    for t in sopa.find_all(True):
        if t.attrs is None:
            continue
        cls = " ".join(t.get("class", [])) + " " + (t.get("id") or "")
        if t.name not in ("body", "html", "main") and RUIDO.search(cls):
            t.decompose()
    for t in sopa.find_all("header"):
        t.decompose()
    rodape = ""
    for f in sopa.find_all("footer"):
        partes: list[str] = []
        _percorrer(f, partes)
        rodape += "".join(partes)
        f.decompose()

    corpo = sopa.body or sopa
    partes: list[str] = []
    _percorrer(corpo, partes)
    texto = "".join(partes)
    if com_rodape and rodape.strip():
        texto += "\n\n## Rodapé\n" + rodape
    linhas = [_limpo(l) for l in texto.split("\n")]
    final, anterior = [], None
    for l in linhas:
        if not l or l == "-":
            if final and final[-1] != "":
                final.append("")
            continue
        if l != anterior:
            final.append(l)
        anterior = l
    return {
        "titulo": titulo,
        "canonica": canonica,
        "noindex": noindex,
        "texto": "\n".join(final).strip(),
        "links": links,
        "pdfs": pdfs,
    }
