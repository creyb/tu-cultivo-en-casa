"""Publica pines verticales en Pinterest para los artículos que aún no tienen uno.

Lee los feeds RSS de las cuatro secciones de la web ya desplegada, mira qué
artículos no tienen todavía pin vertical en su tablero y publica los más
recientes, hasta --max por ejecución.

Variables de entorno (en GitHub Actions vienen de los secretos):
  PINTEREST_APP_ID, PINTEREST_APP_SECRET, PINTEREST_REFRESH_TOKEN
  GH_TOKEN               token con permiso para escribir secretos del repo; se usa
                         para guardar el refresh token nuevo que da Pinterest
  GITHUB_REPOSITORY      owner/repo donde se guarda ese secreto
  PINTEREST_API_BASE     opcional; por defecto https://api.pinterest.com/v5

Uso:
  python publish.py --dry-run --out pines/   # solo genera las imágenes, sin API
  python publish.py --max 2
"""

import argparse
import base64
import io
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

from PIL import Image

from make_pin import build_pin

SITE = "https://tucultivoencasa.com"
API = (os.environ.get("PINTEREST_API_BASE") or "https://api.pinterest.com/v5").rstrip("/")
SANDBOX = "api-sandbox." in API
UTM = "utm_source=pinterest&utm_medium=social&utm_campaign=pin-vertical"

# sección -> (etiqueta en el pin, nombre del tablero)
SECTIONS = {
    "huerto-urbano": ("Huerto urbano", "Huerto urbano: qué plantar cada mes"),
    "guias-cultivo": ("Guías de cultivo", "Cómo cultivar en casa y en maceta"),
    "cuidado-mantenimiento": ("Cuidado y plagas", "Cuidado de plantas y plagas del huerto"),
    "reviews-productos": ("Productos probados", "Productos para el huerto urbano"),
}

USER_AGENT = "tucultivoencasa-pin-publisher/1.0"


# ---------------------------------------------------------------- utilidades

def log(msg: str) -> None:
    print(msg, flush=True)


def http(method: str, url: str, *, headers=None, data: bytes | None = None) -> bytes:
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("User-Agent", USER_AGENT)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.read()
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:500]
        raise SystemExit(f"HTTP {e.code} en {method} {url.split('?')[0]}: {body}") from None


def gh_bin() -> str:
    found = shutil.which("gh")
    if found:
        return found
    win = Path(r"C:\Program Files\GitHub CLI\gh.exe")
    if win.exists():
        return str(win)
    raise SystemExit("No encuentro GitHub CLI (gh).")


# ---------------------------------------------------------------- artículos

def load_articles() -> list[dict]:
    ns = {"media": "http://search.yahoo.com/mrss/"}
    articles = []
    for section, (label, board) in SECTIONS.items():
        xml = http("GET", f"{SITE}/{section}/index.xml")
        for item in ET.fromstring(xml).iter("item"):
            enclosure = item.find("enclosure")
            image = enclosure.get("url") if enclosure is not None else None
            if not image:
                media = item.find("media:content", ns)
                image = media.get("url") if media is not None else None
            if not image:
                log(f"  (sin portada, se omite) {item.findtext('link')}")
                continue
            articles.append({
                "section": section,
                "label": label,
                "board": board,
                "title": (item.findtext("title") or "").strip(),
                "link": (item.findtext("link") or "").strip(),
                "description": (item.findtext("description") or "").strip(),
                "image": image,
                "date": parsedate_to_datetime(item.findtext("pubDate")),
            })
    articles.sort(key=lambda a: a["date"], reverse=True)
    return articles


def render(article: dict) -> bytes:
    cover = Image.open(io.BytesIO(http("GET", article["image"])))
    pin = build_pin(cover, article["title"], article["label"])
    buf = io.BytesIO()
    pin.save(buf, "JPEG", quality=90, optimize=True, progressive=True)
    return buf.getvalue()


def pin_link(article: dict) -> str:
    sep = "&" if "?" in article["link"] else "?"
    return f"{article['link']}{sep}{UTM}"


# ---------------------------------------------------------------- Pinterest

def refresh_access_token() -> str:
    app_id = os.environ["PINTEREST_APP_ID"]
    secret = os.environ["PINTEREST_APP_SECRET"]
    refresh = os.environ["PINTEREST_REFRESH_TOKEN"]
    basic = base64.b64encode(f"{app_id}:{secret}".encode()).decode()
    body = urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": refresh}).encode()
    data = json.loads(http(
        "POST", f"{API}/oauth/token",
        headers={"Authorization": f"Basic {basic}",
                 "Content-Type": "application/x-www-form-urlencoded"},
        data=body,
    ))
    access = data["access_token"]
    new_refresh = data.get("refresh_token")
    if os.environ.get("GITHUB_ACTIONS"):
        print(f"::add-mask::{access}")
        if new_refresh:
            print(f"::add-mask::{new_refresh}")
    if new_refresh and new_refresh != refresh:
        save_refresh_token(new_refresh)
    return access


def save_refresh_token(token: str) -> None:
    """Pinterest rota el refresh token en cada uso: hay que guardar el nuevo."""
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not repo or not os.environ.get("GH_TOKEN"):
        raise SystemExit("Pinterest ha dado un refresh token nuevo y no puedo guardarlo "
                         "(faltan GITHUB_REPOSITORY o GH_TOKEN).")
    subprocess.run([gh_bin(), "secret", "set", "PINTEREST_REFRESH_TOKEN", "--repo", repo],
                   input=token.encode(), check=True, capture_output=True)
    log("Refresh token renovado y guardado en los secretos del repo.")


class Pinterest:
    def __init__(self, token: str):
        self.headers = {"Authorization": f"Bearer {token}"}

    def get_all(self, path: str, params: dict | None = None) -> list[dict]:
        items, bookmark, seen = [], None, set()
        while True:
            if bookmark in seen:
                return items
            seen.add(bookmark)
            q = dict(params or {}, page_size=100)
            if bookmark:
                q["bookmark"] = bookmark
            data = json.loads(http("GET", f"{API}{path}?{urllib.parse.urlencode(q)}",
                                   headers=self.headers))
            if os.environ.get("PINTEREST_DEBUG"):
                log(f"  GET {path}: {len(data.get('items', []))} items, bookmark={'sí' if data.get('bookmark') else 'no'}")
            items += data.get("items", [])
            bookmark = data.get("bookmark")
            if not bookmark:
                return items

    def boards(self) -> dict[str, str]:
        return {b["name"]: b["id"] for b in self.get_all("/boards")}

    def create_board(self, name: str) -> str:
        """En el sandbox no existen los tableros reales: se crean copias allí."""
        board = json.loads(http("POST", f"{API}/boards",
                                data=json.dumps({"name": name, "privacy": "PUBLIC"}).encode(),
                                headers={**self.headers, "Content-Type": "application/json"}))
        log(f"Tablero creado en el sandbox: {name}")
        return board["id"]

    def board_links(self, board_id: str) -> set[str]:
        return {p.get("link") or "" for p in self.get_all(f"/boards/{board_id}/pins")}

    def create_pin(self, board_id: str, article: dict, jpeg: bytes) -> dict:
        payload = {
            "board_id": board_id,
            "link": pin_link(article),
            "title": article["title"][:100],
            "description": article["description"][:500],
            "alt_text": f"Portada del artículo: {article['title']}"[:500],
            "media_source": {
                "source_type": "image_base64",
                "content_type": "image/jpeg",
                "data": base64.b64encode(jpeg).decode(),
            },
        }
        return json.loads(http("POST", f"{API}/pins", data=json.dumps(payload).encode(),
                               headers={**self.headers, "Content-Type": "application/json"}))


def already_pinned(article: dict, links: set[str]) -> bool:
    path = urllib.parse.urlparse(article["link"]).path
    return any("utm_campaign=pin-vertical" in l and urllib.parse.urlparse(l).path == path
               for l in links)


# ---------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=2, help="pines como máximo en esta ejecución")
    ap.add_argument("--dry-run", action="store_true", help="no llama a la API, solo genera imágenes")
    ap.add_argument("--out", type=Path, help="carpeta donde guardar las imágenes generadas")
    args = ap.parse_args()

    articles = load_articles()
    log(f"{len(articles)} artículos en los feeds.")
    if SANDBOX:
        # El sandbox no ve los tableros reales pero no deja repetir su nombre.
        for a in articles:
            a["board"] = f"{a['board']} (pruebas)"

    if args.dry_run:
        pending, client, board_ids = articles[: args.max], None, {}
    else:
        client = Pinterest(refresh_access_token())
        board_ids = client.boards()
        log(f"Tableros visibles en {API}: {sorted(board_ids)}")
        missing = {a["board"] for a in articles} - board_ids.keys()
        if missing and SANDBOX:
            for name in sorted(missing):
                board_ids[name] = client.create_board(name)
        elif missing:
            raise SystemExit(f"No encuentro estos tableros: {sorted(missing)}")
        links = {name: client.board_links(board_ids[name]) for name in {a["board"] for a in articles}}
        pending = [a for a in articles if not already_pinned(a, links[a["board"]])]
        log(f"{len(pending)} artículos sin pin vertical.")
        pending = pending[: args.max]

    for article in pending:
        jpeg = render(article)
        if args.out:
            args.out.mkdir(parents=True, exist_ok=True)
            slug = urllib.parse.urlparse(article["link"]).path.strip("/").split("/")[-1]
            (args.out / f"{slug}.jpg").write_bytes(jpeg)
        if args.dry_run:
            log(f"[dry-run] {article['title']}")
            continue
        pin = client.create_pin(board_ids[article["board"]], article, jpeg)
        log(f"Pin creado {pin.get('id')}: {article['title']} → {article['board']}")

    if not pending:
        log("Nada que publicar.")


if __name__ == "__main__":
    sys.exit(main())
