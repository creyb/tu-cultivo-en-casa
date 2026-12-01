"""Autoriza la app de Pinterest y guarda las credenciales como secretos del repo.

Se ejecuta una vez en local (y otra vez si el refresh token llegara a caducar):

    python scripts/pinterest/auth.py

1. Pide la clave secreta de la app (no se muestra al escribirla).
2. Abre Pinterest en el navegador para que des permiso.
3. Recoge el código en http://localhost:8085/, lo cambia por los tokens y los
   guarda con `gh secret set`, sin imprimirlos nunca.
4. Opcionalmente guarda el token de GitHub que usa la Action para renovar el
   refresh token (Pinterest lo cambia en cada uso).
"""

import base64
import getpass
import http.server
import json
import os
import secrets
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

APP_ID = "1645662"
REDIRECT = "http://localhost:8085/"
SCOPES = "boards:read,pins:read,pins:write"
TOKEN_URL = "https://api.pinterest.com/v5/oauth/token"
REPO = "creyb/tu-cultivo-en-casa"


def gh_bin() -> str:
    found = shutil.which("gh")
    if found:
        return found
    win = Path(r"C:\Program Files\GitHub CLI\gh.exe")
    if win.exists():
        return str(win)
    sys.exit("No encuentro GitHub CLI (gh).")


def gh_env() -> dict:
    """Usa la sesión de gh del dueño del repo aunque la cuenta activa sea otra."""
    owner = REPO.split("/")[0]
    token = subprocess.run([gh_bin(), "auth", "token", "--user", owner],
                           capture_output=True, text=True)
    env = dict(os.environ)
    if token.returncode == 0 and token.stdout.strip():
        env["GH_TOKEN"] = token.stdout.strip()
    return env


def set_secret(name: str, value: str) -> None:
    done = subprocess.run([gh_bin(), "secret", "set", name, "--repo", REPO],
                          input=value.encode(), capture_output=True, env=gh_env())
    if done.returncode != 0:
        sys.exit(f"No pude guardar {name}: {done.stderr.decode('utf-8', 'replace')[:300]}")
    print(f"  ✅ Secreto {name} guardado.")


def wait_for_code(state: str) -> str:
    result: dict = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if "code" not in q and "error" not in q:
                self.send_response(404)
                self.end_headers()
                return
            result.update({k: v[0] for k, v in q.items()})
            ok = "code" in q and q.get("state", [""])[0] == state
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            msg = ("Listo, ya puedes cerrar esta pestaña y volver a la terminal."
                   if ok else "Algo ha fallado; mira la terminal.")
            self.wfile.write(f"<h2 style='font-family:sans-serif'>{msg}</h2>".encode())

        def log_message(self, *args):
            pass

    with http.server.HTTPServer(("localhost", 8085), Handler) as server:
        while not result:
            server.handle_request()

    if "error" in result:
        sys.exit(f"Pinterest devolvió un error: {result.get('error')}")
    if result.get("state") != state:
        sys.exit("El parámetro state no coincide; se aborta por seguridad.")
    return result["code"]


def main() -> None:
    print("Pega con CLIC DERECHO (en Windows, Ctrl+V no funciona en campos ocultos).")
    secret = getpass.getpass("Clave secreta de la app de Pinterest (no se verá al pegarla): ").strip()
    if len(secret) < 20 or not secret.isprintable():
        sys.exit(f"La clave no parece bien pegada (se recibieron {len(secret)} caracteres). "
                 "Vuelve a ejecutar el script y pégala con clic derecho.")
    print(f"Clave recibida ({len(secret)} caracteres).")

    state = secrets.token_urlsafe(16)
    url = "https://www.pinterest.com/oauth/?" + urllib.parse.urlencode({
        "client_id": APP_ID,
        "redirect_uri": REDIRECT,
        "response_type": "code",
        "scope": SCOPES,
        "state": state,
    })
    print("\nAbriendo Pinterest para que des permiso a la app…")
    print(f"Si no se abre solo, entra aquí:\n{url}\n")
    webbrowser.open(url)
    code = wait_for_code(state)

    basic = base64.b64encode(f"{APP_ID}:{secret}".encode()).decode()
    req = urllib.request.Request(TOKEN_URL, method="POST", data=urllib.parse.urlencode({
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT,
    }).encode())
    req.add_header("Authorization", f"Basic {basic}")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read())
    except urllib.error.HTTPError as e:
        sys.exit(f"Error {e.code} al pedir el token: {e.read().decode('utf-8', 'replace')[:300]}")

    if "refresh_token" not in data:
        sys.exit("La respuesta no trae refresh token.")
    days = data.get("refresh_token_expires_in", 0) // 86400
    print(f"Tokens recibidos (ámbitos: {data.get('scope')}; refresh válido {days} días).")

    set_secret("PINTEREST_APP_SECRET", secret)
    set_secret("PINTEREST_REFRESH_TOKEN", data["refresh_token"])

    print("\nLa Action necesita un token de GitHub para guardar el refresh token nuevo")
    print("que da Pinterest en cada uso. Si ya lo guardaste antes, pulsa Enter para saltar.")
    pat = getpass.getpass("Token de GitHub (pégalo con clic derecho): ").strip()
    if pat and (len(pat) < 20 or not pat.isprintable()):
        sys.exit(f"El token de GitHub no parece bien pegado ({len(pat)} caracteres). "
                 "Pinterest ya está autorizado: guárdalo con  gh secret set GH_SECRETS_TOKEN "
                 f"--repo {REPO}  (pegándolo con clic derecho).")
    if pat:
        set_secret("GH_SECRETS_TOKEN", pat)

    print("\nTodo listo 🌱")


if __name__ == "__main__":
    main()
