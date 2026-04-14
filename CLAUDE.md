# CLAUDE.md

Este fichero proporciona guía a Claude Code (claude.ai/code) cuando trabaja
con código de este repositorio.

## Contexto del proyecto

**mcp-gmail** es un servidor FastMCP (tercer proyecto hermano del sistema
GLPI MCP) que expone dos tools para integrar Gmail en el pipeline:

| Tool | Propósito |
|------|-----------|
| `fetch_latest_unread` | Lee el email no leído más antiguo, descarga adjuntos `.pdf/.doc/.docx/.txt` a `ATTACHMENT_DEST_FOLDER`. No marca como leído. |
| `mark_as_read` | Marca un email concreto como leído (llamado por el orquestador tras procesar). |

El proyecto está **en construcción por PRs** sobre la rama `send_email`:

- ✅ PR 1 — Bootstrap FastMCP + hexagonal (hecho)
- ⏳ PR 2 — OAuth flow Google (Aplicación Web) + persistencia refresh_token
- ⏳ PR 3 — Implementación real de use cases + adapter Gmail + tests

Cuando retomes trabajo aquí, empieza por leer [`agents.md`](agents.md) para
el contexto general y luego mira en qué PR estamos.

## Arquitectura

Hexagonal estricta (Ports & Adapters), más formal que la de mcp-server:

```
src/glpi_mcp_gmail/
├── domain/              # Pydantic models + ABC ports (sin deps externas)
├── application/         # Use cases
├── infrastructure/
│   ├── gmail/           # OAuth + google-api-python-client (GmailApiAdapter)
│   └── storage/         # Filesystem local (LocalFileSystemStorage)
├── tools/               # Wrappers MCP que invocan use cases
├── config/              # pydantic-settings (Settings)
└── server.py            # Composition Root: wiring + mcp.run()
```

**Regla de oro de dependencias:** `domain` no importa nada del resto. Si te
ves añadiendo `from fastmcp` o `from googleapiclient` en `domain/`, algo va
mal — revisar el diseño.

## Desarrollo

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"

cp .env.example .env
# editar .env — mínimo GMAIL_ACCOUNT

# Arranque
.venv/bin/python -m glpi_mcp_gmail.server
# o
.venv/bin/glpi-mcp-gmail
```

Puerto por defecto: **8082** · Transporte: **streamable-http** · Endpoint: `http://localhost:8082/mcp`.

Ver [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) para despliegue completo,
systemd y troubleshooting.

## Comandos frecuentes

```bash
# Smoke test sin arrancar el servidor
.venv/bin/python -c "
import asyncio
from glpi_mcp_gmail import server
async def go():
    for t in await server.mcp.list_tools(): print(t.name)
asyncio.run(go())
"

# Tests (cuando existan, a partir de PR 3)
.venv/bin/pytest tests/ -v

# Calidad
.venv/bin/black src/ tests/
.venv/bin/ruff check src/ tests/
.venv/bin/mypy src/
```

## Decisiones fijas del usuario (no volver a preguntar)

| Decisión | Valor |
|---|---|
| Orden de procesamiento | Email **más antiguo** unread (FIFO) |
| Marcar como leído | Solo vía `mark_as_read`, **después** del procesamiento, **siempre** (incluso con errores parciales) |
| Adjuntos no permitidos | Ignorar en silencio, solo contabilizar |
| Limpieza `ATTACHMENT_DEST_FOLDER` | No limpiar — lo hace mcp-server |
| Tipo credencial Google | **Aplicación Web** (NO Desktop) |
| Redirect URI | `http://localhost:8000/oauth/gmail/callback` (servido por mcp-client, no por mcp-gmail) |
| Scope OAuth | Solo `gmail.modify` (mínimo) |
| PRs | Individuales por feature, no bundled |

## Convenio de errores

En MCP una tool puede terminar devolviendo un dict (*result* JSON-RPC) o
lanzando una excepción (*error* JSON-RPC "crudo"). **A partir de PR 3** las
tools de este proyecto deben **devolver siempre diccionarios** con un campo
`error` tipado para que mcp-client pueda decidir qué hacer con cada caso
(p. ej. `{"code": "no_unread"}` no es un fallo, es un estado a mostrar en la
UI; un `{"code": "oauth_expired"}` sí requiere re-autorización).

**En PR 1** los use cases lanzan `NotImplementedError` a propósito: es una
señal deliberada de "no implementado" mientras esté en desarrollo, en vez
de fingir éxito con un dict vacío.

## Al modificar…

**¿Añades una tool nueva?**
1. Define modelo de retorno en `domain/models.py` (Pydantic).
2. Añade método abstracto a `GmailPort` en `domain/ports.py` si necesita algo nuevo.
3. Crea el use case en `application/use_cases.py`.
4. Implementa en `infrastructure/gmail/client.py`.
5. Crea wrapper MCP en `tools/`.
6. Registra en `server.py`.

**¿Cambias el flujo OAuth?**
- Todo vive en `infrastructure/gmail/oauth.py`. Es el único sitio que toca
  `client_secret.json` y `token.json`.

**¿Nuevo tipo de filtro de adjuntos?**
- Settings: añade a `ALLOWED_EXTENSIONS` en `.env`.
- Lógica de filtrado: en el use case `FetchLatestUnreadUseCase.execute()`,
  no en el adapter — el domain decide, el adapter descarga.

## Seguridad (no relajar)

- `credentials/client_secret.json` y `credentials/token.json` están en
  `.gitignore`. Verifica antes de hacer commits.
- Las variables OAuth **nunca** deben acabar en logs — usar logging con
  nivel DEBUG solo localmente.
- Path traversal en `ATTACHMENT_DEST_FOLDER`: debe ser absoluta. Si se
  permite cambiarla vía argumento, validar antes.
- Scope Gmail: solo `gmail.modify`. No añadir `gmail.send` ni
  `https://mail.google.com/` por comodidad — principio de mínimo privilegio.

## Proyectos relacionados

- **mcp-client** (`:8000`, hermano): orquesta — invoca estas tools vía MCP.
- **mcp-server** (`:8081`, hermano): procesa los PDFs descargados aquí.

## Memoria persistente

En futuras sesiones, consulta las memorias del usuario:
- `project_gmail_glpi_feature.md` — diseño de la feature completa.
- `reference_gmail_oauth.md` — credenciales y configuración OAuth.
- `project_glpi_mcp_architecture.md` — arquitectura del sistema.
