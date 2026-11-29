"""News module (phase 16): pluggable sources, RSS/Atom parsing, SEC EDGAR, tagging by jurisdiction and topic,
linking to clients, stored in app/data/news.sqlite. Read-only: Folionyx only GETs public feeds you have enabled.
"""
import datetime
import html
import json
import os
import re
import sqlite3
import time
import xml.etree.ElementTree as ET

from . import sources as S

SCHEMA = r"""
CREATE TABLE IF NOT EXISTS items (
  id INTEGER PRIMARY KEY, source TEXT NOT NULL, guid TEXT NOT NULL, title TEXT NOT NULL, link TEXT, published TEXT, summary TEXT,
  jurisdictions TEXT NOT NULL, topics TEXT NOT NULL, fetched_at TEXT NOT NULL, UNIQUE (source, guid));
CREATE TABLE IF NOT EXISTS fetch_log (id INTEGER PRIMARY KEY, source TEXT NOT NULL, at TEXT NOT NULL, status TEXT NOT NULL, added INTEGER, detail TEXT);
CREATE TABLE IF NOT EXISTS watch (id INTEGER PRIMARY KEY, slug TEXT NOT NULL, term TEXT NOT NULL, created_at TEXT NOT NULL, created_by TEXT NOT NULL, UNIQUE (slug, term));
"""

ATOM = "{http://www.w3.org/2005/Atom}"
EU = ("AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE", "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE")

JURIS_WORDS = [
    (r"\bHMRC\b|Companies House|\bUK\b|United Kingdom|Britain|\bGOV\.UK\b|Making Tax Digital", "GB"),
    (r"\bSEC\b|\bIRS\b|United States|\bU\.S\.|Federal Reserve|\bEDGAR\b", "US"),
    (r"\bCRA\b|Canada Revenue|Canada|Ontario|Quebec|Québec|British Columbia|Alberta", "CA"),
    (r"European Commission|\bEU\b|European Union|ViDA|EUR-Lex", "EU"),
    (r"Germany|German|Bundes", "DE"), (r"France|French", "FR"), (r"Italy|Italian", "IT"), (r"Spain|Spanish", "ES"),
    (r"Netherlands|Dutch", "NL"), (r"Poland|Polish|KSeF", "PL"), (r"Belgium|Belgian", "BE"), (r"Sweden|Swedish", "SE"),
    (r"Ireland|Irish", "IE"), (r"Austria|Austrian", "AT"), (r"Denmark|Danish", "DK"), (r"Romania|Romanian", "RO"),
    (r"Gulf|\bUAE\b|Saudi|\bOPEC\b|Qatar|Oman|Kuwait|Bahrain", "GULF"), (r"Japan|China|Hong Kong|Singapore|India|\bAsia", "ASIA"),
]
TOPIC_WORDS = [
    (r"\bVAT\b|value added tax|GST|HST|sales tax", "vat"), (r"corporation tax|corporate (income )?tax|\bCIT\b|franchise tax|Pillar Two", "corporate_tax"),
    (r"PAYE|payroll|National Insurance|\bRTI\b|withholding|employment tax", "payroll"),
    (r"Companies House|confirmation statement|director|PSC|identity verification|company law|register", "company_law"),
    (r"e-?invoic|KSeF|\bSDI\b|Peppol|Factur|e-?Rechnung|VERI\*?FACTU", "e_invoicing"),
    (r"10-K|10-Q|8-K|20-F|S-1|prospectus|securities|filing", "securities"), (r"penalt|late filing|interest charge|fine", "penalties"),
    (r"deadline|due date|extension", "deadlines"), (r"oil|crude|\bLNG\b|Brent|OPEC|energy", "energy"),
    (r"market|shares|stock|bond|yield|earnings", "markets"), (r"Self Assessment|personal tax|income tax|capital gains|inheritance tax", "personal_tax"),
    (r"R&D|research and development|relief|allowance|credit", "reliefs"),
]


def db_path(archive):
    root = os.path.dirname(os.path.abspath(archive))
    d = os.path.join(root, "app", "data")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "news.sqlite")


def connect(archive):
    c = sqlite3.connect(db_path(archive))
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    return c


def _now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()


def _clean(s, n=500):
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    s = re.sub(r"\s+", " ", s).strip()
    return s[:n] + ("…" if len(s) > n else "")


def _date(s):
    if not s:
        return None
    s = s.strip()
    for fmt in ("%a, %d %b %Y %H:%M:%S %z", "%a, %d %b %Y %H:%M:%S %Z", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d"):
        try:
            d = datetime.datetime.strptime(s.replace("Z", "+0000") if "%z" in fmt and s.endswith("Z") else s, fmt)
            if d.tzinfo is None:
                d = d.replace(tzinfo=datetime.timezone.utc)
            return d.astimezone(datetime.timezone.utc).isoformat()
        except ValueError:
            continue
    try:
        return datetime.datetime.fromisoformat(s).astimezone(datetime.timezone.utc).isoformat()
    except ValueError:
        return None


def parse_feed(body):
    """RSS 2.0 or Atom -> list of {guid, title, link, published, summary}. Uses the stdlib parser; DTDs and
    external entities are refused."""
    if isinstance(body, bytes):
        body = body.decode("utf-8", "replace")
    if re.search(r"<!DOCTYPE|<!ENTITY", body[:2000], re.I):
        raise ValueError("Feed contains a DOCTYPE/ENTITY declaration - refused")
    root = ET.fromstring(body.lstrip("\ufeff").strip())
    out = []
    if root.tag == ATOM + "feed":
        for e in root.findall(ATOM + "entry"):
            link = None
            for l in e.findall(ATOM + "link"):
                if l.get("rel") in (None, "alternate"):
                    link = l.get("href"); break
            out.append({"guid": (e.findtext(ATOM + "id") or link or e.findtext(ATOM + "title") or "").strip(), "title": _clean(e.findtext(ATOM + "title"), 300),
                        "link": link, "published": _date(e.findtext(ATOM + "published") or e.findtext(ATOM + "updated")),
                        "summary": _clean(e.findtext(ATOM + "summary") or "")})
    else:
        ch = root.find("channel") if root.tag == "rss" else root
        for it in (ch.findall("item") if ch is not None else []):
            link = (it.findtext("link") or "").strip() or None
            out.append({"guid": (it.findtext("guid") or link or it.findtext("title") or "").strip(), "title": _clean(it.findtext("title"), 300),
                        "link": link, "published": _date(it.findtext("pubDate")), "summary": _clean(it.findtext("description") or "")})
    return [x for x in out if x["title"] and x["guid"]]


def tag(item, src):
    text = "%s %s" % (item.get("title", ""), item.get("summary", ""))
    j = list(src.get("jurisdictions") or [])
    for rx, code in JURIS_WORDS:
        if re.search(rx, text) and code not in j:
            j.append(code)
    t = list(src.get("topics") or [])
    for rx, topic in TOPIC_WORDS:
        if re.search(rx, text, re.I) and topic not in t:
            t.append(topic)
    return j, t


def _store(c, sid, items, src):
    added = 0
    for it in items:
        j, t = tag(it, src)
        cur = c.execute("INSERT OR IGNORE INTO items(source,guid,title,link,published,summary,jurisdictions,topics,fetched_at) VALUES (?,?,?,?,?,?,?,?,?)",
                        (sid, it["guid"][:500], it["title"], it.get("link"), it.get("published"), it.get("summary"), json.dumps(j), json.dumps(t), _now()))
        added += cur.rowcount
    return added


def _headers(src, env):
    h = {"Accept": "application/atom+xml, application/rss+xml, application/xml, application/json;q=0.9"}
    ua = (env.get("SEC_USER_AGENT") or "").strip() if src["kind"] == "edgar" else ""
    h["User-Agent"] = ua or "Folionyx news reader (no contact configured)"
    return h


def refresh(archive, transport, only=None, env=None, tickers=(), ciks=(), pause=0.15):
    """Fetch enabled sources. Returns per-source results. Disabled sources are skipped with the reason."""
    env = os.environ if env is None else env
    c = connect(archive)
    results = []
    try:
        for src in S.SOURCES:
            if only and src["id"] not in only:
                continue
            on, why = S.state(src, env)
            if not on:
                results.append({"source": src["id"], "status": "skipped", "reason": why}); continue
            urls = []
            if src.get("per_ticker"):
                urls = [src["url"].replace("{ticker}", re.sub(r"[^A-Z0-9.\-^]", "", t.upper())) for t in tickers][:20]
            else:
                urls = [S.feed_url(src, env)]
            if src["kind"] == "edgar":
                urls += [src["submissions_url"] % int(k) for k in ciks if str(k).isdigit()][:20]
            added, errors = 0, []
            for u in urls:
                r = transport.request("GET", u, _headers(src, env))
                if r.status != 200:
                    errors.append("%s -> HTTP %s" % (u, r.status)); continue
                try:
                    if u.endswith(".json"):
                        items = edgar_items(r.json())
                    else:
                        items = parse_feed(r.body)
                except (ValueError, ET.ParseError) as e:
                    errors.append("%s -> %s" % (u, e)); continue
                added += _store(c, src["id"], items, src)
                if pause:
                    time.sleep(pause)
            status = "ok" if not errors else ("partial" if added else "error")
            c.execute("INSERT INTO fetch_log(source,at,status,added,detail) VALUES (?,?,?,?,?)", (src["id"], _now(), status, added, "; ".join(errors)[:2000]))
            results.append({"source": src["id"], "status": status, "added": added, "errors": errors})
        c.commit()
    finally:
        c.close()
    return results


def edgar_items(data, limit=40):
    """data.sec.gov submissions JSON -> items (one per recent filing)."""
    name = data.get("name") or ""
    cik = str(data.get("cik") or "").lstrip("0")
    rec = (data.get("filings") or {}).get("recent") or {}
    out = []
    for i, form in enumerate((rec.get("form") or [])[:limit]):
        acc = rec["accessionNumber"][i]
        doc = (rec.get("primaryDocument") or [""] * (i + 1))[i]
        link = "https://www.sec.gov/Archives/edgar/data/%s/%s/%s" % (cik, acc.replace("-", ""), doc) if doc else None
        out.append({"guid": acc, "title": "%s - %s filed %s" % (name, form, rec["filingDate"][i]), "link": link,
                    "published": _date(rec["filingDate"][i]), "summary": "Form %s; report date %s" % (form, (rec.get("reportDate") or [""] * (i + 1))[i] or "n/a")})
    return out


def client_scopes(archive):
    """{slug: {"name", "jurisdictions": set, "terms": [watch terms]}} from CLIENT.json entities and the watch list."""
    out = {}
    for slug in sorted(os.listdir(archive)) if os.path.isdir(archive) else []:
        p = os.path.join(archive, slug, "CLIENT.json")
        if slug.startswith("_") or not os.path.isfile(p):
            continue
        with open(p, encoding="utf-8") as f:
            meta = json.load(f)
        e = meta.get("entity") or {}
        j = set()
        if e.get("country"):
            j.add(e["country"])
            if e["country"] in EU:
                j.add("EU")
        out[slug] = {"name": meta.get("name", slug), "jurisdictions": j, "terms": [meta.get("name", "")]}
    c = connect(archive)
    try:
        for r in c.execute("SELECT slug, term FROM watch"):
            out.setdefault(r["slug"], {"name": r["slug"], "jurisdictions": set(), "terms": []})["terms"].append(r["term"])
    finally:
        c.close()
    return out


def links_for(item, scopes):
    """Clients an item is relevant to: named by a watch term (strong) or in the client's jurisdiction (jurisdiction)."""
    text = ("%s %s" % (item["title"], item.get("summary") or "")).lower()
    out = []
    for slug, s in scopes.items():
        terms = [t for t in s["terms"] if t and len(t) >= 3 and t.lower() in text]
        if terms:
            out.append({"slug": slug, "name": s["name"], "why": "mentions " + ", ".join(terms[:3])})
        elif s["jurisdictions"] & set(item["jurisdictions"]):
            out.append({"slug": slug, "name": s["name"], "why": "jurisdiction"})
    return out


def query(archive, jurisdiction=None, topic=None, source=None, client=None, q=None, limit=100):
    c = connect(archive)
    try:
        rows = [dict(r) for r in c.execute("SELECT * FROM items ORDER BY COALESCE(published, fetched_at) DESC, id DESC LIMIT 2000")]
        log = [dict(r) for r in c.execute("SELECT source, MAX(at) at, status, added, detail FROM fetch_log GROUP BY source")]
    finally:
        c.close()
    scopes = client_scopes(archive)
    all_j = sorted({j for r in rows for j in json.loads(r["jurisdictions"])})
    out = []
    for r in rows:
        r["jurisdictions"], r["topics"] = json.loads(r["jurisdictions"]), json.loads(r["topics"])
        if jurisdiction and jurisdiction not in r["jurisdictions"]:
            continue
        if topic and topic not in r["topics"]:
            continue
        if source and r["source"] != source:
            continue
        if q and q.lower() not in (r["title"] + " " + (r["summary"] or "")).lower():
            continue
        r["clients"] = links_for(r, scopes)
        if client and client not in [x["slug"] for x in r["clients"]]:
            continue
        out.append(r)
        if len(out) >= limit:
            break
    return {"items": out, "fetch_log": log, "filters": {"jurisdictions": all_j,
            "topics": sorted({t for _, t in TOPIC_WORDS} | {"tax", "legislation", "macro"}), "sources": [s["id"] for s in S.SOURCES], "clients": sorted(scopes)}}


_auto = {"thread": None}


def start_auto_refresh(archive, transport_factory, env=None):
    """Background refresh of enabled sources every FOLIONYX_NEWS_AUTO_REFRESH_MINUTES (minimum 15; off when unset)."""
    import threading
    env = os.environ if env is None else env
    try:
        minutes = int(env.get("FOLIONYX_NEWS_AUTO_REFRESH_MINUTES") or 0)
    except ValueError:
        minutes = 0
    if minutes <= 0 or _auto["thread"]:
        return None
    minutes = max(minutes, 15)

    def loop():
        while True:
            try:
                refresh(archive, transport_factory())
            except Exception as e:  # keep the server running; the error is logged in fetch_log on the next success
                c = connect(archive)
                try:
                    c.execute("INSERT INTO fetch_log(source,at,status,added,detail) VALUES (?,?,?,?,?)", ("auto", _now(), "error", 0, str(e)[:500]))
                    c.commit()
                finally:
                    c.close()
            time.sleep(minutes * 60)
    t = threading.Thread(target=loop, name="folionyx-news", daemon=True)
    t.start()
    _auto["thread"] = t
    return minutes


def _qv(q, k):
    v = q.get(k)
    if isinstance(v, list):
        v = v[0] if v else None
    return v or None


def api_get(archive, path, q):
    if path in ("/api/news", "/api/news/"):
        return 200, query(archive, _qv(q, "jurisdiction"), _qv(q, "topic"), _qv(q, "source"), _qv(q, "client"), _qv(q, "q"), int(_qv(q, "limit") or 100))
    if path == "/api/news/sources":
        return 200, {"sources": S.public_view()}
    if path == "/api/news/watch":
        c = connect(archive)
        try:
            return 200, {"watch": [dict(r) for r in c.execute("SELECT * FROM watch ORDER BY slug, term")]}
        finally:
            c.close()
    from ..api import ApiError
    raise ApiError(404, "Not found")


def api_post(archive, path, d):
    from ..api import ApiError, _transport
    who = (d.get("who") or "").strip()
    if path == "/api/news/refresh":
        only = d.get("sources") or None
        c = connect(archive)
        try:
            w = [r["term"] for r in c.execute("SELECT term FROM watch")]
        finally:
            c.close()
        tickers = [t[7:] for t in w if t.upper().startswith("TICKER:")]
        ciks = [t[4:] for t in w if t.upper().startswith("CIK:")]
        return 200, {"results": refresh(archive, _transport(), only, tickers=tickers, ciks=ciks)}
    if path == "/api/news/watch":
        if not who:
            raise ApiError(400, "Enter your name (who is doing this).")
        slug, term = (d.get("slug") or "").strip(), (d.get("term") or "").strip()
        if not re.match(r"^[a-z0-9][a-z0-9-]{0,80}$", slug) or not (2 <= len(term) <= 120):
            raise ApiError(400, "Give a client and a watch term (2-120 characters; TICKER:XYZ or CIK:0000320193 for market and EDGAR feeds)")
        c = connect(archive)
        try:
            if d.get("remove"):
                c.execute("DELETE FROM watch WHERE slug=? AND term=?", (slug, term))
            else:
                c.execute("INSERT OR IGNORE INTO watch(slug,term,created_at,created_by) VALUES (?,?,?,?)", (slug, term, _now(), who))
            c.commit()
        finally:
            c.close()
        return 200, {"ok": True}
    raise ApiError(404, "Not found")
