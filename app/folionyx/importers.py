"""Switching to Folionyx from Xero / QuickBooks: import a client's existing data.

Supported CSV exports (column names are matched case-insensitively, leading '*' ignored):
* Chart of accounts  - Xero 'Export' from Accounting > Chart of accounts (*Code, *Name, *Type, *Tax Code, Description)
                       QuickBooks Online 'Account List' report (Account / Full name, Type, Detail type, Account #)
* Contacts           - Xero contacts export (ContactName, EmailAddress, TaxNumber, AccountNumber, PO address...)
                       QuickBooks Customer / Supplier list export (Name / Customer / Supplier, Email, Phone, Company...)
* Trial balance      - Xero Trial Balance report (Account e.g. 'Sales (200)', Debit, Credit)
                       QuickBooks Trial Balance report (account column, Debit, Credit; title rows are skipped)
* Invoices / bills   - Xero sales invoice / bill export (*ContactName, *InvoiceNumber, *InvoiceDate, *DueDate, *AccountCode,
                       *UnitAmount, *Quantity, *TaxType, TaxAmount) - one row per line
                       QuickBooks invoice / bill list (Date, No. / Num, Customer / Supplier / Name, Due date, Amount, Open balance)

Every import is a two-step process: preview() returns what would happen (nothing is written), and commit()
posts it. Every posting carries the import file's archive path as its source_document.
"""
import csv
import io
import re
from decimal import Decimal

from .ledger import LedgerError, SYS
from .money import to_pence

XERO_TYPES = {
    "current asset": "current_asset", "bank": "current_asset", "inventory": "current_asset", "prepayment": "current_asset",
    "fixed asset": "fixed_asset", "non-current asset": "fixed_asset", "depreciation": "accumulated_depreciation",
    "current liability": "current_liability", "liability": "current_liability", "non-current liability": "non_current_liability",
    "equity": "equity", "revenue": "income", "sales": "income", "other income": "income",
    "direct costs": "expense", "expense": "expense", "overhead": "expense",
}
QB_TYPES = {
    "bank": "current_asset", "accounts receivable (a/r)": "current_asset", "accounts receivable": "current_asset",
    "other current assets": "current_asset", "other current asset": "current_asset", "fixed assets": "fixed_asset", "fixed asset": "fixed_asset",
    "other assets": "fixed_asset", "accounts payable (a/p)": "current_liability", "accounts payable": "current_liability",
    "credit card": "current_liability", "other current liabilities": "current_liability", "other current liability": "current_liability",
    "long term liabilities": "non_current_liability", "long term liability": "non_current_liability", "equity": "equity",
    "income": "income", "other income": "income", "cost of goods sold": "expense", "cost of sales": "expense",
    "expenses": "expense", "expense": "expense", "other expense": "expense",
}
TYPE_STATEMENT = {  # default FRS 102 statement line for accounts that are new to the Folionyx chart
    "current_asset": "BS F1 C.II.4 Other debtors", "fixed_asset": "BS F1 B.II.4 Payments on account and assets in course of construction",
    "accumulated_depreciation": "BS F1 B.II.4 Payments on account and assets in course of construction",
    "current_liability": "BS F1 E.8 Other creditors including taxation and social security",
    "non_current_liability": "BS F1 H.8 Other creditors including taxation and social security",
    "equity": "BS F1 K.IV.4 Other reserves, including the fair value reserve", "income": "PL F1 1 Turnover",
    "expense": "PL F1 5 Administrative expenses",
}
XERO_TAX = [  # (substring of Xero / QuickBooks tax rate name, Folionyx VAT code)
    ("postponed", "PVA"), ("reverse charge", "RC"), ("20%", "S"), ("standard", "S"), ("5%", "R"), ("reduced", "R"),
    ("zero", "Z"), ("exempt", "E"), ("no vat", "O"), ("outside", "O"), ("ec acquisitions", "NIEU_P"), ("ec goods", "NIEU_S"),
]


def vat_code_from(name):
    n = (name or "").lower()
    for k, v in XERO_TAX:
        if k in n:
            return v
    return "O"


def _norm(h):
    return re.sub(r"[^a-z0-9#]+", " ", (h or "").replace("*", "").strip().lower()).strip()


def read_csv(text, required_any=None):
    """Parse CSV text; skip report title rows until a header row containing one of required_any is found."""
    if text.startswith("\ufeff"):
        text = text[1:]
    rows = list(csv.reader(io.StringIO(text)))
    start = 0
    if required_any:
        for i, r in enumerate(rows[:30]):
            normed = {_norm(c) for c in r}
            if any(x in normed for x in required_any):
                start = i
                break
    if start >= len(rows):
        return [], []
    head = [_norm(h) for h in rows[start]]
    out = []
    for r in rows[start + 1:]:
        if not any(c.strip() for c in r):
            continue
        out.append({head[i]: (r[i].strip() if i < len(r) else "") for i in range(len(head))})
    return head, out


def pick(row, *names):
    for n in names:
        v = row.get(n)
        if v not in (None, ""):
            return v
    return ""


def detect_source(head):
    h = set(head)
    if {"code", "name", "type"} <= h or "contactname" in h or "invoicenumber" in h or "accountcode" in h:
        return "xero"
    return "quickbooks"


# ---------------------------------------------------------------- chart of accounts
def parse_coa(text):
    head, rows = read_csv(text, {"code", "name", "account", "full name", "account #"})
    src = detect_source(head)
    out = []
    for r in rows:
        if src == "xero":
            code, name, typ = pick(r, "code"), pick(r, "name"), XERO_TYPES.get(pick(r, "type").lower())
            tax = pick(r, "tax code")
        else:
            name = pick(r, "account", "full name", "name")
            code = pick(r, "account #", "number", "account number")
            m = re.match(r"^(\d{3,6})\s+(.*)$", name)
            if not code and m:
                code, name = m.group(1), m.group(2)
            typ = QB_TYPES.get(pick(r, "type", "account type").lower())
            tax = pick(r, "default tax code", "tax code")
        if not name or name.lower().startswith("total"):
            continue
        out.append({"code": code, "name": name, "type": typ, "source_type": pick(r, "type", "account type"),
                    "vat_default": vat_code_from(tax) if tax else "", "description": pick(r, "description", "detail type")})
    return src, out


def coa_plan(led, text):
    """Map each imported account to a Folionyx account: same code -> keep; same name -> map; otherwise create."""
    src, accts = parse_coa(text)
    existing = {a["code"]: a for a in led.accounts()}
    by_name = {a["name"].lower(): a for a in existing.values()}
    plan = []
    for a in accts:
        if a["code"] and a["code"] in existing:
            plan.append(dict(a, action="map", target=a["code"], note="Same code in Folionyx chart: %s" % existing[a["code"]]["name"]))
        elif a["name"].lower() in by_name:
            plan.append(dict(a, action="map", target=by_name[a["name"].lower()]["code"], note="Matched by name"))
        elif not a["type"]:
            plan.append(dict(a, action="skip", target=None, note="Unknown account type %r - map it by hand" % a["source_type"]))
        else:
            code = a["code"] or _free_code(led, a["type"])
            plan.append(dict(a, action="create", target=code, note="New account (%s)" % a["type"]))
    return {"source": src, "plan": plan}


def _free_code(led, typ):
    base = {"current_asset": 1180, "fixed_asset": 90, "accumulated_depreciation": 91, "current_liability": 2250, "non_current_liability": 2460,
            "equity": 3300, "income": 4980, "expense": 6970}.get(typ, 9900)
    used = {a["code"] for a in led.accounts()}
    n = base
    while ("%04d" % n) in used:
        n += 1
    return "%04d" % n


def commit_coa(led, text, who, source_document):
    plan = coa_plan(led, text)
    created, mapping = 0, {}
    for p in plan["plan"]:
        key = p["code"] or p["name"]
        if p["action"] == "create":
            led.add_account(p["target"], p["name"], p["type"], TYPE_STATEMENT.get(p["type"]), who, vat_default=p["vat_default"] or "n/a",
                            is_bank=(p["source_type"].lower() == "bank"), source="import:" + plan["source"])
            created += 1
        if p["target"]:
            mapping[key] = p["target"]
            mapping[p["name"].lower()] = p["target"]
    from . import db as _db
    import json
    old = json.loads(_db.get_setting(led.conn, "import_account_map", "{}"))
    old.update(mapping)
    _db.set_setting(led.conn, "import_account_map", json.dumps(old), who)
    _db.audit(led.conn, who, "import_coa", "accounts", None, {"source": plan["source"], "created": created, "file": source_document})
    return {"created": created, "mapped": len(mapping), "source": plan["source"]}


def account_for(led, code_or_name):
    import json
    from . import db as _db
    m = json.loads(_db.get_setting(led.conn, "import_account_map", "{}"))
    key = (code_or_name or "").strip()
    if key in m:
        return m[key]
    if key.lower() in m:
        return m[key.lower()]
    if led.account(key):
        return key
    r = led.conn.execute("SELECT code FROM accounts WHERE lower(name)=lower(?)", (key,)).fetchone()
    return r[0] if r else None


# ---------------------------------------------------------------- contacts
def parse_contacts(text, default_kind="both"):
    head, rows = read_csv(text, {"contactname", "name", "customer", "supplier", "vendor", "display name"})
    src = detect_source(head)
    out = []
    for r in rows:
        name = pick(r, "contactname", "display name", "name", "customer", "supplier", "vendor", "company name", "company")
        if not name or name.lower().startswith("total"):
            continue
        kind = default_kind
        if "customer" in head and "supplier" not in head:
            kind = "customer"
        if ("supplier" in head or "vendor" in head) and "customer" not in head:
            kind = "supplier"
        addr = ", ".join(x for x in [pick(r, "poaddressline1", "billing address", "address", "billing street"), pick(r, "pocity", "billing city"),
                                     pick(r, "popostalcode", "billing zip", "billing postcode")] if x)
        out.append({"name": name, "kind": kind, "email": pick(r, "emailaddress", "email"), "phone": pick(r, "phonenumber", "phone"),
                    "vat_number": pick(r, "taxnumber", "vat registration number", "tax registration number", "vat number"),
                    "account_ref": pick(r, "accountnumber", "account no", "account number"), "address": addr})
    return src, out


def commit_contacts(led, text, who, source_document, default_kind="both"):
    src, cs = parse_contacts(text, default_kind)
    added = skipped = 0
    for c in cs:
        if led.find_contact(c["name"]):
            skipped += 1
            continue
        led.add_contact(c["name"], c["kind"], who, source_document=source_document, email=c["email"], phone=c["phone"],
                        vat_number=c["vat_number"], account_ref=c["account_ref"], address=c["address"], external_id=src)
        added += 1
    return {"source": src, "added": added, "skipped_existing": skipped}


# ---------------------------------------------------------------- trial balance / opening balances
def parse_tb(text):
    head, rows = read_csv(text, {"debit", "credit"})
    src = detect_source(head)
    acct_col = next((h for h in head if h in ("account", "account code", "code", "account name", "name", "")), head[0] if head else "")
    out = []
    for r in rows:
        label = r.get(acct_col, "") or r.get("", "")
        if not label or label.lower().startswith("total"):
            continue
        code = pick(r, "account code", "code")
        m = re.search(r"\(([^)]+)\)\s*$", label)  # Xero: 'Sales (200)'
        name = label
        if not code and m:
            code, name = m.group(1).strip(), label[:m.start()].strip()
        m2 = re.match(r"^(\d{3,6})\s+(.*)$", label)  # QuickBooks with numbering: '1200 Bank'
        if not code and m2:
            code, name = m2.group(1), m2.group(2)
        dr = to_pence(pick(r, "debit", "debit gbp", "ytd debit") or 0)
        cr = to_pence(pick(r, "credit", "credit gbp", "ytd credit") or 0)
        if not dr and not cr:
            continue
        out.append({"code": code, "name": name, "debit": dr, "credit": cr})
    return src, out


def tb_plan(led, text):
    src, lines = parse_tb(text)
    dr = sum(l["debit"] for l in lines)
    cr = sum(l["credit"] for l in lines)
    for l in lines:
        l["target"] = account_for(led, l["code"]) or account_for(led, l["name"])
    unmapped = [l for l in lines if not l["target"]]
    return {"source": src, "lines": lines, "total_debit": dr, "total_credit": cr, "balanced": dr == cr, "unmapped": unmapped}


def commit_tb(led, text, date, who, source_document):
    plan = tb_plan(led, text)
    if not plan["balanced"]:
        raise LedgerError("The trial balance does not balance (debits %s, credits %s). Fix the export first." % (plan["total_debit"], plan["total_credit"]))
    if plan["unmapped"]:
        raise LedgerError("Map these accounts first (import the chart of accounts): " + ", ".join("%s %s" % (l["code"], l["name"]) for l in plan["unmapped"][:10]))
    agg = {}
    for l in plan["lines"]:
        agg[l["target"]] = agg.get(l["target"], 0) + l["debit"] - l["credit"]
    lines = [{"account": k, "amount": v, "description": "Opening balance from %s" % plan["source"]} for k, v in agg.items() if v]
    jid = led.post_journal(date, "Opening balances imported from %s trial balance" % plan["source"].title(), lines, source_document, who, kind="opening")
    return {"journal_id": jid, "lines": len(lines), "source": plan["source"]}


# ---------------------------------------------------------------- invoices and bills
def parse_invoices(text):
    head, rows = read_csv(text, {"invoicenumber", "no", "num", "invoice no", "number"})
    src = detect_source(head)
    invs = {}
    for r in rows:
        if src == "xero":
            num, contact = pick(r, "invoicenumber"), pick(r, "contactname")
            if not num:
                continue
            inv = invs.setdefault((contact, num), {"number": num, "contact": contact, "date": _d(pick(r, "invoicedate")),
                                                   "due_date": _d(pick(r, "duedate")) or _d(pick(r, "invoicedate")),
                                                   "reference": pick(r, "reference"), "currency": pick(r, "currency") or "GBP",
                                                   "total": to_pence(pick(r, "total") or 0), "lines": [], "outstanding": None})
            qty = Decimal(pick(r, "quantity") or "1")
            unit = to_pence(pick(r, "unitamount") or 0)
            tax_amt = to_pence(pick(r, "taxamount") or 0)
            line_amount_type = pick(r, "lineamounttypes").lower()
            gross_line = "inclusive" in line_amount_type
            net = int(qty * unit) - (tax_amt if gross_line else 0)
            inv["lines"].append({"description": pick(r, "description"), "account_code": pick(r, "accountcode"), "net": net,
                                 "vat": tax_amt, "vat_code": vat_code_from(pick(r, "taxtype")), "quantity": str(qty)})
        else:
            num = pick(r, "no", "num", "invoice no", "number", "no.")
            typ = pick(r, "transaction type", "type").lower()
            if not num or (typ and not any(k in typ for k in ("invoice", "bill", "credit"))):
                continue
            contact = pick(r, "customer", "supplier", "vendor", "name")
            gross = to_pence(pick(r, "amount", "total", "total amount") or 0)
            vat = to_pence(pick(r, "vat amount", "tax amount", "vat") or 0)
            open_bal = pick(r, "open balance", "balance")
            invs[(contact, num)] = {"number": num, "contact": contact, "date": _d(pick(r, "date")), "due_date": _d(pick(r, "due date")) or _d(pick(r, "date")),
                                    "reference": pick(r, "memo", "description"), "currency": "GBP", "total": gross,
                                    "credit": "credit" in typ, "outstanding": to_pence(open_bal) if open_bal else None,
                                    "lines": [{"description": pick(r, "memo", "description") or "Imported", "account_code": pick(r, "account", "income account", "expense account"),
                                               "net": gross - vat, "vat": vat, "vat_code": "S" if vat else "O"}]}
    for inv in invs.values():  # Xero 'tax inclusive' exports: line amounts already include VAT
        if src == "xero" and inv["total"] and sum(l["net"] + l["vat"] for l in inv["lines"]) != inv["total"] \
                and sum(l["net"] for l in inv["lines"]) == inv["total"]:
            for l in inv["lines"]:
                l["net"] -= l["vat"]
    return src, list(invs.values())


def _d(s):
    s = (s or "").strip()
    if not s:
        return ""
    m = re.match(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$", s)  # UK dd/mm/yyyy
    if m:
        return "%s-%02d-%02d" % (m.group(3), int(m.group(2)), int(m.group(1)))
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return m.group(0)
    m = re.match(r"^(\d{1,2}) (\w{3})\w* (\d{4})$", s)
    if m:
        months = "jan feb mar apr may jun jul aug sep oct nov dec".split()
        return "%s-%02d-%02d" % (m.group(3), months.index(m.group(2).lower()[:3]) + 1, int(m.group(1)))
    raise LedgerError("Unrecognised date %r (use dd/mm/yyyy or yyyy-mm-dd)" % s)


def commit_invoices(led, text, kind, mode, who, source_document, default_account=None, conversion_date=None):
    """mode 'open_items': record only what is still outstanding at the conversion date as subledger detail
    (Dr/Cr control with an offsetting control line, so the control balance from the TB import is not doubled).
    mode 'transactions': post every invoice in full with VAT (use when migrating from the start of a VAT period)."""
    if kind not in ("sales", "purchase") or mode not in ("open_items", "transactions"):
        raise LedgerError("kind must be sales/purchase and mode open_items/transactions")
    src, invs = parse_invoices(text)
    done, skipped = 0, []
    for inv in invs:
        contact = led.find_contact(inv["contact"])
        cid = contact["id"] if contact else led.add_contact(inv["contact"], "customer" if kind == "sales" else "supplier", who, source_document=source_document, external_id=src)
        if mode == "transactions":
            lines = []
            for l in inv["lines"]:
                acct = account_for(led, l["account_code"]) or default_account
                if not acct:
                    skipped.append("%s: account %s not mapped" % (inv["number"], l["account_code"]))
                    lines = None
                    break
                lines.append({"description": l["description"], "account": acct, "net": l["net"], "vat": l["vat"], "vat_code": l["vat_code"]})
            if not lines:
                continue
            try:
                led.create_invoice(kind, cid, inv["number"], inv["date"], inv["due_date"], lines, source_document, who,
                                   is_credit=bool(inv.get("credit")), reference=inv.get("reference"))
                done += 1
            except LedgerError as e:
                skipped.append("%s: %s" % (inv["number"], e))
        else:
            out = inv["outstanding"] if inv["outstanding"] is not None else (inv["total"] or sum(l["net"] + l["vat"] for l in inv["lines"]))
            if not out:
                continue
            try:
                _open_item(led, kind, cid, inv, out, conversion_date or inv["date"], who, source_document)
                done += 1
            except LedgerError as e:
                skipped.append("%s: %s" % (inv["number"], e))
    return {"source": src, "imported": done, "skipped": skipped, "mode": mode}


def _open_item(led, kind, cid, inv, outstanding, date, who, source_document):
    from . import db as _db
    ctrl = SYS["debtors"][0] if kind == "sales" else SYS["creditors"][0]
    sign = 1 if kind == "sales" else -1
    if inv.get("credit"):
        sign = -sign
    c = led.conn
    if c.execute("SELECT 1 FROM invoices WHERE kind=? AND number=? AND contact_id=?", (kind, inv["number"], cid)).fetchone():
        raise LedgerError("already imported")
    c.execute("BEGIN IMMEDIATE")
    try:
        jid = led.post_journal(date, "Open item %s %s brought forward (conversion)" % (inv["number"], inv["contact"]),
                               [{"account": ctrl, "amount": sign * abs(outstanding), "contact_id": cid, "description": "Open item " + inv["number"]},
                                {"account": ctrl, "amount": -sign * abs(outstanding), "description": "Offset: control balance comes from the opening trial balance"}],
                               source_document, who, kind="opening_item", reference=inv["number"], _in_tx=True)
        cur = c.execute("INSERT INTO invoices(kind,is_credit,number,contact_id,date,due_date,reference,currency,net,vat,gross,journal_id,source_document,created_at,created_by)"
                        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (kind, 1 if inv.get("credit") else 0, inv["number"], cid, inv["date"] or date, inv["due_date"] or date, "Conversion open item",
                         "GBP", abs(outstanding), 0, abs(outstanding), jid, source_document, _db.now(), who))
        c.execute("INSERT INTO invoice_lines(invoice_id,description,account_code,net,vat_code,vat) VALUES (?,?,?,?,?,?)",
                  (cur.lastrowid, "Balance brought forward from previous software", ctrl, abs(outstanding), "O", 0))
        c.execute("COMMIT")
    except Exception:
        c.execute("ROLLBACK")
        raise
