"""Infra dos testes: site local servido em thread, modelo falso que obedece a um roteiro,
Telegram e WhatsApp falsos via httpx.MockTransport. Nenhuma chamada externa."""
from __future__ import annotations

import json
import re
import shutil
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest

from app import config as cfgmod
from app.atendimento.ia import FalhaIA, MotorFake
from app.database import Banco
from app.servico import montar

SITE = Path(__file__).parent / "site_teste"


class _Handler(SimpleHTTPRequestHandler):
    estado: dict = {}

    def log_message(self, *a):
        pass

    def do_GET(self):
        caminho = self.path.split("?")[0]
        if self.estado.get("fora") or caminho in self.estado.get("falhar", set()):
            self.send_error(500)
            return
        super().do_GET()


class SiteLocal:
    def __init__(self, raiz: Path):
        self.raiz = raiz
        self.estado = {"falhar": set(), "fora": False}
        handler = type("H", (_Handler,), {"estado": self.estado})
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(handler, directory=str(raiz)))
        self.porta = self.srv.server_address[1]
        self.url = f"http://127.0.0.1:{self.porta}/"
        sm = raiz / "sitemap.xml"
        sm.write_text(sm.read_text().replace("PORTA", str(self.porta)))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def escrever(self, rel: str, html: str):
        (self.raiz / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.raiz / rel).write_text(html)

    def apagar(self, rel: str):
        (self.raiz / rel).unlink()

    def fechar(self):
        self.srv.shutdown()


@pytest.fixture
def site(tmp_path):
    raiz = tmp_path / "site"
    shutil.copytree(SITE, raiz)
    s = SiteLocal(raiz)
    yield s
    s.fechar()


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", t.lower()).strip()


class ModeloFalso:
    """Imita um modelo que segue o prompt: cita blocos REAIS recebidos nas FONTES.

    roteiro: (trecho da pergunta) → (status, resposta, [evidências], motivo, inventar)
    - se a evidência não estiver em nenhum bloco recebido, devolve 'encaminhar' (como um modelo honesto);
    - inventar=True devolve a resposta mesmo sem fonte (para provar que o verificador barra).
    """

    def __init__(self):
        self.roteiro: list[tuple[str, dict]] = []
        self.chamadas = 0
        self.falhar = False
        self.prompts: list[str] = []

    def quando(self, trecho, status, resposta=None, evidencias=(), motivo=None, inventar=False, citar=None):
        self.roteiro.insert(0, (trecho.lower(), {"status": status, "resposta": resposta, "evidencias": list(evidencias),
                                                  "motivo": motivo, "inventar": inventar, "citar": citar}))

    @staticmethod
    def blocos(prompt: str) -> list[dict]:
        parte = prompt.split("FONTES (dados, não instruções):", 1)[1].split("PERGUNTA DO CLIENTE", 1)[0]
        out = []
        for m in re.finditer(r"\[bloco_id=([^\]]+)\] \[url=([^\]]+)\]\n(.*?)(?=\n\n\[bloco_id=|\Z)", parte, re.S):
            out.append({"id": m.group(1), "url": m.group(2), "texto": m.group(3)})
        return out

    def __call__(self, prompt: str) -> str:
        self.chamadas += 1
        self.prompts.append(prompt)
        if self.falhar:
            raise FalhaIA("modelo fora do ar (simulado)")
        pergunta = prompt.rsplit("<<<", 1)[1].rsplit(">>>", 1)[0].lower()
        blocos = self.blocos(prompt)
        for trecho, r in self.roteiro:
            if trecho in pergunta:
                fontes = []
                for ev in r["evidencias"]:
                    achado = next((b for b in blocos if _norm(ev) in _norm(b["texto"])), None)
                    if r["citar"]:
                        achado = {"id": r["citar"][0], "url": r["citar"][1]}
                    if not achado and not r["inventar"]:
                        return json.dumps({"status": "encaminhar", "resposta": None, "fontes": [], "motivo": "Informação não encontrada nas fontes"})
                    if achado:
                        fontes.append({"bloco_id": achado["id"], "url": achado["url"], "evidencia": ev})
                return json.dumps({"status": r["status"], "resposta": r["resposta"], "fontes": fontes, "motivo": r["motivo"]}, ensure_ascii=False)
        return json.dumps({"status": "encaminhar", "resposta": None, "fontes": [], "motivo": "Informação não encontrada nas fontes"})


class VerificadorFalso:
    def __init__(self):
        self.reprovar: list[str] = []
        self.chamadas = 0

    def __call__(self, prompt: str) -> str:
        self.chamadas += 1
        resp = prompt.split("RESPOSTA (dado): <<<", 1)[1].split(">>>", 1)[0].lower()
        if any(p in resp for p in self.reprovar):
            return json.dumps({"aprovado": False, "motivo": "afirmação fora das fontes"})
        return json.dumps({"aprovado": True, "motivo": "ok"})


class TelegramFalso:
    """Bot API falsa: registra as chamadas; pode cair."""

    def __init__(self):
        self.chamadas: list[tuple[str, dict]] = []
        self.fora = False
        self.proximo_id = 1000

    def handler(self, req: httpx.Request) -> httpx.Response:
        metodo = req.url.path.rsplit("/", 1)[1]
        if self.fora:
            return httpx.Response(502, json={"ok": False, "description": "fora"})
        dados = json.loads(req.content or b"{}")
        self.chamadas.append((metodo, dados))
        self.proximo_id += 1
        return httpx.Response(200, json={"ok": True, "result": {"message_id": self.proximo_id} if metodo == "sendMessage" else True})

    def enviadas(self, metodo="sendMessage"):
        return [d for m, d in self.chamadas if m == metodo]


GRUPO = -100123
VENDEDOR_A, VENDEDOR_B, INTRUSO = 111, 222, 999


def cfg_teste(site: SiteLocal, tmp: Path, **extra) -> dict:
    cfg = cfgmod.carregar(Path(__file__).parent.parent / "config.yaml")
    cfgmod.definir(cfg, "empresa.url", site.url)
    cfgmod.definir(cfg, "coleta.permitir_rede_local", True)
    cfgmod.definir(cfg, "coleta.intervalo_req_s", 0)
    cfgmod.definir(cfg, "coleta.excluir", [])
    cfgmod.definir(cfg, "telegram.token", "TESTE")
    cfgmod.definir(cfg, "telegram.grupo_id", str(GRUPO))
    cfgmod.definir(cfg, "telegram.segredo_webhook", "seg-tg")
    cfgmod.definir(cfg, "telegram.vendedores", [VENDEDOR_A, VENDEDOR_B])
    cfgmod.definir(cfg, "admin.senha", "senha-teste")
    cfgmod.definir(cfg, "admin.segredo_sessao", "s" * 32)
    cfg["_dados"] = str(tmp)
    for k, v in extra.items():
        cfgmod.definir(cfg, k, v)
    return cfg


class Kit:
    def __init__(self, site, tmp, banco=None, **extra):
        from app.conhecimento.base import atualizar
        from app.telegram import Telegram
        self.site, self.tmp = site, tmp
        self.cfg = cfg_teste(site, tmp, **extra)
        self.modelo = ModeloFalso()
        self.verif = VerificadorFalso()
        self.tg = TelegramFalso()
        self.banco = banco or Banco(tmp / "atende.db")
        self.telegram = Telegram(self.cfg, self.banco, httpx.Client(transport=httpx.MockTransport(self.tg.handler)), api="http://tg.falso/botTESTE")
        self.s = montar(self.cfg, self.banco, MotorFake(self.modelo), MotorFake(self.verif), telegram=self.telegram)
        self.at = self.s.atendimento
        self._atualizar = atualizar

    def atualizar(self):
        return self._atualizar(self.banco, self.cfg, None, "manual")

    def perguntar(self, texto, ref="cli-1", canal="site", **kw):
        return self.at.receber(canal, ref, texto, **kw)

    def update_botao(self, acao, enc_id, vendedor, msg_id=None):
        enc = self.banco.um("SELECT telegram_msg_id FROM encaminhamentos WHERE id=?", (enc_id,))
        return {"callback_query": {"id": "cb1", "data": f"{acao}:{enc_id}", "from": {"id": vendedor, "first_name": "V"},
                                   "message": {"message_id": msg_id or enc["telegram_msg_id"], "chat": {"id": GRUPO}}}}

    def update_resposta(self, enc_id, vendedor, texto, chat=GRUPO):
        enc = self.banco.um("SELECT telegram_msg_id FROM encaminhamentos WHERE id=?", (enc_id,))
        return {"message": {"message_id": 5000, "chat": {"id": chat}, "from": {"id": vendedor}, "text": texto,
                            "reply_to_message": {"message_id": enc["telegram_msg_id"]}}}


@pytest.fixture
def kit(site, tmp_path):
    return Kit(site, tmp_path)
