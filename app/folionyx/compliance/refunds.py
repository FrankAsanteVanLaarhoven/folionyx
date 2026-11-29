"""Refunds tracker: VAT repayments, CIS deductions suffered, CT repayments and other overpayments.

Suggestions come only from the ledger (a repayable VAT return position, CIS deductions suffered). Claims are
submissions, so moving a refund to 'claimed' needs an approved 'Refund claim' (or the filing approval that carries
it, e.g. the VAT return). Nothing is claimed automatically.
"""
import datetime

from .. import db as _db
from . import store

KINDS = ("VAT repayment", "CIS deductions suffered", "Corporation Tax repayment", "PAYE overpayment", "R&D payable credit", "Other")
FLOW = {"identified": ("claimed", "withdrawn"), "claimed": ("received", "rejected"), "rejected": ("claimed", "withdrawn"), "received": (), "withdrawn": ()}


def suggest(led, today=None):
    """Ledger-derived refund candidates. VAT: each of the last 4 calendar quarters with a repayable position."""
    from .. import reports, cis_ledger
    today = datetime.date.fromisoformat(today) if isinstance(today, str) else (today or datetime.date.today())
    out = []
    y, q = today.year, (today.month - 1) // 3
    for _ in range(4):
        q -= 1
        if q < 0:
            y, q = y - 1, 3
        start = datetime.date(y, q * 3 + 1, 1)
        end = (datetime.date(y + (q == 3), (q * 3 + 3) % 12 + 1, 1) - datetime.timedelta(days=1))
        vr = reports.vat_return(led, start.isoformat(), end.isoformat())
        if vr["position"] == "repayable":
            out.append({"kind": "VAT repayment", "period": "%s to %s" % (start, end), "amount": vr["boxes_pence"][4] - vr["boxes_pence"][3],
                        "basis": "VAT return position from the ledger (box 4 exceeds box 3)", "source": "ledger:vat_return"})
    ty = today.year if (today.month, today.day) >= (4, 6) else today.year - 1
    try:
        suffered = cis_ledger.suffered_ytd(led, "%d-04-06" % ty, today.isoformat())
    except Exception:
        suffered = 0
    if suffered:
        out.append({"kind": "CIS deductions suffered", "period": "tax year %d-%02d to date" % (ty, (ty + 1) % 100), "amount": suffered,
                    "basis": "CIS deductions suffered recorded in the ledger - offset via EPS or reclaim", "source": "ledger:cis_payments"})
    return out


def add(conn, kind, amount, basis, who, period=None, source=None, currency="GBP", notes=None):
    store.ensure(conn)
    if kind not in KINDS:
        raise ValueError("Unknown refund type")
    if not (who or "").strip() or not (basis or "").strip():
        raise ValueError("Record who and the basis for the refund")
    if amount is not None and int(amount) < 0:
        raise ValueError("Amount must be positive (pence)")
    cur = conn.execute("INSERT INTO refunds(kind,period,amount,currency,basis,source,notes,created_at,created_by) VALUES (?,?,?,?,?,?,?,?,?)",
                       (kind, period, None if amount is None else int(amount), currency, basis, source, notes, _db.now(), who))
    _db.audit(conn, who, "refund_identified", "refunds", str(cur.lastrowid), {"kind": kind, "amount": amount})
    return get(conn, cur.lastrowid)


def get(conn, rid):
    r = conn.execute("SELECT * FROM refunds WHERE id=?", (rid,)).fetchone()
    if not r:
        raise ValueError("No such refund")
    return dict(r)


def list_all(conn):
    store.ensure(conn)
    rows = _db.rows(conn.execute("SELECT * FROM refunds ORDER BY id DESC"))
    open_amt = sum(r["amount"] or 0 for r in rows if r["status"] in ("identified", "claimed"))
    return {"refunds": rows, "open_pence": open_amt, "received_pence": sum(r["received_amount"] or 0 for r in rows if r["status"] == "received")}


def move(conn, rid, status, who, on=None, approval_ref=None, reference=None, received_amount=None):
    r = get(conn, rid)
    if status not in FLOW[r["status"]]:
        raise ValueError("Cannot move a refund from %s to %s" % (r["status"], status))
    if not (who or "").strip():
        raise ValueError("Record who is doing this")
    on = on or datetime.date.today().isoformat()
    if status == "claimed":
        a = conn.execute("SELECT decision, executed_at FROM approvals WHERE approval_ref=?", (approval_ref,)).fetchone() if approval_ref else None
        if not a or a["decision"] != "approved":
            raise ValueError("A claim needs an approved approval reference (Refund claim, or the filing that carries the claim)")
        conn.execute("UPDATE refunds SET status=?, claimed_on=?, approval_ref=?, reference=COALESCE(?,reference) WHERE id=?", (status, on, approval_ref, reference, rid))
    elif status == "received":
        if received_amount is None:
            raise ValueError("Enter the amount received (pence) from the bank statement or remittance")
        conn.execute("UPDATE refunds SET status=?, received_on=?, received_amount=?, reference=COALESCE(?,reference) WHERE id=?", (status, on, int(received_amount), reference, rid))
    else:
        conn.execute("UPDATE refunds SET status=? WHERE id=?", (status, rid))
    _db.audit(conn, who, "refund_" + status, "refunds", str(rid), {"approval_ref": approval_ref, "received_amount": received_amount})
    return get(conn, rid)
