# mcp-gmail

Servidor MCP (FastMCP) que lee la bandeja de entrada de una cuenta Gmail y
descarga los adjuntos de contratos permitidos a una carpeta local, para que
`mcp-server` los procese después mediante `tool_batch_contracts`.

Es el tercer proyecto hermano del sistema GLPI MCP, junto con `mcp-client`
(proxy REST) y `mcp-server` (procesamiento GLPI).

## Tools MCP expuestas

| Tool | Propósito |
|---|---|
| `fetch_latest_unread` | Lee el correo no leído más antiguo, descarga adjuntos pdf/doc/docx/txt a `ATTACHMENT_DEST_FOLDER`. **No marca como leído.** |
| `mark_as_read` | Marca un `email_id` como leído. Se llama tras el procesamiento. |

## Arquitectura

Hexagonal (Ports & Adapters):

```
src/glpi_mcp_gmail/
├── domain/              # modelos + ports (sin dependencias externas)
├── application/         # use cases
├── infrastructure/
│   ├── gmail/           # OAuth + Google API client
│   └── storage/         # filesystem local
├── tools/               # driving adapters MCP
├── config/              # pydantic-settings
└── server.py            # composition root
```

## Setup

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"

cp .env.example .env
# Editar .env: GMAIL_ACCOUNT, rutas a credentials, destino de adjuntos, etc.
```

## Credenciales Google

Las credenciales son tipo **Aplicación Web** (no Desktop). Coloca el JSON
descargado de Google Cloud Console en `credentials/client_secret.json`.

El fichero `credentials/token.json` (refresh_token + access_token persistentes)
se genera la primera vez que se completa el flujo OAuth — se implementa en el
PR 2 de esta feature.

Ambos ficheros están en `.gitignore` y no deben subirse al repositorio.

## Ejecución

```bash
python -m glpi_mcp_gmail.server
# o vía entry point
glpi-mcp-gmail
```

Por defecto escucha en `0.0.0.0:8082` con transporte `streamable-http`.

## Estado del desarrollo

Este proyecto está en construcción por PRs sobre la rama `send_email`:

- ✅ **PR 1** — Bootstrap FastMCP + hexagonal
- ⏳ PR 2 — OAuth flow + persistencia refresh_token
- ⏳ PR 3 — Implementación real de `fetch_latest_unread` y `mark_as_read` + tests
