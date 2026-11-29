"""Bank feeds from files: CSV, OFX / QFX and ISO 20022 CAMT.053, with de-duplication, matching rules,
suggested matches and reconciliation. Live Open Banking feeds are in openbanking.py (disabled until a provider
contract and credentials exist)."""
import csv
import datetime
import hashlib
import io
import re
import xml.etree.ElementTree as ET

from . import db as _db
from .ledger import LedgerError, SYS
from .money import to_pence


# ---------------------------------------------------------------- parsers -> [{date, amount, description, reference, counterparty, fitid, balance}]
def detect_format(filename, text):
    f = (filename or "").lower()
    head = text.lstrip()[:400]
    if f.endswith((".ofx", ".qfx")) or "OFXHEADER" in head or "<OFX>" in head.upper():
        return "ofx"
    if f.endswith(".xml") or "camt.053" in head or "BkToCstmrStmt" in text[:2000]:
        return "camt053"
    return "csv"


def _date_any(s):
    s = (s or "").strip()
    m = re.match(r"^(\d{4})(\d{2})(\d{2})(\d{6})?", s)  # OFX 20260415120000[0:GMT]
    if m:
        return "%s-%s-%s" % m.groups()[:3]
    for cand in (s, s[:10], s.split("T")[0], s.split(" ")[0]):
        for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%y", "%d %b %Y", "%d %B %Y", "%d.%m.%Y", "%d-%b-%Y", "%d %b %y"):
            try:
                return datetime.datetime.strptime(cand, fmt).date().isoformat()
            except ValueError:
                continue
    raise LedgerError("Unrecognised date %r" % s)


def parse_csv(text):
    if text.startswith("\ufeff"):
        text = text[1:]
    rows = list(csv.reader(io.StringIO(text)))
    hi = 0
    for i, r in enumerate(rows[:15]):
        low = [c.strip().lower() for c in r]
        if any("date" in c for c in low) and any(k in " ".join(low) for k in ("amount", "paid", "money", "debit", "credit", "value")):
            hi = i
            break
    head = [c.strip().lower() for c in rows[hi]]

    def col(*names):
        for n in names:
            for i, h in enumerate(head):
                if h == n:
                    return i
        for n in names:
            for i, h in enumerate(head):
                if n in h:
                    return i
        return None
    c_date = col("date", "transaction date", "posting date")
    c_desc = col("description", "details", "narrative", "transaction description", "memo", "payee", "name")
    c_amt = col("amount", "value", "amount (gbp)")
    c_in = col("paid in", "money in", "credit", "credit amount", "in")
    c_out = col("paid out", "money out", "debit", "debit amount", "out")
    c_ref = col("reference", "ref", "transaction reference")
    c_bal = col("balance", "running balance")
    c_type = col("type", "transaction type")
    if c_date is None or (c_amt is None and c_in is None and c_out is None):
        raise LedgerError("CSV needs a Date column and either Amount or Paid in / Paid out columns")
    out = []
    for r in rows[hi + 1:]:
        if not r or not any(x.strip() for x in r):
            continue
        g = lambda i: r[i].strip() if i is not None and i < len(r) else ""
        if c_amt is not None and g(c_amt):
            amt = to_pence(g(c_amt))
            if c_in is None and c_out is None and c_type is not None and g(c_type).upper() in ("DEBIT", "DR", "D"):
                amt = -abs(amt)
        else:
            amt = to_pence(g(c_in) or 0) - abs(to_pence(g(c_out) or 0))
        out.append({"date": _date_any(g(c_date)), "amount": amt, "description": g(c_desc), "reference": g(c_ref),
                    "counterparty": "", "fitid": "", "balance": to_pence(g(c_bal)) if g(c_bal) else None})
    return out


def parse_ofx(text):
    """OFX 1.x (SGML, unclosed tags) and OFX 2.x (XML); QFX is OFX with Intuit extensions."""
    out = []
    for block in re.findall(r"<STMTTRN>(.*?)(?:</STMTTRN>|(?=<STMTTRN>)|(?=</BANKTRANLIST>))", text, re.S | re.I):
        def tag(t):
            m = re.search(r"<%s>([^<\r\n]*)" % t, block, re.I)
            return m.group(1).strip() if m else ""
        name, memo = tag("NAME"), tag("MEMO")
        out.append({"date": _date_any(tag("DTPOSTED")), "amount": to_pence(tag("TRNAMT")),
                    "description": name if not memo or memo == name else (name + " " + memo).strip(),
                    "reference": tag("REFNUM") or tag("CHECKNUM"), "counterparty": name, "fitid": tag("FITID"), "balance": None})
    if not out and "<OFX" not in text.upper():
        raise LedgerError("Not an OFX/QFX file")
    return out


def parse_camt053(text):
    try:
        root = ET.fromstring(text.encode("utf-8") if isinstance(text, str) else text)
    except ET.ParseError as e:
        raise LedgerError("CAMT.053 file is not well-formed XML: %s" % e)
    ns = root.tag.split("}")[0].strip("{") if root.tag.startswith("{") else ""
    if "camt.053" not in ns:
        raise LedgerError("Not a CAMT.053 document (namespace %s)" % ns)

    def find(el, path):
        cur = el
        for part in path.split("/"):
            if cur is None:
                return None
            cur = cur.find("{%s}%s" % (ns, part) if ns else part)
        return cur

    def text_of(el, path):
        e = find(el, path)
        return e.text.strip() if e is not None and e.text else ""
    out = []
    for stmt in root.iter("{%s}Stmt" % ns):
        for n in stmt.findall("{%s}Ntry" % ns):
            amt_el = find(n, "Amt")
            amt = to_pence(amt_el.text if amt_el is not None else 0)
            if text_of(n, "CdtDbtInd") == "DBIT":
                amt = -amt
            if text_of(n, "Sts/Cd") in ("PDNG", "INFO") or text_of(n, "Sts") in ("PDNG", "INFO"):
                continue  # only booked entries
            d = text_of(n, "BookgDt/Dt") or text_of(n, "BookgDt/DtTm") or text_of(n, "ValDt/Dt")
            tx = find(n, "NtryDtls/TxDtls")
            desc = text_of(tx, "RmtInf/Ustrd") if tx is not None else ""
            cp = ""
            if tx is not None:
                cp = text_of(tx, "RltdPties/Dbtr/Nm") if amt > 0 else text_of(tx, "RltdPties/Cdtr/Nm")
                cp = cp or text_of(tx, "RltdPties/Dbtr/Pty/Nm") or text_of(tx, "RltdPties/Cdtr/Pty/Nm")
            ref = text_of(n, "AcctSvcrRef") or (text_of(tx, "Refs/EndToEndId") if tx is not None else "")
            out.append({"date": _date_any(d), "amount": amt, "description": desc or text_of(n, "AddtlNtryInf") or cp,
                        "reference": ref, "counterparty": cp, "fitid": text_of(n, "NtryRef") or ref, "balance": None})
    return out


PARSERS = {"csv": parse_csv, "ofx": parse_ofx, "camt053": parse_camt053}


def fingerprint(t, seq=0):
    """Stable identity for de-duplication. Uses the bank's own id (FITID / NtryRef) when present, otherwise
    date + amount + normalised description + reference + the occurrence number of that combination in the file."""
    if t.get("fitid"):
        basis = "id|" + t["fitid"]
    else:
        basis = "|".join([t["date"], str(t["amount"]), re.sub(r"\s+", " ", (t.get("description") or "").upper()).strip(),
                          (t.get("reference") or "").upper(), str(seq)])
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:32]


def import_statement(led, account_code, filename, text, who, source_document, fmt=None):
    who = (who or "").strip()
    if not who:
        raise LedgerError("Record who is importing the statement")
    acct = led.account(account_code)
    if not acct or not acct["is_bank"]:
        raise LedgerError("Choose a bank account")
    if not (source_document or "").strip():
        raise LedgerError("Give the archive path of the statement file (source_document)")
    fmt = fmt or detect_format(filename, text)
    if fmt not in PARSERS:
        raise LedgerError("Unsupported format %s" % fmt)
    txns = PARSERS[fmt](text)
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    c = led.conn
    seen, new, dup = {}, 0, 0
    c.execute("BEGIN IMMEDIATE")
    try:
        cur = c.execute("INSERT INTO bank_imports(account_code, filename, format, sha256, rows, new_rows, duplicates, source_document, imported_at, imported_by)"
                        " VALUES (?,?,?,?,?,?,?,?,?,?)", (account_code, filename, fmt, sha, len(txns), 0, 0, source_document, _db.now(), who))
        imp = cur.lastrowid
        for t in txns:
            key = (t["date"], t["amount"], (t.get("description") or "").upper(), (t.get("reference") or "").upper())
            seq = seen.get(key, 0)
            seen[key] = seq + 1
            fp = fingerprint(t, seq)
            try:
                c.execute("INSERT INTO bank_lines(account_code,date,amount,description,reference,counterparty,fitid,balance,fingerprint,import_id)"
                          " VALUES (?,?,?,?,?,?,?,?,?,?)", (account_code, t["date"], t["amount"], t.get("description"), t.get("reference"),
                                                            t.get("counterparty"), t.get("fitid"), t.get("balance"), fp, imp))
                new += 1
            except Exception as e:  # sqlite3.IntegrityError on the unique fingerprint
                if "UNIQUE" not in str(e).upper():
                    raise
                dup += 1
        c.execute("UPDATE bank_imports SET new_rows=?, duplicates=? WHERE id=?", (new, dup, imp))
        _db.audit(c, who, "bank_import", "bank_imports", imp, {"file": filename, "format": fmt, "new": new, "duplicates": dup})
        c.execute("COMMIT")
    except Exception:
        c.execute("ROLLBACK")
        raise
    return {"import_id": imp, "format": fmt, "rows": len(txns), "new": new, "duplicates": dup}


def bank_lines(led, account_code, status=None):
    q, a = "SELECT * FROM bank_lines WHERE account_code=?", [account_code]
    if status:
        q += " AND status=?"
        a.append(status)
    return _db.rows(led.conn.execute(q + " ORDER BY date, id", a))


# ---------------------------------------------------------------- rules and suggestions
def add_rule(led, name, match_text, account_code, who, direction="any", vat_code="O", contact_id=None, amount_min=None, amount_max=None):
    if not led.account(account_code):
        raise LedgerError("Rule account does not exist")
    if not (match_text or "").strip():
        raise LedgerError("Rule needs text to match")
    cur = led.conn.execute("INSERT INTO bank_rules(name,match_text,direction,amount_min,amount_max,account_code,vat_code,contact_id,created_at,created_by)"
                           " VALUES (?,?,?,?,?,?,?,?,?,?)", (name or match_text, match_text, direction, amount_min, amount_max, account_code,
                                                             vat_code, contact_id, _db.now(), who))
    _db.audit(led.conn, who, "add_bank_rule", "bank_rules", cur.lastrowid, {"match": match_text, "account": account_code})
    return cur.lastrowid


def rules(led):
    return _db.rows(led.conn.execute("SELECT * FROM bank_rules WHERE active=1 ORDER BY id"))


def _rule_hits(rule, line):
    text = " ".join(x or "" for x in (line["description"], line["reference"], line["counterparty"])).upper()
    if rule["match_text"].upper() not in text:
        return False
    if rule["direction"] == "in" and line["amount"] <= 0 or rule["direction"] == "out" and line["amount"] >= 0:
        return False
    a = abs(line["amount"])
    if rule["amount_min"] is not None and a < rule["amount_min"] or rule["amount_max"] is not None and a > rule["amount_max"]:
        return False
    return True


def _tokens(s):
    return {w for w in re.findall(r"[A-Z0-9]{3,}", (s or "").upper()) if w not in {"LTD", "LIMITED", "PLC", "THE", "AND", "PAYMENT", "BANK", "TRANSFER", "FPS", "BGC", "DDR"}}


def suggestions(led, bank_line_id):
    """Ranked candidate matches for one statement line: open invoices, unreconciled ledger postings on the bank
    account, and matching rules."""
    bl = led.conn.execute("SELECT * FROM bank_lines WHERE id=?", (bank_line_id,)).fetchone()
    if not bl:
        raise LedgerError("No such statement line")
    bl = dict(bl)
    out = []
    words = _tokens(" ".join(x or "" for x in (bl["description"], bl["reference"], bl["counterparty"])))
    kind = "sales" if bl["amount"] > 0 else "purchase"
    for inv in led.invoices(kind=kind, open_only=True):
        if inv["is_credit"]:
            continue
        score = 0
        if inv["outstanding"] == abs(bl["amount"]):
            score += 60
        elif abs(bl["amount"]) < inv["outstanding"]:
            score += 10
        else:
            continue
        if inv["number"] and inv["number"].upper() in " ".join(x or "" for x in (bl["description"], bl["reference"])).upper():
            score += 35
        if words & _tokens(inv["contact"]):
            score += 25
        if score >= 35:
            out.append({"type": "invoice", "score": min(score, 100), "invoice_id": inv["id"], "label": "%s %s %s — outstanding %.2f" % (
                "Sales invoice" if kind == "sales" else "Bill", inv["number"], inv["contact"], inv["outstanding"] / 100.0), "amount": inv["outstanding"]})
    d0 = datetime.date.fromisoformat(bl["date"])
    for l in led.conn.execute(
            "SELECT l.id, l.amount, j.id AS journal_id, j.number, j.date, j.memo FROM journal_lines l JOIN journals j ON j.id=l.journal_id"
            " WHERE l.account_code=? AND l.amount=? AND j.id NOT IN (SELECT journal_id FROM reconciliations)"
            " AND j.id NOT IN (SELECT reverses_id FROM journals WHERE reverses_id IS NOT NULL) AND j.reverses_id IS NULL",
            (bl["account_code"], bl["amount"])):
        days = abs((datetime.date.fromisoformat(l["date"]) - d0).days)
        if days <= 10:
            out.append({"type": "ledger", "score": 90 - days * 3, "journal_id": l["journal_id"], "label": "Ledger %s %s %s" % (l["number"], l["date"], l["memo"]),
                        "amount": l["amount"]})
    for r in rules(led):
        if _rule_hits(r, bl):
            a = led.account(r["account_code"])
            out.append({"type": "rule", "score": 70, "rule_id": r["id"], "label": "Rule '%s' → %s %s (VAT %s)" % (r["name"], r["account_code"], a["name"] if a else "", r["vat_code"]),
                        "amount": bl["amount"]})
    return {"line": bl, "suggestions": sorted(out, key=lambda s: -s["score"])}


# ---------------------------------------------------------------- reconcile actions
def _mark(led, bank_line_id, journal_id, method, who):
    led.conn.execute("INSERT INTO reconciliations(bank_line_id, journal_id, method, matched_at, matched_by) VALUES (?,?,?,?,?)",
                     (bank_line_id, journal_id, method, _db.now(), who))
    led.conn.execute("UPDATE bank_lines SET status='matched' WHERE id=?", (bank_line_id,))
    _db.audit(led.conn, who, "reconcile", "bank_lines", bank_line_id, {"journal_id": journal_id, "method": method})


def _line(led, bank_line_id):
    bl = led.conn.execute("SELECT b.*, i.source_document AS stmt_doc FROM bank_lines b LEFT JOIN bank_imports i ON i.id=b.import_id WHERE b.id=?",
                          (bank_line_id,)).fetchone()
    if not bl:
        raise LedgerError("No such statement line")
    if bl["status"] != "unmatched":
        raise LedgerError("This statement line is already %s" % bl["status"])
    return dict(bl)


def match_existing(led, bank_line_id, journal_id, who):
    bl = _line(led, bank_line_id)
    amt = led.conn.execute("SELECT COALESCE(SUM(amount),0) FROM journal_lines WHERE journal_id=? AND account_code=?",
                           (journal_id, bl["account_code"])).fetchone()[0]
    if amt != bl["amount"]:
        raise LedgerError("The ledger entry moves the bank by %.2f but the statement line is %.2f" % (amt / 100.0, bl["amount"] / 100.0))
    if led.conn.execute("SELECT 1 FROM reconciliations WHERE journal_id=?", (journal_id,)).fetchone():
        raise LedgerError("That ledger entry is already reconciled")
    led.conn.execute("BEGIN IMMEDIATE")
    try:
        _mark(led, bank_line_id, journal_id, "existing", who)
        led.conn.execute("COMMIT")
    except Exception:
        led.conn.execute("ROLLBACK")
        raise
    return journal_id


def match_invoice(led, bank_line_id, invoice_id, who):
    bl = _line(led, bank_line_id)
    led.conn.execute("BEGIN IMMEDIATE")
    try:
        jid = led.record_payment(invoice_id, bl["date"], abs(bl["amount"]), bl["account_code"], who, bl["stmt_doc"] or "bank-statement",
                                 reference=bl["reference"] or None, _in_tx=True)
        moved = led.conn.execute("SELECT SUM(amount) FROM journal_lines WHERE journal_id=? AND account_code=?", (jid, bl["account_code"])).fetchone()[0]
        if moved != bl["amount"]:
            raise LedgerError("Direction mismatch: the statement line and the invoice point opposite ways")
        _mark(led, bank_line_id, jid, "invoice", who)
        led.conn.execute("COMMIT")
    except Exception:
        led.conn.execute("ROLLBACK")
        raise
    return jid


def create_from_line(led, bank_line_id, account_code, who, vat_code="O", contact_id=None, memo=None):
    """Spend/receive money directly (no invoice), e.g. bank charges. VAT-inclusive amounts are split at the code's rate."""
    from .ledger import VAT_CODES
    from decimal import Decimal, ROUND_HALF_UP
    bl = _line(led, bank_line_id)
    if not led.account(account_code):
        raise LedgerError("Account does not exist")
    gross = bl["amount"]
    rate = VAT_CODES.get(vat_code, {}).get("rate", 0) if vat_code in ("S", "R") else 0
    vat = int((Decimal(abs(gross)) * rate / (100 + rate)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if rate else 0
    net = abs(gross) - vat
    side = "S" if gross > 0 else "P"
    sign = -1 if gross > 0 else 1   # receipts credit income; payments debit costs
    lines = [{"account": bl["account_code"], "amount": gross, "description": bl["description"]},
             {"account": account_code, "amount": sign * net, "description": bl["description"], "contact_id": contact_id,
              "vat_code": vat_code, "vat_role": "net", "vat_side": side}]
    if vat:
        lines.append({"account": SYS["vat_out"][0] if side == "S" else SYS["vat_in"][0], "amount": sign * vat, "description": "VAT: " + (bl["description"] or ""),
                      "vat_code": vat_code, "vat_role": "tax", "vat_side": side})
    led.conn.execute("BEGIN IMMEDIATE")
    try:
        jid = led.post_journal(bl["date"], memo or ("Bank: " + (bl["description"] or "")), lines, bl["stmt_doc"] or "bank-statement", who,
                               kind="bank", reference=bl["reference"] or None, _in_tx=True)
        _mark(led, bank_line_id, jid, "created", who)
        led.conn.execute("COMMIT")
    except Exception:
        led.conn.execute("ROLLBACK")
        raise
    return jid


def apply_rule(led, bank_line_id, rule_id, who):
    r = led.conn.execute("SELECT * FROM bank_rules WHERE id=?", (rule_id,)).fetchone()
    if not r:
        raise LedgerError("No such rule")
    return create_from_line(led, bank_line_id, r["account_code"], who, vat_code=r["vat_code"], contact_id=r["contact_id"], memo="Bank rule: " + r["name"])


def ignore_line(led, bank_line_id, who, reason):
    _line(led, bank_line_id)
    if not (reason or "").strip():
        raise LedgerError("Give a reason for ignoring a statement line")
    led.conn.execute("UPDATE bank_lines SET status='ignored' WHERE id=?", (bank_line_id,))
    _db.audit(led.conn, who, "ignore_bank_line", "bank_lines", bank_line_id, {"reason": reason})


def reconciliation(led, account_code, as_of, statement_balance=None):
    """Bank reconciliation statement: ledger balance vs statement balance, with unreconciled items either side."""
    ledger_bal = led.balance(account_code, as_of)
    unpresented = _db.rows(led.conn.execute(
        "SELECT j.id AS journal_id, j.number, j.date, j.memo, j.kind, SUM(l.amount) AS amount FROM journal_lines l JOIN journals j ON j.id=l.journal_id"
        " WHERE l.account_code=? AND j.date<=? AND j.id NOT IN (SELECT journal_id FROM reconciliations) GROUP BY j.id ORDER BY j.date",
        (account_code, as_of)))
    unpresented = [u for u in unpresented if u["amount"]]
    unmatched = _db.rows(led.conn.execute("SELECT * FROM bank_lines WHERE account_code=? AND date<=? AND status='unmatched' ORDER BY date",
                                          (account_code, as_of)))
    stmt_from_lines = sum(x["amount"] for x in led.conn.execute("SELECT amount FROM bank_lines WHERE account_code=? AND date<=? AND status<>'ignored'",
                                                                (account_code, as_of)))
    last_bal = led.conn.execute("SELECT balance FROM bank_lines WHERE account_code=? AND date<=? AND balance IS NOT NULL ORDER BY date DESC, id DESC LIMIT 1",
                                (account_code, as_of)).fetchone()
    stmt = statement_balance if statement_balance is not None else (last_bal[0] if last_bal else None)
    # Opening balances are already inside the statement's running balance, so they are never "unpresented".
    unpresented = [u for u in unpresented if u["kind"] != "opening"]
    unpresented_total = sum(u["amount"] for u in unpresented)
    adjusted = (stmt + unpresented_total - sum(x["amount"] for x in unmatched)) if stmt is not None else None
    return {"account": account_code, "as_of": as_of, "ledger_balance": ledger_bal, "statement_balance": stmt,
            "statement_lines_total": stmt_from_lines, "unpresented": unpresented, "unmatched_statement_lines": unmatched,
            "difference": None if adjusted is None else ledger_bal - adjusted,
            "balanced": adjusted is not None and ledger_bal == adjusted,
            # Fully reconciled only when every statement line has been dealt with (matched, created or ignored)
            # and the statement balance agrees with the ledger after unpresented items.
            "reconciled": adjusted is not None and ledger_bal == adjusted and not unmatched}
