"""Proteções do coletor (§5.7): SSRF, domínios autorizados, caminhos excluídos."""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urljoin, urlsplit, urlunsplit


class Recusado(Exception):
    pass


def normalizar(url: str) -> str:
    p = urlsplit(url.strip())
    esquema = p.scheme.lower()
    host = (p.hostname or "").lower()
    porta = f":{p.port}" if p.port and not ((esquema == "http" and p.port == 80) or (esquema == "https" and p.port == 443)) else ""
    caminho = p.path or "/"
    return urlunsplit((esquema, host + porta, caminho, p.query, ""))


def absoluta(base: str, href: str) -> str | None:
    if not href or href.startswith(("mailto:", "tel:", "javascript:", "#", "data:")):
        return None
    return normalizar(urljoin(base, href))


def dominio_ok(url: str, dominios: list[str]) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in dominios)


def caminho_ok(url: str, incluir: list[str], excluir: list[str]) -> bool:
    caminho = urlsplit(url).path or "/"
    if any(caminho.startswith(e) for e in excluir):
        return False
    return not incluir or any(caminho.startswith(i) for i in incluir)


def ip_proibido(ip: str) -> bool:
    a = ipaddress.ip_address(ip)
    return a.is_private or a.is_loopback or a.is_link_local or a.is_multicast or a.is_reserved or a.is_unspecified


def checar_url(url: str, permitir_local: bool = False) -> None:
    p = urlsplit(url)
    if p.scheme not in ("http", "https"):
        raise Recusado(f"esquema não permitido: {p.scheme}")
    if p.username or p.password:
        raise Recusado("URL com credenciais")
    if not p.hostname:
        raise Recusado("URL sem host")
    if permitir_local:
        return
    try:
        infos = socket.getaddrinfo(p.hostname, p.port or (443 if p.scheme == "https" else 80))
    except socket.gaierror as e:
        raise Recusado(f"DNS falhou: {e}") from e
    for info in infos:
        if ip_proibido(info[4][0]):
            raise Recusado(f"endereço interno bloqueado: {p.hostname}")
