# Instalação

## Requisitos
Linux com Python 3.11+ (ou Docker com Compose), um domínio com HTTPS e um CLI de IA autenticado pela assinatura (`claude` ou `codex`) no mesmo servidor.

## Com Docker
```bash
git clone https://github.com/inematds/atende-site.git && cd atende-site
cp .env.example .env && chmod 600 .env
python3 -c "import secrets;print(secrets.token_hex(32))"   # cole em SESSAO_SEGREDO
nano .env config.yaml
docker compose up -d --build
docker compose exec atende-site python -m app.cli coletar
curl -s 127.0.0.1:8080/pronto
```
O CLI de IA precisa existir dentro do container. O caminho mais simples é rodar sem Docker (abaixo) quando a IA for pela assinatura do servidor.

## Sem Docker (systemd)
```bash
sudo useradd -r -m -d /opt/atende-site atende
sudo -u atende git clone https://github.com/inematds/atende-site.git /opt/atende-site
cd /opt/atende-site && sudo -u atende python3 -m venv .venv && sudo -u atende .venv/bin/pip install -r requirements.txt
sudo -u atende cp .env.example .env && sudo chmod 600 .env   # preencher
sudo cp services/atende-site.service services/atende-site-backup.* /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now atende-site atende-site-backup.timer
```

## Proxy HTTPS (Nginx)
```nginx
location / {
    proxy_pass http://127.0.0.1:8080;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_buffering off;              # SSE do painel e do widget
    proxy_read_timeout 1h;
}
```
O proxy precisa repassar os headers `X-Telegram-Bot-Api-Secret-Token` e `X-Hub-Signature-256`.

## Atualizar a versão
`git pull && docker compose up -d --build` (ou `systemctl restart atende-site`). As migrações do banco rodam sozinhas ao iniciar.

## Integração com o que já existe no servidor
- **Roteador de motores** (troca de motor/conta quando a cota acaba): aponte `ia.comando` para ele e use `ia.campo_saida: texto` se ele devolver um envelope JSON.
- **Quarentena e aprovação**: mudanças de motor feitas no painel ficam em `config_mudancas` (status `quarentena`) até aprovação; a aprovação AL4 fica em `aprovacoes`.
- **Alertas**: `TELEGRAM_ALERTAS_ID` recebe falhas operacionais, separado do grupo comercial.
