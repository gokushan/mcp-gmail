# mcp-gmail

An MCP (Model Context Protocol) server that integrates Gmail with the GLPI automation pipeline. Reads unread emails from a Gmail account, downloads contract attachments (pdf/doc/docx/txt), and persists them to a local folder for batch processing by `mcp-server`.

**mcp-gmail** is the third sibling project in the GLPI MCP system, alongside `mcp-client` (REST proxy) and `mcp-server` (contract processor).

---

## Table of Contents

- [Quick Start](#quick-start)
- [Features](#features)
- [Architecture](#architecture)
- [Local Development](#local-development)
- [Docker Deployment](#docker-deployment)
- [Configuration](#configuration)
- [Troubleshooting](#troubleshooting)
- [Related Projects](#related-projects)

---

## Quick Start

### Option 1: Local (Development)

```bash
# Clone and setup
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"

# Configure
cp .env.example .env
# Edit .env with your Gmail account, OAuth redirect URI, etc.

# Bootstrap OAuth (one-time authorization)
.venv/bin/python scripts/bootstrap_oauth.py

# Run the server
.venv/bin/python -m glpi_mcp_gmail.server
# Server listens on http://0.0.0.0:8082/mcp (by default)
```

### Option 2: Docker (Production)

```bash
# Setup environment
cp .env.docker.example .env
# Edit .env with your paths and configuration

# Build and run
docker-compose up -d

# Verify
docker logs mcp-gmail
```

The server will be available at `http://localhost:8082/mcp`.

---

## Features

### MCP Tools Exposed

| Tool | Purpose |
|------|---------|
| `fetch_latest_unread` | Read oldest unread email, download allowed attachments (pdf/doc/docx/txt) to `ATTACHMENT_DEST_FOLDER`. Does **not** mark as read. |
| `mark_as_read` | Mark a specific email as read (called after processing). |

### Key Capabilities

- ✅ **OAuth 2.0 + PKCE**: Secure Google account authorization (Web Application type)
- ✅ **Automatic Token Refresh**: Access tokens auto-renew; only bootstrap once
- ✅ **Safe Attachment Downloads**: Validates extensions, respects `ALLOWED_EXTENSIONS`
- ✅ **Hexagonal Architecture**: Domain-driven, port/adapter pattern (no external deps in core)
- ✅ **Docker-Ready**: Non-root user, configurable UID/GID, volume mounts for credentials and batch folders
- ✅ **Comprehensive Logging**: DEBUG/INFO/WARNING/ERROR levels, configurable via `.env`

---

## Architecture

```
src/glpi_mcp_gmail/
├── domain/                    # Pydantic models + ABC ports (no external deps)
├── application/               # Use cases (FetchLatestUnreadUseCase, MarkAsReadUseCase)
├── infrastructure/
│   ├── gmail/                 # OAuth + Google API client adapter
│   └── storage/               # Local filesystem adapter
├── tools/                     # MCP tool wrappers
├── config/                    # Pydantic Settings (environment loading)
└── server.py                  # Composition Root (wiring + MCP startup)
```

**Architecture Principle**: Dependencies point inward. `domain/` imports nothing from the rest; `application/` depends only on `domain/` ports; `infrastructure/` implements those ports.

---

## Local Development

### Prerequisites

- **Python 3.10+**
- **pip** or **uv** (recommended for speed)
- **Google OAuth 2.0 credentials** (Web Application type, downloaded from Google Cloud Console)
- **A Gmail account** configured in `.env` (e.g., `administracioncontratoscsa@gmail.com`)

### Setup

```bash
# Create virtual environment
python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
.venv/bin/pip install -e ".[dev]"
# Or with uv:
uv pip install -e ".[dev]"

# Configure environment
cp .env.example .env
# Edit .env and set:
#   - GMAIL_ACCOUNT: your Gmail address
#   - GMAIL_CLIENT_SECRET_PATH: path to client_secret.json
#   - GMAIL_TOKEN_PATH: where to save token.json
#   - GMAIL_OAUTH_REDIRECT_URI: must match Google Cloud Console (default: http://localhost:8000/oauth/gmail/callback)
#   - ATTACHMENT_DEST_FOLDER: where to download attachments
```

### Bootstrap OAuth (One-Time)

Before running the server, authorize the app to access your Gmail account:

```bash
.venv/bin/python scripts/bootstrap_oauth.py
```

This will:
1. Open your browser to Google's consent screen
2. Generate a `refresh_token` and save it to `credentials/token.json`
3. The server will auto-renew the access token from that point forward

**Note:** The `client_secret.json` and `token.json` files are in `.gitignore` and must **never** be committed.

### Running the Server Locally

```bash
# Default: streamable-http transport, port 8082
.venv/bin/python -m glpi_mcp_gmail.server

# Or via entry point:
.venv/bin/glpi-mcp-gmail
```

You should see:
```
[INFO] Starting mcp-gmail on 0.0.0.0:8082 (transport=streamable-http, account=...)
[INFO] Application startup complete.
```

### Running Tests

```bash
# All tests
.venv/bin/pytest tests/ -v

# Single test
.venv/bin/pytest tests/test_oauth.py::test_bootstrap -v

# With coverage
.venv/bin/pytest tests/ --cov=src --cov-report=html
```

### Code Quality

```bash
# Format code
.venv/bin/black src/ tests/

# Lint
.venv/bin/ruff check src/ tests/

# Type check
.venv/bin/mypy src/
```

---

## Docker Deployment

For complete Docker setup instructions, see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

### Quick Docker Start

```bash
# Prepare environment
cp .env.docker.example .env

# Build and run
docker-compose build
docker-compose up -d

# Check logs
docker-compose logs -f mcp-gmail

# Stop
docker-compose down
```

### Volume Mounts

The container mounts two key volumes:

| Host Path | Container Path | Purpose |
|---|---|---|
| `/home/gokushan/Documentos/batch` | `/app/data/batch` | Downloaded attachments (writable) |
| `/home/gokushan/Documentos/credenciales` | `/app/credentials` | OAuth credentials (readable) |

Adjust these in `.env` via `DOCKER_HOST_PATH_BATCH` and `DOCKER_HOST_PATH_CREDENTIALS`.

### User Permissions

The container runs as non-root user `mcpuser` with configurable UID/GID:

```bash
# Check your IDs
id -u  # USER_ID
id -g  # GROUP_ID

# Set in .env before building
USER_ID=1000
GROUP_ID=1000
docker-compose build
```

---

## Configuration

### Environment Variables

All configuration is loaded from `.env`. Key variables:

| Variable | Type | Default | Description |
|---|---|---|---|
| **Gmail Account** | | | |
| `GMAIL_ACCOUNT` | string | – | Gmail address to monitor (e.g., `user@gmail.com`) |
| **OAuth Credentials** | | | |
| `GMAIL_CLIENT_SECRET_PATH` | path | `./credentials/client_secret.json` | Path to Google OAuth client_secret.json (Web Application type) |
| `GMAIL_TOKEN_PATH` | path | `./credentials/token.json` | Path where refresh_token + access_token are persisted |
| `GMAIL_OAUTH_REDIRECT_URI` | string | `http://localhost:8000/oauth/gmail/callback` | Must match redirect URI in Google Cloud Console |
| `GMAIL_OAUTH_SCOPE` | string | `https://www.googleapis.com/auth/gmail.modify` | OAuth scope (use `gmail.modify` for read + mark-as-read) |
| **Attachments** | | | |
| `ATTACHMENT_DEST_FOLDER` | path | `/home/gokushan/Documentos/batch` | Folder where downloaded attachments are saved |
| `ALLOWED_EXTENSIONS` | string | `pdf,doc,docx,txt` | Comma-separated list of allowed attachment extensions |
| **Logging** | | | |
| `LOG_LEVEL` | string | `INFO` | Log level: DEBUG, INFO, WARNING, ERROR |
| **MCP Transport** | | | |
| `MCP_TRANSPORT` | string | `streamable-http` | Transport type: `streamable-http`, `sse`, `stdio` |
| `MCP_HOST` | string | `0.0.0.0` | Host to bind (use `0.0.0.0` to accept external connections) |
| `MCP_PORT` | int | `8082` | Port to listen on |
| **Docker (Host Paths)** | | | |
| `DOCKER_HOST_PATH_BATCH` | path | `/home/gokushan/Documentos/batch` | Host path for batch folder |
| `DOCKER_HOST_PATH_CREDENTIALS` | path | `/home/gokushan/Documentos/credenciales` | Host path for credentials folder |
| `USER_ID` | int | `1000` | UID of user in Docker (should match your host user) |
| `GROUP_ID` | int | `1000` | GID of user in Docker (should match your host group) |
| `APP_VERSION` | string | `latest` | Docker image tag (for version tracking) |

### Example `.env` (Local Development)

```bash
GMAIL_ACCOUNT=administracioncontratoscsa@gmail.com
GMAIL_CLIENT_SECRET_PATH=./credentials/client_secret.json
GMAIL_TOKEN_PATH=./credentials/token.json
GMAIL_OAUTH_REDIRECT_URI=http://localhost:8000/oauth/gmail/callback
GMAIL_OAUTH_SCOPE=https://www.googleapis.com/auth/gmail.modify
ATTACHMENT_DEST_FOLDER=/home/gokushan/Documentos/batch
ALLOWED_EXTENSIONS=pdf,doc,docx,txt
LOG_LEVEL=INFO
MCP_TRANSPORT=streamable-http
MCP_HOST=0.0.0.0
MCP_PORT=8082
```

---

## Troubleshooting

### Error: "Token file not found at /app/credentials/token.json"

**Cause**: OAuth credentials have not been initialized.

**Solution**: Run bootstrap (locally) or ensure `token.json` exists in the mounted credentials folder (Docker).

```bash
# Local
.venv/bin/python scripts/bootstrap_oauth.py

# Docker: ensure credentials are mounted and contain token.json
ls -la /home/gokushan/Documentos/credenciales/token.json
```

### Error: "Permission denied" when writing to batch folder

**Cause**: File ownership/permissions mismatch between host and container.

**Solution**:
1. Verify host folder ownership and permissions
2. Ensure `USER_ID` and `GROUP_ID` in `.env` match your host user (check with `id -u` and `id -g`)
3. Rebuild: `docker-compose build --no-cache` and restart

### Error: "invalid_grant" in logs

**Cause**: OAuth token has been revoked or is invalid.

**Solution**: Revoke access in [myaccount.google.com/permissions](https://myaccount.google.com/permissions) and re-run bootstrap.

### Server starts but tools return errors

**Possible Causes**:
- OAuth credentials not initialized → run bootstrap
- `.env` not found or incorrectly formatted → verify file exists and syntax is valid
- Attachment folder not writable → check permissions and volume mounts

**Debug**:
```bash
# Check what the server loaded
docker exec mcp-gmail python3 -c "
from glpi_mcp_gmail.config import settings
print('Log level:', settings.log_level)
print('Attachment folder:', settings.attachment_dest_folder)
print('OAuth scope:', settings.gmail_oauth_scope)
"
```

---

## Integration with GLPI MCP System

**mcp-gmail** is part of a three-project system:

```
Gmail Account (mcp-gmail :8082)
    ↓ fetch_latest_unread
    ↓ [attachments downloaded to /Documentos/batch]
    ↓
mcp-server (:8081)
    ↓ tool_batch_contracts
    ↓ [extracts text, calls LLM, creates GLPI contract]
    ↓
GLPI (:8080)
    ↓ [stores contract + attachment]
    ↓
mcp-client (:8000) [orchestrates the flow]
```

---

## Related Projects

- **[mcp-server](../mcp-server)**: Processes downloaded PDFs, extracts structured data via LLM, creates contracts in GLPI
- **[mcp-client](../mcp-client)**: REST proxy that orchestrates the complete pipeline
- **[GLPI MCP System Architecture](../CLAUDE.md)**: Overall system design and integration guide

---

## Development Resources

- [DEPLOYMENT.md](docs/DEPLOYMENT.md) — Complete deployment guide (Docker & manual)
- [OAUTH.md](docs/OAUTH.md) — OAuth 2.0 flow, token refresh, troubleshooting
- [DOCKER.md](DOCKER.md) — Docker-specific setup and troubleshooting
- [CLAUDE.md](CLAUDE.md) — Architecture and design decisions

---

## License

MIT
