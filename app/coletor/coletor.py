"""Coleta do site (§5): sitemap + links internos, robots.txt, limites, sem IA."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from collections import deque
from dataclasses import dataclass, field
from urllib import robotparser
from urllib.parse import urljoin, urlsplit

import httpx

from . import extrator
from .seguranca import Recusado, absoluta, caminho_ok, checar_url, dominio_ok, normalizar

MAX_REDIRECTS = 5


@dataclass
class Resultado:
    url: str
    situacao: str                # ok | nao_encontrada | erro | bloqueada | ignorada
    titulo: str = ""
    texto: str = ""
    canonica: str | None = None
    motivo: str = ""


@dataclass
class Coleta:
    paginas: list[Resultado] = field(default_factory=list)
    nao_coletadas: list[Resultado] = field(default_factory=list)


class Coletor:
    def __init__(self, cfg: dict, cliente: httpx.Client | None = None):
        c = cfg.get("coleta", {})
        self.inicio = normalizar(cfg["empresa"]["url"])
        host = urlsplit(self.inicio).hostname
        self.dominios = c.get("dominios_autorizados") or [host]
        self.incluir = c.get("incluir") or []
        self.excluir = c.get("excluir") or []
        self.max_paginas = int(c.get("max_paginas", 200))
        self.max_bytes = int(c.get("max_bytes_pagina", 2_000_000))
        self.intervalo = float(c.get("intervalo_req_s", 0.5))
        self.local = bool(c.get("permitir_rede_local", False))
        self.pdfs = bool(c.get("pdfs", False))
        self.ua = c.get("user_agent", "atende-site")
        self.cliente = cliente or httpx.Client(timeout=float(c.get("timeout_s", 15)), follow_redirects=False,
                                               headers={"User-Agent": self.ua})
        self._robots: robotparser.RobotFileParser | None = None
        self._ultimo = 0.0

    # --- rede -----------------------------------------------------------
    def _esperar(self):
        falta = self.intervalo - (time.monotonic() - self._ultimo)
        if falta > 0:
            time.sleep(falta)
        self._ultimo = time.monotonic()

    def baixar(self, url: str) -> tuple[int, str, bytes, str]:
        atual = url
        for _ in range(MAX_REDIRECTS + 1):
            checar_url(atual, self.local)
            if not dominio_ok(atual, self.dominios):
                raise Recusado(f"fora do domínio autorizado: {atual}")
            self._esperar()
            with self.cliente.stream("GET", atual) as r:
                if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                    atual = normalizar(urljoin(atual, r.headers["location"]))
                    continue
                dados = bytearray()
                for parte in r.iter_bytes():
                    dados += parte
                    if len(dados) > self.max_bytes:
                        raise Recusado("página maior que o limite")
                return r.status_code, r.headers.get("content-type", ""), bytes(dados), atual
        raise Recusado("redirecionamentos demais")

    def robots(self) -> robotparser.RobotFileParser:
        if self._robots is None:
            rp = robotparser.RobotFileParser()
            try:
                st, _, dados, _ = self.baixar(urljoin(self.inicio, "/robots.txt"))
                rp.parse(dados.decode("utf-8", "replace").splitlines() if st == 200 else [])
            except (Recusado, httpx.HTTPError):
                rp.parse([])
            self._robots = rp
        return self._robots

    def permitido(self, url: str) -> bool:
        return self.robots().can_fetch(self.ua, url)

    def sitemap(self) -> list[str]:
        candidatos = [urljoin(self.inicio, "/sitemap.xml")]
        try:
            candidatos += list(self.robots().site_maps() or [])
        except Exception:
            pass
        vistos, urls = set(), []
        fila = deque((c, 0) for c in candidatos)
        while fila:
            sm, prof = fila.popleft()
            if sm in vistos or prof > 2:
                continue
            vistos.add(sm)
            try:
                st, _, dados, _ = self.baixar(normalizar(sm))
                if st != 200:
                    continue
                raiz = ET.fromstring(dados)
            except Exception:
                continue
            for loc in raiz.iter():
                if loc.tag.endswith("loc") and loc.text:
                    alvo = loc.text.strip()
                    if raiz.tag.endswith("sitemapindex"):
                        fila.append((alvo, prof + 1))
                    else:
                        urls.append(normalizar(alvo))
        return urls

    # --- coleta ---------------------------------------------------------
    def _aceita(self, url: str) -> bool:
        return dominio_ok(url, self.dominios) and caminho_ok(url, self.incluir, self.excluir)

    def coletar(self, conhecidas: list[str] | None = None) -> Coleta:
        res = Coleta()
        fila = deque([self.inicio] + self.sitemap() + list(conhecidas or []))
        vistos: set[str] = set()
        while fila and len(res.paginas) < self.max_paginas:
            url = fila.popleft()
            if url in vistos:
                continue
            vistos.add(url)
            if not self._aceita(url):
                res.nao_coletadas.append(Resultado(url, "ignorada", motivo="fora do escopo configurado"))
                continue
            if not self.permitido(url):
                res.nao_coletadas.append(Resultado(url, "bloqueada", motivo="robots.txt"))
                continue
            try:
                st, tipo, dados, final = self.baixar(url)
            except Recusado as e:
                res.nao_coletadas.append(Resultado(url, "bloqueada", motivo=str(e)))
                continue
            except httpx.HTTPError as e:
                res.paginas.append(Resultado(url, "erro", motivo=f"rede: {type(e).__name__}"))
                continue
            if st in (404, 410):
                res.paginas.append(Resultado(url, "nao_encontrada", motivo=f"HTTP {st}"))
                continue
            if st >= 400:
                res.paginas.append(Resultado(url, "erro", motivo=f"HTTP {st}"))
                continue
            if "pdf" in tipo:
                if self.pdfs:
                    texto = _pdf_texto(dados)
                    res.paginas.append(Resultado(url, "ok", titulo=url.rsplit("/", 1)[-1], texto=texto))
                continue
            if "html" not in tipo:
                res.nao_coletadas.append(Resultado(url, "ignorada", motivo=f"tipo {tipo}"))
                continue
            info = extrator.extrair(dados.decode("utf-8", "replace"), com_rodape=(url == self.inicio))
            if info["noindex"]:
                res.nao_coletadas.append(Resultado(url, "ignorada", motivo="noindex"))
                continue
            res.paginas.append(Resultado(final, "ok", info["titulo"], info["texto"], info["canonica"]))
            for href in info["links"] + (info["pdfs"] if self.pdfs else []):
                alvo = absoluta(final, href)
                if alvo and alvo not in vistos and self._aceita(alvo):
                    fila.append(alvo)
        for url in fila:
            if url not in vistos:
                res.nao_coletadas.append(Resultado(url, "ignorada", motivo="limite de páginas"))
        return res


def _pdf_texto(dados: bytes) -> str:
    binario = shutil.which("pdftotext")
    if not binario:
        return ""
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(dados)
        f.flush()
        r = subprocess.run([binario, "-layout", f.name, "-"], capture_output=True, timeout=60)
        return r.stdout.decode("utf-8", "replace")
