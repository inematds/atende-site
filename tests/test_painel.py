"""Painel administrativo, configuração com quarentena, avaliação, relatórios, modos e saúde."""
import httpx
from fastapi.testclient import TestClient

from app import auditoria, filas
from app.api import criar_app
from app.whatsapp import Meta


def _logado(kit):
    cli = TestClient(criar_app(kit.s, tarefas=False))
    r = cli.post("/admin/login", data={"senha": "senha-teste"}, follow_redirects=False)
    assert r.status_code == 303 and "atende_admin" in r.cookies
    return cli


def _csrf(cli, pagina="/admin/config"):
    html = cli.get(pagina).text
    return html.split('name="csrf" value="', 1)[1].split('"', 1)[0]


def test_admin_exige_login(kit):
    cli = TestClient(criar_app(kit.s, tarefas=False))
    for rota in ["/admin", "/admin/conversas", "/admin/base", "/admin/config", "/admin/logs", "/admin/exportar.csv", "/admin/testar"]:
        r = cli.get(rota, follow_redirects=False)
        assert r.status_code in (401, 303), rota
    assert cli.post("/admin/login", data={"senha": "errada"}, follow_redirects=False).headers["location"].endswith("erro=1")


def test_paginas_do_painel_abrem(kit):
    kit.atualizar()
    kit.modelo.quando("carga horária", "respondido", "O Python tem 40 horas.", ["Carga horária: 40 horas"])
    kit.perguntar("Qual a carga horária do Python?")
    kit.perguntar("Vocês têm estacionamento?", ref="b")
    cli = _logado(kit)
    for rota in ["/admin", "/admin?dias=7", "/admin/conversas", "/admin/conversas?q=estacionamento", "/admin/andamento", "/admin/conversa/1",
                 "/admin/encaminhados", "/admin/sem-resposta", "/admin/base", "/admin/base?q=preço", "/admin/paginas", "/admin/testar",
                 "/admin/config", "/admin/auditoria", "/admin/logs"]:
        r = cli.get(rota)
        assert r.status_code == 200, (rota, r.text[:300])
    assert "estacionamento" in cli.get("/admin/conversas?q=estacionamento").text
    assert "Nenhuma conversa" not in cli.get("/admin").text          # visão geral lista as recentes
    assert "python.html" in cli.get("/admin/conversa/1").text   # fonte visível
    csv = cli.get("/admin/exportar.csv")
    assert csv.status_code == 200 and csv.text.startswith("conversa_id,canal")


def test_csrf_obrigatorio(kit):
    cli = _logado(kit)
    r = cli.post("/admin/config", data={"campo": "atendimento.saudacao", "valor": "Oi!", "csrf": "falso"})
    assert r.status_code == 403


def test_config_simples_vale_na_hora_e_motor_vai_para_quarentena(kit):
    cli = _logado(kit)
    tok = _csrf(cli)
    cli.post("/admin/config", data={"campo": "atendimento.saudacao", "valor": "Oi! Pergunte sobre nossos cursos.", "csrf": tok})
    assert kit.cfg["atendimento"]["saudacao"] == "Oi! Pergunte sobre nossos cursos."
    estilo_antes = kit.cfg["atendimento"]["estilo"]
    cli.post("/admin/config", data={"campo": "atendimento.estilo", "valor": "Muito formal", "csrf": tok})
    assert kit.cfg["atendimento"]["estilo"] == estilo_antes                     # produção não mudou
    m = kit.banco.um("SELECT * FROM config_mudancas WHERE campo='atendimento.estilo'")
    assert m["status"] == "quarentena"
    assert kit.s.overrides(True)["atendimento.estilo"] == "Muito formal"        # Testar IA já usa
    cli.post(f"/admin/config/{m['id']}/aprovar", data={"csrf": tok})
    assert kit.cfg["atendimento"]["estilo"] == "Muito formal"


def test_producao_exige_al4(kit):
    cli = _logado(kit)
    tok = _csrf(cli)
    r = cli.post("/admin/config", data={"campo": "modo", "valor": "producao", "csrf": tok}, follow_redirects=False)
    assert "AL4" in r.headers["location"] or "AL4" in cli.get(r.headers["location"]).text
    assert kit.cfg["modo"] == "teste"
    cli.post("/admin/aprovar-al4", data={"quem": "Dono", "nota": "homologação conferida", "csrf": tok})
    cli.post("/admin/config", data={"campo": "modo", "valor": "producao", "csrf": tok})
    assert kit.cfg["modo"] == "producao"


def test_avaliacao_manual_alimenta_auditoria_sem_mudar_base(kit):
    kit.atualizar()
    kit.modelo.quando("carga horária", "respondido", "O Python tem 40 horas.", ["Carga horária: 40 horas"])
    kit.perguntar("Qual a carga horária do Python?")
    blocos_antes = kit.banco.um("SELECT count(*) n FROM blocos")["n"]
    cli = _logado(kit)
    tok = _csrf(cli, "/admin/conversa/1")
    rid = kit.banco.um("SELECT id FROM respostas")["id"]
    cli.post(f"/admin/avaliar/{rid}", data={"rotulo": "incompleta", "esperada": "40 horas, aulas gravadas", "csrf": tok})
    assert kit.banco.um("SELECT rotulo FROM avaliacoes")["rotulo"] == "incompleta"
    assert "Avaliação humana: incompleta" in auditoria.melhoria_semanal(kit.banco)
    assert kit.banco.um("SELECT count(*) n FROM blocos")["n"] == blocos_antes


def test_testar_ia_nao_envolve_cliente_nem_telegram(kit):
    kit.atualizar()
    cli = _logado(kit)
    tok = _csrf(cli, "/admin/testar")
    r = cli.post("/admin/testar", data={"pergunta": "Vocês têm estacionamento?", "csrf": tok})
    assert r.status_code == 200 and "encaminhar" in r.text
    assert kit.tg.enviadas() == []
    assert kit.banco.um("SELECT count(*) n FROM saida")["n"] == 0


def test_relatorios_frequentes_e_ausentes(kit):
    kit.atualizar()
    for i, q in enumerate(["Tem desconto para empresas?", "Tem desconto à vista?", "Vocês têm estacionamento?"]):
        kit.perguntar(q, ref=f"r{i}")
    aus = {a["tema"]: a["perguntas"] for a in auditoria.ausentes(kit.banco)}
    assert aus.get("Desconto") == 2
    assert dict(auditoria.frequentes(kit.banco)).get("Desconto") == 2
    assert "Informações ausentes" in auditoria.relatorio_diario(kit.banco)


def test_modo_teste_nunca_envia_de_verdade(kit):
    kit.atualizar()
    kit.perguntar("Vocês têm estacionamento?", ref="5541900000000", canal="whatsapp")
    chamou = []
    filas.processar(kit.banco, "teste", {"whatsapp": lambda a, p: chamou.append(a)})
    assert chamou == []
    assert kit.banco.um("SELECT count(*) n FROM saida WHERE real=1")["n"] == 0


def test_saude_e_pronto(kit):
    cli = TestClient(criar_app(kit.s, tarefas=False))
    assert cli.get("/saude").json() == {"ok": True}
    assert cli.get("/pronto").status_code == 503          # base vazia
    kit.atualizar()
    p = cli.get("/pronto")
    assert p.status_code == 200 and p.json()["pronto"] is True and p.json()["blocos_ativos"] >= 6


def test_widget_e_demo_servidos(kit):
    cli = TestClient(criar_app(kit.s, tarefas=False))
    assert "EventSource" in cli.get("/widget/chat.js").text
    assert cli.get("/widget/chat.css").status_code == 200
    assert "widget/chat.js" in cli.get("/demo").text


def test_meta_cloud_api_assinatura_e_midia(kit):
    kit.atualizar()
    kit.cfg["whatsapp"]["meta"].update({"app_secret": "app-sec", "verify_token": "vt", "phone_number_id": "123", "access_token": "tok"})
    enviados = []
    kit.s.whatsapp = Meta(kit.cfg, httpx.Client(transport=httpx.MockTransport(lambda r: (enviados.append(r), httpx.Response(200, json={}))[1])), api="http://meta.falso")
    cli = TestClient(criar_app(kit.s, tarefas=False))
    assert cli.get("/webhook/whatsapp?hub.mode=subscribe&hub.verify_token=vt&hub.challenge=42").text == "42"
    assert cli.get("/webhook/whatsapp?hub.mode=subscribe&hub.verify_token=x&hub.challenge=42").status_code == 403
    import hashlib, hmac, json
    corpo = json.dumps({"entry": [{"changes": [{"value": {"messages": [{"from": "5541911112222", "id": "wamid.1", "type": "image"}]}}]}]}).encode()
    sig = "sha256=" + hmac.new(b"app-sec", corpo, hashlib.sha256).hexdigest()
    assert cli.post("/webhook/whatsapp", content=corpo, headers={"x-hub-signature-256": "sha256=errada"}).status_code == 401
    assert cli.post("/webhook/whatsapp", content=corpo, headers={"x-hub-signature-256": sig}).status_code == 200
    ia = kit.banco.um("SELECT texto FROM mensagens WHERE autor='ia'")
    assert ia["texto"] == kit.cfg["atendimento"]["mensagem_midia"]       # mídia: informa a limitação
    kit.s.whatsapp.enviar("5541911112222", "teste")
    assert enviados and enviados[-1].url.path == "/123/messages"


def test_ssrf_bloqueia_endereco_interno():
    import pytest
    from app.coletor.seguranca import Recusado, checar_url
    for u in ["http://127.0.0.1/", "http://169.254.169.254/latest/meta-data", "http://10.0.0.1/", "file:///etc/passwd", "http://user:pw@example.com/"]:
        with pytest.raises(Recusado):
            checar_url(u, permitir_local=False)


def test_backup_e_restauracao(kit, tmp_path):
    kit.atualizar()
    destino = kit.banco.backup(tmp_path / "bk" / "a.db")
    from app.database import Banco
    b2 = Banco(destino)
    assert b2.um("SELECT count(*) n FROM blocos WHERE ativo=1")["n"] >= 6


def test_retencao_apaga_conversas_antigas(kit):
    kit.atualizar()
    kit.perguntar("Vocês têm estacionamento?", ref="velho")
    kit.banco.x("UPDATE conversas SET atualizada_em='2020-01-01T00:00:00+00:00', estado='encerrado'")
    assert auditoria.aplicar_retencao(kit.banco, 180) == 1
    assert kit.banco.um("SELECT count(*) n FROM mensagens")["n"] == 0
    assert kit.banco.um("SELECT cliente_ref FROM conversas")["cliente_ref"].startswith("apagado-")
