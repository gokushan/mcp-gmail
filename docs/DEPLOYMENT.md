# Deployment Guide: GLPI MCP Gmail

Complete guide for deploying mcp-gmail in development and production environments (both local and Docker).

> [!NOTE]
> All commands in this guide should be run from the mcp-gmail project root directory.

---

## Table of Contents

1. [Essential Files for Deployment](#essential-files-for-deployment)
2. [Prerequisites](#prerequisites)
3. [Environment Variables Reference](#environment-variables-reference)
4. [Local Deployment (Development)](#local-deployment-development)
5. [Docker Deployment (Recommended)](#docker-deployment-recommended)
6. [Permissions and Security](#permissions-and-security)
7. [Troubleshooting](#troubleshooting)

---

## Essential Files for Deployment

When deploying mcp-gmail to another machine, copy only these essential files:

### Required Files
- **`src/`** — Source code of the server
- **`pyproject.toml`** — Dependencies and project metadata
- **`uv.lock`** — Lock file ensuring exact package versions
- **`.env.example`** — Template for environment configuration
- **`.env.docker.example`** — Template for Docker-specific configuration
- **`Dockerfile`** — Container image definition
- **`docker-compose.yml`** — Multi-service orchestration (if using Docker)
- **`.dockerignore`** — Files to exclude from Docker build
- **`README.md`** — Project overview
- **`docs/`** — Documentation (this file, OAUTH.md, etc.)
- **`scripts/bootstrap_oauth.py`** — OAuth initialization script (one-time)

### Files to Exclude
- **`.venv/`** — Regenerate in the target environment
- **`.git/`** — Not needed for execution (unless you want to track changes)
- **`__pycache__/`, `*.pyc`** — Temporary Python files
- **`credentials/`** — OAuth files (create fresh on target or mount from secure location)
- **`.env`** — Real credentials (create locally on target)

---

## Prerequisites

### System Requirements

| Component | Version | Purpose |
|---|---|---|
| **Python** | 3.10+ | Only if running locally (not needed for Docker) |
| **Docker & Docker Compose** | Latest | Required for containerized deployment |
| **uv** | Latest | Optional but recommended for faster local development |
| **Gmail Account** | Any | Account to monitor for contract emails |
| **Google Cloud Project** | Active | OAuth 2.0 credentials (Web Application type) |

### Google Cloud Setup

Before deploying, prepare OAuth credentials:

1. **Create a Google Cloud Project** (if you don't have one)
   - Go to [Google Cloud Console](https://console.cloud.google.com/)
   - Create a new project

2. **Enable Gmail API**
   - In the project, enable the "Gmail API"

3. **Create OAuth 2.0 Credentials (Web Application)**
   - Go to `Credentials` > `Create Credentials` > `OAuth 2.0 Client ID`
   - Choose **"Web application"** as the application type
   - Add authorized redirect URIs:
     - `http://localhost:8000/oauth/gmail/callback` (for local development)
     - `http://your-domain.com/oauth/gmail/callback` (if using mcp-client as the redirect handler)
   - Download the JSON and save as `credentials/client_secret.json`

4. **Run OAuth Bootstrap** (one-time, before first deployment)
   ```bash
   .venv/bin/python scripts/bootstrap_oauth.py
   ```
   This generates `credentials/token.json` (the refresh token).

> [!IMPORTANT]
> The `client_secret.json` and `token.json` files must **never** be committed to version control. They are in `.gitignore`.

---

## Environment Variables Reference

### Variable Definitions Table

| Variable | Type | Range/Values | Default | Required | Description |
|---|---|---|---|---|---|
| **Gmail Account** |||||
| `GMAIL_ACCOUNT` | string | Valid email | – | ✅ | Gmail address to monitor |
| **OAuth Credentials** |||||
| `GMAIL_CLIENT_SECRET_PATH` | path | Absolute or relative | `./credentials/client_secret.json` | – | Path to Google OAuth client_secret.json |
| `GMAIL_TOKEN_PATH` | path | Absolute or relative | `./credentials/token.json` | – | Path to persist refresh_token + access_token |
| `GMAIL_OAUTH_REDIRECT_URI` | string | Valid HTTP(S) URL | `http://localhost:8000/oauth/gmail/callback` | – | Must match Google Cloud Console |
| `GMAIL_OAUTH_SCOPE` | string | `gmail.modify` (recommended) | `https://www.googleapis.com/auth/gmail.modify` | – | OAuth scope (use `gmail.modify` for minimum permissions) |
| **Attachments** |||||
| `ATTACHMENT_DEST_FOLDER` | path | Absolute path | `/home/gokushan/Documentos/batch` | ✅ | Where to save downloaded attachments |
| `ALLOWED_EXTENSIONS` | string | Comma-separated | `pdf,doc,docx,txt` | – | Filter: only download these extensions |
| **Logging** |||||
| `LOG_LEVEL` | string | DEBUG \| INFO \| WARNING \| ERROR | `INFO` | – | Verbosity of server logs |
| **MCP Transport** |||||
| `MCP_TRANSPORT` | string | `streamable-http` \| `sse` \| `stdio` | `streamable-http` | – | Transport protocol for MCP clients |
| `MCP_HOST` | string | `0.0.0.0` (any) or specific IP | `0.0.0.0` | – | Host to bind the server to |
| `MCP_PORT` | int | 1024–65535 | `8082` | – | Port to listen on |
| **Docker (Host Paths)** |||||
| `DOCKER_HOST_PATH_BATCH` | path | Absolute path | `/home/gokushan/Documentos/batch` | ✅ (Docker only) | Host path for attachments volume |
| `DOCKER_HOST_PATH_CREDENTIALS` | path | Absolute path | `/home/gokushan/Documentos/credenciales` | ✅ (Docker only) | Host path for credentials volume |
| `USER_ID` | int | 1–65535 | `1000` | – | Docker: UID for the `mcpuser` container user |
| `GROUP_ID` | int | 1–65535 | `1000` | – | Docker: GID for the `mcpuser` container group |
| `APP_VERSION` | string | Semantic version | `latest` | – | Docker image tag (for version tracking) |

---

## Local Deployment (Development)

### Step 1: Setup Python Environment

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### Step 2: Configure Environment

```bash
cp .env.example .env
nano .env  # Edit with your Gmail account, paths, etc.
```

### Step 3: Bootstrap OAuth (One-Time)

```bash
.venv/bin/python scripts/bootstrap_oauth.py
```

### Step 4: Run the Server

```bash
.venv/bin/python -m glpi_mcp_gmail.server
# Expected: [INFO] Starting mcp-gmail on 0.0.0.0:8082...
```

### Step 5: Run Tests

```bash
.venv/bin/pytest tests/ -v
.venv/bin/pytest tests/ --cov=src --cov-report=html
```

### Code Quality

```bash
.venv/bin/black src/ tests/
.venv/bin/ruff check src/ tests/
.venv/bin/mypy src/
```

---

## Docker Deployment (Recommended)

### Step 1: Prepare Environment

```bash
cp .env.docker.example .env
# Edit .env with your paths and user IDs
```

### Step 2: Create Required Directories

```bash
mkdir -p /home/gokushan/Documentos/batch /home/gokushan/Documentos/credenciales
chmod 755 /home/gokushan/Documentos/batch /home/gokushan/Documentos/credenciales

# Copy credentials from local bootstrap
cp ./credentials/token.json /home/gokushan/Documentos/credenciales/
```

### Step 3: Build and Run

```bash
docker-compose build
docker-compose up -d

# Verify
docker-compose logs -f mcp-gmail
```

### Useful Commands

```bash
docker-compose ps              # View running containers
docker-compose logs -f         # View live logs
docker exec mcp-gmail bash    # Access container shell
docker-compose down           # Stop containers
```

---

## Permissions and Security

### File Permissions

```bash
chmod 600 .env
chmod 600 credentials/client_secret.json credentials/token.json
chmod 755 /path/to/attachment/folder
```

### Docker User IDs

```bash
# Match your host IDs
USER_ID=$(id -u)
GROUP_ID=$(id -g)
# Update .env before building
```

### OAuth Token Security

- Tokens stored in `token.json` contain refresh tokens
- Never commit to version control (in `.gitignore`)
- If compromised, revoke at [myaccount.google.com/permissions](https://myaccount.google.com/permissions)
- Use minimal scope: `gmail.modify` only

---

## Troubleshooting

### "Token file not found"
```bash
# Local: Re-run bootstrap
.venv/bin/python scripts/bootstrap_oauth.py

# Docker: Ensure token.json in mounted credentials directory
ls /home/gokushan/Documentos/credenciales/token.json
```

### "Permission denied" writing to batch folder
```bash
# Check and fix ownership
ls -la /home/gokushan/Documentos/batch
chmod 755 /home/gokushan/Documentos/batch

# For Docker: Ensure USER_ID/GROUP_ID match your host
id -u  # Get USER_ID
id -g  # Get GROUP_ID
# Update .env and rebuild
```

### "invalid_grant" in logs
```bash
# Token revoked or expired - re-authorize
rm credentials/token.json
.venv/bin/python scripts/bootstrap_oauth.py
```

### Port 8082 already in use
```bash
# Change port in .env
MCP_PORT=8083

# Or find and stop the process
lsof -i :8082
```

---

## Related Documentation

- [README.md](../README.md) — Quick start and features
- [OAUTH.md](OAUTH.md) — Detailed OAuth flow
- [DOCKER.md](../DOCKER.md) — Docker setup guide
