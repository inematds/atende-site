"""API (FastAPI): widget, webhooks, saúde/prontidão, painel /admin com SSE e tarefas de fundo."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import secrets
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response, StreamingResponse
from fastapi.templating import Jinja2Templates

from . import auditoria, config as cfgmod, filas
from .atendimento.motor import Atendimento, SemNotificador
from .conhecimento.base import atualizar, ultima_atualizacao_ok
from .database import agora
from .pesquisa import buscar
from .servico import Servico, montar

RAIZ = Path(__file__).resolve().parent.parent
TPL = Jinja2Templates(directory=str(Path(__file__).parent / "admin" / "templates"))
WIDGET = RAIZ / "widget"
COOKIE = "atende_admin"


class Limitador:
    """Proteção simples contra abuso/spam no widget (§14, §26)."""

    def __init__(self, n: int = 20, janela: int = 60):
        self.n, self.janela = n, janela
        self.hist: dict[str, deque] = defaultdict(deque)

    def ok(self, chave: str) -> bool:
        agora_ = time.monotonic()
        h = self.hist[chave]
        while h and agora_ - h[0] > self.janela:
            h.popleft()
        if len(h) >= self.n:
            return False
        h.append(agora_)
        return True


def criar_app(servico: Servico | None = None, tarefas: bool = True) -> FastAPI:
    s = servico or montar()

    @asynccontextmanager
    async def vida(app: FastAPI):
        loops = []
        if tarefas:
            loops = [asyncio.create_task(_loop_saida(s)), asyncio.create_task(_loop_coleta(s)), asyncio.create_task(_loop_pendentes(s))]
        yield
        for t in loops:
            t.cancel()

    app = FastAPI(title="atende-site", lifespan=vida, docs_url=None, redoc_url=None)
    app.state.s = s
    lim = Limitador()

    # --- saúde -------------------------------------------------------------
    @app.get("/saude")
    def saude():
        return {"ok": True}

    @app.get("/pronto")
    def pronto():
        try:
            blocos = s.banco.um("SELECT count(*) n FROM blocos WHERE ativo=1")["n"]
        except Exception as e:
            return JSONResponse({"pronto": False, "banco": str(e)}, 503)
        fila = s.banco.um("SELECT count(*) n FROM saida WHERE status='pendente'")["n"]
        enc = s.banco.um("SELECT count(*) n FROM encaminhamentos WHERE status='pendente'")["n"]
        corpo = {"pronto": blocos > 0, "modo": s.cfg.get("modo"), "blocos_ativos": blocos, "ultima_atualizacao": ultima_atualizacao_ok(s.banco),
                 "fila_saida": fila, "encaminhamentos_sem_notificar": enc, "telegram": bool(s.telegram), "whatsapp": bool(s.whatsapp)}
        return JSONResponse(corpo, 200 if corpo["pronto"] else 503)

    # --- widget ------------------------------------------------------------
    def _origem_ok(request: Request) -> bool:
        permitidas = s.cfg.get("widget", {}).get("origens_permitidas", ["*"])
        origem = request.headers.get("origin")
        return "*" in permitidas or not origem or origem in permitidas

    def _sessao(sessao: str, token: str) -> dict:
        c = s.banco.um("SELECT * FROM conversas WHERE canal='site' AND cliente_ref=?", (sessao,))
        if not c or not token or not hmac.compare_digest(c["token"] or "", token):
            raise HTTPException(404, "sessão não encontrada")
        return c

    def _cors(resp: Response, request: Request) -> Response:
        origem = request.headers.get("origin")
        if origem and _origem_ok(request):
            resp.headers["Access-Control-Allow-Origin"] = origem
            resp.headers["Vary"] = "Origin"
        return resp

    @app.options("/api/chat/{rest:path}")
    def preflight(rest: str, request: Request):
        r = Response(status_code=204)
        r.headers["Access-Control-Allow-Methods"] = "GET, POST"
        r.headers["Access-Control-Allow-Headers"] = "Content-Type"
        return _cors(r, request)

    @app.post("/api/chat/sessao")
    async def nova_sessao(request: Request):
        if not _origem_ok(request):
            raise HTTPException(403, "origem não permitida")
        ip = request.client.host if request.client else "?"
        if not lim.ok("sessao:" + ip):
            raise HTTPException(429, "muitas sessões")
        c = s.atendimento.conversa("site", secrets.token_urlsafe(12))
        a = s.cfg["atendimento"]
        return _cors(JSONResponse({"sessao": c["cliente_ref"], "token": c["token"], "saudacao": a["saudacao"],
                                   "nome": a["nome_assistente"], "titulo": s.cfg["widget"].get("titulo", "Atendimento"),
                                   "cor": s.cfg["widget"].get("cor", "#FACC15")}), request)

    @app.post("/api/chat/mensagem")
    async def mensagem(request: Request):
        d = await request.json()
        c = _sessao(str(d.get("sessao", "")), str(d.get("token", "")))
        texto = str(d.get("texto", ""))[:2000]
        if not lim.ok("msg:" + c["cliente_ref"]):
            raise HTTPException(429, "muitas mensagens; aguarde um instante")
        r = await asyncio.to_thread(s.atendimento.receber, "site", c["cliente_ref"], texto)
        fontes = [{"url": f["url"]} for f in r.get("fontes", [])] if s.cfg["atendimento"].get("mostrar_fontes", True) else []
        return _cors(JSONResponse({"status": r.get("status"), "resposta": r.get("resposta"), "fontes": fontes, "mensagem_id": r.get("mensagem_id")}), request)

    @app.post("/api/chat/contato")
    async def contato(request: Request):
        d = await request.json()
        c = _sessao(str(d.get("sessao", "")), str(d.get("token", "")))
        s.banco.x("UPDATE conversas SET nome=?, contato=? WHERE id=?", (str(d.get("nome", ""))[:80] or None, str(d.get("contato", ""))[:120] or None, c["id"]))
        return _cors(JSONResponse({"ok": True}), request)

    @app.get("/api/chat/mensagens")
    def mensagens(sessao: str, token: str, depois: int = 0, request: Request = None):
        c = _sessao(sessao, token)
        return _cors(JSONResponse({"estado": c["estado"], "mensagens": s.atendimento.mensagens_desde(c["id"], depois)}), request)

    @app.get("/api/chat/eventos")
    async def eventos_chat(sessao: str, token: str, depois: int = 0):
        c = _sessao(sessao, token)

        async def gerar():
            ultimo = depois
            for _ in range(600):  # ~10 min; o widget reconecta
                novas = s.atendimento.mensagens_desde(c["id"], ultimo)
                for m in novas:
                    ultimo = m["id"]
                    yield f"data: {json.dumps(m, ensure_ascii=False)}\n\n"
                await asyncio.sleep(1)
        return StreamingResponse(gerar(), media_type="text/event-stream")

    @app.get("/widget/chat.js")
    def chat_js():
        return FileResponse(WIDGET / "chat.js", media_type="application/javascript")

    @app.get("/widget/chat.css")
    def chat_css():
        return FileResponse(WIDGET / "chat.css", media_type="text/css")

    @app.get("/demo", response_class=HTMLResponse)
    def demo(request: Request):
        return TPL.TemplateResponse(request, "demo.html", {"empresa": s.cfg["empresa"]["nome"]})

    # --- webhooks ------------------------------------------------------------
    @app.get("/webhook/whatsapp")
    def wa_verificar(request: Request):
        if s.whatsapp is None or s.whatsapp.nome != "meta":
            raise HTTPException(404)
        ch = s.whatsapp.verificar_assinatura_webhook(dict(request.query_params))
        if ch is None:
            raise HTTPException(403)
        return PlainTextResponse(ch)

    @app.post("/webhook/whatsapp")
    async def wa_receber(request: Request):
        if s.whatsapp is None:
            raise HTTPException(404, "WhatsApp desligado")
        corpo = await request.body()
        if not s.whatsapp.autenticar({k.lower(): v for k, v in request.headers.items()}, corpo, dict(request.query_params)):
            raise HTTPException(401)
        dados = json.loads(corpo or b"{}")
        for st in s.whatsapp.status(dados):
            s.banco.evento("whatsapp_status", {"id": st.externo_id, "status": st.status})
        feitos = 0
        for e in s.whatsapp.entradas(dados):
            await asyncio.to_thread(s.atendimento.receber, "whatsapp", e.numero, e.texto, e.externo_id, e.nome, e.midia)
            feitos += 1
        return {"ok": True, "processadas": feitos}

    @app.post("/webhook/telegram")
    async def tg_receber(request: Request):
        if s.telegram is None:
            raise HTTPException(404, "Telegram desligado")
        if not s.telegram.autenticar({k.lower(): v for k, v in request.headers.items()}):
            raise HTTPException(401)
        upd = await request.json()
        r = await asyncio.to_thread(s.telegram.processar, upd, s.atendimento)
        return {"ok": True, "resultado": r}

    # --- admin -----------------------------------------------------------------
    def _segredo() -> bytes:
        seg = s.cfg.get("admin", {}).get("segredo_sessao") or ""
        if not seg:
            seg = s.extras.setdefault("segredo_volatil", secrets.token_hex(32))
        return seg.encode()

    def _assinar(valor: str) -> str:
        return valor + "." + hmac.new(_segredo(), valor.encode(), hashlib.sha256).hexdigest()

    def _logado(request: Request) -> bool:
        v = request.cookies.get(COOKIE, "")
        base, _, ass = v.rpartition(".")
        if not base or not hmac.compare_digest(_assinar(base), v):
            return False
        try:
            return int(base.split(":")[1]) > time.time()
        except (IndexError, ValueError):
            return False

    def _csrf(request: Request) -> str:
        return hmac.new(_segredo(), ("csrf" + request.cookies.get(COOKIE, "")).encode(), hashlib.sha256).hexdigest()[:32]

    def _exigir(request: Request, csrf: str | None = None):
        if not _logado(request):
            raise HTTPException(401, "login necessário")
        if csrf is not None and not hmac.compare_digest(csrf, _csrf(request)):
            raise HTTPException(403, "token inválido")

    def tela(request: Request, nome: str, **ctx):
        base = {"empresa": s.cfg["empresa"]["nome"], "modo": s.cfg.get("modo"), "csrf": _csrf(request), "aba": nome.split(".")[0]}
        return TPL.TemplateResponse(request, nome, base | ctx)

    @app.get("/admin/login", response_class=HTMLResponse)
    def login_form(request: Request, erro: str = ""):
        return TPL.TemplateResponse(request, "login.html", {"erro": erro, "sem_senha": not s.cfg.get("admin", {}).get("senha")})

    @app.post("/admin/login")
    def login(request: Request, senha: str = Form("")):
        certa = s.cfg.get("admin", {}).get("senha") or ""
        if not certa or not hmac.compare_digest(senha, certa):
            time.sleep(0.5)
            return RedirectResponse("/admin/login?erro=1", 303)
        r = RedirectResponse("/admin", 303)
        r.set_cookie(COOKIE, _assinar(f"admin:{int(time.time()) + 12 * 3600}"), httponly=True, samesite="strict",
                     secure=s.cfg.get("modo") != "teste", max_age=12 * 3600)
        return r

    @app.get("/admin/sair")
    def sair():
        r = RedirectResponse("/admin/login", 303)
        r.delete_cookie(COOKIE)
        return r

    @app.exception_handler(HTTPException)
    async def erro_http(request: Request, exc: HTTPException):
        if exc.status_code == 401 and request.url.path.startswith("/admin") and request.method == "GET" and "text/html" in request.headers.get("accept", ""):
            return RedirectResponse("/admin/login", 303)
        return JSONResponse({"erro": exc.detail}, exc.status_code)

    @app.get("/admin", response_class=HTMLResponse)
    def visao(request: Request, dias: int = 1):
        _exigir(request)
        return tela(request, "visao.html", i=auditoria.indicadores(s.banco, dias), dias=dias, freq=auditoria.frequentes(s.banco, 7)[:8],
                    aus=auditoria.ausentes(s.banco, 7)[:8], recentes=_lista_conversas(s, "", "", "", 8))

    @app.get("/admin/conversas", response_class=HTMLResponse)
    def conversas(request: Request, q: str = "", canal: str = "", estado: str = ""):
        _exigir(request)
        return tela(request, "conversas.html", lista=_lista_conversas(s, q, canal, estado, 200), q=q, canal=canal, estado=estado)

    @app.get("/admin/andamento", response_class=HTMLResponse)
    def andamento(request: Request):
        _exigir(request)
        return tela(request, "conversas.html", lista=_lista_conversas(s, "", "", "andamento", 200), q="", canal="", estado="andamento", titulo="Em andamento")

    @app.get("/admin/conversa/{cid}", response_class=HTMLResponse)
    def conversa(request: Request, cid: int):
        _exigir(request)
        c = s.banco.um("SELECT * FROM conversas WHERE id=?", (cid,))
        if not c:
            raise HTTPException(404)
        msgs = s.banco.todos("SELECT * FROM mensagens WHERE conversa_id=? ORDER BY id", (cid,))
        resp = {r["mensagem_ia_id"]: r for r in s.banco.todos("SELECT * FROM respostas WHERE conversa_id=?", (cid,)) if r["mensagem_ia_id"]}
        for r in resp.values():
            r["fontes"] = s.banco.todos("SELECT * FROM fontes WHERE resposta_id=?", (r["id"],))
            r["avaliacao"] = s.banco.um("SELECT * FROM avaliacoes WHERE resposta_id=? ORDER BY id DESC LIMIT 1", (r["id"],))
        encs = s.banco.todos("SELECT * FROM encaminhamentos WHERE conversa_id=? ORDER BY id", (cid,))
        return tela(request, "conversa.html", c=c, msgs=msgs, resp=resp, encs=encs, rotulos=auditoria.ROTULOS)

    @app.post("/admin/avaliar/{rid}")
    def avaliar(request: Request, rid: int, rotulo: str = Form(...), esperada: str = Form(""), nota: str = Form(""), csrf: str = Form("")):
        _exigir(request, csrf)
        if rotulo not in auditoria.ROTULOS:
            raise HTTPException(400, "rótulo inválido")
        r = s.banco.um("SELECT conversa_id FROM respostas WHERE id=?", (rid,))
        if not r:
            raise HTTPException(404)
        s.banco.inserir("avaliacoes", {"resposta_id": rid, "rotulo": rotulo, "esperada": esperada[:2000] or None, "nota": nota[:500] or None, "criada_em": agora()})
        return RedirectResponse(f"/admin/conversa/{r['conversa_id']}", 303)

    @app.get("/admin/encaminhados", response_class=HTMLResponse)
    def encaminhados(request: Request):
        _exigir(request)
        lista = s.banco.todos("SELECT e.*, c.canal, c.nome FROM encaminhamentos e JOIN conversas c ON c.id=e.conversa_id ORDER BY e.id DESC LIMIT 200")
        return tela(request, "encaminhados.html", lista=lista)

    @app.post("/admin/reenviar-pendentes")
    def reenviar(request: Request, csrf: str = Form("")):
        _exigir(request, csrf)
        s.atendimento.reenviar_pendentes()
        return RedirectResponse("/admin/encaminhados", 303)

    @app.get("/admin/sem-resposta", response_class=HTMLResponse)
    def sem_resposta(request: Request, dias: int = 7):
        _exigir(request)
        return tela(request, "sem_resposta.html", aus=auditoria.ausentes(s.banco, dias), dias=dias)

    @app.get("/admin/base", response_class=HTMLResponse)
    def base(request: Request, q: str = ""):
        _exigir(request)
        if q:
            blocos = buscar(s.banco, s.cfg, q)
        else:
            blocos = s.banco.todos("SELECT id, titulo, secao, texto, url, versao FROM blocos WHERE ativo=1 ORDER BY pagina_id, id LIMIT 300")
        total = s.banco.um("SELECT count(*) n FROM blocos WHERE ativo=1")["n"]
        return tela(request, "conhecimento.html", blocos=blocos, q=q, total=total)

    @app.get("/admin/paginas", response_class=HTMLResponse)
    def paginas(request: Request):
        _exigir(request)
        pags = s.banco.todos("SELECT * FROM paginas ORDER BY status, url")
        ats = s.banco.todos("SELECT * FROM atualizacoes ORDER BY id DESC LIMIT 15")
        return tela(request, "paginas.html", pags=pags, ats=ats)

    @app.post("/admin/atualizar")
    async def atualizar_agora(request: Request, csrf: str = Form("")):
        _exigir(request, csrf)
        await asyncio.to_thread(atualizar, s.banco, s.cfg, None, "manual")
        return RedirectResponse("/admin/paginas", 303)

    @app.get("/admin/testar", response_class=HTMLResponse)
    def testar_form(request: Request):
        _exigir(request)
        return tela(request, "testar.html", r=None, pergunta="", quarentena=s.overrides(True) != s.overrides(False))

    @app.post("/admin/testar", response_class=HTMLResponse)
    async def testar(request: Request, pergunta: str = Form(...), csrf: str = Form(""), sessao: str = Form("")):
        _exigir(request, csrf)
        cfg_t = cfgmod.com_overrides(s.cfg, s.overrides(True))
        a = Atendimento(s.banco, cfg_t, s.gerador, s.verificador, SemNotificador())
        sessao = sessao or "teste-" + secrets.token_hex(4)
        r = await asyncio.to_thread(a.receber, "teste", sessao, pergunta)
        rec = buscar(s.banco, cfg_t, pergunta)
        hist = s.banco.todos("SELECT m.autor, m.texto FROM mensagens m JOIN conversas c ON c.id=m.conversa_id WHERE c.canal='teste' AND c.cliente_ref=? ORDER BY m.id", (sessao,))
        return tela(request, "testar.html", r=r, pergunta=pergunta, rec=rec, sessao=sessao, hist=hist, quarentena=s.overrides(True) != s.overrides(False))

    @app.get("/admin/config", response_class=HTMLResponse)
    def config_tela(request: Request, erro: str = ""):
        _exigir(request)
        muds = s.banco.todos("SELECT * FROM config_mudancas ORDER BY id DESC LIMIT 50")
        aprov = s.banco.todos("SELECT * FROM aprovacoes ORDER BY id DESC")
        return tela(request, "config.html", cfg=cfgmod.publico(s.cfg), muds=muds, aprov=aprov, erro=erro, motor=sorted(cfgmod.CAMPOS_MOTOR))

    @app.post("/admin/config")
    def config_salvar(request: Request, campo: str = Form(...), valor: str = Form(...), csrf: str = Form("")):
        _exigir(request, csrf)
        if campo not in CAMPOS_EDITAVEIS:
            raise HTTPException(400, "campo não editável pelo painel")
        try:
            v = json.loads(valor) if CAMPOS_EDITAVEIS[campo] != "texto" else valor
        except json.JSONDecodeError:
            return RedirectResponse("/admin/config?erro=valor+inv%C3%A1lido", 303)
        try:
            s.mudar(campo, v)
        except PermissionError as e:
            return RedirectResponse(f"/admin/config?erro={e}", 303)
        return RedirectResponse("/admin/config", 303)

    @app.post("/admin/config/{mid}/{acao}")
    def config_decidir(request: Request, mid: int, acao: str, csrf: str = Form("")):
        _exigir(request, csrf)
        s.decidir(mid, acao == "aprovar")
        return RedirectResponse("/admin/config", 303)

    @app.post("/admin/aprovar-al4")
    def aprovar_al4(request: Request, quem: str = Form(...), nota: str = Form(""), csrf: str = Form("")):
        _exigir(request, csrf)
        s.banco.inserir("aprovacoes", {"nivel": "AL4", "quem": quem[:80], "nota": nota[:500], "criada_em": agora()})
        return RedirectResponse("/admin/config", 303)

    @app.get("/admin/auditoria", response_class=HTMLResponse)
    def auditoria_tela(request: Request):
        _exigir(request)
        avs = s.banco.todos("SELECT a.*, m.texto pergunta, r.conversa_id FROM avaliacoes a JOIN respostas r ON r.id=a.resposta_id "
                            "JOIN mensagens m ON m.id=r.mensagem_cliente_id ORDER BY a.id DESC LIMIT 100")
        return tela(request, "auditoria.html", diario=auditoria.relatorio_diario(s.banco), semanal=auditoria.melhoria_semanal(s.banco),
                    freq=auditoria.frequentes(s.banco, 7), avs=avs)

    @app.get("/admin/logs", response_class=HTMLResponse)
    def logs(request: Request):
        _exigir(request)
        fal = s.banco.todos("SELECT * FROM falhas ORDER BY id DESC LIMIT 200")
        sai = s.banco.todos("SELECT id, destino, alvo, status, real, tentativas, erro, criada_em FROM saida ORDER BY id DESC LIMIT 100")
        return tela(request, "logs.html", fal=fal, sai=sai)

    @app.get("/admin/exportar.csv")
    def exportar(request: Request, dias: int = 30):
        _exigir(request)
        return Response(auditoria.conversas_csv(s.banco, dias), media_type="text/csv",
                        headers={"Content-Disposition": "attachment; filename=conversas.csv"})

    @app.get("/admin/eventos")
    async def eventos_admin(request: Request):
        _exigir(request)
        inicio = (s.banco.um("SELECT max(id) m FROM eventos")["m"] or 0)

        async def gerar():
            ultimo = inicio
            for _ in range(900):
                for e in s.banco.todos("SELECT * FROM eventos WHERE id>? ORDER BY id LIMIT 50", (ultimo,)):
                    ultimo = e["id"]
                    yield f"event: {e['tipo']}\ndata: {e['dados']}\n\n"
                await asyncio.sleep(1)
        return StreamingResponse(gerar(), media_type="text/event-stream")

    @app.get("/admin/static/{nome}")
    def estatico(nome: str):
        arq = Path(__file__).parent / "admin" / "static" / Path(nome).name
        if not arq.exists():
            raise HTTPException(404)
        return FileResponse(arq)

    return app


CAMPOS_EDITAVEIS = {
    "atendimento.nome_assistente": "texto", "atendimento.saudacao": "texto", "atendimento.estilo": "texto",
    "atendimento.mensagem_encaminhamento": "texto", "atendimento.mensagem_fila": "texto",
    "coleta.frequencia_min": "json", "atendimento.mostrar_fontes": "json", "atendimento.verificar_antes": "json",
    "atendimento.registrar_conversas": "json", "atendimento.encaminhar_sem_resposta": "json", "atendimento.permitir_humano": "json",
    "pesquisa.trechos": "json", "ia.comando": "json", "ia.verificador_ia": "json", "modo": "texto",
}


def _lista_conversas(s: Servico, q: str, canal: str, estado: str, limite: int) -> list[dict]:
    sql = ("SELECT c.*, (SELECT texto FROM mensagens WHERE conversa_id=c.id AND autor='cliente' ORDER BY id DESC LIMIT 1) ultima, "
           "(SELECT status FROM respostas WHERE conversa_id=c.id ORDER BY id DESC LIMIT 1) ultimo_status FROM conversas c WHERE c.canal!='teste'")
    params: list = []
    if q:
        ids = [r["id"] for r in s.banco.todos("SELECT id FROM mensagens_fts WHERE mensagens_fts MATCH ? LIMIT 500", (_fts_q(q),))]
        if not ids:
            return []
        sql += f" AND c.id IN (SELECT conversa_id FROM mensagens WHERE id IN ({','.join('?' * len(ids))}))"
        params += ids
    if canal:
        sql += " AND c.canal=?"
        params.append(canal)
    if estado == "andamento":
        sql += " AND c.estado NOT IN ('encerrado') AND c.atualizada_em >= datetime('now','-1 hour')"
    elif estado:
        sql += " AND c.estado=?"
        params.append(estado)
    sql += " ORDER BY c.atualizada_em DESC LIMIT ?"
    params.append(limite)
    return s.banco.todos(sql, params)


def _fts_q(q: str) -> str:
    termos = [t for t in q.replace('"', " ").split() if t]
    return " ".join(f'"{t}"' for t in termos) or '""'


# --- tarefas de fundo ----------------------------------------------------------
async def _loop_saida(s: Servico):
    def enviar_wa(alvo, payload):
        if s.whatsapp is None:
            raise RuntimeError("WhatsApp desligado")
        s.whatsapp.enviar(alvo, payload["texto"])
    while True:
        try:
            await asyncio.to_thread(filas.processar, s.banco, s.cfg.get("modo", "teste"), {"whatsapp": enviar_wa}, 50, s.atendimento.falha_entrega)
        except Exception as e:
            s.banco.falha("operacional", "fila", repr(e))
        await asyncio.sleep(3)


async def _loop_coleta(s: Servico):
    await asyncio.sleep(5)
    while True:
        try:
            await asyncio.to_thread(atualizar, s.banco, s.cfg, None, "agendada")
        except Exception as e:
            if s.telegram:
                try:
                    s.telegram.alertar(f"atualização do site falhou: {e}")
                except Exception:
                    pass
        await asyncio.sleep(max(5, int(s.cfg.get("coleta", {}).get("frequencia_min", 60))) * 60)


async def _loop_pendentes(s: Servico):
    voltas = 0
    while True:
        await asyncio.sleep(60)
        voltas += 1
        if voltas % 1440 == 1:
            try:
                await asyncio.to_thread(auditoria.aplicar_retencao, s.banco, int(s.cfg.get("retencao", {}).get("conversas_dias", 180)))
            except Exception as e:
                s.banco.falha("operacional", "retencao", repr(e))
        try:
            await asyncio.to_thread(s.atendimento.reenviar_pendentes)
        except Exception as e:
            s.banco.falha("operacional", "telegram", f"reenviar pendentes: {e}")
