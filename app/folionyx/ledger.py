"""Double-entry ledger.

Rules enforced here (and by triggers in db.py):
* every journal balances: sum of signed line amounts (debit +, credit -) is exactly zero;
* every journal carries a source_document path (traceability rule) and the name of who posted it;
* posted journals, lines and invoices are immutable - corrections are reversals or credit notes;
* nothing posts into a locked period, or into a date with no financial period set up;
* journals are hash-chained (sha256), so any tampering with the file is detectable by verify_chain().
"""
import calendar
import csv
import datetime
import hashlib
import json
import os
from decimal import Decimal, ROUND_HALF_UP

from . import db as _db
from .money import to_pence, vat_on

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(APP_DIR)
COA_FILES = {
    "frs102": "chart-of-accounts/frs-102-small-medium.csv",
    "frs105": "chart-of-accounts/frs-105-micro-entity.csv",
    "ifrs": "chart-of-accounts/ifrs.csv",
    "sole": "chart-of-accounts/sole-trader-partnership.csv",
}

# System accounts the engine posts to. These codes exist in the FRS 102 / FRS 105 / IFRS charts;
# for other charts they are added (source 'folionyx-system') if missing.
SYS = {
    "debtors": ("1100", "Trade debtors control", "current_asset", "BS F1 C.II.1 Trade debtors"),
    "bank": ("1200", "Bank current account", "current_asset", "BS F1 C.IV Cash at bank and in hand"),
    "creditors": ("2100", "Trade creditors control", "current_liability", "BS F1 E.4 Trade creditors"),
    "vat_control": ("2200", "VAT control", "current_liability", "BS F1 E.8 Other creditors including taxation and social security"),
    "vat_out": ("2201", "VAT on outputs (sales)", "current_liability", "BS F1 E.8 Other creditors including taxation and social security"),
    "vat_in": ("2202", "VAT on inputs (purchases)", "current_liability", "BS F1 E.8 Other creditors including taxation and social security"),
    "paye": ("2210", "PAYE and NIC control", "current_liability", "BS F1 E.8 Other creditors including taxation and social security"),
    "net_wages": ("2220", "Net wages control", "current_liability", "BS F1 E.8 Other creditors including taxation and social security"),
    "pension": ("2230", "Pension contributions control", "current_liability", "BS F1 E.8 Other creditors including taxation and social security"),
    "retained": ("3200", "Profit and loss account (retained earnings)", "equity", "BS F1 K.V Profit and loss account"),
    "wages": ("6000", "Gross wages and salaries", "expense", "PL F1 5 Administrative expenses"),
    "er_nic": ("6010", "Employer's National Insurance", "expense", "PL F1 5 Administrative expenses"),
    "er_pension": ("6020", "Employer's pension contributions", "expense", "PL F1 5 Administrative expenses"),
    "fx": ("7600", "Foreign-exchange gains and losses", "expense", "PL F1 5 Administrative expenses"),
    "conversion": ("9980", "Opening balance conversion clearing", "suspense", "Suspense - must be nil once a migration balances"),
    "suspense": ("9999", "Mispostings pending correction", "suspense", "Suspense - must be cleared before reporting"),
}

# VAT treatment codes. rate = % used to calculate VAT on the line.
VAT_CODES = {
    "S": {"label": "Standard rate 20%", "rate": 20},
    "R": {"label": "Reduced rate 5%", "rate": 5},
    "Z": {"label": "Zero rate 0%", "rate": 0},
    "E": {"label": "Exempt", "rate": 0},
    "O": {"label": "Outside the scope / no VAT (excluded from boxes 6 and 7)", "rate": 0},
    "RC": {"label": "Domestic reverse charge / services from abroad (purchase: self-account 20%)", "rate": 20, "reverse": True},
    "PVA": {"label": "Postponed import VAT accounting 20%", "rate": 20, "reverse": True},
    "NIEU_S": {"label": "NI goods supplied to EU (boxes 6 and 8)", "rate": 0},
    "NIEU_P": {"label": "NI acquisitions of goods from EU 20% (boxes 2, 4, 7, 9)", "rate": 20, "acquisition": True},
}
VAT_ROLES = {"net", "tax", "tax_rc", "tax_acq"}

BANK_TYPES = ("current_asset",)


class LedgerError(ValueError):
    """A business-rule violation. The message is safe to show to the user."""


def _today():
    return datetime.date.today().isoformat()


def _date(s, field="date"):
    try:
        return datetime.date.fromisoformat(str(s)[:10]).isoformat()
    except ValueError:
        raise LedgerError("%s must be a date in YYYY-MM-DD format" % field)


def _who(who):
    who = (who or "").strip()
    if not who:
        raise LedgerError("Record who is doing this (your name).")
    return who


def _src(source_document):
    s = (source_document or "").strip()
    if not s:
        raise LedgerError("Every entry needs a source_document path (the invoice, receipt, statement or working paper it comes from).")
    if ".." in s.replace("\\", "/").split("/"):
        raise LedgerError("source_document must be a path inside the client archive.")
    return s


class Ledger:
    def __init__(self, client_dir, create=False):
        self.client_dir = client_dir
        self.conn = _db.connect(client_dir, create=create)

    def close(self):
        self.conn.close()

    # ------------------------------------------------------------------ setup
    def is_initialised(self):
        return self.conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0] > 0

    def initialise(self, coa_key, fy_start, who, company=None):
        """Create accounts from a chart template and twelve monthly periods for the first financial year."""
        who = _who(who)
        if coa_key not in COA_FILES:
            raise LedgerError("Unknown chart of accounts. Use one of: " + ", ".join(COA_FILES))
        if self.is_initialised():
            raise LedgerError("The books are already set up for this client.")
        path = os.path.join(ROOT, COA_FILES[coa_key])
        with open(path, encoding="utf-8") as f:
            chart = list(csv.DictReader(f))
        c = self.conn
        c.execute("BEGIN")
        try:
            for r in chart:
                code = r["code"].strip()
                is_bank = 1 if ("C.IV" in (r.get("statement_line") or "") or "bank" in r["name"].lower()) and r["type"] in BANK_TYPES else 0
                is_ctrl = 1 if code in ("1100", "2100", "2200", "2201", "2202") else 0
                c.execute("INSERT INTO accounts(code,name,type,statement_line,vat_default,is_bank,is_control,source,created_at,created_by)"
                          " VALUES (?,?,?,?,?,?,?,?,?,?)",
                          (code, r["name"].strip(), r["type"].strip(), r.get("statement_line"), r.get("vat_default"),
                           is_bank, is_ctrl, COA_FILES[coa_key], _db.now(), who))
            for key, (code, name, typ, line) in SYS.items():
                if not c.execute("SELECT 1 FROM accounts WHERE code=?", (code,)).fetchone():
                    c.execute("INSERT INTO accounts(code,name,type,statement_line,vat_default,is_bank,is_control,source,created_at,created_by)"
                              " VALUES (?,?,?,?,?,?,?,?,?,?)", (code, name, typ, line, "n/a", 1 if key == "bank" else 0,
                                                              1 if key in ("debtors", "creditors", "vat_control", "vat_out", "vat_in") else 0,
                                                              "folionyx-system", _db.now(), who))
            _db.set_setting(c, "coa", coa_key, who)
            _db.set_setting(c, "fy_start", _date(fy_start, "fy_start"), who)
            for k, v in (company or {}).items():
                _db.set_setting(c, k, v, who)
            self._create_year(_date(fy_start, "fy_start"), who)
            _db.audit(c, who, "initialise", "ledger", None, {"coa": coa_key, "fy_start": fy_start, "accounts": len(chart)})
            c.execute("COMMIT")
        except Exception:
            c.execute("ROLLBACK")
            raise
        return {"accounts": self.conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]}

    def settings(self):
        return {r["key"]: r["value"] for r in self.conn.execute("SELECT key, value FROM settings")}

    def set_settings(self, values, who):
        who = _who(who)
        allowed = {"company_name", "company_number", "vrn", "utr", "nino", "paye_ref", "accounts_office_ref",
                   "vat_scheme", "vat_stagger", "framework", "registered_office", "directors", "share_capital_note",
                   "principal_activity", "itsa_business_id"}
        for k, v in values.items():
            if k not in allowed:
                raise LedgerError("Unknown setting: %s" % k)
            _db.set_setting(self.conn, k, v, who)

    # ------------------------------------------------------------------ periods
    def _create_year(self, start, who):
        d = datetime.date.fromisoformat(start)
        for _ in range(12):
            last = calendar.monthrange(d.year, d.month)[1]
            # Periods run from the FY start day; for a 1st-of-month start this is calendar months.
            if d.day == 1:
                end = d.replace(day=last)
            else:
                nm = (d.replace(day=1) + datetime.timedelta(days=32)).replace(day=1)
                end = nm.replace(day=min(d.day, calendar.monthrange(nm.year, nm.month)[1])) - datetime.timedelta(days=1)
            self.conn.execute("INSERT OR IGNORE INTO periods(start, end) VALUES (?, ?)", (d.isoformat(), end.isoformat()))
            d = end + datetime.timedelta(days=1)
        _db.audit(self.conn, who, "create_periods", "periods", start)

    def add_year(self, who):
        who = _who(who)
        last = self.conn.execute("SELECT MAX(end) FROM periods").fetchone()[0]
        if not last:
            raise LedgerError("Set up the books first.")
        start = (datetime.date.fromisoformat(last) + datetime.timedelta(days=1)).isoformat()
        self._create_year(start, who)
        return start

    def periods(self):
        return _db.rows(self.conn.execute("SELECT * FROM periods ORDER BY start"))

    def period_for(self, date):
        return self.conn.execute("SELECT * FROM periods WHERE start<=? AND end>=?", (date, date)).fetchone()

    def lock_period(self, period_id, who):
        who = _who(who)
        p = self.conn.execute("SELECT * FROM periods WHERE id=?", (period_id,)).fetchone()
        if not p:
            raise LedgerError("No such period")
        if p["status"] == "locked":
            return dict(p)
        # Lock earlier open periods too: a lock date means everything up to it is closed.
        self.conn.execute("UPDATE periods SET status='locked', locked_at=?, locked_by=? WHERE end<=? AND status='open'",
                          (_db.now(), who, p["end"]))
        _db.audit(self.conn, who, "lock_period", "periods", period_id, {"up_to": p["end"]})
        return dict(self.conn.execute("SELECT * FROM periods WHERE id=?", (period_id,)).fetchone())

    def unlock_period(self, period_id, who, reason):
        who = _who(who)
        if not (reason or "").strip():
            raise LedgerError("Give a reason for re-opening a locked period (it is kept in the audit log).")
        p = self.conn.execute("SELECT * FROM periods WHERE id=?", (period_id,)).fetchone()
        if not p:
            raise LedgerError("No such period")
        self.conn.execute("UPDATE periods SET status='open', locked_at=NULL, locked_by=NULL WHERE start>=? AND status='locked'", (p["start"],))
        _db.audit(self.conn, who, "unlock_period", "periods", period_id, {"from": p["start"], "reason": reason})
        return dict(self.conn.execute("SELECT * FROM periods WHERE id=?", (period_id,)).fetchone())

    # ------------------------------------------------------------------ accounts and contacts
    def accounts(self):
        return _db.rows(self.conn.execute("SELECT * FROM accounts ORDER BY code"))

    def account(self, code):
        r = self.conn.execute("SELECT * FROM accounts WHERE code=?", (code,)).fetchone()
        return dict(r) if r else None

    def add_account(self, code, name, typ, statement_line, who, vat_default="n/a", is_bank=False, source=None):
        who = _who(who)
        code = str(code).strip()
        if not code or not name:
            raise LedgerError("Account code and name are required")
        if self.account(code):
            raise LedgerError("Account %s already exists" % code)
        valid = {"fixed_asset", "accumulated_depreciation", "current_asset", "current_liability", "non_current_liability",
                 "provision", "equity", "income", "expense", "taxation", "suspense"}
        if typ not in valid:
            raise LedgerError("Account type must be one of: " + ", ".join(sorted(valid)))
        self.conn.execute("INSERT INTO accounts(code,name,type,statement_line,vat_default,is_bank,source,created_at,created_by)"
                          " VALUES (?,?,?,?,?,?,?,?,?)", (code, name, typ, statement_line, vat_default, 1 if is_bank else 0,
                                                          source or "manual", _db.now(), who))
        _db.audit(self.conn, who, "add_account", "accounts", code, {"name": name, "type": typ})
        return self.account(code)

    def contacts(self, kind=None):
        q = "SELECT * FROM contacts" + (" WHERE kind=? OR kind='both'" if kind else "") + " ORDER BY name"
        return _db.rows(self.conn.execute(q, (kind,) if kind else ()))

    def add_contact(self, name, kind, who, source_document=None, **extra):
        who = _who(who)
        if not (name or "").strip():
            raise LedgerError("Contact name is required")
        if kind not in ("customer", "supplier", "both"):
            raise LedgerError("Contact kind must be customer, supplier or both")
        cols = ["email", "phone", "vat_number", "company_number", "address", "account_ref", "external_id"]
        vals = [extra.get(k) for k in cols]
        cur = self.conn.execute("INSERT INTO contacts(kind,name," + ",".join(cols) + ",source_document,created_at,created_by)"
                                " VALUES (?,?," + ",".join("?" * len(cols)) + ",?,?,?)",
                                [kind, name.strip()] + vals + [source_document, _db.now(), who])
        _db.audit(self.conn, who, "add_contact", "contacts", cur.lastrowid, {"name": name, "kind": kind})
        return cur.lastrowid

    def find_contact(self, name):
        r = self.conn.execute("SELECT * FROM contacts WHERE lower(name)=lower(?)", (name.strip(),)).fetchone()
        return dict(r) if r else None

    # ------------------------------------------------------------------ journals
    def _next_number(self, date):
        y = date[:4]
        n = self.conn.execute("SELECT COUNT(*) FROM journals WHERE number LIKE ?", ("J%s-%%" % y,)).fetchone()[0]
        return "J%s-%06d" % (y, n + 1)

    @staticmethod
    def _hash(prev, header, lines):
        payload = json.dumps({"prev": prev, "h": header, "l": lines}, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def post_journal(self, date, memo, lines, source_document, who, kind="manual", reference=None,
                     currency="GBP", fx_rate=None, reverses_id=None, _in_tx=False):
        """Post a balanced journal.

        lines: [{account, debit|credit|amount (pence or '12.34'), description, contact_id, invoice_id,
                 vat_code, vat_role, vat_side, fx_amount}]
        For a non-GBP journal give fx_rate = units of currency per GBP 1 and fx_amount on each line;
        the GBP amount is fx_amount / fx_rate and any rounding difference goes to the FX account.
        """
        who = _who(who)
        date = _date(date)
        src = _src(source_document)
        memo = (memo or "").strip()
        if not memo:
            raise LedgerError("Give the journal a narrative (memo).")
        p = self.period_for(date)
        if not p:
            raise LedgerError("No financial period covers %s. Add the financial year first." % date)
        if p["status"] == "locked":
            raise LedgerError("The period %s to %s is locked. Post the entry in an open period, or re-open the period with a reason." % (p["start"], p["end"]))
        if not lines or len(lines) < 2:
            raise LedgerError("A journal needs at least two lines.")
        currency = (currency or "GBP").upper()
        rate = Decimal("1")
        if currency != "GBP":
            if not fx_rate:
                raise LedgerError("Give an exchange rate (units of %s per GBP 1) for a foreign-currency journal." % currency)
            rate = Decimal(str(fx_rate))
            if rate <= 0:
                raise LedgerError("Exchange rate must be positive")
        norm = []
        for i, ln in enumerate(lines, 1):
            acct = str(ln.get("account") or ln.get("account_code") or "").strip()
            a = self.account(acct)
            if not a:
                raise LedgerError("Line %d: account %r does not exist" % (i, acct))
            if not a["active"]:
                raise LedgerError("Line %d: account %s is inactive" % (i, acct))
            fx_amt = None
            if currency != "GBP":
                fx_amt = self._amount(ln, fx=True)
                amt = int((Decimal(fx_amt) / rate).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            else:
                amt = self._amount(ln)
            if amt == 0 and not fx_amt:
                continue
            vc, vr, vs = ln.get("vat_code"), ln.get("vat_role"), ln.get("vat_side")
            if vc or vr or vs:
                if vc not in VAT_CODES or vr not in VAT_ROLES or vs not in ("S", "P"):
                    raise LedgerError("Line %d: VAT tagging needs vat_code (%s), vat_role (%s) and vat_side (S or P)"
                                      % (i, "/".join(VAT_CODES), "/".join(sorted(VAT_ROLES))))
            norm.append({"account_code": acct, "amount": amt, "fx_amount": fx_amt, "description": ln.get("description"),
                         "contact_id": ln.get("contact_id"), "invoice_id": ln.get("invoice_id"),
                         "vat_code": vc, "vat_role": vr, "vat_side": vs})
        if currency != "GBP":
            fx_total = sum(l["fx_amount"] for l in norm)
            if fx_total != 0:
                raise LedgerError("Journal does not balance in %s: debits and credits differ by %s" % (currency, _money(fx_total)))
            diff = sum(l["amount"] for l in norm)
            if diff:
                norm.append({"account_code": SYS["fx"][0], "amount": -diff, "fx_amount": 0, "description": "FX rounding",
                             "contact_id": None, "invoice_id": None, "vat_code": None, "vat_role": None, "vat_side": None})
        total = sum(l["amount"] for l in norm)
        if total != 0:
            dr = sum(l["amount"] for l in norm if l["amount"] > 0)
            cr = -sum(l["amount"] for l in norm if l["amount"] < 0)
            raise LedgerError("Journal rejected: debits %s do not equal credits %s (difference %s)." % (_money(dr), _money(cr), _money(abs(total))))
        if len(norm) < 2:
            raise LedgerError("A journal needs at least two non-zero lines.")
        c = self.conn
        own_tx = not _in_tx and not c.in_transaction
        if own_tx:
            c.execute("BEGIN IMMEDIATE")
        try:
            prev = c.execute("SELECT hash FROM journals ORDER BY id DESC LIMIT 1").fetchone()
            prev = prev[0] if prev else "GENESIS"
            number = self._next_number(date)
            created = _db.now()
            header = {"number": number, "date": date, "memo": memo, "kind": kind, "src": src, "ref": reference,
                      "cur": currency, "rate": str(rate), "rev": reverses_id, "at": created, "by": who}
            h = self._hash(prev, header, [[l["account_code"], l["amount"], l["fx_amount"], l["vat_code"], l["vat_role"], l["vat_side"]] for l in norm])
            cur = c.execute("INSERT INTO journals(number,date,memo,kind,source_document,reference,currency,fx_rate,reverses_id,created_at,created_by,prev_hash,hash)"
                            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (number, date, memo, kind, src, reference, currency, str(rate), reverses_id, created, who, prev, h))
            jid = cur.lastrowid
            for n, l in enumerate(norm, 1):
                c.execute("INSERT INTO journal_lines(journal_id,line_no,account_code,amount,fx_amount,description,contact_id,invoice_id,vat_code,vat_role,vat_side)"
                          " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                          (jid, n, l["account_code"], l["amount"], l["fx_amount"], l["description"], l["contact_id"], l["invoice_id"],
                           l["vat_code"], l["vat_role"], l["vat_side"]))
            _db.audit(c, who, "post_journal", "journals", jid, {"number": number, "kind": kind, "source_document": src})
            if own_tx:
                c.execute("COMMIT")
        except Exception:
            if own_tx:
                c.execute("ROLLBACK")
            raise
        return jid

    @staticmethod
    def _amount(ln, fx=False):
        if fx:
            if ln.get("fx_amount") is not None:
                return int(ln["fx_amount"])
        if ln.get("amount") is not None:
            v = ln["amount"]
            return v if isinstance(v, int) else to_pence(v)
        dr, cr = ln.get("debit"), ln.get("credit")
        dr = (dr if isinstance(dr, int) else to_pence(dr)) if dr not in (None, "") else 0
        cr = (cr if isinstance(cr, int) else to_pence(cr)) if cr not in (None, "") else 0
        if dr and cr:
            raise LedgerError("A line cannot have both a debit and a credit")
        if dr < 0 or cr < 0:
            raise LedgerError("Debit and credit amounts must be positive; use the other column instead")
        return dr - cr

    def journal(self, jid):
        j = self.conn.execute("SELECT * FROM journals WHERE id=?", (jid,)).fetchone()
        if not j:
            return None
        out = dict(j)
        out["lines"] = _db.rows(self.conn.execute("SELECT * FROM journal_lines WHERE journal_id=? ORDER BY line_no", (jid,)))
        r = self.conn.execute("SELECT id, number FROM journals WHERE reverses_id=?", (jid,)).fetchone()
        out["reversed_by"] = dict(r) if r else None
        return out

    def journals(self, limit=200, offset=0):
        return _db.rows(self.conn.execute(
            "SELECT j.*, (SELECT SUM(amount) FROM journal_lines WHERE journal_id=j.id AND amount>0) AS total,"
            " (SELECT id FROM journals r WHERE r.reverses_id=j.id) AS reversed_by FROM journals j ORDER BY j.date DESC, j.id DESC LIMIT ? OFFSET ?",
            (limit, offset)))

    def reverse_journal(self, jid, date, who, reason, source_document=None):
        """Correct a posting by posting its exact mirror. The original stays untouched."""
        who = _who(who)
        if not (reason or "").strip():
            raise LedgerError("Give a reason for the reversal.")
        j = self.journal(jid)
        if not j:
            raise LedgerError("No such journal")
        if j["reversed_by"]:
            raise LedgerError("Journal %s has already been reversed by %s" % (j["number"], j["reversed_by"]["number"]))
        if j["reverses_id"]:
            raise LedgerError("This journal is itself a reversal; post a fresh correcting journal instead.")
        if self.conn.execute("SELECT 1 FROM invoices WHERE journal_id=?", (jid,)).fetchone():
            raise LedgerError("This journal belongs to an invoice. Issue a credit note instead of reversing it.")
        lines = [{"account": l["account_code"], "amount": -l["amount"], "fx_amount": None if l["fx_amount"] is None else -l["fx_amount"],
                  "description": "Reversal: " + (l["description"] or ""), "contact_id": l["contact_id"], "invoice_id": l["invoice_id"],
                  "vat_code": l["vat_code"], "vat_role": l["vat_role"], "vat_side": l["vat_side"]} for l in j["lines"]]
        c = self.conn
        c.execute("BEGIN IMMEDIATE")
        try:
            new = self.post_journal(date or _today(), "Reversal of %s: %s" % (j["number"], reason), lines,
                                    source_document or j["source_document"], who, kind="reversal",
                                    reference=j["number"], currency=j["currency"], fx_rate=j["fx_rate"] if j["currency"] != "GBP" else None,
                                    reverses_id=jid, _in_tx=True)
            # a reversed payment frees the invoice again
            c.execute("INSERT INTO allocations(invoice_id, journal_id, amount, date, created_at, created_by)"
                      " SELECT invoice_id, ?, -amount, ?, ?, ? FROM allocations WHERE journal_id=?", (new, date or _today(), _db.now(), who, jid))
            c.execute("COMMIT")
        except Exception:
            c.execute("ROLLBACK")
            raise
        return new

    def verify_chain(self):
        prev = "GENESIS"
        for j in self.conn.execute("SELECT * FROM journals ORDER BY id"):
            lines = [[l["account_code"], l["amount"], l["fx_amount"], l["vat_code"], l["vat_role"], l["vat_side"]]
                     for l in self.conn.execute("SELECT * FROM journal_lines WHERE journal_id=? ORDER BY line_no", (j["id"],))]
            header = {"number": j["number"], "date": j["date"], "memo": j["memo"], "kind": j["kind"], "src": j["source_document"],
                      "ref": j["reference"], "cur": j["currency"], "rate": j["fx_rate"], "rev": j["reverses_id"], "at": j["created_at"], "by": j["created_by"]}
            if j["prev_hash"] != prev or self._hash(prev, header, lines) != j["hash"]:
                return {"ok": False, "broken_at": j["number"]}
            if sum(l[1] for l in lines) != 0:
                return {"ok": False, "broken_at": j["number"], "reason": "unbalanced"}
            prev = j["hash"]
        return {"ok": True}

    # ------------------------------------------------------------------ invoices and credit notes
    def create_invoice(self, kind, contact_id, number, date, due_date, lines, source_document, who,
                       is_credit=False, reference=None, currency="GBP", fx_rate=None):
        """Sales or purchase invoice / credit note. lines: [{description, account, net, vat_code, quantity, unit_price, vat}]

        Posting (sales invoice):    Dr 1100 gross; Cr income net; Cr 2201 VAT.
        Posting (purchase invoice): Dr cost net; Dr 2202 VAT; Cr 2100 gross.
        Reverse-charge / PVA purchases self-account: Dr 2202 VAT and Cr 2201 VAT (net nil, boxes 1 and 4).
        Credit notes post the mirror image.
        """
        who = _who(who)
        src = _src(source_document)
        if kind not in ("sales", "purchase"):
            raise LedgerError("Invoice kind must be sales or purchase")
        date, due_date = _date(date), _date(due_date or date, "due_date")
        contact = self.conn.execute("SELECT * FROM contacts WHERE id=?", (contact_id,)).fetchone()
        if not contact:
            raise LedgerError("Choose a contact")
        number = (number or "").strip()
        if not number:
            raise LedgerError("Invoice number is required")
        if self.conn.execute("SELECT 1 FROM invoices WHERE kind=? AND is_credit=? AND number=? AND contact_id=?",
                             (kind, 1 if is_credit else 0, number, contact_id)).fetchone():
            raise LedgerError("%s %s already exists for this contact" % ("Credit note" if is_credit else "Invoice", number))
        side = "S" if kind == "sales" else "P"
        sign = 1 if kind == "sales" else -1          # sales: income is a credit (negative)
        if is_credit:
            sign = -sign
        ctrl = SYS["debtors"][0] if kind == "sales" else SYS["creditors"][0]
        vat_acct = SYS["vat_out"][0] if kind == "sales" else SYS["vat_in"][0]
        jl, ilines, net_t, vat_t, gross_t = [], [], 0, 0, 0
        for i, ln in enumerate(lines, 1):
            code = ln.get("vat_code") or "S"
            if code not in VAT_CODES:
                raise LedgerError("Line %d: unknown VAT code %s" % (i, code))
            spec = VAT_CODES[code]
            if kind == "sales" and (spec.get("reverse") or spec.get("acquisition")):
                raise LedgerError("Line %d: VAT code %s applies to purchases only. Use Z/E/O or NIEU_S for sales." % (i, code))
            acct = str(ln.get("account") or "").strip()
            if not self.account(acct):
                raise LedgerError("Line %d: account %r does not exist" % (i, acct))
            if ln.get("net") in (None, "") and ln.get("quantity") not in (None, "") and ln.get("unit_price") not in (None, ""):
                net = int((Decimal(str(ln["quantity"])) * Decimal(to_pence(ln["unit_price"]))).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            else:
                net = ln["net"] if isinstance(ln.get("net"), int) else to_pence(ln.get("net"))
            vat = ln["vat"] if isinstance(ln.get("vat"), int) else (to_pence(ln["vat"]) if ln.get("vat") not in (None, "") else vat_on(net, spec["rate"]))
            if net < 0 or vat < 0:
                raise LedgerError("Line %d: amounts must be positive (use a credit note for refunds)" % i)
            self_account = spec.get("reverse") or spec.get("acquisition")
            net_t += net
            if not self_account:
                vat_t += vat
            gross_t += net + (0 if self_account else vat)
            desc = ln.get("description") or ""
            jl.append({"account": acct, "amount": -sign * net, "description": desc, "contact_id": contact_id,
                       "vat_code": code, "vat_role": "net", "vat_side": side})
            if vat and not self_account:
                jl.append({"account": vat_acct, "amount": -sign * vat, "description": "VAT: " + desc, "contact_id": contact_id,
                           "vat_code": code, "vat_role": "tax", "vat_side": side})
            elif vat and self_account:
                jl.append({"account": SYS["vat_in"][0], "amount": -sign * vat, "description": "Self-accounted input VAT: " + desc,
                           "vat_code": code, "vat_role": "tax", "vat_side": "P"})
                jl.append({"account": SYS["vat_out"][0], "amount": sign * vat, "description": "Self-accounted output VAT: " + desc,
                           "vat_code": code, "vat_role": "tax_acq" if spec.get("acquisition") else "tax_rc", "vat_side": "P"})
            ilines.append((desc, acct, None if ln.get("quantity") in (None, "") else str(ln.get("quantity")),
                           None if ln.get("unit_price") in (None, "") else to_pence(ln.get("unit_price")), net, code, vat))
        if gross_t <= 0 and net_t <= 0:
            raise LedgerError("An invoice needs at least one line with a value")
        jl.insert(0, {"account": ctrl, "amount": sign * gross_t, "description": "%s %s %s" % (contact["name"], "CN" if is_credit else "INV", number),
                      "contact_id": contact_id})
        c = self.conn
        c.execute("BEGIN IMMEDIATE")
        try:
            jkind = ("sales" if kind == "sales" else "purchase") + ("_credit" if is_credit else "_invoice")
            memo = "%s %s %s — %s" % ("Sales" if kind == "sales" else "Purchase", "credit note" if is_credit else "invoice", number, contact["name"])
            if currency != "GBP":
                for l in jl:
                    l["fx_amount"] = l.pop("amount")
            jid = self.post_journal(date, memo, jl, src, who, kind=jkind, reference=number, currency=currency, fx_rate=fx_rate, _in_tx=True)
            if currency != "GBP":  # store GBP values on the invoice
                gl = c.execute("SELECT amount FROM journal_lines WHERE journal_id=? AND line_no=1", (jid,)).fetchone()[0]
                gross_gbp = abs(gl)
                rate = Decimal(str(fx_rate))
                net_gbp = int((Decimal(net_t) / rate).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
                vat_gbp = gross_gbp - net_gbp
            else:
                gross_gbp, net_gbp, vat_gbp = gross_t, net_t, vat_t
            cur = c.execute("INSERT INTO invoices(kind,is_credit,number,contact_id,date,due_date,reference,currency,net,vat,gross,journal_id,source_document,created_at,created_by)"
                            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (kind, 1 if is_credit else 0, number, contact_id, date, due_date, reference, currency, net_gbp, vat_gbp, gross_gbp,
                             jid, src, _db.now(), who))
            inv = cur.lastrowid
            for il in ilines:
                c.execute("INSERT INTO invoice_lines(invoice_id,description,account_code,quantity,unit_price,net,vat_code,vat) VALUES (?,?,?,?,?,?,?,?)",
                          (inv,) + il)
            _db.audit(c, who, "create_invoice", "invoices", inv, {"kind": kind, "credit": is_credit, "number": number, "gross": gross_gbp})
            c.execute("COMMIT")
        except Exception:
            c.execute("ROLLBACK")
            raise
        return inv

    def invoice(self, inv_id):
        r = self.conn.execute("SELECT i.*, c.name AS contact FROM invoices i JOIN contacts c ON c.id=i.contact_id WHERE i.id=?", (inv_id,)).fetchone()
        if not r:
            return None
        out = dict(r)
        out["lines"] = _db.rows(self.conn.execute("SELECT * FROM invoice_lines WHERE invoice_id=?", (inv_id,)))
        out["allocated"] = self.conn.execute("SELECT COALESCE(SUM(amount),0) FROM allocations WHERE invoice_id=?", (inv_id,)).fetchone()[0]
        out["outstanding"] = out["gross"] - out["allocated"]
        return out

    def invoices(self, kind=None, open_only=False):
        q = ("SELECT i.*, c.name AS contact, COALESCE((SELECT SUM(amount) FROM allocations a WHERE a.invoice_id=i.id),0) AS allocated"
             " FROM invoices i JOIN contacts c ON c.id=i.contact_id" + (" WHERE i.kind=?" if kind else "") + " ORDER BY i.date DESC, i.id DESC")
        out = _db.rows(self.conn.execute(q, (kind,) if kind else ()))
        for r in out:
            r["outstanding"] = r["gross"] - r["allocated"]
        if open_only:
            out = [r for r in out if r["outstanding"] != 0]
        return out

    def record_payment(self, invoice_id, date, amount, bank_account, who, source_document, reference=None, _in_tx=False):
        """Receipt against a sales invoice (Dr bank, Cr 1100) or payment of a purchase invoice (Dr 2100, Cr bank).
        Refunds of credit notes work the other way round."""
        who = _who(who)
        inv = self.invoice(invoice_id)
        if not inv:
            raise LedgerError("No such invoice")
        amt = amount if isinstance(amount, int) else to_pence(amount)
        if amt <= 0:
            raise LedgerError("Payment amount must be positive")
        if amt > inv["outstanding"]:
            raise LedgerError("Payment %s is more than the %s outstanding" % (_money(amt), _money(inv["outstanding"])))
        b = self.account(bank_account)
        if not b or not b["is_bank"]:
            raise LedgerError("Choose a bank account")
        sales = inv["kind"] == "sales"
        sign = 1 if sales else -1
        if inv["is_credit"]:
            sign = -sign
        ctrl = SYS["debtors"][0] if sales else SYS["creditors"][0]
        what = ("Receipt" if sales else "Payment") if not inv["is_credit"] else "Refund"
        lines = [{"account": bank_account, "amount": sign * amt, "description": "%s %s %s" % (what, inv["contact"], inv["number"])},
                 {"account": ctrl, "amount": -sign * amt, "description": "%s %s" % (what, inv["number"]), "contact_id": inv["contact_id"], "invoice_id": invoice_id}]
        c = self.conn
        own = not _in_tx and not c.in_transaction
        if own:
            c.execute("BEGIN IMMEDIATE")
        try:
            jid = self.post_journal(date, "%s — %s %s" % (what, inv["contact"], inv["number"]), lines, source_document, who,
                                    kind="receipt" if sales else "payment", reference=reference or inv["number"], _in_tx=True)
            c.execute("INSERT INTO allocations(invoice_id, journal_id, amount, date, created_at, created_by) VALUES (?,?,?,?,?,?)",
                      (invoice_id, jid, amt, _date(date), _db.now(), who))
            if own:
                c.execute("COMMIT")
        except Exception:
            if own:
                c.execute("ROLLBACK")
            raise
        return jid

    def allocate_credit(self, credit_id, invoice_id, amount, who):
        """Set a credit note against an invoice for the same contact (no ledger movement: both sit in the control account)."""
        who = _who(who)
        cn, inv = self.invoice(credit_id), self.invoice(invoice_id)
        if not cn or not inv or not cn["is_credit"] or inv["is_credit"]:
            raise LedgerError("Choose a credit note and an invoice")
        if cn["contact_id"] != inv["contact_id"] or cn["kind"] != inv["kind"]:
            raise LedgerError("The credit note and invoice must be for the same contact and ledger")
        amt = amount if isinstance(amount, int) else to_pence(amount)
        if amt <= 0 or amt > cn["outstanding"] or amt > inv["outstanding"]:
            raise LedgerError("Allocation must be positive and no more than either outstanding balance")
        c = self.conn
        c.execute("BEGIN IMMEDIATE")
        try:
            for i in (credit_id, invoice_id):
                c.execute("INSERT INTO allocations(invoice_id, journal_id, amount, date, created_at, created_by) VALUES (?,?,?,?,?,?)",
                          (i, cn["journal_id"], amt, _today(), _db.now(), who))
            _db.audit(c, who, "allocate_credit", "invoices", invoice_id, {"credit_note": credit_id, "amount": amt})
            c.execute("COMMIT")
        except Exception:
            c.execute("ROLLBACK")
            raise

    # ------------------------------------------------------------------ balances
    def balance(self, code, to_date=None, from_date=None):
        q, a = "SELECT COALESCE(SUM(l.amount),0) FROM journal_lines l JOIN journals j ON j.id=l.journal_id WHERE l.account_code=?", [code]
        if from_date:
            q += " AND j.date>=?"
            a.append(from_date)
        if to_date:
            q += " AND j.date<=?"
            a.append(to_date)
        return self.conn.execute(q, a).fetchone()[0]

    def audit_log(self, limit=200):
        return _db.rows(self.conn.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)))


def _money(p):
    from .money import fmt
    return "£" + fmt(p)
