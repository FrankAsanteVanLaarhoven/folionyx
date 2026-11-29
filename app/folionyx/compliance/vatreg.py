"""VAT / sales-tax registration monitor.

UK (source uk_vat_register, GOV.UK 'Register for VAT', accessed 2026-11-29):
  * historic test - taxable turnover in the last 12 months goes over the threshold: register within 30 days of the
    end of the month it went over; effective from the first day of the second month after that month;
  * forward test - expected to go over in the next 30 days alone: register by the end of that 30-day period,
    effective from the date you realised.
Canada (ca_gst_register): small supplier - more than $30,000 in a single calendar quarter or over four consecutive quarters.
US states: economic nexus thresholds from the pack (sales_tax_nexus).
Turnover comes from the ledger only; nothing is estimated.
"""
import datetime

from .. import jurisdictions as J
from ..jurisdictions import dates as D

TAXABLE_CODES = ("S", "R", "Z", "NIEU_S")


def tax(code, tid):
    for t in J.get(code)["taxes"]:
        if t["id"] == tid:
            return t
    raise KeyError(tid)


def monthly_turnover(led, start, end):
    """Taxable sales by month in pence. Uses VAT-tagged sales lines (standard, reduced, zero); if the books carry no
    VAT tags, falls back to credits on income accounts and says so."""
    q = ("SELECT substr(j.date,1,7) ym, -SUM(l.amount) amt FROM journal_lines l JOIN journals j ON j.id=l.journal_id"
         " WHERE l.vat_role='net' AND l.vat_side='S' AND l.vat_code IN (%s) AND j.date>=? AND j.date<=? GROUP BY ym" % ",".join("?" * len(TAXABLE_CODES)))
    rows = {r["ym"]: r["amt"] for r in led.conn.execute(q, TAXABLE_CODES + (start, end))}
    basis = "VAT-tagged taxable sales (standard, reduced and zero-rated; exempt and outside-scope excluded)"
    if not rows:
        rows = {r["ym"]: r["amt"] for r in led.conn.execute(
            "SELECT substr(j.date,1,7) ym, -SUM(l.amount) amt FROM journal_lines l JOIN journals j ON j.id=l.journal_id JOIN accounts a ON a.code=l.account_code"
            " WHERE a.type='income' AND j.date>=? AND j.date<=? GROUP BY ym", (start, end))}
        basis = "All income accounts (no VAT tags found) - remove exempt and outside-scope income before relying on this"
    return rows, basis


def _months(end_month, n):
    y, m = end_month
    out = []
    for _ in range(n):
        out.append("%04d-%02d" % (y, m))
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return list(reversed(out))


def uk_test(led, as_of, threshold_gbp=None, expected_next_30_days_gbp=None, registered=False):
    vat = tax("GB", "vat")
    th = vat["registration_threshold"]
    threshold = threshold_gbp if threshold_gbp is not None else th["value"]
    dereg = vat.get("deregistration_threshold", {}).get("value")
    as_of = datetime.date.fromisoformat(as_of) if isinstance(as_of, str) else as_of
    first = D.add_months(datetime.date(as_of.year, as_of.month, 1), -35)
    monthly, basis = monthly_turnover(led, first.isoformat(), as_of.isoformat())
    months = _months((as_of.year, as_of.month), 24)
    rolling, breach = [], None
    for i in range(11, len(months)):
        window = months[i - 11:i + 1]
        total = sum(monthly.get(m, 0) for m in window)
        rolling.append({"month_end": months[i], "rolling_12_pence": total})
        if breach is None and total > threshold * 100:
            breach = months[i]
    out = {"country": "GB", "as_of": as_of.isoformat(), "threshold_gbp": threshold, "threshold_source": th["source"], "basis": basis,
           "deregistration_threshold_gbp": dereg, "rolling": rolling[-12:], "registered": registered, "current_rolling_12_pence": rolling[-1]["rolling_12_pence"]}
    if registered:
        out["result"] = "already registered"
        if dereg is not None and out["current_rolling_12_pence"] < dereg * 100:
            out["note"] = "Taxable turnover is below the deregistration threshold - you may be able to deregister (a choice, not an obligation)."
        return out
    if breach:
        y, m = int(breach[:4]), int(breach[5:])
        month_end = datetime.date(y, m, D.last_day(y, m))
        out.update(result="must register", went_over_in=breach,
                   register_by=(month_end + datetime.timedelta(days=30)).isoformat(),
                   effective_date=D.add_months(datetime.date(y, m, 1), 2).isoformat(),
                   rule="Historic test: over the threshold in the 12 months to the end of %s" % breach)
    elif expected_next_30_days_gbp is not None and expected_next_30_days_gbp > threshold:
        out.update(result="must register", effective_date=as_of.isoformat(), register_by=(as_of + datetime.timedelta(days=30)).isoformat(),
                   rule="Forward test: expected taxable turnover in the next 30 days alone is over the threshold")
    else:
        head = threshold * 100 - out["current_rolling_12_pence"]
        out.update(result="not yet required", headroom_pence=max(head, 0),
                   warning=(out["current_rolling_12_pence"] >= threshold * 100 * 0.8))
    out["next_step"] = "Registration (VAT1) is a submission: it needs an approval in Folionyx and is made by a person on GOV.UK." if out.get("result") == "must register" else None
    return out


def ca_test(quarters_cad):
    """quarters_cad: list of the last four calendar-quarter taxable supplies (oldest first), in dollars, from the books."""
    th = tax("CA", "gst_hst")["registration_threshold"]
    q = [float(x) for x in quarters_cad][-4:]
    over_q = [i for i, v in enumerate(q) if v > th["value"]]
    return {"country": "CA", "threshold_cad": th["value"], "source": th["source"], "last_four_quarters": q, "total": sum(q),
            "result": "must register" if over_q or sum(q) > th["value"] else "small supplier",
            "rule": "More than the threshold in a single calendar quarter or over the last four consecutive quarters",
            "note": "Effective-date rules differ for the single-quarter and four-quarter tests - confirm on canada.ca before applying."}


def us_nexus(sales_by_state):
    """sales_by_state: {"US-CA": {"sales": 600000, "transactions": 50}, ...} for the measurement period."""
    out = []
    for code, s in sales_by_state.items():
        try:
            p = J.resolve("US", code)
        except Exception:
            out.append({"state": code, "result": "PENDING", "note": "No pack for this state yet"}); continue
        n = p.get("sales_tax_nexus")
        th = (n or {}).get("threshold") or {}
        if th.get("status") == "PENDING" or th.get("value") is None:
            out.append({"state": code, "result": "PENDING", "note": "No verified economic-nexus threshold in the pack"}); continue
        tx = th.get("transactions")
        both = "both tests" in (th.get("basis") or "")
        over_sales = s.get("sales", 0) > th["value"]
        over_tx = tx is not None and s.get("transactions", 0) > tx
        hit = (over_sales and over_tx) if both else (over_sales or over_tx)
        out.append({"state": code, "sales": s.get("sales"), "transactions": s.get("transactions"), "threshold": th["value"],
                    "transactions_threshold": tx, "test": "and" if both else "or", "result": "nexus - register" if hit else "below threshold",
                    "source": th.get("source"), "measurement": th.get("basis")})
    return out
