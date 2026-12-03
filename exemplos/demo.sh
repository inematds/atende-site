#!/usr/bin/env bash
# atende-site — demonstração completa com um comando: o site de teste (Escola Exemplo, inventada)
# + o atendimento em modo TESTE (nada é enviado a cliente nenhum; Telegram e WhatsApp desligados).
#
#   ./exemplos/demo.sh            só neste computador  → http://127.0.0.1:18080/demo
#   ./exemplos/demo.sh --rede     também na rede local → http://<IP-da-máquina>:18080/demo
#   ./exemplos/demo.sh --rede --ip 192.168.1.50   escolhe o IP (máquina com mais de uma rede)
#
# Ctrl+C desliga os dois. Senha do painel: ADMIN_SENHA (padrão demo-local). Dados em .demo/ (apagáveis).
set -euo pipefail
cd "$(dirname "$0")/.."
RAIZ=$PWD
HOST=127.0.0.1; IP=127.0.0.1
while [ $# -gt 0 ]; do
  case "$1" in
    --rede) HOST=0.0.0.0; IP=$(hostname -I 2>/dev/null | awk '{print $1}'); IP=${IP:-127.0.0.1} ;;
    --ip) IP="$2"; shift ;;
    -h|--help) sed -n 2,9p "$0"; exit 0 ;;
    *) echo "opção desconhecida: $1" >&2; exit 2 ;;
  esac; shift
done
PORTA_SITE=${PORTA_SITE:-18765}; PORTA_APP=${PORTA_APP:-18080}
DEMO=$RAIZ/.demo; rm -rf "$DEMO/site"; mkdir -p "$DEMO/dados"
cp -r tests/site_teste "$DEMO/site"
sed -i "s#http://127.0.0.1:PORTA#http://$IP:$PORTA_SITE#g" "$DEMO/site/sitemap.xml"
sed "s#url: \"http://127.0.0.1:18765/\"#url: \"http://$IP:$PORTA_SITE/\"#" exemplos/config.demo.yaml > "$DEMO/config.yaml"

export ATENDE_CONFIG=$DEMO/config.yaml ATENDE_DADOS=$DEMO/dados
export ADMIN_SENHA=${ADMIN_SENHA:-demo-local}
export SESSAO_SEGREDO=${SESSAO_SEGREDO:-$(python3 -c 'import secrets;print(secrets.token_hex(16))')}

python3 -m http.server --bind "$HOST" "$PORTA_SITE" -d "$DEMO/site" >/dev/null 2>&1 &
PID_SITE=$!; PID_APP=
desligar() {   # o servidor espera os chats abertos fecharem; após 2 s, força
  trap - EXIT INT TERM; kill $PID_SITE $PID_APP 2>/dev/null
  for _ in 1 2 3 4; do kill -0 $PID_APP 2>/dev/null || break; sleep 0.5; done
  kill -9 $PID_APP 2>/dev/null; wait 2>/dev/null; echo; echo "demonstração desligada"; }
trap desligar EXIT; trap 'exit 130' INT TERM
sleep 1
./atende migrar
echo "lendo o site de teste…"; ./atende coletar
cat <<EOF

  Demonstração no ar (modo TESTE: nada sai para cliente nenhum)
  Chat do cliente : http://$IP:$PORTA_APP/demo
  Painel          : http://$IP:$PORTA_APP/admin   (senha: $ADMIN_SENHA)
  Site de teste   : http://$IP:$PORTA_SITE/
  Pergunte no chat: "Quanto custa o curso de Python?" e "Tem desconto para empresas?"
  Ctrl+C desliga.

EOF
./atende serve --host "$HOST" --porta "$PORTA_APP" &
PID_APP=$!
wait $PID_APP
