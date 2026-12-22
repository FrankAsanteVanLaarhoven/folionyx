#!/usr/bin/env python3
"""Folionyx local UI server.

Zero dependencies: Python 3.8+ standard library only (macOS system python3 is fine).
Optional: lxml (XSD validation of RTI / Companies House files), arelle-release (deep iXBRL validation).

    cd ledgerlead
    python3 app/server.py            # then open http://localhost:8080
    python3 app/server.py --port 9000 --open

The server binds to 127.0.0.1 only. It serves the pack and the Folionyx engine
(double-entry ledger per client in archive/<client>/ledger/books.sqlite, bank feeds,
VAT/ITSA/RTI, Companies House, iXBRL and payroll - see app/folionyx/api.py).
Every change needs an explicit confirmation flag from the UI; nothing is ever sent
to HMRC or Companies House without a recorded human approval of the exact file.
"""
import argparse
import datetime
import json
import mimetypes
import os
import re
import shutil
import socket
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hmrc_public import read_public
from folionyx import __version__ as ENGINE_VERSION  # noqa: E402
from folionyx import api as engine  # noqa: E402
from folionyx.ledger import LedgerError  # noqa: E402
from folionyx import auth as _auth  # noqa: E402
from folionyx.auth import web as auth_web  # noqa: E402

APP_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(APP_DIR)  # the ledgerlead folder
STATIC = os.path.join(APP_DIR, "static")
ARCHIVE = os.path.join(ROOT, "archive")
NAME = "Folionyx"
VERSION = ENGINE_VERSION
TEMPLATES = {
    "company": "_client-template",
    "individual": "_individual-template",
}
TEXT_EXT = {".md", ".csv", ".json", ".txt", ".xml"}
SKIP_DIRS = {"app", "__pycache__", ".git", "node_modules"}
MAX_FILE = 2 * 1024 * 1024
MAX_POST = 65536
MAX_UPLOAD = 8 * 1024 * 1024      # bank statements and Xero / QuickBooks CSV exports
ALLOWED_HOSTS = {"localhost", "127.0.0.1", "[::1]"}
PRIVATE_DIR = os.path.join(APP_DIR, "data", "private")   # users, sealed TOTP secrets, auth key: never served, synced or zipped
AUTH = _auth.AuthStore(PRIVATE_DIR)


def html_escape(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def safe_path(rel):
    """Resolve a pack-relative path; return None if it escapes ROOT."""
    rel = (rel or "").replace("\\", "/").lstrip("/")
    full = os.path.realpath(os.path.join(ROOT, rel))
    root = os.path.realpath(ROOT)
    if full != root and not full.startswith(root + os.sep):
        return None
    priv = os.path.realpath(PRIVATE_DIR)
    if full == priv or full.startswith(priv + os.sep):
        return None
    return full


def build_tree(path, rel=""):
    node = {"name": os.path.basename(path) or "ledgerlead", "path": rel, "type": "dir", "children": []}
    try:
        entries = sorted(os.listdir(path), key=lambda s: s.lower())
    except OSError:
        return node
    dirs, files = [], []
    for e in entries:
        if e.startswith("."):
            continue
        full = os.path.join(path, e)
        child_rel = (rel + "/" + e) if rel else e
        if os.path.isdir(full):
            if rel == "" and e in SKIP_DIRS:
                continue
            if e in SKIP_DIRS:
                continue
            dirs.append(build_tree(full, child_rel))
        else:
            files.append({"name": e, "path": child_rel, "type": "file",
                          "ext": os.path.splitext(e)[1].lower()})
    node["children"] = dirs + files
    return node


def slugify(name):
    s = name.strip().lower()
    s = re.sub(r"[&+]", " and ", s)
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:60]


def list_clients():
    out = []
    if not os.path.isdir(ARCHIVE):
        return out
    for e in sorted(os.listdir(ARCHIVE), key=lambda s: s.lower()):
        full = os.path.join(ARCHIVE, e)
        if not os.path.isdir(full) or e.startswith("_") or e.startswith("."):
            continue
        meta = {"slug": e, "name": e, "template": "unknown", "created": None}
        mp = os.path.join(full, "CLIENT.json")
        if os.path.isfile(mp):
            try:
                with open(mp, encoding="utf-8") as f:
                    meta.update(json.load(f))
            except (OSError, ValueError):
                pass
        meta["path"] = "archive/" + e
        out.append(meta)
    return out


def copy_template(src, dst):
    """Copy a template tree (directories and file contents only, no metadata)."""
    os.makedirs(dst)
    for dirpath, dirnames, filenames in os.walk(src):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        rel = os.path.relpath(dirpath, src)
        target = dst if rel == "." else os.path.join(dst, rel)
        if not os.path.isdir(target):
            os.makedirs(target)
        for fn in filenames:
            if fn.startswith("."):
                continue
            shutil.copyfile(os.path.join(dirpath, fn), os.path.join(target, fn))


def create_client(name, template_key, entity=None):
    """entity (optional): {country, subdivision, legal_form, size_tier, listed, group, year_end, incorporated, flags, ...}
    validated against the jurisdiction packs; the folder template follows the legal form."""
    if entity:
        from folionyx import jurisdictions
        try:
            entity = jurisdictions.validate_entity(entity)
        except ValueError as exc:
            return 400, {"error": str(exc)}
        template_key = entity["template"]
    if template_key not in TEMPLATES:
        return 400, {"error": "Unknown template. Use 'company' or 'individual'."}
    name = (name or "").strip()
    if len(name) < 2 or len(name) > 120:
        return 400, {"error": "Enter the client's legal name (2 to 120 characters)."}
    slug = slugify(name)
    if not slug:
        return 400, {"error": "The name must contain letters or numbers."}
    src = os.path.join(ARCHIVE, TEMPLATES[template_key])
    dst = os.path.join(ARCHIVE, slug)
    if not os.path.isdir(src):
        return 500, {"error": "Template folder is missing: archive/" + TEMPLATES[template_key]}
    if os.path.exists(dst):
        return 409, {"error": "A client folder archive/%s already exists. Nothing was changed." % slug}
    try:
        copy_template(src, dst)
    except OSError as exc:
        shutil.rmtree(dst, ignore_errors=True)
        return 500, {"error": "Could not create the folder: %s" % exc}
    meta = {
        "name": name,
        "slug": slug,
        "template": template_key,
        "created": datetime.datetime.now().replace(microsecond=0).isoformat(),
        "created_by": NAME + " UI",
    }
    if entity:
        meta["entity"] = entity
    with open(os.path.join(dst, "CLIENT.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    # Rewrite the template's top README heading so the folder is clearly this client's
    readme = os.path.join(dst, "README.md")
    if os.path.isfile(readme):
        with open(readme, encoding="utf-8") as f:
            body = f.read()
        with open(readme, "w", encoding="utf-8") as f:
            f.write("# %s — client archive\n\nCreated %s from `archive/%s/`. Complete intake in `00-intake/` before any work starts.\n\n---\n\n%s"
                    % (name, meta["created"], TEMPLATES[template_key], body))
    meta["path"] = "archive/" + slug
    return 201, meta


class Handler(BaseHTTPRequestHandler):
    server_version = NAME + "/" + VERSION

    def log_message(self, fmt, *args):
        sys.stderr.write("[%s] %s\n" % (datetime.datetime.now().strftime("%H:%M:%S"), fmt % args))

    # --- helpers -------------------------------------------------------
    def _host_ok(self):
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].lower()
        return host in ALLOWED_HOSTS

    def _send(self, code, body, ctype="application/json; charset=utf-8", cookie=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _static(self, rel):
        rel = rel.lstrip("/") or "index.html"
        full = os.path.realpath(os.path.join(STATIC, rel))
        if not full.startswith(os.path.realpath(STATIC) + os.sep) or not os.path.isfile(full):
            return self._send(404, {"error": "Not found"})
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript",):
            ctype += "; charset=utf-8"
        with open(full, "rb") as f:
            self._send(200, f.read(), ctype)

    # --- routes --------------------------------------------------------
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, {"error": "Folionyx only answers on localhost."})
        u = urlparse(self.path)
        q = parse_qs(u.query)
        p = u.path
        token = auth_web.cookie_token(self.headers.get("Cookie"))
        sess, err = auth_web.gate(AUTH, "GET", p, token)
        if err:
            return self._send(err[0], {"error": err[1], "auth": True})
        if p == "/api/auth/status":
            return self._send(200, auth_web.status(AUTH, token))
        if p in ("/", "/index.html"):
            return self._static("index.html")
        if p.startswith("/static/"):
            return self._static(p[len("/static/"):])
        if p in ("/api/hmrc-public/guide", "/api/hmrc-public/changes"):
            if self.headers.get("X-Folionyx") != "1" or u.query:
                return self._send(403, {"error": "Use the public updates screen."})
            try:
                text = read_public(p.rsplit("/", 1)[1])
            except (OSError, ValueError):
                return self._send(502, {"error": "Public source unavailable."})
            return self._send(200, text, "text/plain; charset=utf-8")
        if p == "/api/info":
            return self._send(200, {"name": NAME, "version": VERSION, "root": os.path.basename(ROOT),
                                    "today": datetime.date.today().isoformat()})
        if p == "/api/squad":
            fp = os.path.join(ROOT, "squad", "squad.json")
            if not os.path.isfile(fp):
                return self._send(404, {"error": "squad/squad.json missing"})
            with open(fp, encoding="utf-8") as f:
                return self._send(200, f.read())
        if p == "/api/tree":
            return self._send(200, build_tree(ROOT))
        if p == "/api/file":
            rel = (q.get("path") or [""])[0]
            full = safe_path(rel)
            if not full or not os.path.isfile(full):
                return self._send(404, {"error": "File not found"})
            if os.path.splitext(full)[1].lower() not in TEXT_EXT:
                return self._send(415, {"error": "Only .md, .csv, .json and .txt files can be viewed"})
            if os.path.getsize(full) > MAX_FILE:
                return self._send(413, {"error": "File too large to preview"})
            with open(full, encoding="utf-8", errors="replace") as f:
                return self._send(200, {"path": rel, "content": f.read()})
        if p == "/api/checklists":
            d = os.path.join(ROOT, "checklists")
            items = []
            for e in sorted(os.listdir(d)) if os.path.isdir(d) else []:
                if e.endswith(".md"):
                    with open(os.path.join(d, e), encoding="utf-8") as f:
                        first = f.readline().strip().lstrip("# ").strip()
                    items.append({"id": e[:-3], "title": first, "path": "checklists/" + e})
            return self._send(200, items)
        if p == "/api/clients":
            return self._send(200, {"clients": list_clients(), "templates": list(TEMPLATES.keys())})
        if p == "/oauth/hmrc/callback":
            msg, ok = engine.oauth_callback(q)
            page = ('<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="3;url=/#/vat"><title>HMRC</title>'
                    '<body style="font-family:sans-serif;padding:40px"><h2>%s</h2><p>%s</p><p><a href="/#/vat">Back to Folionyx</a></p>'
                    % ("Connected" if ok else "Not connected", html_escape(msg)))
            return self._send(200 if ok else 400, page, "text/html; charset=utf-8")
        if p == "/api/engine/status" or p.startswith(("/api/c/", "/api/packs", "/api/news", "/api/compliance")):
            return self._engine(lambda: engine.get(ARCHIVE, p, q, self.server.server_address[1]))
        return self._send(404, {"error": "Not found"})

    def _engine(self, fn):
        try:
            code, body = fn()
        except engine.ApiError as e:
            code, body = e.code, {"error": e.msg}
        except LedgerError as e:
            code, body = 400, {"error": str(e)}
        except FileNotFoundError as e:
            code, body = 409, {"error": str(e)}
        except (ValueError, KeyError, TypeError) as e:
            code, body = 400, {"error": "Invalid request: %s" % e}
        except Exception as e:  # keep the UI informed instead of dropping the connection
            code, body = 500, {"error": "Unexpected error: %s: %s" % (type(e).__name__, e)}
        if isinstance(body, tuple) and body and body[0] == "html":
            return self._send(code, body[1], "text/html; charset=utf-8")
        return self._send(code, body if body is not None else {"ok": True})

    def do_POST(self):
        if not self._host_ok():
            return self._send(403, {"error": "Folionyx only answers on localhost."})
        origin = self.headers.get("Origin")
        if origin:
            ohost = urlparse(origin).hostname or ""
            if ohost not in ("localhost", "127.0.0.1", "::1"):
                return self._send(403, {"error": "Cross-origin request refused."})
        if self.headers.get("X-Folionyx") != "1":
            return self._send(403, {"error": "Missing UI header."})
        u = urlparse(self.path)
        limit = MAX_UPLOAD if re.search(r"/(bank/import|import/(preview|commit))$", u.path) else MAX_POST
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length > limit:
                return self._send(413, {"error": "Request too large (limit %d KB)" % (limit // 1024)})
            data = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(data, dict):
                raise ValueError("object expected")
        except (ValueError, TypeError):
            return self._send(400, {"error": "Invalid JSON"})
        token = auth_web.cookie_token(self.headers.get("Cookie"))
        if u.path.startswith("/api/auth/"):
            code, body, cookie = auth_web.handle(AUTH, u.path, data, token)
            return self._send(code, body, cookie=cookie)
        sess, err = auth_web.gate(AUTH, "POST", u.path, token)
        if err:
            return self._send(err[0], {"error": err[1], "auth": True})
        data.pop("_auth", None)                       # identity and MFA facts come from the session, never from the browser
        if sess:
            data["_auth"] = auth_web.engine_identity(sess)
            data["who"] = sess["user"]["display_name"]
        if u.path == "/api/demo" or u.path.startswith(("/api/c/", "/api/news")):
            return self._engine(lambda: engine.post(ARCHIVE, u.path, data, self.server.server_address[1],
                                                    os.path.join(ARCHIVE, TEMPLATES["company"])))
        if u.path == "/api/clients":
            if data.get("confirm") is not True:
                return self._send(400, {"error": "Confirmation required."})
            try:
                code, body = create_client(data.get("name"), data.get("template", "company"), data.get("entity"))
            except Exception as exc:  # keep the UI informed instead of dropping the connection
                code, body = 500, {"error": "Unexpected error: %s" % exc}
            return self._send(code, body)
        return self._send(404, {"error": "Not found"})


def port_free(host, port):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # match HTTPServer; ignore TIME_WAIT
    try:
        s.bind((host, port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def main():
    ap = argparse.ArgumentParser(description="Run the %s browser UI for the LedgerLead pack." % NAME)
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8080")))
    ap.add_argument("--open", action="store_true", help="open the browser automatically")
    args = ap.parse_args()
    host = "127.0.0.1"
    port = args.port
    for _ in range(20):
        if port_free(host, port):
            break
        port += 1
    else:
        sys.exit("No free port found near %d" % args.port)
    httpd = ThreadingHTTPServer((host, port), Handler)
    url = "http://localhost:%d" % port
    print("%s %s — serving %s" % (NAME, VERSION, ROOT), flush=True)
    print("Open %s in your browser. Press Ctrl+C to stop." % url, flush=True)
    if args.open:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    from folionyx import news as _news
    from folionyx.transport import UrllibTransport
    mins = _news.start_auto_refresh(ARCHIVE, UrllibTransport)
    if mins:
        print("News: refreshing enabled feeds every %d minutes (FOLIONYX_NEWS_AUTO_REFRESH_MINUTES)." % mins, flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
