#!/usr/bin/env python3
"""Foodexam-Server: liefert die App aus und speichert Profile pro Benutzerkonto.

Nur Python-Standardbibliothek (http.server, sqlite3, hashlib). Aufruf:

    python server.py serve              # Webserver starten
    python server.py passwd BENUTZER    # Passwort setzen (z. B. vergessen)
    python server.py users              # Konten auflisten
    python server.py backup ZIELDATEI   # Konsistente Kopie der Datenbank
"""
import base64
import getpass
import hashlib
import hmac
import json
import mimetypes
import os
import re
import secrets
import sqlite3
import sys
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(os.environ.get("STATIC_DIR", Path(__file__).with_name("public"))).resolve()
DB_PATH = os.environ.get("DB_PATH", "/data/foodexam.sqlite3")
LISTEN_PORT = int(os.environ.get("LISTEN_PORT", "8080"))
ALLOW_REGISTRATION = os.environ.get("ALLOW_REGISTRATION", "true").strip().lower() in ("1", "true", "yes", "on")

COOKIE = "foodexam_session"
SESSION_SECONDS = 90 * 24 * 3600
MAX_BODY = 2_000_000
USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,31}$")
ANSWERS = {"yes", "maybe", "depends", "no"}
SCRYPT = {"n": 2**14, "r": 8, "p": 1}

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
}


# --------------------------------------------------------------------------- Datenbank

def db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")
    return conn


@contextmanager
def transaction():
    """Eine Verbindung je Anfrage: Commit bei Erfolg, Rollback bei Fehler, danach schließen."""
    conn = db()
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db():
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    with transaction() as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                expires_at INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);
            CREATE TABLE IF NOT EXISTS profiles (
                user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                data TEXT NOT NULL,
                revision INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            );
            """
        )
        conn.execute("DELETE FROM sessions WHERE expires_at < ?", (int(time.time()),))


# --------------------------------------------------------------------------- Passwörter & Sitzungen

def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, maxmem=64 * 1024 * 1024, dklen=32, **SCRYPT)
    b64 = lambda b: base64.b64encode(b).decode()
    return f"scrypt${SCRYPT['n']}${SCRYPT['r']}${SCRYPT['p']}${b64(salt)}${b64(digest)}"


def check_password(password, stored):
    try:
        _, n, r, p, salt, digest = stored.split("$")
        expected = base64.b64decode(digest)
        actual = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p),
                                maxmem=64 * 1024 * 1024, dklen=len(expected))
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(conn, user_id):
    token = secrets.token_urlsafe(32)
    conn.execute("INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
                 (token_hash(token), user_id, int(time.time()) + SESSION_SECONDS))
    return token


class RateLimiter:
    """Begrenzt Fehlversuche je Schlüssel (Benutzername bzw. IP) in einem Zeitfenster."""

    def __init__(self):
        self.lock = threading.Lock()
        self.hits = {}

    def blocked(self, key, limit, window):
        now = time.time()
        with self.lock:
            recent = [t for t in self.hits.get(key, []) if now - t < window]
            self.hits[key] = recent
            return len(recent) >= limit

    def hit(self, key):
        with self.lock:
            self.hits.setdefault(key, []).append(time.time())
            if len(self.hits) > 10000:  # Speicher begrenzen
                self.hits.clear()


LIMITER = RateLimiter()


# --------------------------------------------------------------------------- Profilprüfung

class BadRequest(Exception):
    pass


def validate_state(s):
    """Spiegelt validate() aus app.js: nur bekannte Felder, Strings, begrenzte Größen."""
    if not isinstance(s, dict):
        raise BadRequest("Ungültiges Profil")
    clean = {"answers": {}, "notes": {}, "profile": {}, "custom": []}
    for key in ("answers", "notes", "profile"):
        part = s.get(key) or {}
        if not isinstance(part, dict) or len(part) > 20000:
            raise BadRequest("Ungültige Felder")
        for k, v in part.items():
            if not isinstance(v, str) or len(k) > 200:
                raise BadRequest("Ungültige Werte")
            if k in ("__proto__", "constructor", "prototype"):
                continue
            if key == "answers" and v not in ANSWERS:
                raise BadRequest("Ungültige Auswahl")
            clean[key][k] = v[:10000]
    custom = s.get("custom") or []
    if not isinstance(custom, list) or len(custom) > 5000:
        raise BadRequest("Ungültige Ergänzungen")
    ids = set()
    for item in custom:
        if (not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"].startswith("custom-")
                or len(item["id"]) > 100 or item["id"] in ids or not isinstance(item.get("name"), str)
                or not item["name"].strip() or type(item.get("group")) is not int or not 0 <= item["group"] < 100):
            raise BadRequest("Ungültiges eigenes Lebensmittel")
        ids.add(item["id"])
        clean["custom"].append({"id": item["id"], "name": item["name"][:120], "group": item["group"]})
    return clean


# --------------------------------------------------------------------------- HTTP

class Handler(BaseHTTPRequestHandler):
    server_version = "foodexam"
    sys_version = ""
    timeout = 20

    # ---- Hilfen
    def send(self, status, body=b"", content_type="application/json; charset=utf-8", headers=None):
        self.send_response(status)
        for k, v in SECURITY_HEADERS.items():
            self.send_header(k, v)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, status, data, headers=None):
        h = {"Cache-Control": "no-store"}
        h.update(headers or {})
        self.send(status, json.dumps(data, ensure_ascii=False).encode(), headers=h)

    def error(self, status, message):
        self.json(status, {"error": message})

    def client_ip(self):
        return self.client_address[0]

    def cookie_header(self, token, max_age):
        secure = "; Secure" if self.headers.get("X-Forwarded-Proto", "").lower() == "https" else ""
        return f"{COOKIE}={token}; Path=/; Max-Age={max_age}; HttpOnly; SameSite=Lax{secure}"

    def session_token(self):
        for part in (self.headers.get("Cookie") or "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == COOKIE and value:
                return value
        return None

    def current_user(self, conn):
        token = self.session_token()
        if not token:
            return None
        row = conn.execute(
            "SELECT users.id, users.username, users.password_hash FROM sessions JOIN users ON users.id = sessions.user_id "
            "WHERE sessions.token_hash = ? AND sessions.expires_at > ?", (token_hash(token), int(time.time()))).fetchone()
        return row

    def read_json(self):
        if self.headers.get("X-Foodexam") != "1":  # Schutz gegen Cross-Site-Anfragen
            raise BadRequest("Anfrage abgelehnt")
        if not (self.headers.get("Content-Type") or "").startswith("application/json"):
            raise BadRequest("JSON erwartet")
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise BadRequest("Ungültige Länge")
        if length > MAX_BODY:
            raise BadRequest("Anfrage zu groß")
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, UnicodeDecodeError):
            raise BadRequest("Ungültiges JSON")
        if not isinstance(data, dict):
            raise BadRequest("Ungültiges JSON")
        return data

    # ---- Routing
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/healthz":
            return self.send(200, b"ok\n", "text/plain; charset=utf-8", {"Cache-Control": "no-store"})
        if path.startswith("/api/"):
            return self.api("GET", path)
        return self.static(path)

    def do_POST(self):
        self.api("POST", urlsplit(self.path).path)

    def do_PUT(self):
        self.api("PUT", urlsplit(self.path).path)

    def static(self, path):
        rel = unquote(path).lstrip("/") or "index.html"
        target = (ROOT / rel).resolve()
        if target.is_dir():
            target = target / "index.html"
        if ROOT not in target.parents or not target.is_file() or any(p.startswith(".") for p in target.relative_to(ROOT).parts):
            return self.send(404, b"Not found\n", "text/plain; charset=utf-8")
        stat = target.stat()
        etag = f'"{stat.st_mtime_ns:x}-{stat.st_size:x}"'
        headers = {"Cache-Control": "no-cache", "ETag": etag}
        if self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            for k, v in {**SECURITY_HEADERS, **headers}.items():
                self.send_header(k, v)
            self.end_headers()
            return
        ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        self.send(200, target.read_bytes(), ctype, headers)

    def api(self, method, path):
        try:
            with transaction() as conn:
                route = {
                    ("GET", "/api/me"): self.api_me,
                    ("POST", "/api/register"): self.api_register,
                    ("POST", "/api/login"): self.api_login,
                    ("POST", "/api/logout"): self.api_logout,
                    ("GET", "/api/state"): self.api_get_state,
                    ("PUT", "/api/state"): self.api_put_state,
                    ("POST", "/api/password"): self.api_password,
                    ("POST", "/api/delete-account"): self.api_delete_account,
                }.get((method, path))
                if not route:
                    return self.error(404, "Unbekannte Adresse")
                body = self.read_json() if method != "GET" else None
                route(conn, body)
        except BadRequest as e:
            self.error(400, str(e))
        except Exception as e:  # nichts Internes an den Browser geben
            self.log_error("API-Fehler %s %s: %r", method, path, e)
            self.error(500, "Interner Serverfehler")

    def require_user(self, conn):
        user = self.current_user(conn)
        if not user:
            self.error(401, "Bitte anmelden")
        return user

    # ---- Endpunkte
    def api_me(self, conn, _):
        user = self.current_user(conn)
        self.json(200, {"user": user["username"] if user else None, "registration": ALLOW_REGISTRATION})

    def credentials(self, body):
        username = str(body.get("username", "")).strip().lower()
        password = body.get("password")
        if not isinstance(password, str):
            raise BadRequest("Passwort fehlt")
        return username, password

    def api_register(self, conn, body):
        if not ALLOW_REGISTRATION:
            return self.error(403, "Neue Konten sind auf diesem Server deaktiviert")
        ip_key = ("register", self.client_ip())
        if LIMITER.blocked(ip_key, 10, 3600):
            return self.error(429, "Zu viele neue Konten. Bitte später erneut versuchen")
        username, password = self.credentials(body)
        if not USERNAME_RE.match(username):
            raise BadRequest("Benutzername: 3–32 Zeichen, Kleinbuchstaben, Ziffern, Punkt, Binde- oder Unterstrich")
        if not 8 <= len(password) <= 200:
            raise BadRequest("Passwort: mindestens 8 Zeichen")
        try:
            cur = conn.execute("INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
                               (username, hash_password(password), int(time.time())))
        except sqlite3.IntegrityError:
            return self.error(409, "Dieser Benutzername ist bereits vergeben")
        LIMITER.hit(ip_key)
        token = create_session(conn, cur.lastrowid)
        self.json(201, {"user": username}, {"Set-Cookie": self.cookie_header(token, SESSION_SECONDS)})

    def api_login(self, conn, body):
        username, password = self.credentials(body)
        user_key, ip_key = ("login-user", username), ("login-ip", self.client_ip())
        if LIMITER.blocked(user_key, 10, 900) or LIMITER.blocked(ip_key, 50, 900):
            return self.error(429, "Zu viele Fehlversuche. Bitte in 15 Minuten erneut versuchen")
        row = conn.execute("SELECT id, password_hash FROM users WHERE username = ?", (username,)).fetchone()
        if not check_password(password, row["password_hash"] if row else DUMMY_HASH) or not row:
            LIMITER.hit(user_key)
            LIMITER.hit(ip_key)
            return self.error(401, "Benutzername oder Passwort falsch")
        token = create_session(conn, row["id"])
        self.json(200, {"user": username}, {"Set-Cookie": self.cookie_header(token, SESSION_SECONDS)})

    def api_logout(self, conn, _):
        token = self.session_token()
        if token:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash(token),))
        self.json(200, {"user": None}, {"Set-Cookie": self.cookie_header("", 0)})

    def api_get_state(self, conn, _):
        user = self.require_user(conn)
        if not user:
            return
        row = conn.execute("SELECT data, revision, updated_at FROM profiles WHERE user_id = ?", (user["id"],)).fetchone()
        if not row:
            return self.json(200, {"state": None, "revision": 0, "updatedAt": None})
        self.json(200, {"state": json.loads(row["data"]), "revision": row["revision"], "updatedAt": row["updated_at"]})

    def api_put_state(self, conn, body):
        user = self.require_user(conn)
        if not user:
            return
        state = validate_state(body.get("state"))
        base = body.get("revision")
        if type(base) is not int:
            raise BadRequest("Revision fehlt")
        row = conn.execute("SELECT revision FROM profiles WHERE user_id = ?", (user["id"],)).fetchone()
        current = row["revision"] if row else 0
        if base != current:
            return self.json(409, {"error": "Das Profil wurde inzwischen auf einem anderen Gerät geändert",
                                   "revision": current})
        data, now = json.dumps(state, ensure_ascii=False, separators=(",", ":")), int(time.time())
        conn.execute(
            "INSERT INTO profiles (user_id, data, revision, updated_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET data = excluded.data, revision = excluded.revision, "
            "updated_at = excluded.updated_at", (user["id"], data, current + 1, now))
        self.json(200, {"revision": current + 1, "updatedAt": now})

    def api_password(self, conn, body):
        user = self.require_user(conn)
        if not user:
            return
        current, new = body.get("current"), body.get("new")
        if not isinstance(current, str) or not isinstance(new, str):
            raise BadRequest("Passwort fehlt")
        if not check_password(current, user["password_hash"]):
            return self.error(403, "Aktuelles Passwort ist falsch")
        if not 8 <= len(new) <= 200:
            raise BadRequest("Neues Passwort: mindestens 8 Zeichen")
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(new), user["id"]))
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (user["id"],))  # andere Geräte abmelden
        token = create_session(conn, user["id"])
        self.json(200, {"user": user["username"]}, {"Set-Cookie": self.cookie_header(token, SESSION_SECONDS)})

    def api_delete_account(self, conn, body):
        user = self.require_user(conn)
        if not user:
            return
        if not isinstance(body.get("password"), str) or not check_password(body["password"], user["password_hash"]):
            return self.error(403, "Passwort ist falsch")
        conn.execute("DELETE FROM users WHERE id = ?", (user["id"],))
        self.json(200, {"user": None}, {"Set-Cookie": self.cookie_header("", 0)})


# --------------------------------------------------------------------------- Kommandozeile

def cmd_passwd(username):
    username = username.strip().lower()
    password = getpass.getpass(f"Neues Passwort für {username}: ")
    if len(password) < 8 or password != getpass.getpass("Wiederholen: "):
        sys.exit("Abgebrochen: Passwörter ungleich oder kürzer als 8 Zeichen.")
    with transaction() as conn:
        cur = conn.execute("UPDATE users SET password_hash = ? WHERE username = ?", (hash_password(password), username))
        if not cur.rowcount:
            if not USERNAME_RE.match(username):
                sys.exit("Ungültiger Benutzername.")
            conn.execute("INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
                         (username, hash_password(password), int(time.time())))
            print(f"Konto {username} angelegt.")
        else:
            conn.execute("DELETE FROM sessions WHERE user_id = (SELECT id FROM users WHERE username = ?)", (username,))
            print(f"Passwort für {username} geändert; bestehende Anmeldungen wurden beendet.")


def cmd_users():
    with transaction() as conn:
        for row in conn.execute("SELECT u.username, u.created_at, p.updated_at FROM users u "
                                "LEFT JOIN profiles p ON p.user_id = u.id ORDER BY u.username"):
            fmt = lambda t: time.strftime("%Y-%m-%d %H:%M", time.localtime(t)) if t else "–"
            print(f"{row['username']:<32} angelegt {fmt(row['created_at'])}  zuletzt gespeichert {fmt(row['updated_at'])}")


def cmd_backup(target):
    with transaction() as src:
        dst = sqlite3.connect(target)
        try:
            src.backup(dst)
        finally:
            dst.close()
    print(f"Sicherung geschrieben: {target}")


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "serve"
    init_db()
    if cmd == "serve":
        server = ThreadingHTTPServer(("0.0.0.0", LISTEN_PORT), Handler)
        server.daemon_threads = True
        print(f"Foodexam läuft auf Port {LISTEN_PORT} · Datenbank {DB_PATH} · "
              f"Registrierung {'offen' if ALLOW_REGISTRATION else 'geschlossen'}", flush=True)
        server.serve_forever()
    elif cmd == "passwd" and len(argv) == 3:
        cmd_passwd(argv[2])
    elif cmd == "users":
        cmd_users()
    elif cmd == "backup" and len(argv) == 3:
        cmd_backup(argv[2])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
