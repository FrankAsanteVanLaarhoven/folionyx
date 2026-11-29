"""Reports from the ledger: trial balance, P&L, balance sheet (FRS 102 Format 1 / FRS 105 formats via the chart's
statement_line mapping), general ledger, aged debtors/creditors and the VAT 9-box return."""
import datetime
import re

from .ledger import SYS, VAT_CODES
from .money import round_down_pound

PL_TYPES = {"income", "expense", "taxation"}

FRS102_PL = [  # (item, label) in Companies Act Sch 1 Format 1 order
    (1, "Turnover"), (2, "Cost of sales"), (4, "Distribution costs"), (5, "Administrative expenses"), (6, "Other operating income"),
    (7, "Income from shares in group undertakings"), (8, "Income from participating interests"),
    (9, "Income from other fixed asset investments"), (10, "Other interest receivable and similar income"),
    (11, "Amounts written off investments"), (12, "Interest payable and similar expenses"), (13, "Tax on profit or loss"),
    (19, "Other taxes not shown under the above items")]
FRS105_PL = [("A", "Turnover"), ("B", "Other income"), ("C", "Cost of raw materials and consumables"), ("D", "Staff costs"),
             ("E", "Depreciation and other amounts written off assets"), ("F", "Other charges"), ("G", "Tax")]
FRS102_BS = [("A", "Called up share capital not paid"), ("B", "Fixed assets"), ("C", "Current assets"),
             ("D", "Prepayments and accrued income"), ("E", "Creditors: amounts falling due within one year"),
             ("H", "Creditors: amounts falling due after more than one year"), ("I", "Provisions for liabilities"),
             ("J", "Accruals and deferred income"), ("K", "Capital and reserves")]
FRS105_BS = {"Called up share capital not paid": "A", "Fixed assets": "B", "Current assets": "C", "Prepayments and accrued income": "D",
             "Creditors: amounts falling due within one year": "E", "Creditors: amounts falling due after more than one year": "H",
             "Provisions for liabilities": "I", "Accruals and deferred income": "J", "Capital and reserves": "K"}
FRS102_BS_SUB = {"B.I": "Intangible assets", "B.II": "Tangible assets", "B.III": "Investments", "C.I": "Stocks", "C.II": "Debtors",
                 "C.III": "Investments", "C.IV": "Cash at bank and in hand"}


def _is_pl(a):
    sl = (a.get("statement_line") or "").strip()
    if sl.startswith(("PL", "IS")):
        return True
    if sl.startswith("BS"):
        return False
    return a["type"] in PL_TYPES


def balances(led, to_date=None, from_date=None):
    q = ("SELECT a.code, a.name, a.type, a.statement_line, COALESCE(SUM(l.amount),0) AS bal FROM accounts a"
         " LEFT JOIN journal_lines l ON l.account_code=a.code LEFT JOIN journals j ON j.id=l.journal_id")
    cond, args = [], []
    if to_date:
        cond.append("(j.date IS NULL OR j.date<=?)")
        args.append(to_date)
    if from_date:
        cond.append("(j.date IS NULL OR j.date>=?)")
        args.append(from_date)
    if cond:
        q += " WHERE " + " AND ".join(cond)
    q += " GROUP BY a.code ORDER BY a.code"
    return [dict(r) for r in led.conn.execute(q, args)]


def trial_balance(led, as_of):
    rows = [r for r in balances(led, as_of) if r["bal"]]
    dr = sum(r["bal"] for r in rows if r["bal"] > 0)
    cr = -sum(r["bal"] for r in rows if r["bal"] < 0)
    return {"as_of": as_of, "rows": [{"code": r["code"], "name": r["name"], "type": r["type"],
                                       "debit": r["bal"] if r["bal"] > 0 else 0, "credit": -r["bal"] if r["bal"] < 0 else 0} for r in rows],
            "total_debit": dr, "total_credit": cr, "balanced": dr == cr}


def _framework(led):
    coa = led.settings().get("coa", "frs102")
    return {"frs102": "FRS 102", "frs105": "FRS 105", "ifrs": "IFRS", "sole": "Sole trader / partnership"}.get(coa, coa), coa


def profit_and_loss(led, date_from, date_to):
    fw, coa = _framework(led)
    rows = [r for r in balances(led, date_to, date_from) if _is_pl(r) and r["bal"]]
    groups = {}
    for r in rows:
        sl = r["statement_line"] or ""
        key, label = None, sl or r["type"]
        m = re.match(r"PL F1 (\d+) (.+)", sl)
        m5 = re.match(r"IS ([A-G]) (.+)", sl)
        if m:
            key, label = int(m.group(1)), m.group(2)
        elif m5:
            key, label = m5.group(1), m5.group(2)
        else:
            key = label
        g = groups.setdefault(key, {"key": key, "label": label, "amount": 0, "accounts": []})
        g["amount"] += -r["bal"]  # credit-positive (income +, cost -)
        g["accounts"].append({"code": r["code"], "name": r["name"], "amount": -r["bal"]})
    lines = []

    def add(label, amount, kind="item", key=None):
        lines.append({"label": label, "amount": amount, "kind": kind, "key": key,
                      "accounts": groups.get(key, {}).get("accounts", []) if key is not None else []})

    def g(k):
        return groups.get(k, {}).get("amount", 0)
    if coa == "frs102" or any(isinstance(k, int) for k in groups):
        fmt = "FRS 102 Section 5 / Companies Act Schedule 1 Format 1"
        add("Turnover", g(1), key=1)
        add("Cost of sales", g(2), key=2)
        gp = g(1) + g(2)
        add("Gross profit or loss", gp, "subtotal")
        for k in (4, 5, 6):
            add(dict(FRS102_PL)[k], g(k), key=k)
        op = gp + g(4) + g(5) + g(6)
        add("Operating profit or loss", op, "subtotal")
        for k in (7, 8, 9, 10, 11, 12):
            if g(k):
                add(dict(FRS102_PL)[k], g(k), key=k)
        pbt = op + sum(g(k) for k in (7, 8, 9, 10, 11, 12))
        add("Profit or loss before taxation", pbt, "subtotal")
        add("Tax on profit or loss", g(13), key=13)
        if g(19):
            add("Other taxes not shown under the above items", g(19), key=19)
        known = {1, 2, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 19}
        other = sum(v["amount"] for k, v in groups.items() if k not in known)
        if other:
            add("Unmapped profit and loss items (check chart mapping)", other, "warning")
        profit = pbt + g(13) + g(19) + other
        turnover, cost_sales = g(1), g(2)
    elif coa == "frs105" or any(k in ("A", "B", "C", "D", "E", "F", "G") for k in groups):
        fmt = "FRS 105 / Companies Act Schedule 1 micro-entity profit and loss format"
        for k, lab in FRS105_PL:
            add(lab, g(k), key=k)
        known = {k for k, _ in FRS105_PL}
        other = sum(v["amount"] for k, v in groups.items() if k not in known)
        if other:
            add("Unmapped profit and loss items (check chart mapping)", other, "warning")
        pbt = sum(g(k) for k in "ABCDEF") + other
        profit = pbt + g("G")
        turnover, cost_sales = g("A"), g("C")
    else:
        fmt = "Grouped by statement line (%s chart)" % fw
        for k, v in sorted(groups.items(), key=lambda kv: str(kv[0])):
            add(v["label"], v["amount"], key=k)
        tax = sum(v["amount"] for v in groups.values() if "tax" in str(v["label"]).lower())
        profit = sum(v["amount"] for v in groups.values())
        pbt = profit - tax
        turnover = sum(v["amount"] for v in groups.values() if v["amount"] > 0)
        cost_sales = 0
    add("Profit or loss for the financial period", profit, "total")
    return {"from": date_from, "to": date_to, "framework": fw, "format": fmt, "lines": lines, "profit": profit,
            "profit_before_tax": pbt, "turnover": turnover, "cost_of_sales": cost_sales, "groups": groups}


def _bs_key(sl, coa=None):
    """'BS F1 C.II.1 Trade debtors' -> ('C', 'C.II', 'Trade debtors'); 'BS F1 Creditors: amounts falling due within one year' -> ('E', None, ...)."""
    sl = (sl or "").strip()
    m = re.match(r"BS F1 ([A-K])(?=[.\s]|$)(?:\.([IVX]+))?(?:\.(\d+))?\s*(.*)", sl)
    if m:
        letter = m.group(1)
        return letter, (letter + "." + m.group(2)) if m.group(2) else None, m.group(4)
    if sl.startswith("BS F1 "):
        rest = sl[6:].strip()
        for lab, letter in FRS105_BS.items():
            if rest.startswith(lab):
                return letter, None, lab
    return None, None, sl


def balance_sheet(led, as_of, prior_as_of=None):
    fw, coa = _framework(led)
    bals = balances(led, as_of)
    groups, subs, warnings = {}, {}, []
    pl_total = 0
    for r in bals:
        if not r["bal"]:
            continue
        if _is_pl(r):
            pl_total += r["bal"]
            continue
        letter, sub, label = _bs_key(r["statement_line"], coa)
        if not letter:
            if r["type"] == "suspense":
                warnings.append("Suspense account %s %s has a balance of %s; clear it before reporting." % (r["code"], r["name"], r["bal"] / 100.0))
                letter = "E" if r["bal"] < 0 else "C"
            elif r["type"] in ("fixed_asset", "accumulated_depreciation"):
                letter = "B"
            elif r["type"] == "current_asset":
                letter = "C"
            elif r["type"] == "current_liability":
                letter = "E"
            elif r["type"] == "non_current_liability":
                letter = "H"
            elif r["type"] == "provision":
                letter = "I"
            elif r["type"] == "equity":
                letter = "K"
            else:
                letter = "C" if r["bal"] > 0 else "E"
        groups.setdefault(letter, []).append({"code": r["code"], "name": r["name"], "bal": r["bal"], "sub": sub, "label": label})
        if sub:
            subs[sub] = subs.get(sub, 0) + r["bal"]

    def tot(letter):
        return sum(x["bal"] for x in groups.get(letter, []))
    A, B, C, D = tot("A"), tot("B"), tot("C"), tot("D")
    E, H, I, J = -tot("E"), -tot("H"), -tot("I"), -tot("J")
    K_booked = -tot("K")
    retained_extra = -pl_total  # profit not yet closed to reserves
    K = K_booked + retained_extra
    ncl = C + D - E                      # item F: net current assets (liabilities)
    talcl = A + B + ncl                  # item G: total assets less current liabilities
    net_assets = talcl - H - I - J
    share_capital = -sum(x["bal"] for x in groups.get("K", []) if x["code"] == "3000")
    retained = -sum(x["bal"] for x in groups.get("K", []) if x["code"] == SYS["retained"][0] or x["sub"] == "K.V") + retained_extra
    other_reserves = K - share_capital - retained
    out = {
        "as_of": as_of, "framework": fw, "format": "FRS 105 micro-entity balance sheet format" if coa == "frs105" else "Companies Act Schedule 1 Format 1 balance sheet",
        "called_up_share_capital_not_paid": A, "fixed_assets": B, "current_assets": C,
        "prepayments_accrued_income": D, "creditors_within_one_year": E, "net_current_assets": ncl,
        "total_assets_less_current_liabilities": talcl, "creditors_after_one_year": H, "provisions": I,
        "accruals_deferred_income": J, "net_assets": net_assets, "capital_and_reserves": K,
        "share_capital": share_capital, "retained_earnings": retained, "other_reserves": other_reserves,
        "profit_unclosed": retained_extra, "subtotals": {k: v for k, v in subs.items()},
        "subtotal_labels": FRS102_BS_SUB, "groups": groups, "warnings": warnings,
        "balanced": net_assets == K,
    }
    if not out["balanced"]:
        out["warnings"].append("Balance sheet does not balance: net assets %s vs capital and reserves %s" % (net_assets, K))
    return out


def general_ledger(led, code, date_from, date_to):
    a = led.account(code)
    if not a:
        return None
    opening = led.conn.execute("SELECT COALESCE(SUM(l.amount),0) FROM journal_lines l JOIN journals j ON j.id=l.journal_id"
                               " WHERE l.account_code=? AND j.date<?", (code, date_from)).fetchone()[0]
    rows = [dict(r) for r in led.conn.execute(
        "SELECT j.id AS journal_id, j.number, j.date, j.memo, j.kind, j.source_document, j.created_by, l.amount, l.description, l.vat_code"
        " FROM journal_lines l JOIN journals j ON j.id=l.journal_id WHERE l.account_code=? AND j.date>=? AND j.date<=? ORDER BY j.date, j.id, l.line_no",
        (code, date_from, date_to))]
    run = opening
    for r in rows:
        run += r["amount"]
        r["balance"] = run
    return {"account": a, "from": date_from, "to": date_to, "opening": opening, "rows": rows, "closing": run}


def aged(led, kind, as_of):
    """kind: 'debtors' (sales ledger) or 'creditors' (purchase ledger). Buckets by days past due date."""
    inv_kind = "sales" if kind == "debtors" else "purchase"
    rows = led.conn.execute(
        "SELECT i.*, c.name AS contact, COALESCE((SELECT SUM(a.amount) FROM allocations a WHERE a.invoice_id=i.id AND a.date<=?),0) AS paid"
        " FROM invoices i JOIN contacts c ON c.id=i.contact_id WHERE i.kind=? AND i.date<=? ORDER BY c.name, i.date",
        (as_of, inv_kind, as_of)).fetchall()
    buckets = ["current", "1-30", "31-60", "61-90", "90+"]
    by_contact, totals = {}, dict.fromkeys(buckets + ["total"], 0)
    asd = datetime.date.fromisoformat(as_of)
    detail = []
    for r in rows:
        out = r["gross"] - r["paid"]
        if not out:
            continue
        if r["is_credit"]:
            out = -out
        days = (asd - datetime.date.fromisoformat(r["due_date"])).days
        b = "current" if days <= 0 else "1-30" if days <= 30 else "31-60" if days <= 60 else "61-90" if days <= 90 else "90+"
        c = by_contact.setdefault(r["contact"], dict.fromkeys(buckets + ["total"], 0))
        c[b] += out
        c["total"] += out
        totals[b] += out
        totals["total"] += out
        detail.append({"contact": r["contact"], "number": r["number"], "date": r["date"], "due_date": r["due_date"],
                       "credit_note": bool(r["is_credit"]), "outstanding": out, "days_overdue": max(days, 0), "bucket": b})
    ctrl = led.balance(SYS["debtors"][0] if kind == "debtors" else SYS["creditors"][0], as_of)
    ctrl = ctrl if kind == "debtors" else -ctrl
    return {"kind": kind, "as_of": as_of, "buckets": buckets, "contacts": [dict(contact=k, **v) for k, v in sorted(by_contact.items())],
            "totals": totals, "detail": detail, "control_balance": ctrl, "reconciles": ctrl == totals["total"]}


def vat_return(led, date_from, date_to):
    """HMRC 9-box VAT return from VAT-tagged ledger lines dated in the period (invoice/tax-point basis).

    Box 1 VAT due on sales and other outputs (incl. reverse charge / PVA self-accounted output tax)
    Box 2 VAT due on acquisitions of goods from the EU (Northern Ireland only)
    Box 3 = 1 + 2; Box 4 VAT reclaimed on purchases; Box 5 = |3 - 4|
    Box 6 total sales ex VAT (whole pounds, incl. zero-rated/exempt, excl. outside-scope)
    Box 7 total purchases ex VAT (whole pounds, excl. outside-scope e.g. wages)
    Box 8 NI goods supplied to the EU; Box 9 NI acquisitions of goods from the EU.
    """
    rows = led.conn.execute(
        "SELECT l.vat_code, l.vat_role, l.vat_side, SUM(l.amount) AS amt FROM journal_lines l JOIN journals j ON j.id=l.journal_id"
        " WHERE l.vat_code IS NOT NULL AND j.date>=? AND j.date<=? GROUP BY l.vat_code, l.vat_role, l.vat_side",
        (date_from, date_to)).fetchall()
    b = dict.fromkeys(range(1, 10), 0)
    analysis = []
    for r in rows:
        code, role, side, amt = r["vat_code"], r["vat_role"], r["vat_side"], r["amt"]
        analysis.append({"vat_code": code, "label": VAT_CODES.get(code, {}).get("label", code), "role": role, "side": side, "amount": amt})
        if role == "tax" and side == "S":
            b[1] += -amt
        elif role == "tax_rc":
            b[1] += -amt
        elif role == "tax_acq":
            b[2] += -amt
        elif role == "tax" and side == "P":
            b[4] += amt
        elif role == "net" and side == "S" and code != "O":
            b[6] += -amt
            if code == "NIEU_S":
                b[8] += -amt
        elif role == "net" and side == "P" and code != "O":
            b[7] += amt
            if code == "NIEU_P":
                b[9] += amt
    b[3] = b[1] + b[2]
    b[5] = abs(b[3] - b[4])
    boxes = {"vatDueSales": b[1], "vatDueAcquisitions": b[2], "totalVatDue": b[3], "vatReclaimedCurrPeriod": b[4],
             "netVatDue": b[5], "totalValueSalesExVAT": round_down_pound(b[6]), "totalValuePurchasesExVAT": round_down_pound(b[7]),
             "totalValueGoodsSuppliedExVAT": round_down_pound(b[8]), "totalAcquisitionsExVAT": round_down_pound(b[9])}
    return {"from": date_from, "to": date_to, "boxes_pence": b, "boxes": boxes,
            "position": "payable" if b[3] - b[4] > 0 else "repayable" if b[3] - b[4] < 0 else "nil",
            "basis": "Invoice (tax point) basis from VAT-tagged ledger lines. Cash accounting and flat-rate schemes are not yet calculated automatically.",
            "analysis": analysis}


def hmrc_vat_body(vr, period_key):
    """Body for POST /organisations/vat/{vrn}/returns (VAT (MTD) API 1.0). Money as numbers; boxes 1-5 to 2dp, 6-9 whole pounds."""
    bx = vr["boxes"]

    def p2(x):
        return round(x / 100.0, 2)
    return {"periodKey": period_key, "vatDueSales": p2(bx["vatDueSales"]), "vatDueAcquisitions": p2(bx["vatDueAcquisitions"]),
            "totalVatDue": p2(bx["totalVatDue"]), "vatReclaimedCurrPeriod": p2(bx["vatReclaimedCurrPeriod"]),
            "netVatDue": p2(bx["netVatDue"]), "totalValueSalesExVAT": bx["totalValueSalesExVAT"],
            "totalValuePurchasesExVAT": bx["totalValuePurchasesExVAT"], "totalValueGoodsSuppliedExVAT": bx["totalValueGoodsSuppliedExVAT"],
            "totalAcquisitionsExVAT": bx["totalAcquisitionsExVAT"], "finalised": True}


def post_vat_return_transfer(led, date_from, date_to, post_date, who, source_document):
    """Clear the period's output and input VAT into the VAT control account (the liability to / from HMRC)."""
    out = led.conn.execute("SELECT COALESCE(SUM(l.amount),0) FROM journal_lines l JOIN journals j ON j.id=l.journal_id WHERE l.account_code=? AND j.date>=? AND j.date<=? AND j.kind<>'vat_transfer'",
                           (SYS["vat_out"][0], date_from, date_to)).fetchone()[0]
    inp = led.conn.execute("SELECT COALESCE(SUM(l.amount),0) FROM journal_lines l JOIN journals j ON j.id=l.journal_id WHERE l.account_code=? AND j.date>=? AND j.date<=? AND j.kind<>'vat_transfer'",
                           (SYS["vat_in"][0], date_from, date_to)).fetchone()[0]
    lines = [{"account": SYS["vat_out"][0], "amount": -out, "description": "Clear output VAT %s to %s" % (date_from, date_to)},
             {"account": SYS["vat_in"][0], "amount": -inp, "description": "Clear input VAT %s to %s" % (date_from, date_to)},
             {"account": SYS["vat_control"][0], "amount": out + inp, "description": "VAT return %s to %s" % (date_from, date_to)}]
    return led.post_journal(post_date, "VAT return transfer %s to %s" % (date_from, date_to), lines, source_document, who, kind="vat_transfer")
