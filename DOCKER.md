# Docker Deployment - mcp-gmail

Guía para desplegar mcp-gmail en Docker usando Docker Compose.

## Archivos Docker

- **Dockerfile** — Imagen Python 3.12-slim con FastMCP, user `mcpuser` no-root, puerto 8082
- **docker-compose.yml** — Orquestación con volúmenes para batch y credenciales
- **.dockerignore** — Excluye archivos innecesarios del build (git, cache, .env, etc.)
- **.env.docker.example** — Plantilla de variables de entorno para Docker

## Setup Rápido

### 1. Preparar el archivo .env

```bash
cp .env.docker.example .env
# Editar .env y asegurarse de que estas variables están configuradas:
#   - GMAIL_ACCOUNT
#   - GMAIL_OAUTH_REDIRECT_URI (debe apuntar a mcp-client)
#   - DOCKER_HOST_PATH_BATCH (ruta donde descargar adjuntos)
#   - DOCKER_HOST_PATH_CREDENTIALS (ruta donde están client_secret.json y token.json)
```

### 2. Preparar credenciales OAuth

Las credenciales Google **deben** estar presentes en el host antes de ejecutar Docker:

```bash
# Host path: /home/gokushan/Documentos/credenciales/
ls -la /home/gokushan/Documentos/credenciales/
# Debe contener:
#   - client_secret.json (descargado de Google Cloud Console)
#   - token.json (generado por bootstrap_oauth.py)
```

Si aún no tienes `token.json`, ejecuta el bootstrap de OAuth **antes** de levantar Docker:

```bash
# En el host (no en el contenedor):
.venv/bin/python scripts/bootstrap_oauth.py
# Esto genera token.json en credenciales/
```

### 3. Construir e iniciar

```bash
# Build
docker-compose build

# Start (foreground, útil para ver logs)
docker-compose up

# Start (background, modo daemon)
docker-compose up -d
```

### 4. Verificar que está funcionando

```bash
# Ver logs
docker-compose logs -f mcp-gmail

# Test HTTP (si escucha en 8082)
curl http://localhost:8082/mcp

# Verificar que puede listar tools
curl http://localhost:8082/mcp \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}'
```

### 5. Detener

```bash
docker-compose down
```

## Volúmenes

| Host Path | Container Path | Propósito |
|---|---|---|
| `/home/gokushan/Documentos/batch` | `/app/data/batch` | Descargas de Gmail (output) |
| `/home/gokushan/Documentos/credenciales` | `/app/credentials` | OAuth credentials (input) |

## Usuario en el contenedor

El contenedor corre como usuario `mcpuser` (no-root) con IDs configurables:

```bash
# Personalizar USER_ID/GROUP_ID en .env si tu host usa otros valores:
USER_ID=1000
GROUP_ID=1000

# Ejemplo: tu usuario en host es 1001
USER_ID=1001
GROUP_ID=1001
docker-compose build
```

## Troubleshooting

### ❌ "Permission denied" al escribir en /app/data/batch

**Causa:** Mismatch entre USER_ID/GROUP_ID en docker-compose y el propietario del host path.

**Solución:**
```bash
# En el host, obtén tus IDs:
id -u  # USER_ID
id -g  # GROUP_ID

# Actualiza .env con esos valores
# Reconstruye:
docker-compose build
docker-compose down
docker-compose up
```

### ❌ "No such file or directory: /app/credentials/client_secret.json"

**Causa:** Las credenciales no están en el host en `/home/gokushan/Documentos/credenciales/`.

**Solución:**
```bash
# Verifica que existen:
ls -la /home/gokushan/Documentos/credenciales/

# Si falta token.json, ejecuta bootstrap en el host:
.venv/bin/python scripts/bootstrap_oauth.py
```

### ❌ Puerto 8082 ya en uso

```bash
# Libera el puerto o cambia el mapeo en docker-compose.yml:
# ports:
#   - "8082:8082"  ← cambiar a "8083:8082" si 8082 está ocupado
```

## Notas Importantes

1. **Credenciales = volumen de solo lectura:** Las credenciales se montan como volumen, **no** se copian al build. Si cambias los archivos en el host, el contenedor verá los cambios inmediatamente.

2. **Batch folder = volumen de lectura-escritura:** mcp-gmail escribe aquí. Asegúrate de que tiene permisos 755+ y está compartida con mcp-server (si lo necesitas).

3. **MCP_TRANSPORT:** Por defecto es `streamable-http`. Para cambiar a otro (stdio, sse), edita `.env` y `docker-compose.yml` si es necesario.

4. **Logs:** Mira `docker-compose logs mcp-gmail` para debugging. Ajusta `LOG_LEVEL` en `.env` si necesitas más detalle.

## Integración con el sistema

mcp-gmail se comunica con:
- **mcp-client** (`:8000`) — vía MCP sobre HTTP/1.1 streamable
- **mcp-server** (`:8081`) — comparte `/app/data/batch` (volumen) con mcp-gmail para que mcp-server procese lo que desargó

Asegúrate de que mcp-client y mcp-server también estén ejecutándose (Docker, venv, lo que sea) para una integración fluida.
