"""Corporation Tax computation (UK, financial years 2023 onwards: 19% small profits rate up to the lower limit,
25% main rate above the upper limit, marginal relief fraction 3/200 in between). Limits are divided by
(1 + number of associated companies) and pro-rated for short accounting periods.

Produces a computation note (HTML) for the accounts pack / CT600 working papers. It is a DRAFT computation:
capital allowances are an input (no plant & machinery pool engine yet). The tagged iXBRL computation and CT600 XML
are built from these figures by hmrc/ct600.py (whole-pound profits per financial year, as the CT600 boxes require).
Source: https://www.gov.uk/government/publications/rates-and-allowances-corporation-tax and CTM03950.
"""
import datetime
import html

from . import reports

RATES = {  # financial year (starting 1 April) -> parameters
    2023: {"small": 0.19, "main": 0.25, "lower": 50000, "upper": 250000, "fraction": (3, 200)},
    2024: {"small": 0.19, "main": 0.25, "lower": 50000, "upper": 250000, "fraction": (3, 200)},
    2025: {"small": 0.19, "main": 0.25, "lower": 50000, "upper": 250000, "fraction": (3, 200)},
    2026: {"small": 0.19, "main": 0.25, "lower": 50000, "upper": 250000, "fraction": (3, 200)},
    # FY2027 and FY2028: Budget 2026 OOTLAR Annex A (GOV.UK, 28 Oct 2026) - main 25%, small profits 19%, limits
    # GBP 50,000 / 250,000, standard fraction 3/200 (FY2028 rates are set in Finance Bill 2026-27).
    2027: {"small": 0.19, "main": 0.25, "lower": 50000, "upper": 250000, "fraction": (3, 200)},
    2028: {"small": 0.19, "main": 0.25, "lower": 50000, "upper": 250000, "fraction": (3, 200)},
}
# Accounts whose P&L charge is disallowed for CT (codes from Folionyx charts; edit per client)
DISALLOWABLE_PREFIXES = {
    "6960": "Business entertainment (CTA 2009 s1298)",
    "7000": "Depreciation", "7010": "Depreciation", "7020": "Depreciation", "7030": "Depreciation", "7040": "Depreciation",
    "7050": "Amortisation", "7060": "Depreciation",
    "7100": "Loss on disposal of fixed assets",
    "8000": "Corporation tax charge",
}


def fy_of(d):
    return d.year if d.month >= 4 else d.year - 1


def _split_days(start, end):
    """Days of the accounting period falling in each financial year."""
    out, d = {}, start
    while d <= end:
        fy = fy_of(d)
        fy_end = datetime.date(fy + 1, 3, 31)
        seg_end = min(end, fy_end)
        out[fy] = out.get(fy, 0) + (seg_end - d).days + 1
        d = seg_end + datetime.timedelta(days=1)
    return out


def tax_for_fy(profits, augmented, days, associates, fy):
    """Limits are apportioned by days of the accounting period in the FY / 365 and divided by (1 + associates)."""
    if fy not in RATES:
        raise ValueError("No Corporation Tax rates held for financial year %d - add them to ct.RATES from GOV.UK first." % fy)
    r = RATES[fy]
    div = 1 + max(0, int(associates))
    lower = r["lower"] * days / 365.0 / div
    upper = r["upper"] * days / 365.0 / div
    if augmented <= lower:
        return profits * r["small"], 0.0, "small profits rate %d%%" % (r["small"] * 100)
    main = profits * r["main"]
    if augmented >= upper:
        return main, 0.0, "main rate %d%%" % (r["main"] * 100)
    n, d = r["fraction"]
    mr = n / d * (upper - augmented) * (profits / augmented if augmented else 1)
    return main - mr, mr, "main rate less marginal relief"


def compute(led, period_start, period_end, capital_allowances=0, associates=0, exempt_distributions=0, losses_brought_forward=0):
    """All money inputs in pounds; returns pounds (2dp)."""
    ps, pe = datetime.date.fromisoformat(period_start), datetime.date.fromisoformat(period_end)
    if (pe - ps).days > 365 + (1 if (pe.year % 4 == 0) else 0):
        raise ValueError("A CT accounting period cannot exceed 12 months - split the period first.")
    pl = reports.profit_and_loss(led, period_start, period_end)
    pbt = pl["profit_before_tax"] / 100.0
    turnover = sum(g["amount"] for k, g in pl["groups"].items() if k in (1, "A")) / 100.0
    addbacks = []
    for g in pl["groups"].values():
        for a in g["accounts"]:
            reason = DISALLOWABLE_PREFIXES.get(a["code"])
            if reason and a["amount"] < 0 and reason != "Corporation tax charge":
                addbacks.append({"code": a["code"], "name": a["name"], "reason": reason, "amount": -a["amount"] / 100.0})
    total_add = sum(x["amount"] for x in addbacks)
    adjusted = pbt + total_add - float(capital_allowances)
    losses_used = min(max(adjusted, 0), float(losses_brought_forward))
    taxable = max(0.0, adjusted - losses_used)
    augmented = taxable + float(exempt_distributions)
    total_days = (pe - ps).days + 1
    parts, tax, relief = [], 0.0, 0.0
    for fy, days in sorted(_split_days(ps, pe).items()):
        share = taxable * days / total_days
        aug_share = augmented * days / total_days
        t, mr, basis = tax_for_fy(share, aug_share, days, associates, fy)
        parts.append({"fy": fy, "days": days, "profits": round(share, 2), "tax": round(t, 2), "marginal_relief": round(mr, 2), "basis": basis})
        tax += t
        relief += mr
    return {"period_start": period_start, "period_end": period_end, "turnover": round(turnover, 2), "profit_before_tax": round(pbt, 2), "addbacks": addbacks,
            "capital_allowances": float(capital_allowances), "adjusted_trading_profit": round(adjusted, 2), "losses_used": round(losses_used, 2),
            "losses_carried_forward": round(float(losses_brought_forward) - losses_used + (-adjusted if adjusted < 0 else 0), 2),
            "taxable_total_profits": round(taxable, 2), "augmented_profits": round(augmented, 2), "associates": int(associates),
            "financial_years": parts, "marginal_relief": round(relief, 2), "corporation_tax": round(tax, 2),
            "status": "DRAFT - capital allowances entered manually; review before CT600 submission"}


def note_html(c):
    e = html.escape
    rows = ["<tr><td>Profit before tax per accounts</td><td class=\"n\">%s</td></tr>" % "{:,.2f}".format(c["profit_before_tax"])]
    for a in c["addbacks"]:
        rows.append("<tr><td>Add: %s (%s %s)</td><td class=\"n\">%s</td></tr>" % (e(a["reason"]), e(a["code"]), e(a["name"]), "{:,.2f}".format(a["amount"])))
    rows.append("<tr><td>Less: capital allowances</td><td class=\"n\">(%s)</td></tr>" % "{:,.2f}".format(c["capital_allowances"]))
    if c["losses_used"]:
        rows.append("<tr><td>Less: trading losses brought forward</td><td class=\"n\">(%s)</td></tr>" % "{:,.2f}".format(c["losses_used"]))
    rows.append("<tr class=\"total\"><td>Taxable total profits</td><td class=\"n\">%s</td></tr>" % "{:,.2f}".format(c["taxable_total_profits"]))
    for p in c["financial_years"]:
        rows.append("<tr><td>FY%d: %d days, profits %s, %s</td><td class=\"n\">%s</td></tr>" % (
            p["fy"], p["days"], "{:,.2f}".format(p["profits"]), e(p["basis"]), "{:,.2f}".format(p["tax"])))
    rows.append("<tr class=\"total\"><td>Corporation tax payable</td><td class=\"n\">%s</td></tr>" % "{:,.2f}".format(c["corporation_tax"]))
    return ("<h2>Corporation tax computation (draft)</h2><p class=\"muted\">Period %s to %s. Associated companies: %d. %s. "
            "The tagged (iXBRL) computation for HMRC is produced separately on the Filings page (CT600).</p>"
            "<table class=\"fs\">%s</table>") % (e(c["period_start"]), e(c["period_end"]), c["associates"], e(c["status"]), "".join(rows))
