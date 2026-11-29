"""Late-filing / late-payment penalty estimator. Each rule cites the official page in
folionyx/data/packs/_sources.json. Amounts are estimates of the published scale only;
interest, reasonable-excuse appeals and special cases are not modelled.
"""
import datetime
from decimal import Decimal, ROUND_HALF_UP

from ..jurisdictions import dates as D

RULES = {}


def rule(rid, source, status="CONFIRMED", currency="GBP"):
    def deco(fn):
        RULES[rid] = {"fn": fn, "source": source, "status": status, "currency": currency, "doc": (fn.__doc__ or "").strip()}
        return fn
    return deco


def _months_late(due, filed):
    """Whole calendar months elapsed after the due date (1 day late = 0 months)."""
    m = (filed.year - due.year) * 12 + filed.month - due.month
    if filed.day < due.day and not (D.is_month_end(filed) and D.is_month_end(due)):
        m -= 1
    return max(m, 0)


def _q(x):
    return Decimal(x).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@rule("uk_ch_accounts_private", "uk_ch_penalties")
def ch_private(due, filed, late_last_year=False, **_):
    """Companies House: private company or LLP - £150 (≤1 month), £375 (≤3), £750 (≤6), £1,500 (>6); doubled if also late last year."""
    return _ch(due, filed, late_last_year, (150, 375, 750, 1500))


@rule("uk_ch_accounts_public", "uk_ch_penalties")
def ch_public(due, filed, late_last_year=False, **_):
    """Companies House: public company - £750, £1,500, £3,000, £7,500; doubled if also late last year."""
    return _ch(due, filed, late_last_year, (750, 1500, 3000, 7500))


def _ch(due, filed, late_last_year, scale):
    if filed <= due:
        return {"amount": "0.00", "breakdown": ["Filed on time"]}
    one, three, six = D.add_months(due, 1, "same_or_last"), D.add_months(due, 3, "same_or_last"), D.add_months(due, 6, "same_or_last")
    band = 0 if filed <= one else 1 if filed <= three else 2 if filed <= six else 3
    amt = Decimal(scale[band]) * (2 if late_last_year else 1)
    names = ("not more than 1 month", "more than 1 but not more than 3 months", "more than 3 but not more than 6 months", "more than 6 months")
    return {"amount": str(_q(amt)), "breakdown": ["Late %s: %s" % (names[band], scale[band])] + (["Doubled: also late in the previous financial year"] if late_last_year else [])}


@rule("uk_ct600", "uk_ct_penalties")
def ct600(due, filed, unpaid_tax=None, late_three_in_a_row=False, **_):
    """Company Tax Return: £200 after 1 day, another £200 at 3 months (each £1,000 if late 3 times in a row), 10% of unpaid tax at 6 months and another 10% at 12 months."""
    if filed <= due:
        return {"amount": "0.00", "breakdown": ["Filed on time"]}
    fixed = 1000 if late_three_in_a_row else 200
    amt, br = Decimal(fixed), ["1 day late: %d" % fixed]
    m = _months_late(due, filed)
    if m >= 3:
        amt += fixed; br.append("3 months late: another %d" % fixed)
    notes = []
    for months in (6, 12):
        if m >= months:
            if unpaid_tax is None:
                notes.append("%d months late: plus 10%% of unpaid tax (enter unpaid tax to estimate)" % months)
            else:
                t = _q(Decimal(str(unpaid_tax)) * Decimal("0.10")); amt += t; br.append("%d months late: 10%% of unpaid tax = %s" % (months, t))
    return {"amount": str(_q(amt)), "breakdown": br, "notes": notes + ["At 6 months HMRC may also issue a tax determination."]}


@rule("uk_vat_late_submission", "uk_vat_late_sub")
def vat_points(due, filed, points_before=0, frequency="quarterly", **_):
    """VAT late submission: 1 point per late return; at the threshold (annual 2, quarterly 4, monthly 5) a £200 penalty for each late return."""
    th = {"annual": 2, "quarterly": 4, "monthly": 5}[frequency]
    if filed <= due:
        return {"amount": "0.00", "points": points_before, "breakdown": ["Submitted on time"]}
    pts = min(points_before + 1, th)
    amt = 200 if pts >= th else 0
    return {"amount": "%d.00" % amt, "points": pts, "threshold": th,
            "breakdown": ["Late return: points %d of %d" % (pts, th)] + (["At threshold: £200 penalty"] if amt else [])}


@rule("uk_vat_late_payment", "uk_vat_late_pay")
def vat_late_payment(due, paid, amount=None, outstanding_day15=None, outstanding_day30=None, **_):
    """VAT late payment: nothing to day 15; 3% of what was outstanding at day 15; at day 31 another 3% of what was outstanding at day 30 plus a daily 10% a year on the balance."""
    days = (paid - due).days
    if days <= 15:
        return {"amount": "0.00", "breakdown": ["Paid within 15 days"]}
    if amount is None and outstanding_day15 is None:
        return {"amount": None, "breakdown": ["Enter the VAT outstanding to estimate"]}
    o15 = Decimal(str(outstanding_day15 if outstanding_day15 is not None else amount))
    o30 = Decimal(str(outstanding_day30 if outstanding_day30 is not None else o15))
    first = o15 * Decimal("0.03"); br = ["First penalty 3%% of %s = %s" % (o15, _q(first))]
    second = Decimal(0)
    if days >= 31:
        first += o30 * Decimal("0.03"); br.append("Plus 3%% of %s outstanding at day 30" % o30)
        second = o30 * Decimal("0.10") * Decimal(days - 30) / Decimal(365)
        br.append("Second penalty: 10%% a year for %d days on %s = %s (estimate, assumes the balance stays outstanding)" % (days - 30, o30, _q(second)))
    return {"amount": str(_q(first + second)), "breakdown": br}


@rule("uk_paye_late", "uk_paye_penalties")
def paye_late(employees, first_failure_in_year=False, within_3_days=False, **_):
    """RTI late FPS: monthly penalty by employees - 1-9 £100, 10-49 £200, 50-249 £300, 250+ £400; none for the first failure in the tax year or if within 3 days of payday."""
    if first_failure_in_year or within_3_days:
        return {"amount": "0.00", "breakdown": ["No penalty: %s" % ("first failure in the tax year" if first_failure_in_year else "reported within 3 days of payday")]}
    n = int(employees)
    amt = 100 if n <= 9 else 200 if n <= 49 else 300 if n <= 249 else 400
    return {"amount": "%d.00" % amt, "breakdown": ["%d employees: %d a month" % (n, amt)]}


@rule("uk_sa_late", "SOURCES#33")
def sa_late(due, filed, tax_due=None, **_):
    """Self Assessment: £100; after 3 months £10 a day up to £900; at 6 and 12 months 5% of the tax due or £300, whichever is higher."""
    if filed <= due:
        return {"amount": "0.00", "breakdown": ["Filed on time"]}
    amt, br = Decimal(100), ["Late: 100"]
    m = _months_late(due, filed)
    if m >= 3:
        start = D.add_months(due, 3, "same_or_last")
        days = min((filed - start).days, 90)
        amt += 10 * max(days, 0); br.append("Daily penalties: %d days x 10 (max 900)" % max(days, 0))
    for months in (6, 12):
        if m >= months:
            five = Decimal(str(tax_due)) * Decimal("0.05") if tax_due is not None else Decimal(0)
            amt += max(five, Decimal(300)); br.append("%d months: higher of 5%% of tax due or 300" % months)
    return {"amount": str(_q(amt)), "breakdown": br}


@rule("uk_cs01", "uk_ch_penalties")
def cs01(due, filed, **_):
    """Confirmation statement: no civil penalty scale - not filing is a criminal offence and the company can be struck off."""
    return {"amount": None, "breakdown": ["Late: no fixed penalty; criminal offence and strike-off risk" if filed > due else "Filed on time"]}


@rule("us_6651", "us_6651", status="STATUTORY", currency="USD")
def us_6651(due, filed, tax_due=None, paid=None, **_):
    """IRC 6651: failure to file 5% of the tax per month or part month (max 25%); failure to pay 0.5% per month (max 25%)."""
    if tax_due is None:
        return {"amount": None, "breakdown": ["Enter the tax required to be shown to estimate"]}
    t = Decimal(str(tax_due))
    months = 0
    if filed > due:
        months = _months_late(due, filed) + 1
    ftf = t * min(Decimal("0.05") * months, Decimal("0.25"))
    br = ["Failure to file: %d month(s) x 5%% = %s" % (months, _q(ftf))]
    ftp = Decimal(0)
    if paid and paid > due:
        pm = _months_late(due, paid) + 1
        ftp = t * min(Decimal("0.005") * pm, Decimal("0.25"))
        br.append("Failure to pay: %d month(s) x 0.5%% = %s" % (pm, _q(ftp)))
    return {"amount": str(_q(ftf + ftp)), "breakdown": br,
            "notes": ["Not modelled: the 6651(c) reduction where both apply, the minimum penalty for returns over 60 days late, interest."]}


@rule("us_de_annual_report", "us_de_corp", currency="USD")
def de_annual(due, filed, tax=None, **_):
    """Delaware annual report: $200 penalty plus 1.5% interest per month on tax and penalty."""
    if filed <= due:
        return {"amount": "0.00", "breakdown": ["Filed on time"]}
    months = _months_late(due, filed) + 1
    base = Decimal(200) + Decimal(str(tax or 0))
    interest = base * Decimal("0.015") * months
    return {"amount": str(_q(Decimal(200) + interest)), "breakdown": ["Penalty 200", "Interest 1.5%% x %d month(s) on %s" % (months, base)],
            "notes": [] if tax is not None else ["Enter the franchise tax to include interest on it"]}


@rule("ca_info_return_late", "ca_info_returns", currency="CAD")
def ca_info(due, filed, slips=1, t4_policy=True, **_):
    """CRA late information returns (T4): greater of $100 or a daily amount for up to 100 days by number of slips (relieving policy for T4)."""
    if filed <= due:
        return {"amount": "0.00", "breakdown": ["Filed on time"]}
    days = min((filed - due).days, 100)
    n = int(slips)
    if t4_policy:
        table = [(5, None, 100), (10, 5, 500), (50, 10, 1000), (500, 15, 1500), (2500, 25, 2500), (10000, 50, 5000), (10 ** 12, 75, 7500)]
    else:
        table = [(50, 10, 1000), (500, 15, 1500), (2500, 25, 2500), (10000, 50, 5000), (10 ** 12, 75, 7500)]
    for upto, per_day, mx in table:
        if n <= upto:
            amt = Decimal(100) if per_day is None else max(Decimal(100), min(Decimal(per_day * days), Decimal(mx)))
            return {"amount": str(_q(amt)), "breakdown": ["%d slip(s), %d day(s) late" % (n, days)]}


def estimate(rule_id, **kw):
    r = RULES.get(rule_id)
    if not r:
        return {"rule": rule_id, "amount": None, "status": "PENDING", "breakdown": ["No penalty rule in the pack for this obligation"]}
    for k in ("due", "filed", "paid"):
        if isinstance(kw.get(k), str):
            kw[k] = datetime.date.fromisoformat(kw[k])
    out = r["fn"](**kw)
    out.update({"rule": rule_id, "source": r["source"], "status": r["status"], "currency": r["currency"], "description": r["doc"]})
    return out
