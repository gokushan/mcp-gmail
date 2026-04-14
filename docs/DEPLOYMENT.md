# Despliegue de `mcp-gmail`

Guía para arrancar, verificar y detener el servidor MCP que expone las tools
`fetch_latest_unread` y `mark_as_read`.

Puerto por defecto: **8082** · Transporte: **streamable-http** · Endpoint MCP: **`http://localhost:8082/mcp`**

---

## 1. Requisitos

- Python ≥ 3.10
- Linux / macOS (probado en Linux 6.17)
- El puerto 8082 libre

---

## 2. Primera instalación

```bash
cd /home/gokushan/mcp-project/mcp-gmail

# Entorno virtual aislado
python3 -m venv .venv

# Instalación en modo editable con extras de desarrollo
.venv/bin/pip install -e ".[dev]"
```

---

## 3. Configuración del `.env`

```bash
cp .env.example .env
```

Variables mínimas que deben estar presentes en `.env`:

| Variable | Valor recomendado | Descripción |
|---|---|---|
| `GMAIL_ACCOUNT` | `administracioncontratoscsa@gmail.com` | Cuenta Gmail monitorizada |
| `GMAIL_CLIENT_SECRET_PATH` | `./credentials/client_secret.json` | OAuth client secret (Aplicación Web) |
| `GMAIL_TOKEN_PATH` | `./credentials/token.json` | Refresh token persistente (se crea en PR 2) |
| `GMAIL_OAUTH_REDIRECT_URI` | `http://localhost:8000/oauth/gmail/callback` | Debe coincidir con Google Cloud Console |
| `ATTACHMENT_DEST_FOLDER` | `/home/gokushan/Documentos/batch` | Donde se escriben los adjuntos descargados |
| `ALLOWED_EXTENSIONS` | `pdf,doc,docx,txt` | Extensiones a procesar |
| `MCP_HOST` | `0.0.0.0` | Interfaz de red (0.0.0.0 = todas) |
| `MCP_PORT` | `8082` | Puerto del servidor MCP |

> **Importante:** `credentials/client_secret.json` lo descargas de
> [Google Cloud Console](https://console.cloud.google.com/apis/credentials) con
> tipo **Aplicación Web** y lo colocas manualmente en `credentials/`. Este
> fichero está en `.gitignore` y nunca debe subirse al repositorio.

---

## 4. Autorización OAuth (one-time)

Antes del primer arranque en una máquina nueva hay que autorizar la
aplicación contra Gmail para obtener el `refresh_token`. Esto se hace **una
sola vez**: el refresh_token queda en `credentials/token.json` y el
servidor lo reutiliza/refresca solo a partir de ese momento.

### 4.1 Requisitos previos

- `credentials/client_secret.json` descargado (Aplicación Web, no Desktop).
- `GMAIL_OAUTH_REDIRECT_URI` del `.env` coincide **exactamente** con uno de
  los URIs autorizados en Google Cloud Console.
- El puerto del redirect URI (por defecto **8000**) está **libre** durante
  la autorización. Si `mcp-client` está corriendo ahí, **párralo** durante
  los ~30 segundos que dura el flujo.
- Un navegador disponible en la máquina.

### 4.2 Ejecutar el bootstrap

```bash
cd /home/gokushan/mcp-project/mcp-gmail
.venv/bin/python scripts/bootstrap_oauth.py
```

Flujo esperado:

1. El script lanza un servidor HTTP temporal en `localhost:8000`.
2. Abre el navegador en la pantalla de consentimiento de Google.
3. Inicias sesión con **`administracioncontratoscsa@gmail.com`** y autorizas el scope `gmail.modify`.
4. Google redirige al servidor temporal, éste captura el `code`, lo
   intercambia por tokens y escribe `credentials/token.json` con permisos `0600`.
5. El servidor temporal se cierra y el script termina.

Salida esperada (resumida):

```
=== mcp-gmail OAuth bootstrap ===

  client_secret: credentials/client_secret.json
  token (out):   credentials/token.json
  redirect_uri:  http://localhost:8000/oauth/gmail/callback
  scope:         https://www.googleapis.com/auth/gmail.modify

Starting local callback server on port 8000 (path: /oauth/gmail/callback)...
Please visit this URL to authorize: https://accounts.google.com/o/oauth2/...
Authorization complete. You can close this tab.

=== Success ===
Token saved to: credentials/token.json
refresh_token present — future runs will refresh silently.
```

### 4.3 Cuándo tengo que re-ejecutar el bootstrap

- Si **revocas el acceso** en https://myaccount.google.com/permissions.
- Si **cambias los scopes** en `.env` (`GMAIL_OAUTH_SCOPE`).
- Si se pierde/corrompe `credentials/token.json`.
- Si la app está en **modo "Testing"** en Google Cloud Console: Google
  invalida los `refresh_token` a los 7 días (publicar a "Production" o
  reautorizar semanalmente).
- Si Google invalida el refresh_token por inactividad prolongada
  (>6 meses sin usar) o por superarse el límite de 50 tokens activos por
  (cuenta, client_id).

La tabla completa de disparadores, el detalle del refresco automático en
runtime y un snippet para verificar el estado del token están en
[`OAUTH.md`](OAUTH.md).

### 4.4 Troubleshooting del bootstrap

| Síntoma | Causa | Solución |
|---|---|---|
| `Address already in use` al arrancar el callback | Puerto 8000 ocupado (típicamente mcp-client) | Parar el servicio que usa :8000 mientras dura el bootstrap |
| `Error: redirect_uri_mismatch` en el navegador | La URL en `.env` no está registrada en Google Cloud | Añadir exactamente `http://localhost:8000/oauth/gmail/callback` en "Authorized redirect URIs" |
| `WARNING: no refresh_token returned` | El cliente ya había sido autorizado antes sin `access_type=offline` forzado | Revocar acceso en https://myaccount.google.com/permissions y re-ejecutar |
| `invalid_client` | `client_secret.json` no corresponde al proyecto correcto o es de tipo Desktop | Re-descargar credenciales tipo "Aplicación Web" |

---

## 5. Arranque

### 5.1 Modo foreground (desarrollo)

```bash
cd /home/gokushan/mcp-project/mcp-gmail
.venv/bin/python -m glpi_mcp_gmail.server
```

Salida esperada:

```
╭──────────────────────────────────────────────────────────────────────────────╮
│                                FastMCP 3.2.3                                 │
│                  🖥  Server:      GLPI MCP Gmail, 3.2.3                       │
╰──────────────────────────────────────────────────────────────────────────────╯

INFO  Starting MCP server 'GLPI MCP Gmail' with transport 'streamable-http'
      on http://0.0.0.0:8082/mcp
INFO  Uvicorn running on http://0.0.0.0:8082 (Press CTRL+C to quit)
```

Paro con `Ctrl+C`.

Si todavía no has ejecutado `scripts/bootstrap_oauth.py`, verás además una
línea `WARNING  Gmail OAuth not initialized: Token file not found at ...`.
El servidor arranca igualmente y publica las tools, pero cualquier llamada
real fallará con un `RuntimeError` explicando que hay que correr el bootstrap.

### 5.2 Modo background (para dejarlo corriendo)

```bash
cd /home/gokushan/mcp-project/mcp-gmail
nohup .venv/bin/python -m glpi_mcp_gmail.server \
      > /tmp/mcp-gmail.log 2>&1 &
echo $! > /tmp/mcp-gmail.pid
```

- Logs: `tail -f /tmp/mcp-gmail.log`
- Parar: `kill $(cat /tmp/mcp-gmail.pid)`

### 5.3 Entry point instalado

`pip install -e .` registra el comando `glpi-mcp-gmail`:

```bash
.venv/bin/glpi-mcp-gmail
```

### 5.4 Cambiar puerto puntualmente

Override por variable de entorno (tiene prioridad sobre `.env`):

```bash
MCP_PORT=9090 .venv/bin/python -m glpi_mcp_gmail.server
```

---

## 6. Verificación post-despliegue

### 6.1 Puerto escuchando

```bash
ss -tlnp | grep 8082
```

Debes ver una línea con `LISTEN 0 2048 0.0.0.0:8082 ... users:(("python",pid=...,fd=6))`.

### 6.2 El endpoint MCP responde

> ⚠️ **`http://localhost:8082/mcp` NO muestra una página web.** Es un endpoint
> JSON-RPC sobre HTTP que solo responde a POST con cabeceras concretas. Abrirlo
> en el navegador devuelve `405 Method Not Allowed` o similar — es lo esperado.

**Test rápido de handshake + lista de tools:**

```bash
# 1) initialize (captura la session-id devuelta en la cabecera)
SESSION=$(curl -s -D - -o /dev/null \
  -X POST http://localhost:8082/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize",
       "params":{"protocolVersion":"2024-11-05","capabilities":{},
                 "clientInfo":{"name":"curl","version":"1"}}}' \
  | grep -i '^mcp-session-id:' | awk '{print $2}' | tr -d '\r')
echo "session=$SESSION"

# 2) notifications/initialized (cierra el handshake)
curl -s -X POST http://localhost:8082/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -H "mcp-session-id: $SESSION" \
  -d '{"jsonrpc":"2.0","method":"notifications/initialized"}'

# 3) tools/list — debe devolver fetch_latest_unread y mark_as_read
curl -s -X POST http://localhost:8082/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -H "mcp-session-id: $SESSION" \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}'
```

### 6.3 MCP Inspector (interfaz gráfica, recomendado para inspeccionar)

```bash
npx @modelcontextprotocol/inspector
```

En el Inspector configura:

- **Transport Type:** Streamable HTTP
- **URL:** `http://localhost:8082/mcp`

Verás las dos tools listadas. Al invocarlas, mientras estén en estado PR 1 (sin
lógica), devolverán `NotImplementedError` — es el comportamiento esperado hasta
completar los PRs 2 (OAuth) y 3 (implementación).

### 6.4 Smoke test Python local

Sin pasar por la red, verifica que las tools están registradas:

```bash
.venv/bin/python -c "
import asyncio
from glpi_mcp_gmail import server
async def go():
    for t in await server.mcp.list_tools():
        print(' -', t.name)
asyncio.run(go())
"
```

---

## 7. Estado actual (PR 2 completado)

| Capacidad | Estado |
|---|---|
| Servidor arranca en :8082 | ✅ Funciona |
| Tools visibles vía MCP | ✅ Funciona |
| Flujo OAuth Gmail + bootstrap | ✅ Funciona (sección 4) |
| Refresh automático de access_token | ✅ Funciona |
| Invocar `fetch_latest_unread` | ❌ Lanza `NotImplementedError` (PR 3) |
| Invocar `mark_as_read` | ❌ Lanza `NotImplementedError` (PR 3) |

---

## 7. Integración como servicio systemd (opcional, producción)

Crear `/etc/systemd/system/mcp-gmail.service`:

```ini
[Unit]
Description=MCP Gmail Server (GLPI pipeline)
After=network.target

[Service]
Type=simple
User=gokushan
WorkingDirectory=/home/gokushan/mcp-project/mcp-gmail
EnvironmentFile=/home/gokushan/mcp-project/mcp-gmail/.env
ExecStart=/home/gokushan/mcp-project/mcp-gmail/.venv/bin/python -m glpi_mcp_gmail.server
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now mcp-gmail
sudo systemctl status mcp-gmail
journalctl -u mcp-gmail -f
```

---

## 8. Troubleshooting

| Síntoma | Causa probable | Solución |
|---|---|---|
| `Address already in use` | Otro proceso ocupa 8082 | `lsof -i :8082` y terminar, o cambiar `MCP_PORT` |
| `ModuleNotFoundError: glpi_mcp_gmail` | venv no activo o `pip install -e .` no ejecutado | Reinstalar en el venv correcto |
| `ValidationError: GMAIL_ACCOUNT field required` | Falta `.env` o variable | Copiar `.env.example` y rellenar |
| Inspector dice "connection refused" | Servidor no levantado o puerto bloqueado | `ss -tlnp \| grep 8082` |
| Tool devuelve `NotImplementedError` | Estado normal en PR 1 | Esperar PR 3 |

---

## 9. Referencias

- [FastMCP — framework del servidor](https://gofastmcp.com)
- [Especificación MCP](https://modelcontextprotocol.io)
- [Google Gmail API](https://developers.google.com/gmail/api)
- Código fuente: `src/glpi_mcp_gmail/server.py` (composition root)
