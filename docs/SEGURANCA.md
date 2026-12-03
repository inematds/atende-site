# Segurança e privacidade

- **Segredos** só no `.env` (fora do git, `chmod 600`). O painel mostra a configuração com segredos mascarados; logs não registram tokens.
- **Painel**: senha (`ADMIN_SENHA`), cookie assinado com HMAC, `HttpOnly`, `SameSite=Strict`, `Secure` fora do modo teste, validade de 12 h; todo POST exige token anti-CSRF.
- **Webhooks**: Telegram por `secret_token`; Meta por HMAC SHA-256 do corpo; Evolution por segredo na URL. Sem autenticação → 401.
- **Coletor**: só HTTP/HTTPS, só os domínios autorizados, bloqueio de IP interno (SSRF), redirecionamentos conferidos a cada salto (máx. 5), limite de tamanho por página, respeito ao `robots.txt` e `noindex`, nada de área com login.
- **Prompt injection**: pergunta e páginas entram no prompt como dados delimitados; o cliente não consegue fechar o delimitador; a resposta passa por verificação determinística (fonte real, trecho literal, números conferidos) e por um verificador independente.
- **Isolamento**: cada conversa do widget tem sessão + token aleatório; outro token não lê a conversa. O histórico enviado à IA é só o da própria conversa.
- **Abuso**: limite de 20 mensagens por minuto por sessão e de criação de sessões por IP; mensagens cortadas em 2.000 caracteres; o widget escreve tudo como texto (sem HTML).
- **LGPD**: dados mínimos (nome e contato só se o cliente informar); retenção em `retencao.conversas_dias`; relatórios de auditoria com e-mail e telefone mascarados (a exportação CSV do painel é completa e fica restrita ao login); o grupo de vendedores vê só os 4 últimos dígitos do WhatsApp.
- **Clientes não executam comandos** nem alteram configuração ou base: só o painel autenticado muda configurações, e o que afeta o motor passa por quarentena.
