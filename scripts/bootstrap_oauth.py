"""One-time interactive OAuth bootstrap for mcp-gmail.

Run this script ONCE, on the machine where mcp-gmail will live, to authorize
the application against Gmail. It:

  1. Reads the OAuth Web-application credentials from ``GMAIL_CLIENT_SECRET_PATH``.
  2. Starts a temporary HTTP server on the host/port/path derived from
     ``GMAIL_OAUTH_REDIRECT_URI`` (default http://localhost:8000/oauth/gmail/callback).
  3. Opens the default browser to the Google consent screen.
  4. Captures the authorization ``code`` that Google redirects back.
  5. Exchanges it for access_token + refresh_token.
  6. Saves everything to ``GMAIL_TOKEN_PATH`` with 0600 permissions.
  7. Exits.

Run again only if you revoke access, change scopes, or lose the token file.

Requirements while running this script:
  * The port used by the redirect URI (default 8000) MUST be free — if
    mcp-client is running there, stop it during the ~30 seconds of OAuth flow.
  * A local browser must be available (if headless, copy the URL printed).

Usage:
    .venv/bin/python scripts/bootstrap_oauth.py
"""

from __future__ import annotations

import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from google_auth_oauthlib.flow import Flow

# Ensure the package is importable when run as a plain script.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from glpi_mcp_gmail.config import settings  # noqa: E402


# ---------------------------------------------------------------------------
# Temporary HTTP server that catches the Google redirect
# ---------------------------------------------------------------------------

class _CallbackState:
    code: str | None = None
    error: str | None = None
    done = threading.Event()


def _build_handler(expected_path: str, state: _CallbackState):
    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 (required by http.server API)
            parsed = urlparse(self.path)
            if parsed.path != expected_path:
                self.send_response(404)
                self.end_headers()
                return

            params = parse_qs(parsed.query)
            if "code" in params:
                state.code = params["code"][0]
                body = (
                    b"<html><body style='font-family:sans-serif'>"
                    b"<h2>&#10003; Authorization complete</h2>"
                    b"<p>You can close this tab and return to the terminal.</p>"
                    b"</body></html>"
                )
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif "error" in params:
                state.error = params["error"][0]
                msg = f"Authorization error: {state.error}".encode()
                self.send_response(400)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(msg)))
                self.end_headers()
                self.wfile.write(msg)
            else:
                msg = b"Missing 'code' or 'error' parameter."
                self.send_response(400)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(msg)))
                self.end_headers()
                self.wfile.write(msg)

            state.done.set()

        def log_message(self, fmt, *args):  # silence default stderr logging
            return

    return _Handler


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    client_secret_path = settings.gmail_client_secret_path
    token_path = settings.gmail_token_path
    redirect_uri = settings.gmail_oauth_redirect_uri
    scopes = [settings.gmail_oauth_scope]

    print("\n=== mcp-gmail OAuth bootstrap ===\n")
    print(f"  client_secret: {client_secret_path}")
    print(f"  token (out):   {token_path}")
    print(f"  redirect_uri:  {redirect_uri}")
    print(f"  scope:         {scopes[0]}\n")

    if not client_secret_path.is_file():
        print(f"ERROR: client_secret.json not found at {client_secret_path}")
        print("Download it from Google Cloud Console (OAuth 2.0 Client ID,")
        print("type 'Web application') and place it there.")
        return 1

    if token_path.is_file():
        print(f"WARNING: a token file already exists at {token_path}")
        try:
            resp = input("Overwrite? [y/N]: ").strip().lower()
        except EOFError:
            resp = "n"
        if resp != "y":
            print("Aborted.")
            return 1

    parsed = urlparse(redirect_uri)
    host = parsed.hostname or "localhost"
    port = parsed.port or (80 if parsed.scheme == "http" else 443)
    path = parsed.path or "/"

    # Build the Flow for a Web-type client. Using Flow (not InstalledAppFlow)
    # because the client_secret.json is of type "web" and we must respect the
    # registered redirect URI, which includes a path.
    flow = Flow.from_client_secrets_file(
        str(client_secret_path),
        scopes=scopes,
        redirect_uri=redirect_uri,
    )

    # access_type=offline + prompt=consent guarantees a refresh_token is issued,
    # even if the user has previously authorized this client.
    auth_url, _state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )

    # Spin up the temporary callback server on the exact host/port/path of the
    # registered redirect URI.
    state = _CallbackState()
    try:
        httpd = HTTPServer((host, port), _build_handler(path, state))
    except OSError as exc:
        print(f"\nERROR: cannot bind {host}:{port}: {exc}")
        print("The port is likely already in use — stop whatever is listening")
        print("on it (usually mcp-client) and try again.")
        return 1

    server_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    server_thread.start()
    print(f"Local callback server listening on http://{host}:{port}{path}\n")

    print("Please visit this URL to authorize the application:\n")
    print(f"  {auth_url}\n")

    try:
        webbrowser.open(auth_url)
    except Exception:
        # Headless environment — user will open it manually from the URL above.
        pass

    print("Waiting for the browser redirect (timeout: 5 minutes)...")

    try:
        completed = state.done.wait(timeout=300)
    except KeyboardInterrupt:
        print("\nInterrupted by user.")
        httpd.shutdown()
        return 1
    finally:
        httpd.shutdown()

    if not completed:
        print("\nERROR: timed out waiting for the authorization callback.")
        return 1

    if state.error:
        print(f"\nERROR: authorization failed: {state.error}")
        return 1

    if not state.code:
        print("\nERROR: no authorization code received.")
        return 1

    # Exchange the code for tokens.
    try:
        flow.fetch_token(code=state.code)
    except Exception as exc:
        print(f"\nERROR: failed to exchange code for tokens: {exc}")
        return 1

    creds = flow.credentials

    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(creds.to_json())
    try:
        token_path.chmod(0o600)
    except OSError:
        pass

    print("\n=== Success ===")
    print(f"Token saved to: {token_path}")
    if creds.refresh_token:
        print("refresh_token present — future runs will refresh silently.")
    else:
        print(
            "WARNING: no refresh_token returned. If this keeps happening,"
            " revoke access at https://myaccount.google.com/permissions and"
            " re-run this script."
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
