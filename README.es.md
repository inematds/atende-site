# atende-site

[![atende-site](guia/assets/banner-es.jpg)](https://inematds.github.io/atende-site/guia/es/)

**[🇧🇷 Português](README.md) · 🇺🇸 [English](README.en.md) · 🇪🇸 Español**

## Qué es

Tu cliente pregunta en el chat del sitio o por WhatsApp y recibe la respuesta al instante, **sacada solo de lo que está escrito en tu sitio**, con el enlace de la página que lo prueba. Cuando el sitio no tiene la respuesta, atende-site no inventa: pasa la duda al grupo de los vendedores en Telegram, y la respuesta del vendedor vuelve al cliente por el mismo canal. Un panel muestra las conversaciones, lo que faltó en el sitio y te deja evaluar cada respuesta antes de soltar la atención por sí sola. Corre en tu servidor (Python, SQLite, Docker opcional); la IA es cualquier CLI de suscripción, como `claude -p`.

📖 Guía: **https://inematds.github.io/atende-site/guia/es/** · 🛠️ Construir desde cero: [PLAYBOOK.md](PLAYBOOK.md) (en portugués)

🎬 Video: https://www.youtube.com/watch?v=9xVqYbea6P0 · Short: https://youtube.com/shorts/AVKWa2ZjYEo · en portugués
<!-- VIDEO: entra aqui o link do vídeo explicativo -->

## Empieza aquí (sin programar)

Abre Claude Code o Codex en una carpeta vacía y pega este pedido. La IA lo instala, lo prueba con tu sitio en modo prueba y te muestra el resultado antes de activar nada:

```text
Lee el repositorio https://github.com/inematds/atende-site (el README, el PLAYBOOK.md y la carpeta docs). Pregúntame la dirección del sitio de mi empresa y si quiero probar solo en mi computadora o en una VPS. Instálalo en una carpeta nueva, ejecuta las pruebas y muéstrame el resultado. Después recoge mi sitio en modo prueba (no se envía nada a ningún cliente), haz 10 preguntas que haría un cliente mío y muéstrame, en lenguaje simple, qué respondió, con la página de cada respuesta, y qué enviaría al vendedor por falta de información en el sitio. No actives WhatsApp, Telegram ni el modo producción, y no cambies nada en mi sitio, antes de mi sí.
```

## Cuánto cuesta

La guía y el kit son gratis. Necesitas Claude Pro (o superior) o ChatGPT de pago, y las respuestas de la IA gastan la cuota del plan. Para atender de verdad, suma un servidor, desde unos US$ 5 al mes (valor del 02/12/2026), y un dominio. El WhatsApp oficial cobra por conversación.

- **🧠 IA:** Instala el sistema, escribe las respuestas y revisa cada una. Son unas 2 llamadas por pregunta, y todas gastan la cuota de tu plan.
- **⚙️ Programa, sin IA:** Lee el sitio cada hora, busca los fragmentos, hace la primera revisión, muestra el panel y arma los reportes. Nada de eso gasta IA.
- **🔌 Servicio externo:** Telegram: gratis. WhatsApp oficial: Meta cobra por conversación, revisa el precio en el sitio oficial. Los dos son opcionales y vienen apagados.

## Qué incluye el kit

Este kit te ayuda a instalar en tu sitio y en WhatsApp un asistente que responde solo con lo que está escrito en tus páginas y pasa las demás preguntas a un vendedor. Para eso, recibes lo siguiente:

**Qué hace el asistente**

- **[Lector del sitio](app/coletor/coletor.py)**: vuelve a leer las páginas cada hora, guarda el texto y actualiza solo lo que cambió.
- **[Respuesta con prueba](app/verificador/__init__.py)**: verifica que el fragmento citado y los números aparezcan en la página. Si alguno no aparece, pasa la duda a un vendedor.
- **[Chat para tu sitio](widget/chat.js)**: abre una ventana de chat con el enlace a la página que se usó para responder. Lo agregas a tu sitio con una línea de código.
- **[Conexión con WhatsApp](app/whatsapp/__init__.py)**: recibe y responde mensajes de texto mediante un número de prueba o el servicio oficial de Meta.
- **[Grupo de los vendedores en Telegram](app/telegram/__init__.py)**: envía la duda al grupo con los botones Asumir y Cerrar, y hace llegar al cliente la respuesta del vendedor.
- **[Panel](app/admin/templates)**: te muestra las conversaciones y lo que faltó en el sitio, y te permite probar preguntas y evaluar respuestas.
- **[Informes diarios y semanales](app/auditoria/__init__.py)**: resume las conversaciones con los clientes y sugiere qué publicar en el sitio, sin hacer cambios por su cuenta.
- **[Instrucciones para la IA y sinónimos](prompts)**: incluye las reglas para la IA que responde y para la que verifica, además de una lista de palabras parecidas para la búsqueda.

**Qué incluye el kit**

- **[Demostración con una escuela ficticia](exemplos/demo.sh)**: pone en marcha un sitio de ejemplo, el chat y el panel en modo de prueba, sin enviar nada a los clientes. Requiere que ya tengas el sistema instalado.
- **[Pruebas del sistema y evaluación de 40 preguntas](scripts/avaliar.py)**: comprueba que se cumplan las reglas del sistema y mide cuántas preguntas responde bien la IA en el sitio de ejemplo. La evaluación consume parte de la cuota de tu suscripción.
- **[Playbook de implementación (en portugués)](PLAYBOOK.md)**: te guía desde una carpeta vacía hasta poner el sistema en producción, con instrucciones listas para usar con la IA y una verificación en cada paso.
- **[Manuales y archivos para el servidor](docs)**: explica cómo instalar el sistema, configurar los canales y protegerlo, e incluye archivos para iniciar el servicio y hacer una copia de seguridad diaria de los datos.

---

## Instalación técnica

### Qué hace

- **Lee el sitio solo** cada 60 minutos (sitemap, enlaces internos, `robots.txt`), guarda el texto original y las versiones, y solo reprocesa lo que cambió. Una página fuera de línea por un momento no desaparece de la base; una página eliminada (404/410) sale.
- **Responde solo con fuente.** La IA devuelve un JSON con la respuesta y el fragmento exacto de cada fuente. El código verifica: la fuente existe, fue recuperada ahora, está vigente, el fragmento está en el texto de la página y todo número citado aparece en ella. Después un segundo modelo vuelve a verificar. Si reprueba → va al humano.
- **No inventa precio, descuento ni condición.** Si preguntan lo que el sitio no dice → *"No encontré esa información en nuestro sitio. Encaminé tu duda a nuestro equipo."* (solo después de que Telegram confirme el envío).
- **Telegram de los vendedores:** botones **Asumir** y **Cerrar**, respuesta por *reply*. Un vendedor a la vez, solo los autorizados; la IA se queda callada mientras el humano atiende y vuelve cuando él cierra.
- **WhatsApp con proveedor intercambiable:** Evolution para pruebas (número separado), Cloud API oficial de Meta para producción. Los mensajes duplicados se ignoran; envío con reintento y aviso al vendedor si no se entrega.
- **Widget de una línea** en el sitio, con historial, fuentes clicables, reconexión y sesión aislada por cliente.
- **Panel `/admin`:** visión general, conversaciones en vivo, búsqueda en el historial, encaminados, sin respuesta, base de conocimiento, páginas, **Testar IA**, configuraciones (el cambio en el motor pasa por cuarentena), auditoría con evaluación manual, logs y exportación CSV.
- **Informes:** preguntas más frecuentes e **información ausente en el sitio** — qué publicar para que la atención resuelva sola.
- **Tres modos:** TESTE (nada sale), HOMOLOGAÇÃO (número y chat de prueba), PRODUÇÃO (solo con la aprobación AL4 registrada).

### El proceso, de principio a fin

| # | Paso | Comando | Quién |
|---|---|---|---|
| 1 | Instalar | `python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt` | 🧠 tú |
| 2 | Configurar el sitio y los secretos | editar `config.yaml` (`empresa.url`) y `cp .env.example .env` | 🧠 tú |
| 3 | Correr las pruebas | `.venv/bin/pytest -q` | ⚙️ script |
| 4 | Recolectar el sitio | `./atende coletar` | ⚙️ script |
| 5 | Preguntar por la terminal | `./atende perguntar "quanto custa o curso X?"` | 🤖 `claude -p` |
| 6 | Medir la calidad (§30) | `.venv/bin/python scripts/avaliar.py` → `docs/AVALIACAO.md` | 🤖 `claude -p` |
| 7 | Levantar el servicio | `./atende serve` (o `docker compose up -d --build`) | ⚙️ servicio |
| 8 | Conectar el widget en el sitio | `<script src="https://SEU-DOMINIO/widget/chat.js" async></script>` | 🧠 tú |
| 9 | Conectar Telegram y WhatsApp de prueba | `.env` + `telegram.enabled` / `whatsapp.enabled`, modo `homologacao` | 🧠 tú |
| 10 | Homologar (AL4) | conversar, evaluar en el panel, leer Auditoría y Sin respuesta | 🧠 tú |
| 11 | Aprobar e ir a producción | panel → Configurações → Registrar AL4 → modo `producao` | 🧠 tú |
| 12 | Rutina | actualización del sitio cada 60 min, cola de envío, reenvío a Telegram, backup diario | ⚙️ servicio/timer |

### Demostración

Levanta el sitio de prueba (Escuela Ejemplo, inventada, en `tests/site_teste`) y la atención en **modo de prueba**: nada se envía a ningún cliente, WhatsApp y Telegram quedan apagados. Requiere la instalación hecha (`.venv` y el motor de IA configurado).

```bash
./exemplos/demo.sh                  # solo en esta máquina
./exemplos/demo.sh --rede           # también en la red local (o en internet, en una VPS)
./exemplos/demo.sh --rede --ip 192.168.1.50   # elige la IP cuando la máquina tiene más de una red
ADMIN_SENHA='uma-senha-forte' ./exemplos/demo.sh --rede   # en una VPS: cambia la contraseña del panel
```

Imprime los enlaces: chat `http://<IP>:18080/demo`, panel `http://<IP>:18080/admin` (contraseña `demo-local`, o la de `ADMIN_SENHA`) y sitio de prueba `http://<IP>:18765/`. Ctrl+C apaga los dos. Los datos quedan en `.demo/` (fuera de git, se puede borrar). Puertos: `PORTA_APP` y `PORTA_SITE`. En una VPS, la demostración queda abierta en internet mientras esté encendida: apágala cuando termines.

### Instalar en un VPS limpio

```bash
git clone https://github.com/inematds/atende-site.git && cd atende-site
cp .env.example .env && chmod 600 .env     # preencha ADMIN_SENHA e SESSAO_SEGREDO
nano config.yaml                           # empresa.nome, empresa.url, modo
docker compose up -d --build               # porta 127.0.0.1:8080
curl -s 127.0.0.1:8080/pronto              # depois da primeira coleta: {"pronto": true, ...}
```

Publica por un proxy HTTPS (Nginx/Caddy) apuntando a `127.0.0.1:8080`, incluyendo `/api/`, `/widget/`, `/webhook/` y `/admin`. Sin Docker: `services/atende-site.service` (systemd) y `services/atende-site-backup.timer`. Detalles: [docs/INSTALACAO.md](docs/INSTALACAO.md) (en portugués).

### Operación

| Quiero… | Cómo |
|---|---|
| Cambiar el sitio atendido | `empresa.url` en el `config.yaml` y reiniciar; después `./atende coletar` |
| Actualizar la base ahora | `./atende coletar` o panel → Páginas → Atualizar agora |
| Ver las páginas recolectadas | `./atende paginas` o panel → Páginas |
| Probar preguntas sin cliente | `./atende perguntar "..."` o panel → Testar IA |
| Autorizar a un vendedor | `telegram.vendedores` en el `config.yaml` o `./atende vendedor add <telegram_id> --nome Ana` |
| Cambiar el modelo de IA | panel → Configurações (`ia.comando`, entra en cuarentena) o `config.yaml` |
| Reiniciar | `docker compose restart` o `systemctl restart atende-site` |
| Ver logs y colas | panel → Logs; `./atende fila`; `docker compose logs -f` |
| Recuperar después de una caída | nada: estados, cola de envío y encaminamientos quedan en la base y se retoman |
| Backup / restaurar | `./atende backup` · `./atende restaurar <arquivo>` (con el servicio detenido) |
| Informes | `./atende auditoria` (diario) · `./atende semanal` (propuestas) |

### Documentación

[Especificación](docs/ESPECIFICACAO.md) (en portugués) · [Instalación](docs/INSTALACAO.md) (en portugués) · [WhatsApp](docs/WHATSAPP.md) (en portugués) · [Telegram](docs/TELEGRAM.md) (en portugués) · [Seguridad y LGPD](docs/SEGURANCA.md) (en portugués) · [Monitoreo](docs/MONITORAMENTO.md) (en portugués) · [Evaluación medida](docs/AVALIACAO.md) (en portugués) · [Playbook](PLAYBOOK.md) (en portugués)

### Límites de esta versión

- WhatsApp solo texto (audio, imagen y documento reciben un aviso de limitación).
- Base SQLite: buena para un sitio y algunos cientos de conversaciones por día. Volumen mayor → Postgres + pgvector.
- Sin embeddings por defecto: la búsqueda es textual con sinónimos. Activa embeddings locales cuando tengas el modelo en el servidor.
- Las páginas que solo existen con JavaScript no se leen (Playwright no viene instalado).
- Que las pruebas pasen no garantiza el comportamiento futuro: homologa con tu sitio antes de producción.

## Licencia

MIT.
