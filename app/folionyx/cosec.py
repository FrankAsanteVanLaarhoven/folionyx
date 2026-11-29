"""Company secretary module (UK pack): statutory registers, PSC and identity-verification checks, and templates for
board minutes (with key notes), written resolutions and AGM notices.

Registers are append-and-cease only: entries are never edited or deleted, so the register keeps its history
(Companies Act 2006 s113 members, s162 directors, s790M PSC; charge instruments s859P - source uk_ca2006_registers).
Filings that follow from register changes (AP01, TM01, PSC01, PSC07, CS01) go through the normal approval gate.
"""
import datetime
import json
import os

from . import db as _db

SCHEMA = r"""
CREATE TABLE IF NOT EXISTS cosec_members (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, address TEXT, share_class TEXT NOT NULL DEFAULT 'Ordinary', shares INTEGER NOT NULL,
  entered TEXT NOT NULL, ceased TEXT, source_document TEXT NOT NULL, created_by TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cosec_directors (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT, service_address TEXT, nationality TEXT, occupation TEXT, dob_month_year TEXT,
  appointed TEXT NOT NULL, resigned TEXT, idv_status TEXT NOT NULL DEFAULT 'not verified' CHECK (idv_status IN ('not verified','verified')),
  idv_date TEXT, source_document TEXT NOT NULL, created_by TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cosec_psc (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'individual' CHECK (kind IN ('individual','relevant legal entity','other registrable person')),
  natures_of_control TEXT NOT NULL, notifiable_on TEXT NOT NULL, ceased TEXT, idv_status TEXT NOT NULL DEFAULT 'not verified'
  CHECK (idv_status IN ('not verified','verified','not required')), idv_date TEXT, source_document TEXT NOT NULL, created_by TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cosec_charges (
  id INTEGER PRIMARY KEY, charge_code TEXT, created_on TEXT NOT NULL, persons_entitled TEXT NOT NULL, description TEXT NOT NULL,
  satisfied_on TEXT, instrument_path TEXT, source_document TEXT NOT NULL, created_by TEXT NOT NULL, created_at TEXT NOT NULL);
"""

REGISTERS = {
    "members": ("cosec_members", ("name", "address", "share_class", "shares", "entered"), "ceased", "s113"),
    "directors": ("cosec_directors", ("name", "email", "service_address", "nationality", "occupation", "dob_month_year", "appointed", "idv_status", "idv_date"), "resigned", "s162"),
    "psc": ("cosec_psc", ("name", "kind", "natures_of_control", "notifiable_on", "idv_status", "idv_date"), "ceased", "s790M"),
    "charges": ("cosec_charges", ("charge_code", "created_on", "persons_entitled", "description", "instrument_path"), "satisfied_on", "s859P"),
}
REQUIRED = {"members": ("name", "shares", "entered"), "directors": ("name", "appointed"), "psc": ("name", "natures_of_control", "notifiable_on"),
            "charges": ("created_on", "persons_entitled", "description")}
WR_EXCLUDED = {"remove_director": "s168 removal of a director before the end of their term", "remove_auditor": "s510 removal of an auditor before the end of their term"}


class CosecError(ValueError):
    pass


def ensure(conn):
    conn.executescript(SCHEMA)


def _date(s, f):
    try:
        datetime.date.fromisoformat(s)
    except Exception:
        raise CosecError("%s must be a date (YYYY-MM-DD)" % f)
    return s


def add(conn, register, entry, who, source_document):
    ensure(conn)
    if register not in REGISTERS:
        raise CosecError("Unknown register")
    if not (who or "").strip():
        raise CosecError("Record who is making the entry")
    if not (source_document or "").strip():
        raise CosecError("Record the source document (e.g. stock transfer form, consent to act, PSC notice)")
    table, cols, _, _ = REGISTERS[register]
    for k in REQUIRED[register]:
        if entry.get(k) in (None, ""):
            raise CosecError("%s is required" % k.replace("_", " "))
    for k in ("entered", "appointed", "notifiable_on", "created_on", "idv_date"):
        if entry.get(k):
            _date(entry[k], k)
    vals = dict((c, entry.get(c)) for c in cols)
    if register == "members":
        vals["shares"] = int(entry["shares"])
        if vals["shares"] <= 0:
            raise CosecError("shares must be positive")
        vals["share_class"] = entry.get("share_class") or "Ordinary"
    if register == "psc":
        noc = entry["natures_of_control"]
        vals["natures_of_control"] = json.dumps(noc if isinstance(noc, list) else [noc])
        vals["kind"] = entry.get("kind") or "individual"
        vals["idv_status"] = entry.get("idv_status") or ("not verified" if vals["kind"] == "individual" else "not required")
    if register == "directors":
        vals["idv_status"] = entry.get("idv_status") or "not verified"
    keys = [k for k in vals if vals[k] is not None]
    q = "INSERT INTO %s(%s, source_document, created_by, created_at) VALUES (%s)" % (table, ",".join(keys), ",".join("?" * (len(keys) + 3)))
    cur = conn.execute(q, [vals[k] for k in keys] + [source_document, who, _db.now()])
    _db.audit(conn, who, "register_entry", table, str(cur.lastrowid), {"register": register, "source_document": source_document})
    return dict(conn.execute("SELECT * FROM %s WHERE id=?" % table, (cur.lastrowid,)).fetchone())


def cease(conn, register, rid, on, who, source_document):
    ensure(conn)
    table, _, col, _ = REGISTERS[register]
    _date(on, "date")
    if not (who or "").strip() or not (source_document or "").strip():
        raise CosecError("Record who and the source document")
    r = conn.execute("SELECT * FROM %s WHERE id=?" % table, (rid,)).fetchone()
    if not r:
        raise CosecError("No such entry")
    if r[col]:
        raise CosecError("Entry already ceased on %s" % r[col])
    conn.execute("UPDATE %s SET %s=? WHERE id=?" % (table, col), (on, rid))
    _db.audit(conn, who, "register_cease", table, str(rid), {"on": on, "source_document": source_document})
    return dict(conn.execute("SELECT * FROM %s WHERE id=?" % table, (rid,)).fetchone())


def verify_identity(conn, register, rid, on, who):
    """Record that the person's Companies House identity verification is done (SOURCES#57). The personal code itself
    is not stored here - it is entered at filing time and kept with the approval payload."""
    if register not in ("directors", "psc"):
        raise CosecError("Identity verification applies to directors and PSCs")
    table = REGISTERS[register][0]
    _date(on, "date")
    conn.execute("UPDATE %s SET idv_status='verified', idv_date=? WHERE id=?" % table, (on, rid))
    _db.audit(conn, who, "idv_recorded", table, str(rid), {"on": on})
    return dict(conn.execute("SELECT * FROM %s WHERE id=?" % table, (rid,)).fetchone())


def registers(conn, as_of=None):
    ensure(conn)
    out = {}
    for name, (table, _, col, section) in REGISTERS.items():
        rows = _db.rows(conn.execute("SELECT * FROM %s ORDER BY id" % table))
        for r in rows:
            r["current"] = not r.get(col) or (as_of is not None and r[col] > as_of)
            if name == "psc":
                r["natures_of_control"] = json.loads(r["natures_of_control"])
        out[name] = {"section": section, "rows": rows}
    return out


def checks(conn, today=None):
    """PSC and identity checks. Returns findings; nothing is filed."""
    ensure(conn)
    today = today or datetime.date.today().isoformat()
    f = []
    members = _db.rows(conn.execute("SELECT name, share_class, SUM(shares) shares FROM cosec_members WHERE ceased IS NULL GROUP BY name, share_class"))
    total = sum(m["shares"] for m in members)
    holdings = {}
    for m in members:
        holdings[m["name"]] = holdings.get(m["name"], 0) + m["shares"]
    psc_names = {r["name"].strip().lower() for r in conn.execute("SELECT name FROM cosec_psc WHERE ceased IS NULL")}
    for name, sh in sorted(holdings.items()):
        pct = 100.0 * sh / total if total else 0
        if pct > 25 and name.strip().lower() not in psc_names:
            f.append({"level": "high", "check": "psc_missing", "person": name,
                      "message": "%s holds %.2f%% of the shares (more than 25%%) but is not on the PSC register - check and notify (PSC01) within 14 days" % (name, pct),
                      "source": "uk_ca2006_registers"})
    if total and len({m["share_class"] for m in members}) > 1:
        f.append({"level": "info", "check": "share_classes", "message": "More than one share class - the PSC test uses all shares; voting rights need a separate review."})
    for r in conn.execute("SELECT id, name, appointed FROM cosec_directors WHERE resigned IS NULL AND idv_status!='verified'"):
        f.append({"level": "high", "check": "director_idv", "person": r["name"], "message": "%s: identity not yet verified with Companies House - needed for new appointments and, for existing directors, by the next confirmation statement" % r["name"], "source": "SOURCES#57"})
    for r in conn.execute("SELECT id, name FROM cosec_psc WHERE ceased IS NULL AND idv_status='not verified'"):
        f.append({"level": "high", "check": "psc_idv", "person": r["name"], "message": "%s (PSC): identity verification details not yet provided" % r["name"], "source": "SOURCES#57"})
    if not conn.execute("SELECT 1 FROM cosec_directors WHERE resigned IS NULL").fetchone():
        f.append({"level": "high", "check": "no_directors", "message": "No serving director on the register - a private company needs at least one (s154)."})
    if not members:
        f.append({"level": "medium", "check": "no_members", "message": "Register of members is empty - enter the shareholders from the share certificates / incorporation documents."})
    return {"as_of": today, "total_shares": total, "holdings": holdings, "findings": f}


def _save(client_dir, kind, name, text, who, conn):
    folder = os.path.join(client_dir, "company-secretary", kind)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name)
    if os.path.exists(path):
        raise CosecError("%s already exists - minutes are not overwritten; use a new date or number" % name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    _db.audit(conn, who, "cosec_document", kind, name, {"path": os.path.relpath(path, client_dir)})
    return os.path.relpath(path, client_dir)


def board_minutes(conn, client_dir, company, d, who):
    """d: date, place, chair, present[list], in_attendance[list], items[{title, discussion, resolution}], key_notes[list], actions[{who, what, by}]"""
    for k in ("date", "chair", "present", "items"):
        if not d.get(k):
            raise CosecError("%s is required" % k)
    _date(d["date"], "date")
    lines = ["%s" % company.upper(), "MINUTES OF A MEETING OF THE BOARD OF DIRECTORS", "Held on %s%s" % (d["date"], " at %s" % d["place"] if d.get("place") else ""), "",
             "Present: %s (chair)%s" % (d["chair"], "".join(", " + p for p in d["present"] if p != d["chair"])),
             "In attendance: %s" % ", ".join(d.get("in_attendance") or ["none"]), "",
             "1. Quorum and declarations of interest", "   The chair confirmed a quorum was present. Directors declared any interests in the business (Companies Act 2006 s177/s182): %s" % (d.get("interests") or "none declared"), ""]
    for i, it in enumerate(d["items"], 2):
        lines += ["%d. %s" % (i, it.get("title", "")), "   Discussion: %s" % it.get("discussion", ""), "   IT WAS RESOLVED that %s" % it["resolution"] if it.get("resolution") else "   No resolution.", ""]
    lines += ["KEY NOTES"] + ["  - %s" % k for k in (d.get("key_notes") or ["(none recorded)"])] + [""]
    lines += ["ACTIONS"] + ["  - %s: %s (by %s)" % (a.get("who"), a.get("what"), a.get("by")) for a in (d.get("actions") or [])] + [""]
    lines += ["There being no further business the meeting closed.", "", "Signed ............................ Chair      Date ............", "",
              "Keep with the minute book for at least 10 years from the date of the meeting (Companies Act 2006 s248)."]
    return {"path": _save(client_dir, "minutes", "board-minutes-%s.txt" % d["date"], "\n".join(lines), who, conn), "text": "\n".join(lines)}


def written_resolution(conn, client_dir, company, d, who):
    """d: date, kind (ordinary/special), resolutions[{text, purpose?}], circulation_date, eligible_members[list]"""
    for k in ("date", "kind", "resolutions"):
        if not d.get(k):
            raise CosecError("%s is required" % k)
    if d["kind"] not in ("ordinary", "special"):
        raise CosecError("kind must be ordinary or special")
    for r in d["resolutions"]:
        if r.get("purpose") in WR_EXCLUDED:
            raise CosecError("A written resolution cannot be used for %s (Companies Act 2006 s288(2)) - call a general meeting" % WR_EXCLUDED[r["purpose"]])
    majority = "a simple majority (more than 50%)" if d["kind"] == "ordinary" else "a majority of not less than 75%"
    lines = ["%s" % company.upper(), "WRITTEN RESOLUTION%s OF THE MEMBERS (Companies Act 2006 Chapter 2 of Part 13)" % ("S" if len(d["resolutions"]) > 1 else ""),
             "Circulation date: %s" % d.get("circulation_date", d["date"]), "",
             "The directors propose that the following resolution%s be passed as %s resolution%s:" % ("s" if len(d["resolutions"]) > 1 else "", "an " + d["kind"] if d["kind"] == "ordinary" else "a special", "s" if len(d["resolutions"]) > 1 else ""), ""]
    for i, r in enumerate(d["resolutions"], 1):
        lines += ["%s RESOLUTION %d" % (d["kind"].upper(), i), "THAT %s" % r["text"], ""]
    lines += ["AGREEMENT", "The undersigned, being eligible members on the circulation date, irrevocably agree to the resolution(s):", ""]
    lines += ["Signed ............................ %s      Date ............" % m for m in (d.get("eligible_members") or ["(member)"])]
    lines += ["", "NOTES",
              "  - Passing requires %s of the total voting rights of eligible members (s282/s283)." % majority,
              "  - The resolution lapses if not passed within 28 days of the circulation date unless the articles say otherwise (s297).",
              "  - A written resolution cannot remove a director (s168) or an auditor (s510) (s288(2)).",
              "  - Special resolutions (and some ordinary ones) must be filed at Companies House within 15 days (s30) - via the approval gate.",
              "  - Keep a record for at least 10 years (s355)."]
    return {"path": _save(client_dir, "resolutions", "written-resolution-%s.txt" % d["date"], "\n".join(lines), who, conn), "text": "\n".join(lines)}


def agm_notice(conn, client_dir, company, entity, d, who):
    """Public companies must hold an AGM within 6 months of the accounting reference date (s336)."""
    if entity.get("legal_form") != "plc":
        raise CosecError("An AGM is required for public companies (s336). Private companies need one only if their articles require it.")
    for k in ("meeting_date", "place", "year_end_date", "business"):
        if not d.get(k):
            raise CosecError("%s is required" % k)
    from .jurisdictions import dates as D
    ye = datetime.date.fromisoformat(d["year_end_date"])
    latest = D.add_months(ye, 6, "same_or_last")
    md = datetime.date.fromisoformat(d["meeting_date"])
    warn = [] if md <= latest else ["Meeting date is after %s - outside the 6-month period in s336" % latest]
    lines = ["%s" % company.upper(), "NOTICE OF ANNUAL GENERAL MEETING", "",
             "NOTICE is given that the annual general meeting of the company will be held at %s on %s for the following purposes:" % (d["place"], d["meeting_date"]), ""]
    for i, b in enumerate(d["business"], 1):
        lines.append("%d. %s" % (i, b))
    lines += ["", "By order of the board", "............................ Company secretary", "",
              "NOTES", "  - The AGM must be held within 6 months after the accounting reference date (s336); latest date for this year end: %s." % latest,
              "  - Notice for a public company AGM: at least 21 clear days unless all members entitled to attend and vote agree to shorter notice (s307, s337).",
              "  - A member may appoint a proxy (s324)."] + ["  - WARNING: %s" % w for w in warn]
    return {"path": _save(client_dir, "agm", "agm-notice-%s.txt" % d["meeting_date"], "\n".join(lines), who, conn), "text": "\n".join(lines), "warnings": warn, "latest_date": latest.isoformat()}
