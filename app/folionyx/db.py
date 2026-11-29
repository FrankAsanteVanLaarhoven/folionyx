"""SQLite storage: one database per client at archive/<slug>/ledger/books.sqlite.

Posted journals, journal lines and the audit log are append-only: SQLite triggers
abort any UPDATE or DELETE, so the only way to correct a posting is a reversal.
"""
import datetime
import json
import os
import sqlite3

SCHEMA_VERSION = 1

SCHEMA = r"""
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS accounts (
  code TEXT PRIMARY KEY, name TEXT NOT NULL, type TEXT NOT NULL, statement_line TEXT, vat_default TEXT,
  is_bank INTEGER NOT NULL DEFAULT 0, is_control INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1,
  currency TEXT NOT NULL DEFAULT 'GBP', source TEXT, created_at TEXT NOT NULL, created_by TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS contacts (
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL CHECK (kind IN ('customer','supplier','both')), name TEXT NOT NULL,
  email TEXT, phone TEXT, vat_number TEXT, company_number TEXT, address TEXT, account_ref TEXT, external_id TEXT,
  source_document TEXT, created_at TEXT NOT NULL, created_by TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS periods (
  id INTEGER PRIMARY KEY, start TEXT NOT NULL, end TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open'
  CHECK (status IN ('open','locked')), locked_at TEXT, locked_by TEXT, UNIQUE (start, end));
CREATE TABLE IF NOT EXISTS journals (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, date TEXT NOT NULL, memo TEXT NOT NULL, kind TEXT NOT NULL,
  source_document TEXT NOT NULL CHECK (length(trim(source_document)) > 0), reference TEXT,
  currency TEXT NOT NULL DEFAULT 'GBP', fx_rate TEXT NOT NULL DEFAULT '1',
  reverses_id INTEGER REFERENCES journals(id), created_at TEXT NOT NULL, created_by TEXT NOT NULL CHECK (length(trim(created_by)) > 0),
  prev_hash TEXT NOT NULL, hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS journal_lines (
  id INTEGER PRIMARY KEY, journal_id INTEGER NOT NULL REFERENCES journals(id), line_no INTEGER NOT NULL,
  account_code TEXT NOT NULL REFERENCES accounts(code), amount INTEGER NOT NULL, fx_amount INTEGER,
  description TEXT, contact_id INTEGER REFERENCES contacts(id), invoice_id INTEGER,
  vat_code TEXT, vat_role TEXT, vat_side TEXT);
CREATE INDEX IF NOT EXISTS ix_lines_acct ON journal_lines(account_code);
CREATE INDEX IF NOT EXISTS ix_lines_journal ON journal_lines(journal_id);
CREATE INDEX IF NOT EXISTS ix_journals_date ON journals(date);
CREATE TABLE IF NOT EXISTS invoices (
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL CHECK (kind IN ('sales','purchase')), is_credit INTEGER NOT NULL DEFAULT 0,
  number TEXT NOT NULL, contact_id INTEGER NOT NULL REFERENCES contacts(id), date TEXT NOT NULL, due_date TEXT NOT NULL,
  reference TEXT, currency TEXT NOT NULL DEFAULT 'GBP', net INTEGER NOT NULL, vat INTEGER NOT NULL, gross INTEGER NOT NULL,
  journal_id INTEGER NOT NULL REFERENCES journals(id), source_document TEXT NOT NULL, created_at TEXT NOT NULL,
  created_by TEXT NOT NULL, UNIQUE (kind, is_credit, number, contact_id));
CREATE TABLE IF NOT EXISTS invoice_lines (
  id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL REFERENCES invoices(id), description TEXT, account_code TEXT NOT NULL,
  quantity TEXT, unit_price INTEGER, net INTEGER NOT NULL, vat_code TEXT NOT NULL, vat INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS allocations (
  id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL REFERENCES invoices(id), journal_id INTEGER NOT NULL REFERENCES journals(id),
  amount INTEGER NOT NULL, date TEXT NOT NULL, created_at TEXT NOT NULL, created_by TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS bank_imports (
  id INTEGER PRIMARY KEY, account_code TEXT NOT NULL, filename TEXT NOT NULL, format TEXT NOT NULL, sha256 TEXT NOT NULL,
  rows INTEGER NOT NULL, new_rows INTEGER NOT NULL, duplicates INTEGER NOT NULL, source_document TEXT NOT NULL,
  imported_at TEXT NOT NULL, imported_by TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS bank_lines (
  id INTEGER PRIMARY KEY, account_code TEXT NOT NULL, date TEXT NOT NULL, amount INTEGER NOT NULL, description TEXT,
  reference TEXT, counterparty TEXT, fitid TEXT, balance INTEGER, fingerprint TEXT NOT NULL, import_id INTEGER REFERENCES bank_imports(id),
  status TEXT NOT NULL DEFAULT 'unmatched' CHECK (status IN ('unmatched','matched','ignored')),
  UNIQUE (account_code, fingerprint));
CREATE TABLE IF NOT EXISTS reconciliations (
  id INTEGER PRIMARY KEY, bank_line_id INTEGER NOT NULL UNIQUE REFERENCES bank_lines(id), journal_id INTEGER NOT NULL REFERENCES journals(id),
  method TEXT NOT NULL, matched_at TEXT NOT NULL, matched_by TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS bank_rules (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, match_text TEXT NOT NULL, direction TEXT NOT NULL DEFAULT 'any'
  CHECK (direction IN ('any','in','out')), amount_min INTEGER, amount_max INTEGER, account_code TEXT NOT NULL REFERENCES accounts(code),
  vat_code TEXT NOT NULL DEFAULT 'O', contact_id INTEGER REFERENCES contacts(id), active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL, created_by TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY, at TEXT NOT NULL, who TEXT NOT NULL, action TEXT NOT NULL, entity TEXT, entity_id TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS approvals (
  id INTEGER PRIMARY KEY, approval_ref TEXT NOT NULL UNIQUE, item_type TEXT NOT NULL, description TEXT NOT NULL, period TEXT,
  amount INTEGER, payload_sha256 TEXT NOT NULL, payload_path TEXT NOT NULL, requested_by TEXT NOT NULL, requested_at TEXT NOT NULL,
  decision TEXT NOT NULL DEFAULT 'pending' CHECK (decision IN ('pending','approved','rejected')),
  approver_name TEXT, approver_role TEXT, approval_method TEXT, approval_evidence_path TEXT, decided_at TEXT, conditions TEXT,
  executed_at TEXT, executed_by TEXT, submission_ref TEXT, result_path TEXT);
CREATE TABLE IF NOT EXISTS employees (
  id INTEGER PRIMARY KEY, payroll_id TEXT NOT NULL UNIQUE, forename TEXT NOT NULL, surname TEXT NOT NULL, nino TEXT, dob TEXT,
  gender TEXT, address TEXT, postcode TEXT, start_date TEXT, leave_date TEXT, tax_code TEXT NOT NULL, week1month1 INTEGER NOT NULL DEFAULT 0,
  ni_letter TEXT NOT NULL DEFAULT 'A', student_loan TEXT, postgrad_loan INTEGER NOT NULL DEFAULT 0, pay_frequency TEXT NOT NULL DEFAULT 'monthly',
  annual_salary INTEGER, hourly_rate INTEGER, pension_scheme TEXT, pension_ee_pct TEXT NOT NULL DEFAULT '5', pension_er_pct TEXT NOT NULL DEFAULT '3',
  ae_status TEXT, director INTEGER NOT NULL DEFAULT 0, source_document TEXT NOT NULL, created_at TEXT NOT NULL, created_by TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS pay_runs (
  id INTEGER PRIMARY KEY, tax_year TEXT NOT NULL, frequency TEXT NOT NULL, period_no INTEGER NOT NULL, pay_date TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','posted')), journal_id INTEGER REFERENCES journals(id),
  source_document TEXT NOT NULL, created_at TEXT NOT NULL, created_by TEXT NOT NULL, UNIQUE (tax_year, frequency, period_no));
CREATE TABLE IF NOT EXISTS payslips (
  id INTEGER PRIMARY KEY, pay_run_id INTEGER NOT NULL REFERENCES pay_runs(id), employee_id INTEGER NOT NULL REFERENCES employees(id),
  data TEXT NOT NULL, UNIQUE (pay_run_id, employee_id));
CREATE TRIGGER IF NOT EXISTS journals_no_update BEFORE UPDATE ON journals BEGIN SELECT RAISE(ABORT, 'Posted journals are immutable; post a reversal instead'); END;
CREATE TRIGGER IF NOT EXISTS journals_no_delete BEFORE DELETE ON journals BEGIN SELECT RAISE(ABORT, 'Posted journals are immutable; post a reversal instead'); END;
CREATE TRIGGER IF NOT EXISTS lines_no_update BEFORE UPDATE ON journal_lines BEGIN SELECT RAISE(ABORT, 'Posted journal lines are immutable'); END;
CREATE TRIGGER IF NOT EXISTS lines_no_delete BEFORE DELETE ON journal_lines BEGIN SELECT RAISE(ABORT, 'Posted journal lines are immutable'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log BEGIN SELECT RAISE(ABORT, 'Audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log BEGIN SELECT RAISE(ABORT, 'Audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS invoices_no_update BEFORE UPDATE ON invoices BEGIN SELECT RAISE(ABORT, 'Invoices are immutable; issue a credit note'); END;
CREATE TRIGGER IF NOT EXISTS invoices_no_delete BEFORE DELETE ON invoices BEGIN SELECT RAISE(ABORT, 'Invoices are immutable; issue a credit note'); END;
CREATE TRIGGER IF NOT EXISTS approvals_no_delete BEFORE DELETE ON approvals BEGIN SELECT RAISE(ABORT, 'Approval records cannot be deleted'); END;
CREATE TRIGGER IF NOT EXISTS approvals_decide_once BEFORE UPDATE OF decision ON approvals WHEN OLD.decision <> 'pending'
  BEGIN SELECT RAISE(ABORT, 'An approval decision cannot be changed once made'); END;
CREATE TRIGGER IF NOT EXISTS approvals_execute_once BEFORE UPDATE OF executed_at ON approvals WHEN OLD.executed_at IS NOT NULL
  BEGIN SELECT RAISE(ABORT, 'This approval has already been used for a submission'); END;
"""


def now():
    return datetime.datetime.now().replace(microsecond=0).isoformat()


def db_path(client_dir):
    return os.path.join(client_dir, "ledger", "books.sqlite")


def connect(client_dir, create=False):
    path = db_path(client_dir)
    if not os.path.exists(path):
        if not create:
            raise FileNotFoundError("No books yet for this client. Set up the ledger first.")
        os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path, timeout=10, isolation_level=None)  # autocommit; explicit BEGIN for atomic work
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        conn.execute("PRAGMA journal_mode = WAL")
    except sqlite3.DatabaseError:
        pass  # some network/FUSE filesystems refuse WAL; the default rollback journal still works
    conn.executescript(SCHEMA)
    conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))
    return conn


def audit(conn, who, action, entity=None, entity_id=None, detail=None):
    conn.execute("INSERT INTO audit_log(at, who, action, entity, entity_id, detail) VALUES (?,?,?,?,?,?)",
                 (now(), who, action, entity, None if entity_id is None else str(entity_id),
                  json.dumps(detail, default=str) if detail is not None else None))


def get_setting(conn, key, default=None):
    r = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return r["value"] if r else default


def set_setting(conn, key, value, who="system"):
    conn.execute("INSERT INTO settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                 (key, None if value is None else str(value)))
    audit(conn, who, "setting", "settings", key, {"value": value})


def rows(cur):
    return [dict(r) for r in cur.fetchall()]
