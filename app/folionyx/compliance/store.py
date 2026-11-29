"""Compliance tables, kept in the client's books database next to approvals and the audit log."""
import json

from .. import db as _db

SCHEMA = r"""
CREATE TABLE IF NOT EXISTS obligation_status (
  key TEXT PRIMARY KEY, obligation TEXT NOT NULL, period_end TEXT NOT NULL, due TEXT,
  status TEXT NOT NULL CHECK (status IN ('done','not_required')), done_on TEXT NOT NULL, late INTEGER NOT NULL DEFAULT 0,
  evidence TEXT, approval_ref TEXT, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reminder_outbox (
  id INTEGER PRIMARY KEY, key TEXT NOT NULL, obligation TEXT NOT NULL, due TEXT NOT NULL, offset_days INTEGER NOT NULL,
  remind_on TEXT NOT NULL, recipients TEXT NOT NULL, subject TEXT NOT NULL, body TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','approval_requested','sent_manually','cancelled')),
  approval_ref TEXT, created_at TEXT NOT NULL, created_by TEXT NOT NULL, UNIQUE (key, offset_days));
CREATE TABLE IF NOT EXISTS refunds (
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, period TEXT, amount INTEGER, currency TEXT NOT NULL DEFAULT 'GBP',
  status TEXT NOT NULL DEFAULT 'identified' CHECK (status IN ('identified','claimed','received','rejected','withdrawn')),
  basis TEXT NOT NULL, source TEXT, claimed_on TEXT, received_on TEXT, received_amount INTEGER, reference TEXT, approval_ref TEXT,
  notes TEXT, created_at TEXT NOT NULL, created_by TEXT NOT NULL);
"""


def ensure(conn):
    conn.executescript(SCHEMA)


def done_map(conn):
    ensure(conn)
    return {r["key"]: dict(r) for r in conn.execute("SELECT * FROM obligation_status")}


def mark(conn, key, obligation, period_end, due, status, done_on, who, evidence=None, approval_ref=None):
    ensure(conn)
    if not (who or "").strip():
        raise ValueError("Record who is marking this")
    if status not in ("done", "not_required"):
        raise ValueError("status must be done or not_required")
    if approval_ref:
        r = conn.execute("SELECT executed_at FROM approvals WHERE approval_ref=?", (approval_ref,)).fetchone()
        if not r:
            raise ValueError("No approval %s" % approval_ref)
    late = 1 if (status == "done" and due and done_on > due) else 0
    conn.execute("INSERT OR REPLACE INTO obligation_status(key,obligation,period_end,due,status,done_on,late,evidence,approval_ref,recorded_by,recorded_at)"
                 " VALUES (?,?,?,?,?,?,?,?,?,?,?)", (key, obligation, period_end, due, status, done_on, late, evidence, approval_ref, who, _db.now()))
    _db.audit(conn, who, "obligation_" + status, "obligation_status", key, {"done_on": done_on, "late": late, "approval_ref": approval_ref})
    return dict(conn.execute("SELECT * FROM obligation_status WHERE key=?", (key,)).fetchone())


def late_count(conn):
    ensure(conn)
    return conn.execute("SELECT COUNT(*) FROM obligation_status WHERE late=1").fetchone()[0]


def outbox(conn):
    ensure(conn)
    rows = _db.rows(conn.execute("SELECT * FROM reminder_outbox ORDER BY remind_on, id"))
    for r in rows:
        r["recipients"] = json.loads(r["recipients"])
    return rows
