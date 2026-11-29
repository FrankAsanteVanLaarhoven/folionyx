"""CIS deductions in the books - both sides of the Construction Industry Scheme.

Contractor (pays a subcontractor): the purchase invoice is posted as normal (VAT code RC where the domestic reverse
charge applies). The payment settles the whole invoice but only (gross - deduction) leaves the bank; the deduction is
owed to HMRC with PAYE:
    Dr 2100 Trade creditors      settled amount (cash + deduction)
    Cr 1200 Bank                 cash paid
    Cr 2150 CIS deductions owed  deduction            -> paid to HMRC by the 22nd with PAYE (post_hmrc_payment)
Subcontractor (receives a net payment): the sales invoice is posted as normal; the receipt settles it and the deduction
is a tax credit:
    Dr 1200 Bank                 cash received
    Dr 1175 CIS deductions suffered  deduction
    Cr 1100 Trade debtors        settled amount
A limited-company subcontractor reclaims the deduction against its own PAYE/NIC through the EPS
(RecoverableAmountsYTD/CISDeductionsSuffered) - offset_against_paye posts Dr 2210 / Cr 1175. A sole trader or partner
claims it on the Self Assessment return instead (no automatic offset is posted).
Sources: GOV.UK 'What you must do as a CIS contractor' (make deductions; pay HMRC by the 22nd), 'What you must do as a CIS
subcontractor' (limited companies claim through the EPS), HMRC RTI EPS schema (CISDeductionsSuffered).
"""
import json

from . import db as _db
from .hmrc import cis
from .ledger import LedgerError, SYS

CIS_OWED = ("2150", "CIS deductions owed to HMRC", "current_liability", "BS F1 E.8 Other creditors including taxation and social security")
CIS_SUFFERED = ("1175", "CIS deductions suffered (reclaimable)", "current_asset", "BS F1 C.II.4 Other debtors")

SCHEMA = """CREATE TABLE IF NOT EXISTS cis_payments(
  id INTEGER PRIMARY KEY, side TEXT NOT NULL CHECK(side IN ('contractor','subcontractor')), invoice_id INTEGER NOT NULL,
  journal_id INTEGER NOT NULL, date TEXT NOT NULL, tax_month_end TEXT NOT NULL, contact TEXT, utr TEXT, rate INTEGER NOT NULL,
  gross INTEGER NOT NULL, materials INTEGER NOT NULL, deduction INTEGER NOT NULL, cash INTEGER NOT NULL, verification_number TEXT,
  created_at TEXT NOT NULL, created_by TEXT NOT NULL)"""


def _ensure(led, who):
    led.conn.execute(SCHEMA)
    for code, name, typ, line in (CIS_OWED, CIS_SUFFERED):
        a = led.account(code)
        if not a:
            led.add_account(code, name, typ, line, who)
        elif "CIS" not in (a["name"] or "").upper():
            raise LedgerError("Account %s is '%s' in this chart; Folionyx needs %s for '%s'. Renumber that account first." % (code, a["name"], code, name))


def post_payment(led, invoice_id, date, bank_account, gross, materials, rate, who, source_document, verification_number=None, utr=None):
    """gross / materials in pence, excluding VAT (the CIS gross of this payment). The invoice is settled by gross plus the VAT on
    that part of the invoice (pro rata; reverse-charge invoices carry none); cash = settled - CIS deduction."""
    _ensure(led, who)
    inv = led.invoice(invoice_id)
    if not inv:
        raise LedgerError("No such invoice")
    if inv["is_credit"]:
        raise LedgerError("CIS deductions apply to payments, not credit notes")
    gross, materials, rate = int(gross), int(materials), int(rate)
    if gross <= 0 or materials < 0 or materials > gross:
        raise LedgerError("Gross must be positive and materials between 0 and gross")
    if rate == 30 and inv["kind"] == "purchase" and not verification_number:
        raise LedgerError("A 30% (unmatched) deduction needs the verification number HMRC gave")
    ded = cis.deduction(gross, materials, rate)
    # VAT on this payment, pro rata from the invoice (reverse-charge invoices carry no VAT to pay)
    inv_net, inv_vat = inv["net"] or gross, inv["vat"] or 0
    vat = int(round(inv_vat * gross / inv_net)) if inv_vat and inv_net else 0
    settled = gross + vat
    if settled > inv["outstanding"]:
        raise LedgerError("Payment of %s (gross %s + VAT %s) is more than the %s outstanding" % (settled, gross, vat, inv["outstanding"]))
    cash = settled - ded
    tm_end = cis.tax_month(date)[1]
    contact = inv["contact"]
    if inv["kind"] == "purchase":
        side = "contractor"
        lines = [{"account": SYS["creditors"][0], "amount": settled, "description": "CIS payment %s %s" % (contact, inv["number"]),
                  "contact_id": inv["contact_id"], "invoice_id": invoice_id},
                 {"account": bank_account, "amount": -cash, "description": "Net payment after CIS %d%%" % rate},
                 {"account": CIS_OWED[0], "amount": -ded, "description": "CIS deducted at %d%% on labour %s (tax month to %s)" % (rate, gross - materials, tm_end)}]
    else:
        side = "subcontractor"
        lines = [{"account": bank_account, "amount": cash, "description": "Net receipt after CIS %d%%" % rate},
                 {"account": CIS_SUFFERED[0], "amount": ded, "description": "CIS suffered at %d%% (tax month to %s)" % (rate, tm_end)},
                 {"account": SYS["debtors"][0], "amount": -settled, "description": "CIS receipt %s %s" % (contact, inv["number"]),
                  "contact_id": inv["contact_id"], "invoice_id": invoice_id}]
    lines = [l for l in lines if l["amount"]]
    b = led.account(bank_account)
    if not b or not b["is_bank"]:
        raise LedgerError("Choose a bank account")
    c = led.conn
    c.execute("BEGIN IMMEDIATE")
    try:
        jid = led.post_journal(date, "CIS %s - %s %s" % ("payment" if side == "contractor" else "receipt", contact, inv["number"]), lines,
                               source_document, who, kind="payment" if side == "contractor" else "receipt", reference=inv["number"], _in_tx=True)
        c.execute("INSERT INTO allocations(invoice_id, journal_id, amount, date, created_at, created_by) VALUES (?,?,?,?,?,?)",
                  (invoice_id, jid, settled, date, _db.now(), who))
        c.execute("INSERT INTO cis_payments(side,invoice_id,journal_id,date,tax_month_end,contact,utr,rate,gross,materials,deduction,cash,"
                  "verification_number,created_at,created_by) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (side, invoice_id, jid, date, tm_end, contact, utr, rate, gross, materials, ded, cash, verification_number, _db.now(), who))
        _db.audit(c, who, "cis_" + side, "journals", jid, {"invoice": inv["number"], "rate": rate, "deduction": ded})
        c.execute("COMMIT")
    except Exception:
        c.execute("ROLLBACK")
        raise
    return {"journal_id": jid, "side": side, "gross": gross, "materials": materials, "deduction": ded, "vat": vat, "cash": cash,
            "settled": settled, "tax_month_end": tm_end}


def month_summary(led, tax_month_end, side="contractor"):
    """Per-subcontractor totals for the CIS300 (contractor) or the deductions suffered (subcontractor) in a tax month."""
    led.conn.execute(SCHEMA)
    rows = _db.rows(led.conn.execute("SELECT contact, utr, rate, verification_number, SUM(gross) gross, SUM(materials) materials, "
                                     "SUM(deduction) deduction, SUM(cash) cash, COUNT(*) payments FROM cis_payments WHERE side=? AND "
                                     "tax_month_end=? GROUP BY contact, utr, rate, verification_number ORDER BY contact", (side, tax_month_end)))
    return {"tax_month_end": tax_month_end, "side": side, "rows": rows, "deductions": sum(r["deduction"] for r in rows),
            "deadlines": cis.deadlines(tax_month_end)}


def suffered_ytd(led, tax_year_start, upto_month_end):
    led.conn.execute(SCHEMA)
    r = led.conn.execute("SELECT COALESCE(SUM(deduction),0) FROM cis_payments WHERE side='subcontractor' AND date>=? AND tax_month_end<=?",
                         (tax_year_start, upto_month_end)).fetchone()
    return int(r[0])


def post_hmrc_payment(led, date, amount, bank_account, who, source_document):
    """Contractor pays the month's CIS deductions to HMRC (with PAYE): Dr 2150, Cr bank."""
    _ensure(led, who)
    amount = int(amount)
    if amount <= 0 or amount > led.balance(CIS_OWED[0]) * -1:
        raise LedgerError("Amount must be positive and not more than the CIS deductions owed")
    return led.post_journal(date, "CIS deductions paid to HMRC", [
        {"account": CIS_OWED[0], "amount": amount, "description": "CIS deductions paid to HMRC"},
        {"account": bank_account, "amount": -amount, "description": "HMRC PAYE/CIS payment"}], source_document, who, kind="payment")


def offset_against_paye(led, date, amount, who, source_document):
    """Limited-company subcontractor: CIS suffered claimed on the EPS reduces the PAYE/NIC due: Dr 2210, Cr 1175."""
    _ensure(led, who)
    amount = int(amount)
    if amount <= 0 or amount > led.balance(CIS_SUFFERED[0]):
        raise LedgerError("Amount must be positive and not more than the CIS deductions suffered still unclaimed")
    return led.post_journal(date, "CIS deductions suffered set against PAYE (EPS)", [
        {"account": SYS["paye"][0], "amount": amount, "description": "CIS suffered claimed on EPS"},
        {"account": CIS_SUFFERED[0], "amount": -amount, "description": "CIS suffered reclaimed"}], source_document, who, kind="manual")
