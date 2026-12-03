"""Serveur du Cercle RPG (ring.touplitoui.me).

Sert la page et garde une sauvegarde de l'état du jeu (associations traits / profils / notes, et dernières données
chargées) dans un seul fichier JSON (RING_DATA, par défaut /data/state.json). Le mot de passe est géré par Caddy
(basic_auth) : ce serveur n'est joignable que depuis le réseau Docker « proxy ».

Routes :
  GET  /, /index.html, /data.example.json   la page et l'exemple fictif
  GET  /api/state      {assoc, data, at} (objet vide s'il n'y a encore rien)
  PUT  /api/state      {assoc, data, at, base} ; 409 + {current} si quelqu'un a écrit depuis « base » ;
                       refuse d'écraser des associations par un état vide (sauf ?force=1)
  GET  /healthz        ok

Chaque écriture garde une copie : les 30 dernières versions (backups/v-*.json) et la dernière de chaque jour
(backups/jour-AAAA-MM-JJ.json, 90 jours).
"""

import json
import os
import tempfile
import threading
import time
from datetime import date, timedelta
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

HERE = Path(__file__).resolve().parent
STATIC = {"/": "index.html", "/index.html": "index.html", "/data.example.json": "data.example.json"}
TYPES = {".html": "text/html; charset=utf-8", ".json": "application/json; charset=utf-8"}
DATA_FILE = Path(os.environ.get("RING_DATA", "/data/state.json"))
BACKUPS = DATA_FILE.parent / "backups"
MAX_BODY = 4 * 1024 * 1024
KEEP_VERSIONS = 30
KEEP_DAYS = 90

_lock = threading.Lock()


# --- stockage ---------------------------------------------------------------

def load_state():
    try:
        with DATA_FILE.open(encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    # Écriture atomique : jamais de fichier à moitié écrit si le conteneur s'arrête
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)
    os.replace(tmp, path)


def backup(state):
    """Copie de l'état qui vient d'être enregistré : version horodatée + dernière version du jour."""
    if not state:
        return
    stamp = time.strftime("%Y%m%d-%H%M%S") + f"-{int(time.time() * 1000) % 1000:03d}"
    write_json(BACKUPS / f"v-{stamp}.json", state)
    write_json(BACKUPS / f"jour-{date.today().isoformat()}.json", state)
    versions = sorted(BACKUPS.glob("v-*.json"))
    for old in versions[:-KEEP_VERSIONS]:
        old.unlink(missing_ok=True)
    limit = (date.today() - timedelta(days=KEEP_DAYS)).isoformat()
    for day in BACKUPS.glob("jour-*.json"):
        if day.stem[5:] < limit:
            day.unlink(missing_ok=True)


def clean(body):
    if not isinstance(body, dict):
        raise ValueError("objet attendu")
    assoc = body.get("assoc")
    if not isinstance(assoc, dict):
        raise ValueError("assoc doit être un objet")
    for name, s in assoc.items():
        if not isinstance(name, str) or not isinstance(s, dict):
            raise ValueError("assoc : {nom: {t, p, n}} attendu")
    data = body.get("data")
    if data is not None and not isinstance(data, dict):
        raise ValueError("data doit être un objet ou null")
    base = body.get("base")
    return {"assoc": assoc, "data": data}, (int(base) if isinstance(base, (int, float)) else 0)


def has_assoc(assoc):
    return any((s.get("t") or s.get("p") or s.get("n")) for s in (assoc or {}).values() if isinstance(s, dict))


def put_state(body, force=False):
    """Renvoie (status, payload)."""
    new, base = clean(body)
    with _lock:
        cur = load_state()
        cur_at = int(cur.get("at") or 0)
        if cur and base != cur_at:
            return HTTPStatus.CONFLICT, {"error": "modifié ailleurs entre-temps", "current": cur}
        if has_assoc(cur.get("assoc")) and not has_assoc(new["assoc"]) and not force:
            return HTTPStatus.CONFLICT, {"error": "refus d'écraser les fiches par un état vide", "current": cur}
        new["at"] = max(int(time.time() * 1000), cur_at + 1)
        write_json(DATA_FILE, new)
        backup(new)
    return HTTPStatus.OK, {"at": new["at"]}


# --- HTTP -------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    server_version = "ring"

    def log_message(self, fmt, *args):  # pas de journal d'accès
        pass

    def send_json(self, status, payload=None):
        body = b"" if payload is None else json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Cache-Control", "no-store")
        if payload is not None:
            self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in STATIC:
            f = HERE / STATIC[path]
            body = f.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", TYPES[f.suffix])
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif path == "/api/state":
            with _lock:
                self.send_json(HTTPStatus.OK, load_state())
        elif path == "/healthz":
            self.send_json(HTTPStatus.OK, {"ok": True})
        else:
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "introuvable"})

    def do_PUT(self):
        url = urlsplit(self.path)
        if url.path != "/api/state":
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "introuvable"})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                self.send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "trop long"})
                return
            if "application/json" not in (self.headers.get("Content-Type") or ""):
                raise ValueError("Content-Type application/json attendu")
            body = json.loads(self.rfile.read(length) or b"null")
            force = parse_qs(url.query).get("force") == ["1"]
            self.send_json(*put_state(body, force))
        except (ValueError, json.JSONDecodeError) as e:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(e)})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    print(f"ring : port {port}, données {DATA_FILE}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
