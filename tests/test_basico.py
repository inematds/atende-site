from app.pesquisa import buscar


def test_coleta_e_busca(kit):
    r = kit.atualizar()
    assert r["status"] == "ok" and r["novas"] >= 6, r
    urls = {p["url"] for p in kit.banco.todos("SELECT url FROM paginas WHERE status='ativa'")}
    assert not any("/admin/" in u for u in urls), urls
    textos = " ".join(b["texto"] for b in kit.banco.todos("SELECT texto FROM blocos WHERE ativo=1"))
    assert "nao-deve-aparecer" not in textos and "Usamos cookies" not in textos
    assert "Preço: R$ 497,00" in textos
    rec = buscar(kit.banco, kit.cfg, "quanto custa o curso de python?")
    assert any("497" in b["texto"] for b in rec), [b["texto"][:80] for b in rec]
