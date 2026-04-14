# 🤖 AGENT_CONTEXT: mcp-gmail

Si eres un modelo de IA interactuando con este proyecto, usa este documento
como primera lectura. Describe qué es, qué hace y cómo colaborar con él.

## 📝 Resumen del proyecto

**mcp-gmail** es un servidor MCP (Model Context Protocol) basado en FastMCP
que lee la bandeja de entrada de una cuenta Gmail (`GMAIL_ACCOUNT`) y descarga
los adjuntos de contratos permitidos a una carpeta local. Es el tercer
proyecto hermano del sistema GLPI MCP:

- **mcp-client** (`:8000`): proxy REST que orquesta.
- **mcp-server** (`:8081`): motor de procesamiento GLPI + LLM.
- **mcp-gmail** (`:8082`): este proyecto — acceso Gmail.

## 🎯 Misión en el pipeline

El usuario envía contratos por correo a la cuenta monitorizada. El flujo
completo de la feature:

```
Usuario envía email con PDFs
    ↓
mcp-client llama a mcp-gmail.fetch_latest_unread()
    ↓  descarga adjuntos a /home/gokushan/Documentos/batch
mcp-client llama a mcp-server.tool_batch_contracts(batch_folder)
    ↓  LLM extrae datos → crea contrato en GLPI → adjunta PDF
mcp-client llama a mcp-gmail.mark_as_read(email_id)
```

**mcp-gmail NO procesa contratos ni toca GLPI** — solo es un adaptador Gmail.

## 🛠️ Tools expuestas

| Tool | Responsabilidad |
|---|---|
| `fetch_latest_unread()` | Devuelve metadata del email no leído **más antiguo** y descarga sus adjuntos `.pdf/.doc/.docx/.txt`. **No marca como leído.** Si no hay unread, devuelve `email: null`. |
| `mark_as_read(email_id)` | Marca un email como leído. El orquestador la llama tras intentar el procesamiento, sea exitoso o con errores parciales. |

## 🏗️ Arquitectura

Hexagonal estricta (Ports & Adapters):

```
src/glpi_mcp_gmail/
├── domain/              # modelos Pydantic + ABCs (sin deps externas)
│   ├── models.py        # EmailSummary, AttachmentInfo, FetchResult, MarkAsReadResult
│   └── ports.py         # GmailPort (ABC), StoragePort (ABC)
├── application/         # use cases (orquestan ports)
│   └── use_cases.py
├── infrastructure/      # adaptadores secundarios
│   ├── gmail/           # OAuth + google-api-python-client
│   └── storage/         # filesystem local
├── tools/               # adaptadores primarios (MCP)
├── config/              # pydantic-settings
└── server.py            # composition root
```

**Regla de dependencias:** `domain` no importa de nadie. `application` solo
importa de `domain`. `infrastructure` implementa interfaces de `domain`.
`tools` y `server.py` ensamblan todo.

## 📌 Decisiones fijas (no cuestionarlas sin razón nueva)

- Se procesa **solo el correo no leído más antiguo** (FIFO, no el más reciente).
- `fetch_latest_unread` **no** marca el email como leído; el orquestador lo
  hace después en una llamada explícita a `mark_as_read`.
- Adjuntos con extensión fuera de `ALLOWED_EXTENSIONS` → **ignorar
  silenciosamente**, contabilizar en `attachments_rejected_count`, no
  notificar al usuario.
- No se limpia `ATTACHMENT_DEST_FOLDER`: mcp-server mueve los ficheros a
  `procesados/` o `errores/` tras procesarlos.
- OAuth **Aplicación Web** (NO Desktop). Scope: `gmail.modify` (mínimo
  necesario para leer + marcar como leído).
- `credentials/client_secret.json` y `credentials/token.json` están en
  `.gitignore` — **nunca** se suben al repo.

## 🗺️ Estado por PRs (rama `send_email`)

- ✅ **PR 1** — Bootstrap FastMCP + hexagonal (esqueleto, tools registradas, `NotImplementedError`).
- ⏳ **PR 2** — OAuth flow + persistencia refresh_token.
- ⏳ **PR 3** — Implementación real de los use cases + adapter Gmail + tests.

## 📁 Manejo de rutas

- `ATTACHMENT_DEST_FOLDER` debe ser ruta **absoluta** del host.
- Por defecto: `/home/gokushan/Documentos/batch`.
- Esta carpeta la consume mcp-server a continuación, así que debe estar en
  el `GLPI_ALLOWED_ROOTS` de mcp-server.

## ⚠️ Convenio de errores

En MCP, una tool puede terminar de dos formas:

1. **Devolviendo un dict** → el cliente recibe un *result* JSON-RPC normal.
2. **Lanzando una excepción** → FastMCP la convierte en un *error* JSON-RPC,
   y el cliente solo ve un fallo "crudo" del protocolo.

**Regla del proyecto (a partir de PR 3):** las tools deben **devolver
diccionarios** con un campo `error` tipado (p. ej. `{"code": "no_unread",
"message": "..."}`), no lanzar excepciones. Esto permite al orquestador
(mcp-client) reaccionar de forma distinta según el tipo de error — por
ejemplo, "no hay correos" no es un fallo de sistema, es un estado normal
que se muestra en la UI.

**Excepción en PR 1:** los use cases lanzan `NotImplementedError` **a
propósito**. Si alguien invoca las tools ahora, que el fallo sea obvio y
ruidoso en lugar de fingir éxito con un dict vacío.

## 📚 Documentación de referencia

- [`README.md`](README.md): visión rápida y setup.
- [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md): arranque, systemd, verificación.
- `.env.example`: lista completa de variables de configuración.

## 🔗 Componentes relacionados

- **mcp-client** (hermano): invoca estas tools vía MCP Streamable-HTTP.
- **mcp-server** (hermano): procesa los PDFs descargados por este servidor.

---
*Este documento está diseñado para ser la primera lectura de cualquier
agente de IA que entre en el proyecto.*
