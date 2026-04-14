# OAuth de Gmail en `mcp-gmail`

Guía operativa del flujo OAuth 2.0: autorización inicial, refresco automático
y casos en los que hay que volver a autorizar.

---

## 1. Resumen en una línea

El script `scripts/bootstrap_oauth.py` se ejecuta **una sola vez** por
instalación: obtiene un `refresh_token` y lo persiste en
`credentials/token.json`. A partir de ahí mcp-gmail renueva solo los
`access_token` cuando caducan, sin intervención humana.

---

## 2. Arquitectura del OAuth

Google emite dos tokens al autorizar la app:

| Token | Caducidad | Uso |
|---|---|---|
| `access_token` | ~1 hora | Se envía en cada petición a la API de Gmail. |
| `refresh_token` | No caduca por tiempo (salvo casos del §5) | Permite canjearlo por un nuevo `access_token` cuando éste expira, sin volver a pedir consentimiento. |

El **bootstrap** (interactivo, navegador) es lo único que produce el
`refresh_token`. Una vez guardado, el runtime solo necesita leerlo para
refrescar silenciosamente.

---

## 3. Bootstrap: autorización inicial

### Requisitos previos

- `credentials/client_secret.json` descargado de Google Cloud Console
  (OAuth 2.0 Client ID de tipo **"Web application"**).
- La URL de redirect registrada en Google Cloud Console debe coincidir
  **exactamente** con `GMAIL_OAUTH_REDIRECT_URI` del `.env`
  (por defecto `http://localhost:8000/oauth/gmail/callback`).
- El puerto usado por la redirect URI (8000 por defecto) debe estar
  **libre** durante los ~30 segundos del flujo. Si `mcp-client` está
  corriendo en ese puerto, párelo temporalmente.
- Navegador disponible. En entornos headless el script imprime la URL y
  se puede abrir desde otro equipo (siempre que el redirect resuelva al
  host donde corre el script).

### Ejecución

```bash
cd /home/gokushan/mcp-project/mcp-gmail
.venv/bin/python scripts/bootstrap_oauth.py
```

### Qué hace

1. Lee `GMAIL_CLIENT_SECRET_PATH` y `GMAIL_OAUTH_REDIRECT_URI` de `.env`.
2. Levanta un servidor HTTP efímero en el host/puerto/path del redirect.
3. Abre el navegador en la pantalla de consentimiento de Google.
4. Captura el `code` que Google envía de vuelta.
5. Lo intercambia por `access_token` + `refresh_token`.
6. Guarda ambos en `GMAIL_TOKEN_PATH` (por defecto
   `credentials/token.json`) con permisos `0600`.

Al terminar mostrará `=== Success ===` y la ruta del token. Ese fichero
no debe commitearse (ya está en `.gitignore`).

---

## 4. Refresco automático en runtime

Cada arranque de `python -m glpi_mcp_gmail.server` y cada tool call
invocan `GoogleOAuthManager.load_credentials()`
(ver [`src/glpi_mcp_gmail/infrastructure/gmail/oauth.py`](../src/glpi_mcp_gmail/infrastructure/gmail/oauth.py)):

1. Lee `token.json`.
2. Si `access_token` sigue siendo válido → lo usa.
3. Si `access_token` ha caducado y hay `refresh_token`:
   - Llama al endpoint de refresco de Google.
   - Recibe un `access_token` nuevo (sin interacción humana).
   - Reescribe `token.json` atomicamente con el nuevo estado.
4. Si falla el refresco (401 `invalid_grant`) o no hay `refresh_token`,
   lanza `OAuthError` y la tool responde con un error tipado que el
   operador debe resolver con un nuevo bootstrap.

Por tanto, en operación normal **no hay que reautorizar nunca**.

---

## 5. Cuándo hay que volver a lanzar el bootstrap

| Disparador | Qué ocurre | Acción |
|---|---|---|
| Se borra/pierde `credentials/token.json` | Servidor arranca pero las tools fallan con `OAuthNotInitializedError`. | Volver a lanzar `bootstrap_oauth.py`. |
| Revocas el acceso en [myaccount.google.com/permissions](https://myaccount.google.com/permissions) | Próximo refresh devuelve `invalid_grant`. | Nuevo bootstrap. |
| Cambias el scope (`GMAIL_OAUTH_SCOPE`) | Los tokens anteriores no cubren el nuevo scope. | Nuevo bootstrap. |
| App en **modo "Testing"** en Google Cloud Console | Google invalida `refresh_token` a los **7 días**. | Publicar la app a "Production" (interno o verificado) o reautorizar cada semana. |
| `refresh_token` no se usa durante **6 meses** seguidos | Google lo invalida por inactividad. | Nuevo bootstrap. |
| Se supera el límite de **50 `refresh_token` activos** por (cuenta, client_id) | Los más antiguos se invalidan. | Nuevo bootstrap (no común en instalaciones estables). |
| Cambias `client_secret.json` (rotación de credenciales OAuth) | Tokens viejos quedan emparejados al client anterior. | Nuevo bootstrap. |

Síntoma típico cuando toca reautorizar: logs de mcp-gmail con
`invalid_grant` o `Failed to refresh token` y tools devolviendo
`OAuthError`.

---

## 6. Verificación rápida

Para comprobar si el token actual sirve sin ejecutar una tool completa:

```bash
cd /home/gokushan/mcp-project/mcp-gmail
.venv/bin/python -c "
from glpi_mcp_gmail.config import settings
from glpi_mcp_gmail.infrastructure.gmail.oauth import GoogleOAuthManager
mgr = GoogleOAuthManager(
    client_secret_path=settings.gmail_client_secret_path,
    token_path=settings.gmail_token_path,
    scope=settings.gmail_oauth_scope,
)
creds = mgr.load_credentials()
print('OK · valid=', creds.valid, '· has_refresh=', bool(creds.refresh_token))
"
```

Si imprime `OK · valid=True · has_refresh=True` todo está correcto. Si
lanza `OAuthError` o `OAuthNotInitializedError`, consulta la tabla del §5.

---

## 7. Seguridad operativa

- `credentials/client_secret.json` y `credentials/token.json` están en
  `.gitignore` — **nunca** deben acabar en el repo.
- El `token.json` se guarda con permisos `0600` (lectura/escritura solo
  por el propietario).
- Scope mínimo recomendado: `https://www.googleapis.com/auth/gmail.modify`
  (leer + marcar como leído). No añadir `gmail.send` ni
  `https://mail.google.com/` salvo necesidad real.
- Si sospechas compromiso del token, revoca en
  [myaccount.google.com/permissions](https://myaccount.google.com/permissions)
  y relanza el bootstrap.
