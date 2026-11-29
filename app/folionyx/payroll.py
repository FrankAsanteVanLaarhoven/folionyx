"""UK payroll engine. Rate tables by tax year: 2026/27 (confirmed) and 2027/28 (published figures with status; PENDING items block live runs).

Every figure is in RATES below with its GOV.UK / HMRC source (see SOURCES.md, sources 42+).
PAYE follows HMRC 'Specification for PAYE Tax Table Routines' v24.0 (February 2026):
  * Week 1 free/additional pay = ((code number x 10) + 9) / periods, rounded UP to the penny; codes > 500 split into
    multiples of 500 (GBP 96.16 weekly / GBP 416.67 monthly) plus a remainder;
  * taxable pay to date is rounded DOWN to the whole pound;
  * band limits pro-rated to the period (4 dp), band tests use the limit rounded UP to the pound;
  * tax to date rounded DOWN to the penny; overriding regulatory limit 50% of the period's pay.
NICs use the exact percentage method; fractions of a penny of 0.5p or less round down.
Validate against HMRC Basic PAYE Tools for each new client before relying on it for live payroll.
"""
import datetime
import json
import re
from decimal import Decimal, ROUND_CEILING, ROUND_DOWN, ROUND_FLOOR

from . import db as _db
from .ledger import LedgerError, SYS
from .money import r2_half_down

D = Decimal
TAX_YEAR = "2026-27"
RATES_2026_27 = {
    "tax_year": TAX_YEAR,
    "personal_allowance": 12570,
    "emergency_code": "1257L",
    # rUK (England and Northern Ireland) - HMRC PAYE routines v24 Appendix A: R1 10% on a zero-width band, then 20/40/45
    "ruk_bands": [(0, D("0.10")), (37700, D("0.20")), (87440, D("0.40")), (None, D("0.45"))],
    # Scotland - Appendix B: 19/20/21/42/45/48
    "scot_bands": [(3967, D("0.19")), (12989, D("0.20")), (14136, D("0.21")), (31338, D("0.42")), (62710, D("0.45")), (None, D("0.48"))],
    # Wales - Appendix C: Welsh rates for 2026/27 equal the rUK rates
    "wales_bands": [(0, D("0.10")), (37700, D("0.20")), (87440, D("0.40")), (None, D("0.45"))],
    "basic_index": {"ruk": 1, "scot": 1, "wales": 1},  # Gpointer = 2 (1-based) -> index 1
    "max_rate": D("0.50"),
    "w1_500": {"weekly": D("96.16"), "monthly": D("416.67"), "fortnightly": D("192.32"), "four_weekly": D("384.64")},
    # Class 1 NIC thresholds (GOV.UK Rates and thresholds for employers 2026 to 2027)
    "nic": {
        "weekly": {"LEL": D("129"), "PT": D("242"), "ST": D("96"), "FUST": D("481"), "UST": D("967"), "UEL": D("967")},
        "monthly": {"LEL": D("559"), "PT": D("1048"), "ST": D("417"), "FUST": D("2083"), "UST": D("4189"), "UEL": D("4189")},
        "annual": {"LEL": D("6708"), "PT": D("12570"), "ST": D("5000"), "FUST": D("25000"), "UST": D("50270"), "UEL": D("50270")},
    },
    "ee_rates": {**{k: (D("0.08"), D("0.02")) for k in "AFHMNV"}, **{k: (D("0.0185"), D("0.02")) for k in "BEI"},
                 **{k: (D("0.02"), D("0.02")) for k in "JDLZ"}, **{k: (D("0"), D("0")) for k in "CKS"}},
    "er_rate": D("0.15"),
    # employer secondary threshold that applies to each category letter
    "er_threshold": {**{k: "ST" for k in "ABCJ"}, **{k: "FUST" for k in "DEFIKLNS"}, **{k: "UST" for k in "HMVZ"}},
    "employment_allowance": 10500,
    "student_loans": {  # plan: (annual threshold, rate) and per-period thresholds as published
        "1": {"annual": D("26900"), "monthly": D("2241.66"), "weekly": D("517.30"), "rate": D("0.09")},
        "2": {"annual": D("29385"), "monthly": D("2448.75"), "weekly": D("565.09"), "rate": D("0.09")},
        "4": {"annual": D("33795"), "monthly": D("2816.25"), "weekly": D("649.90"), "rate": D("0.09")},
        "5": {"annual": D("25000"), "monthly": D("2083.33"), "weekly": D("480.76"), "rate": D("0.09")},
        "PGL": {"annual": D("21000"), "monthly": D("1750"), "weekly": D("403.84"), "rate": D("0.06")},
    },
    "ae": {"weekly": {"LQE": D("120"), "UQE": D("967"), "trigger": D("192")},
           "monthly": {"LQE": D("520"), "UQE": D("4189"), "trigger": D("833")},
           "annual": {"LQE": D("6240"), "UQE": D("50270"), "trigger": D("10000")}},
    "ssp_weekly": D("123.25"), "ssp_pct_awe": D("0.80"),
    "smp_weekly": D("194.32"), "smp_pct_awe": D("0.90"),
    "nmw": [  # (from date, {band: hourly rate})
        ("2026-04-01", {"21+": D("12.71"), "18-20": D("10.85"), "16-17": D("8.00"), "apprentice": D("8.00")}),
        ("2027-04-01", {"21+": D("13.21"), "18-20": D("11.27"), "16-17": D("8.31"), "apprentice": D("8.31")}),
    ],
}

# ------------------------------------------------------------------ rates by tax year (Phase 11)
# Status of each 2027/28 figure, as published on GOV.UK by 28 Nov 2026:
#   CONFIRMED  - final figure published on GOV.UK
#   ANNOUNCED  - Budget 2026 'Overview of Tax Legislation and Rates' (OOTLAR) Annex A, 28 Oct 2026 (updated 5 Nov 2026);
#                subject to legislation
#   PROPOSED   - published by DWP as proposed rates, subject to Parliament (benefit and pension rates 2027-28, 11 Nov 2026;
#                AE thresholds review, 3 Nov 2026)
#   DERIVED    - per-period figure worked out from a published annual figure with the convention HMRC used for 2026/27
#   STATUTORY  - fixed by legislation / the PAYE routines formula, not an annual rate
#   PENDING    - not yet published: value is None and a live run that needs it is blocked unless an approver overrides
NMW_ALL = RATES_2026_27["nmw"]
RATES_2027_28 = {
    "tax_year": "2027-28",
    "personal_allowance": 12570,
    "emergency_code": "1257L",
    "ruk_bands": [(0, D("0.10")), (37700, D("0.20")), (87440, D("0.40")), (None, D("0.45"))],
    "scot_bands": None,
    "wales_bands": None,
    "basic_index": {"ruk": 1, "scot": 1, "wales": 1},
    "max_rate": D("0.50"),
    "w1_500": {"weekly": D("96.16"), "monthly": D("416.67"), "fortnightly": D("192.32"), "four_weekly": D("384.64")},
    "nic": {
        "weekly": {"LEL": D("133"), "PT": D("242"), "ST": D("96"), "FUST": D("481"), "UST": D("967"), "UEL": D("967")},
        "monthly": {"LEL": None, "PT": D("1048"), "ST": D("417"), "FUST": D("2083"), "UST": D("4189"), "UEL": D("4189")},
        "annual": {"LEL": D("6916"), "PT": D("12570"), "ST": D("5000"), "FUST": D("25000"), "UST": D("50270"), "UEL": D("50270")},
    },
    "ee_rates": RATES_2026_27["ee_rates"],
    "er_rate": D("0.15"),
    "er_threshold": RATES_2026_27["er_threshold"],
    "employment_allowance": 10500,
    "student_loans": {
        "1": None,
        "2": {"annual": D("29385"), "monthly": D("2448.75"), "weekly": D("565.09"), "rate": D("0.09")},
        "4": None,
        "5": {"annual": D("26025"), "monthly": D("2168.75"), "weekly": D("500.48"), "rate": D("0.09")},
        "PGL": {"annual": D("21000"), "monthly": D("1750"), "weekly": D("403.84"), "rate": D("0.06")},
    },
    "ae": {"weekly": {"LQE": D("120"), "UQE": D("967"), "trigger": D("192")},
           "monthly": {"LQE": D("520"), "UQE": D("4189"), "trigger": D("833")},
           "annual": {"LQE": D("6240"), "UQE": D("50270"), "trigger": D("10000")}},
    "ssp_weekly": D("127.55"), "ssp_pct_awe": D("0.80"),
    "smp_weekly": D("201.11"), "smp_pct_awe": D("0.90"),
    "nmw": NMW_ALL,
    "class1a": D("0.15"),          # P11D(b) and real-time Class 1A on payrolled benefits (FPS 2027-28)
    "rti_schema": "RTI RIM 2028 v2.0 (FullPaymentSubmission-2028-v2-0 / EmployerPaymentSummary-2028-v2-0)",
}
_OOTLAR = "Budget 2026 OOTLAR Annex A (GOV.UK, 28 Oct 2026, updated 5 Nov 2026)"
_DWP = "DWP 'Benefit and pension rates 2027 to 2028' (GOV.UK, 11 Nov 2026)"
_AE = "DWP 'Review of the AE earnings trigger and qualifying earnings band for 2027 to 2028' (GOV.UK, 3 Nov 2026)"
_SLC = "GOV.UK news, student loan repayment thresholds 2027 to 2028 (12 Nov 2026)"
STATUS = {
    "2026-27": {"*": ("CONFIRMED", "GOV.UK 'Rates and thresholds for employers 2026 to 2027' and HMRC PAYE routines v24.0")},
    "2027-28": {
        "personal_allowance": ("ANNOUNCED", _OOTLAR), "emergency_code": ("ANNOUNCED", _OOTLAR),
        "ruk_bands": ("ANNOUNCED", _OOTLAR + "; HMRC PAYE tax table routines for 2027/28 not yet published"),
        "scot_bands": ("PENDING", "Scottish rates and bands are set by the Scottish Budget (expected early 2027)"),
        "wales_bands": ("PENDING", "Welsh rates are set by the Senedd (not yet published for 2027/28)"),
        "basic_index": ("STATUTORY", "PAYE routines band pointer"), "max_rate": ("STATUTORY", "PAYE regs: overriding limit 50% of pay"),
        "w1_500": ("STATUTORY", "PAYE routines: code 500 divisor values"),
        "nic.weekly": ("ANNOUNCED", _OOTLAR + " (LEL GBP 133; PT, ST, FUST, UST/AUST/VUST and UEL frozen)"),
        "nic.annual": ("ANNOUNCED", _OOTLAR + " (annual LEL GBP 6,916)"),
        "nic.monthly": ("DERIVED", "From the announced frozen annual thresholds, as HMRC's 2026/27 monthly table"),
        "nic.monthly.LEL": ("PENDING", "Monthly LEL depends on HMRC's rounding of GBP 133 x 52 / 12; not yet published"),
        "ee_rates": ("ANNOUNCED", _OOTLAR + " (8% / 2%; married women's reduced rate 1.85%)"),
        "er_rate": ("ANNOUNCED", _OOTLAR + " (15%)"), "er_threshold": ("STATUTORY", "category letter to secondary threshold"),
        "employment_allowance": ("ANNOUNCED", _OOTLAR + " (GBP 10,500)"),
        "student_loans.1": ("PENDING", "Plan 1 threshold rises with RPI and is not yet published"),
        "student_loans.2": ("CONFIRMED", _SLC + " (GBP 29,385; per-period figures DERIVED)"),
        "student_loans.4": ("PENDING", "Plan 4 threshold rises with RPI and is not yet published"),
        "student_loans.5": ("CONFIRMED", _SLC + " (GBP 26,025; per-period figures DERIVED)"),
        "student_loans.PGL": ("CONFIRMED", _SLC + " (GBP 21,000; per-period figures DERIVED)"),
        "ae": ("PROPOSED", _AE + " (trigger GBP 10,000, LQE GBP 6,240, UQE GBP 50,270; per-period figures DERIVED)"),
        "ssp_weekly": ("PROPOSED", _DWP + " (GBP 127.55)"), "ssp_pct_awe": ("STATUTORY", "80% of AWE (Employment Rights Act 2025)"),
        "smp_weekly": ("PROPOSED", _DWP + " (GBP 201.11; SMP/SAP/SPP/ShPP/SPBP/SNCP)"), "smp_pct_awe": ("STATUTORY", "90% of AWE"),
        "nmw": ("CONFIRMED", "GOV.UK NMW/NLW rates from 1 April 2027 (GBP 13.21 / 11.27 / 8.31 / 8.31)"),
        "class1a": ("ANNOUNCED", _OOTLAR + " (follows the 15% secondary rate)"),
        "apprenticeship_levy": ("PENDING", "Not in the engine; check before 2027/28 EPS"),
        "rti_schema": ("CONFIRMED", "HMRC RTI RIM 2028 v2.0 (FPS/EPS 27-28/2), GOV.UK RTI 2027 to 2028 technical specifications, updated 6 Oct 2026"),
        "paye_routines": ("PENDING", "HMRC 'Specification for PAYE Tax Table Routines' for 2027/28 not yet published"),
    },
}
RATES_BY_YEAR = {"2026-27": RATES_2026_27, "2027-28": RATES_2027_28}
RATES = RATES_2026_27            # backwards-compatible name for the current year

import contextvars as _cv
import copy as _copy
import contextlib as _cl
_ACTIVE = _cv.ContextVar("folionyx_payroll_rates", default=RATES_2026_27)


def R():
    """The rate table in force for the calculation being run (see rates_for)."""
    return _ACTIVE.get()


def tax_year_for(date):
    d = datetime.date.fromisoformat(date) if isinstance(date, str) else (date or datetime.date.today())
    y = d.year if (d.month, d.day) >= (4, 6) else d.year - 1
    return "%d-%02d" % (y, (y + 1) % 100)


def _get(table, path):
    cur = table
    for k in path.split("."):
        if cur is None:
            return None
        cur = cur.get(k) if isinstance(cur, dict) else None
    return cur


def _set(table, path, value):
    ks = path.split(".")
    cur = table
    for k in ks[:-1]:
        if cur.get(k) is None:
            cur[k] = {}
        cur = cur[k]
    cur[ks[-1]] = value


def status_of(tax_year, path):
    st = STATUS.get(tax_year, {})
    if "*" in st:
        return st["*"]
    parts = path.split(".")
    for i in range(len(parts), 0, -1):
        if ".".join(parts[:i]) in st:
            return st[".".join(parts[:i])]
    return ("PENDING", "no status recorded")


def rate_table(tax_year):
    """Flat list of every item with value, status and source - for the UI and SOURCES.md."""
    t = RATES_BY_YEAR.get(tax_year)
    if t is None:
        raise LedgerError("No payroll rate table for %s." % tax_year)
    out = []
    for path in sorted(set(list(STATUS.get(tax_year, {}).keys()) + [k for k in t if k not in ("tax_year", "nic", "student_loans")]
                           + ["nic.weekly", "nic.monthly", "nic.annual", "nic.monthly.LEL"]
                           + ["student_loans." + k for k in t["student_loans"]])):
        if path == "*":
            continue
        v = _get(t, path)
        st, src = status_of(tax_year, path)
        if v is None and st != "PENDING" and path not in ("class1a", "apprenticeship_levy", "rti_schema", "paye_routines"):
            st = "PENDING"
        out.append({"item": path, "value": _jsonable(v), "status": st, "source": src})
    return out


def pending_needed(tax_year, emps, freq):
    """PENDING items a run for these employees needs (None values in the table)."""
    t = RATES_BY_YEAR.get(tax_year)
    if t is None:
        return ["rate_table"]
    need = set()
    fkey = "weekly" if freq in ("weekly", "fortnightly", "four_weekly") else "monthly"
    for k, v in t["nic"][fkey].items():
        if v is None:
            need.add("nic.%s.%s" % (fkey, k))
    for e in emps:
        region = parse_code(e.get("tax_code") or "1257L", bool(e.get("week1month1")))["region"]
        if region != "ruk" and t[region + "_bands"] is None:
            need.add(region + "_bands")
        for plan in [e.get("student_loan")] + (["PGL"] if e.get("postgrad_loan") else []):
            if plan and t["student_loans"].get(str(plan).upper() if str(plan).upper() == "PGL" else str(plan)) is None:
                need.add("student_loans.%s" % plan)
    return sorted(need)


def warnings_for(tax_year):
    if tax_year == "2026-27":
        return []
    out = []
    for item in rate_table(tax_year):
        if item["status"] not in ("CONFIRMED", "STATUTORY"):
            out.append("%s: %s - %s" % (item["item"], item["status"], item["source"]))
    return out


def _coerce(v):
    """Override values arrive as JSON: numbers -> Decimal, band lists -> [(width|None, rate)]."""
    if isinstance(v, list):
        return [(None if w is None else int(w), D(str(r))) if isinstance(w, (int, float, str, type(None))) and not isinstance(w, list) else _coerce(w)
                for w, r in v]
    if isinstance(v, dict):
        return {k: _coerce(x) for k, x in v.items()}
    if isinstance(v, (int, float, str)):
        return D(str(v))
    return v


def table_with_overrides(tax_year, overrides=None):
    t = _copy.deepcopy(RATES_BY_YEAR[tax_year])
    for path, v in (overrides or {}).items():
        if status_of(tax_year, path)[0] != "PENDING" and _get(t, path) is not None:
            raise LedgerError("%s is not PENDING for %s; it cannot be overridden." % (path, tax_year))
        v = _coerce(v)
        if path.endswith("_bands"):
            if not (isinstance(v, list) and v and all(isinstance(b, tuple) and len(b) == 2 for b in v) and v[-1][0] is None):
                raise LedgerError("%s must be a list of [band width, rate] ending with [null, top rate]." % path)
        elif path.startswith("student_loans."):
            if not (isinstance(v, dict) and {"annual", "monthly", "weekly", "rate"} <= set(v)):
                raise LedgerError("%s needs annual, monthly, weekly and rate." % path)
        elif not isinstance(v, D):
            raise LedgerError("%s must be a number." % path)
        _set(t, path, v)
    return t


@_cl.contextmanager
def rates_for(tax_year, overrides=None):
    if tax_year not in RATES_BY_YEAR:
        raise LedgerError("No payroll rate table for %s." % tax_year)
    tok = _ACTIVE.set(table_with_overrides(tax_year, overrides) if overrides else RATES_BY_YEAR[tax_year])
    try:
        yield R()
    finally:
        _ACTIVE.reset(tok)


PERIODS = {"weekly": 52, "fortnightly": 26, "four_weekly": 13, "monthly": 12}


# ------------------------------------------------------------------ tax codes
def parse_code(code, week1month1=False):
    raw = (code or "").strip().upper().replace(" ", "")
    w1 = week1month1
    for suf in ("W1", "M1", "X"):
        if raw.endswith(suf) and len(raw) > len(suf):
            raw, w1 = raw[:-len(suf)], True
            break
    region = "ruk"
    if raw.startswith("S"):
        region, raw = "scot", raw[1:]
    elif raw.startswith("C"):
        region, raw = "wales", raw[1:]
    if raw == "BR":
        return {"region": region, "kind": "BR", "number": 0, "w1m1": w1}
    if raw == "NT":
        return {"region": region, "kind": "NT", "number": 0, "w1m1": w1}
    m = re.match(r"^D(\d)$", raw)
    if m:
        return {"region": region, "kind": "D", "number": int(m.group(1)), "w1m1": w1}
    m = re.match(r"^K(\d+)$", raw)
    if m:
        return {"region": region, "kind": "K", "number": int(m.group(1)), "w1m1": w1}
    m = re.match(r"^(\d+)([LMNTPY])$", raw)
    if m:
        return {"region": region, "kind": "L", "number": int(m.group(1)), "suffix": m.group(2), "w1m1": w1}
    raise LedgerError("Unrecognised tax code %r" % code)


def week1_value(number, freq):
    """Free pay (suffix codes) or additional pay (K codes) for period 1, per PAYE routines para 4.3.1."""
    if number == 0:
        return D("0")
    q, r = divmod(number - 1, 500)
    r += 1
    per = PERIODS[freq]
    rem = (D(r * 10 + 9) / per).quantize(D("0.0001"), rounding=ROUND_DOWN).quantize(D("0.01"), rounding=ROUND_CEILING)
    return rem + q * R()["w1_500"][freq]


def _bands(region):
    return R()[{"ruk": "ruk_bands", "scot": "scot_bands", "wales": "wales_bands"}[region]]


def _tax_on(taxable_pounds, region, n, per):
    """Tax due to date on whole-pound taxable pay to date Tn for period n of `per`."""
    bands = _bands(region)
    tn = D(taxable_pounds)
    cum_width, cum_tax = D(0), D(0)
    for width, rate in bands:
        if width is None:
            return (cum_tax * n / per).quantize(D("0.0001"), rounding=ROUND_DOWN) + (tn - (cum_width * n / per).quantize(D("0.0001"), rounding=ROUND_DOWN)) * rate
        nxt = cum_width + width
        threshold = (nxt * n / per).quantize(D("0.0001"), rounding=ROUND_DOWN)
        cvalue = threshold.quantize(D("1"), rounding=ROUND_CEILING)
        if tn <= cvalue:
            k = (cum_tax * n / per).quantize(D("0.0001"), rounding=ROUND_DOWN)
            c = (cum_width * n / per).quantize(D("0.0001"), rounding=ROUND_DOWN)
            return k + (tn - c) * rate
        cum_tax += D(width) * rate
        cum_width = nxt
    raise AssertionError("unreachable")


def _flat_rate(code):
    bands = _bands(code["region"])
    bi = R()["basic_index"][code["region"]]
    if code["kind"] == "BR":
        return bands[bi][1]
    idx = bi + 1 + code["number"]
    if idx >= len(bands):
        raise LedgerError("Tax code %sD%d does not exist for this region" % ({"scot": "S", "wales": "C"}.get(code["region"], ""), code["number"]))
    return bands[idx][1]


def paye(code_str, pay, freq, period, pay_to_date_prev=D(0), tax_to_date_prev=D(0), week1month1=False, limit_base=None):
    """Tax for this period. pay / *_prev are Decimal pounds. Returns dict with tax (positive = deduction, negative = refund)."""
    code = parse_code(code_str, week1month1)
    per = PERIODS[freq]
    pay = D(pay)
    if code["w1m1"]:
        n, pn, prev_tax = 1, pay, D(0)
    else:
        n, pn, prev_tax = period, D(pay_to_date_prev) + pay, D(tax_to_date_prev)
    if code["kind"] == "NT":
        return {"code": code_str, "tax": D("0.00"), "tax_to_date": prev_tax, "taxable_to_date": D(0), "free_pay": D(0), "limited": False}
    free = D(0)
    if code["kind"] in ("BR", "D"):
        tn = pn.quantize(D("1"), rounding=ROUND_FLOOR) if pn > 0 else D(0)
        ln = (tn * _flat_rate(code)).quantize(D("0.01"), rounding=ROUND_FLOOR)
    else:
        w1 = week1_value(code["number"], freq)
        free = w1 * n
        un = pn + free if code["kind"] == "K" else pn - free
        if un <= 0:
            ln, tn = D(0), D(0)
        else:
            tn = un.quantize(D("1"), rounding=ROUND_FLOOR)
            ln = _tax_on(tn, code["region"], n, per).quantize(D("0.01"), rounding=ROUND_FLOOR)
    tax = ln - prev_tax
    limited = False
    base = pay if limit_base is None else D(limit_base)   # overriding limit: 50% of cash pay (payrolled benefits excluded)
    if tax > 0 and base > 0:
        limit = (base * R()["max_rate"]).quantize(D("0.01"), rounding=ROUND_FLOOR)
        if tax > limit:
            tax, limited = limit, True
            ln = prev_tax + limit
    if base <= 0 and tax > 0:
        tax, ln = D(0), prev_tax
    return {"code": code_str, "tax": tax, "tax_to_date": ln if not code["w1m1"] else D(tax_to_date_prev) + tax,
            "taxable_to_date": tn, "free_pay": free if code["kind"] != "K" else -free, "limited": limited, "w1m1": code["w1m1"]}


# ------------------------------------------------------------------ NICs
def nic(letter, earnings, freq="monthly"):
    """Class 1 NICs for one pay period (exact percentage method). earnings: Decimal pounds of NIC-able pay."""
    letter = (letter or "A").upper()
    if letter not in R()["ee_rates"]:
        raise LedgerError("Unknown NI category letter %s" % letter)
    if letter == "X":
        return {"letter": "X", "employee": D(0), "employer": D(0)}
    t = R()["nic"]["weekly" if freq == "weekly" else "monthly" if freq == "monthly" else "annual"]
    if freq in ("fortnightly", "four_weekly"):
        mult = 2 if freq == "fortnightly" else 4
        t = {k: v * mult for k, v in R()["nic"]["weekly"].items()}
    e = D(earnings)
    main, upper = R()["ee_rates"][letter]
    ee = D(0)
    if e > t["PT"]:
        ee += (min(e, t["UEL"]) - t["PT"]) * main
    if e > t["UEL"]:
        ee += (e - t["UEL"]) * upper
    er_thr = t[R()["er_threshold"][letter]]
    er = (e - er_thr) * R()["er_rate"] if e > er_thr else D(0)
    bands = {"at_lel": min(e, t["LEL"]) if e >= t["LEL"] else D(0),
             "lel_to_pt": max(D(0), min(e, t["PT"]) - t["LEL"]) if e >= t["LEL"] else D(0),
             "pt_to_uel": max(D(0), min(e, t["UEL"]) - t["PT"])}
    return {"letter": letter, "employee": r2_half_down(ee), "employer": r2_half_down(er), "bands": bands, "thresholds": {k: str(v) for k, v in t.items()}}


def nic_director_annual(letter, cumulative_earnings, ee_paid_to_date, er_paid_to_date):
    """Directors: annual earnings period, cumulative method."""
    r = nic(letter, cumulative_earnings, "annual")
    return {"letter": letter, "employee": r["employee"] - D(ee_paid_to_date), "employer": r["employer"] - D(er_paid_to_date),
            "bands": r["bands"]}


# ------------------------------------------------------------------ student and postgraduate loans
def loan_deduction(plan, earnings, freq="monthly"):
    s = R()["student_loans"].get(str(plan).upper() if str(plan).upper() == "PGL" else str(plan))
    if not s:
        raise LedgerError("Unknown loan plan %s (use 1, 2, 4, 5 or PGL)" % plan)
    thr = s["weekly"] if freq == "weekly" else s["monthly"] if freq == "monthly" else (s["weekly"] * (2 if freq == "fortnightly" else 4))
    e = D(earnings)
    if e <= thr:
        return D(0)
    return ((e - thr) * s["rate"]).quantize(D("1"), rounding=ROUND_FLOOR)  # whole pounds, rounded down


# ------------------------------------------------------------------ auto-enrolment
def state_pension_age(dob):
    d = datetime.date.fromisoformat(dob)
    if d < datetime.date(1960, 4, 6):
        return 66
    if d >= datetime.date(1961, 3, 6):
        return 67
    months = (d.year - 1960) * 12 + d.month - 4 + (1 if d.day >= 6 else 0)
    return 66 + max(0, min(months, 11)) / 12.0


def age_on(dob, on):
    d, o = datetime.date.fromisoformat(dob), datetime.date.fromisoformat(on)
    return o.year - d.year - ((o.month, o.day) < (d.month, d.day))


def auto_enrolment(earnings, freq, dob, on_date, ee_pct="5", er_pct="3", scheme="relief_at_source"):
    t = R()["ae"]["weekly" if freq == "weekly" else "monthly"]
    e = D(earnings)
    age = age_on(dob, on_date) if dob else None
    spa = state_pension_age(dob) if dob else 66
    qe = max(D(0), min(e, t["UQE"]) - t["LQE"]) if e > t["LQE"] else D(0)
    if age is not None and 22 <= age < spa and e > t["trigger"]:
        status = "eligible jobholder - must be auto-enrolled"
    elif age is not None and 16 <= age < 75 and e > t["LQE"]:
        status = "non-eligible jobholder - may opt in (employer contributions required)"
    elif age is not None and 16 <= age < 75:
        status = "entitled worker - may ask to join (no employer contribution required)"
    else:
        status = "outside auto-enrolment age range"
    ee = (qe * D(ee_pct) / 100).quantize(D("0.01"))
    er = (qe * D(er_pct) / 100).quantize(D("0.01"))
    ee_net = (ee * D("0.8")).quantize(D("0.01")) if scheme == "relief_at_source" else ee
    return {"status": status, "qualifying_earnings": qe, "employee_gross": ee, "employee_deducted": ee_net, "employer": er,
            "scheme": scheme, "minimum_total_pct": 8, "employer_minimum_pct": 3}


# ------------------------------------------------------------------ statutory payments and NMW
def ssp(awe, qualifying_days_sick, qualifying_days_per_week=5):
    """SSP from 6 April 2026: payable from the first qualifying day, at the lower of GBP 123.25 or 80% of AWE."""
    weekly = min(R()["ssp_weekly"], (D(awe) * R()["ssp_pct_awe"]).quantize(D("0.01")))
    daily = (weekly / D(qualifying_days_per_week)).quantize(D("0.0001"))
    amount = (daily * D(qualifying_days_sick)).quantize(D("0.01"), rounding=ROUND_FLOOR)
    return {"weekly_rate": weekly, "daily_rate": daily, "days": qualifying_days_sick, "amount": amount}


def smp_week(awe, week_no):
    if D(awe) < R()["nic"]["weekly"]["LEL"]:
        return {"eligible": False, "reason": "average weekly earnings below the lower earnings limit (GBP 129)", "amount": D(0)}
    if week_no <= 6:
        amt = (D(awe) * R()["smp_pct_awe"]).quantize(D("0.01"), rounding=ROUND_CEILING)
    elif week_no <= 39:
        amt = min(R()["smp_weekly"], (D(awe) * R()["smp_pct_awe"]).quantize(D("0.01"), rounding=ROUND_CEILING))
    else:
        amt = D(0)
    return {"eligible": True, "week": week_no, "amount": amt}


def nmw_check(gross_pay, hours, dob, on_date, apprentice_first_year=False):
    if not hours or D(hours) <= 0:
        return {"ok": None, "message": "No hours recorded - cannot check minimum wage"}
    rates = [r for d, r in R()["nmw"] if d <= on_date]
    if not rates:
        return {"ok": None, "message": "No NMW rates loaded for that date"}
    rates = rates[-1]
    age = age_on(dob, on_date) if dob else 21
    band = "apprentice" if apprentice_first_year or (apprentice_first_year is None and age < 19) else "21+" if age >= 21 else "18-20" if age >= 18 else "16-17"
    hourly = (D(gross_pay) / D(hours)).quantize(D("0.0001"))
    req = rates[band]
    shortfall = max(D(0), (req * D(hours) - D(gross_pay)).quantize(D("0.01")))
    return {"ok": hourly >= req, "band": band, "required_hourly": req, "actual_hourly": hourly, "shortfall": shortfall}


# ------------------------------------------------------------------ one employee, one period
def calculate(emp, period, gross, ytd, freq="monthly", pay_date=None, hours=None, ssp_days=0, awe=None, smp=D(0), extra_deductions=D(0), benefits=None):
    """emp: employees row (dict). ytd: {'pay','tax','ee_nic','er_nic'} Decimals for earlier periods this tax year."""
    gross = D(gross)
    ssp_amt = ssp(awe, ssp_days)["amount"] if ssp_days and awe is not None else D(0)
    total_pay = gross + ssp_amt + D(smp)
    pension = auto_enrolment(total_pay, freq, emp.get("dob"), pay_date or datetime.date.today().isoformat(),
                             emp.get("pension_ee_pct") or "5", emp.get("pension_er_pct") or "3",
                             "net_pay" if (emp.get("pension_scheme") or "").lower() == "net_pay" else "relief_at_source")
    enrolled = (emp.get("ae_status") or "enrolled") in ("enrolled", "opted_in")
    if not enrolled:
        pension.update({"employee_gross": D(0), "employee_deducted": D(0), "employer": D(0)})
    cash_taxable = total_pay - (pension["employee_gross"] if pension["scheme"] == "net_pay" else D(0))
    pb = payrolled_benefits(benefits, ytd)
    taxable = cash_taxable + pb["total"]          # payrolled benefits are taxed through PAYE but are not NICable earnings
    t = paye(emp["tax_code"], taxable, freq, period, D(ytd.get("taxable_pay", ytd.get("pay", 0))), D(ytd.get("tax", 0)), bool(emp.get("week1month1")),
             limit_base=cash_taxable)
    if emp.get("director"):
        n = nic_director_annual(emp["ni_letter"], D(ytd.get("pay", 0)) + total_pay, D(ytd.get("ee_nic", 0)), D(ytd.get("er_nic", 0)))
    else:
        n = nic(emp["ni_letter"], total_pay, freq)
    sl = loan_deduction(emp["student_loan"], total_pay, freq) if emp.get("student_loan") else D(0)
    pgl = loan_deduction("PGL", total_pay, freq) if emp.get("postgrad_loan") else D(0)
    bands_ytd = None
    if n.get("bands") is not None:
        prev = ytd.get("nic_bands") or {}
        bands_ytd = {k: D(prev.get(k, 0)) + v for k, v in n["bands"].items()}
    net = total_pay - t["tax"] - n["employee"] - sl - pgl - pension["employee_deducted"] - D(extra_deductions)
    nmw = nmw_check(gross, hours, emp.get("dob"), pay_date or datetime.date.today().isoformat()) if hours else None
    return {
        "tax_year": R()["tax_year"], "employee_id": emp.get("id"), "payroll_id": emp.get("payroll_id"), "name": " ".join(x for x in (emp.get("forename"), emp.get("surname")) if x) or "(no name)",
        "period": period, "frequency": freq, "pay_date": pay_date, "tax_code": emp["tax_code"], "ni_letter": emp["ni_letter"],
        "gross": gross, "ssp": ssp_amt, "smp": D(smp), "total_pay": total_pay, "taxable_pay": taxable, "tax": t["tax"], "tax_limited": t["limited"],
        "ee_nic": n["employee"], "er_nic": n["employer"], "nic_bands": n.get("bands"), "nic_bands_ytd": bands_ytd, "hours": hours, "student_loan": sl, "postgrad_loan": pgl,
        "pension_ee": pension["employee_deducted"], "pension_ee_gross": pension["employee_gross"], "pension_er": pension["employer"],
        "ae_status": pension["status"], "other_deductions": D(extra_deductions), "net_pay": net, "nmw": nmw,
        "pbik": pb["period"], "pbik_ytd": pb["ytd"], "pbik_total": pb["total"], "pbik_cars": pb["cars"], "medical_cost": pb["medical_cost"],
        "class1a_pbik": pb["class1a"], "class1a_pbik_ytd": pb["class1a_ytd"],
        "ytd": {"pay": D(ytd.get("pay", 0)) + total_pay, "taxable_pay": D(ytd.get("taxable_pay", ytd.get("pay", 0))) + taxable,
                "tax": D(ytd.get("tax", 0)) + t["tax"], "ee_nic": D(ytd.get("ee_nic", 0)) + n["employee"],
                "er_nic": D(ytd.get("er_nic", 0)) + n["employer"], "student_loan": D(ytd.get("student_loan", 0)) + sl,
                "postgrad_loan": D(ytd.get("postgrad_loan", 0)) + pgl, "pbik_total": D(ytd.get("pbik_total", 0)) + pb["total"]},
    }


# ------------------------------------------------------------------ payrolled benefits in kind (PBiK)
PBIK_KEYS = ("car", "car_fuel", "van", "van_fuel", "medical", "other")
MANDATED_FROM = {"car": "2027-28", "car_fuel": "2027-28", "van": "2027-28", "van_fuel": "2027-28", "medical": "2027-28", "other": "2028-29"}
CAR_REQUIRED = ("make", "first_registered", "co2", "fuel", "price", "available_from", "cash_equivalent")


def payrolled_benefits(benefits, ytd):
    """benefits: {car, car_fuel, van, van_fuel, medical, other: period cash equivalent (pounds); cars: [car data]; medical_cost}.
    Mandatory payrolling from 6 April 2027 for cars, car fuel, vans, van fuel and medical (GOV.UK 'Prepare for mandatory payrolling
    of benefits in kind'; RTI data item guide 2027-28 v1.1 items 255-355). Taxed via PAYE; Class 1A NICs (employer) in real time
    from 2027-28 at the Class 1A rate; for 2026-27 voluntary payrolling, Class 1A stays on the P11D(b)."""
    b = benefits or {}
    prev = (ytd or {}).get("pbik") or {}
    period, ytd_out = {}, {}
    for k in PBIK_KEYS:
        v = D(str(b.get(k) or 0))
        if v < 0 and D(prev.get(k, 0)) + v < 0:
            raise LedgerError("Payrolled %s adjustment would make the year-to-date figure negative" % k)
        period[k] = v
        ytd_out[k] = D(prev.get(k, 0)) + v
    total = sum(period.values(), D(0))
    cars = []
    for c in b.get("cars") or []:
        miss = [f for f in CAR_REQUIRED if c.get(f) in (None, "")]
        if miss:
            raise LedgerError("Payrolled car data is missing: %s (RTI data items 256-271)" % ", ".join(miss))
        cars.append(c)
    if (period["car"] or period["car_fuel"]) and not cars:
        raise LedgerError("Payrolled car benefit needs the car data (make, first registered, CO2, fuel type, list price, available from, cash equivalent)")
    class1a = class1a_ytd = D(0)
    if R()["tax_year"] >= "2027-28":
        rate = R()["class1a"]
        class1a_ytd = r2_half_down(sum(ytd_out.values(), D(0)) * rate)
        class1a = class1a_ytd - D(str((ytd or {}).get("class1a_pbik", 0)))
    return {"period": period, "ytd": ytd_out, "total": total, "cars": cars, "medical_cost": D(str(b.get("medical_cost") or 0)),
            "class1a": class1a, "class1a_ytd": class1a_ytd}


def _jsonable(o):
    if isinstance(o, D):
        return str(o)
    if isinstance(o, dict):
        return {k: _jsonable(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_jsonable(v) for v in o]
    return o


# ------------------------------------------------------------------ persistence: employees, runs, journal
EMP_FIELDS = ["payroll_id", "forename", "surname", "nino", "dob", "gender", "address", "postcode", "start_date", "leave_date", "tax_code",
              "week1month1", "ni_letter", "student_loan", "postgrad_loan", "pay_frequency", "annual_salary", "hourly_rate", "pension_scheme",
              "pension_ee_pct", "pension_er_pct", "ae_status", "director", "source_document"]


def add_employee(led, data, who):
    if not (data.get("forename") and data.get("surname") and data.get("payroll_id")):
        raise LedgerError("Employee needs payroll ID, forename and surname")
    if not (data.get("source_document") or "").strip():
        raise LedgerError("Link the starter form / P45 as the source_document")
    parse_code(data.get("tax_code") or R()["emergency_code"])
    if (data.get("ni_letter") or "A").upper() not in R()["ee_rates"]:
        raise LedgerError("Unknown NI category letter")
    vals = {k: data.get(k) for k in EMP_FIELDS}
    vals["tax_code"] = vals["tax_code"] or R()["emergency_code"]
    vals["ni_letter"] = (vals["ni_letter"] or "A").upper()
    vals["week1month1"] = 1 if vals.get("week1month1") else 0
    vals["postgrad_loan"] = 1 if vals.get("postgrad_loan") else 0
    vals["director"] = 1 if vals.get("director") else 0
    vals["pay_frequency"] = vals["pay_frequency"] or "monthly"
    vals["pension_ee_pct"] = str(vals["pension_ee_pct"] or "5")
    vals["pension_er_pct"] = str(vals["pension_er_pct"] or "3")
    cur = led.conn.execute("INSERT INTO employees(" + ",".join(EMP_FIELDS) + ",created_at,created_by) VALUES (" + ",".join("?" * len(EMP_FIELDS)) + ",?,?)",
                           [vals[k] for k in EMP_FIELDS] + [_db.now(), who])
    _db.audit(led.conn, who, "add_employee", "employees", cur.lastrowid, {"payroll_id": vals["payroll_id"]})
    return cur.lastrowid


def employees(led):
    return _db.rows(led.conn.execute("SELECT * FROM employees ORDER BY surname, forename"))


def _ytd(led, emp_id, tax_year, freq, before_period):
    ytd = {}
    for r in led.conn.execute("SELECT p.data FROM payslips p JOIN pay_runs r ON r.id=p.pay_run_id WHERE p.employee_id=? AND r.tax_year=? AND r.frequency=? AND r.period_no<?",
                              (emp_id, tax_year, freq, before_period)):
        d = json.loads(r[0])
        for k in ("total_pay", "taxable_pay", "tax", "ee_nic", "er_nic", "student_loan", "postgrad_loan"):
            key = "pay" if k == "total_pay" else k
            ytd[key] = ytd.get(key, D(0)) + D(d[k])
        for k, v in (d.get("pbik") or {}).items():
            pb = ytd.setdefault("pbik", {})
            pb[k] = pb.get(k, D(0)) + D(v)
        if d.get("class1a_pbik") is not None:
            ytd["class1a_pbik"] = ytd.get("class1a_pbik", D(0)) + D(d["class1a_pbik"])
        ytd["pbik_total"] = ytd.get("pbik_total", D(0)) + D(d.get("pbik_total") or 0)
        if d.get("nic_bands"):
            nb = ytd.setdefault("nic_bands", {})
            for k, v in d["nic_bands"].items():
                nb[k] = nb.get(k, D(0)) + D(v)
    return ytd


class PendingRates(LedgerError):
    def __init__(self, tax_year, items):
        self.tax_year, self.items = tax_year, items
        super().__init__("Payroll rates for %s are not yet published on GOV.UK for: %s. A live run is blocked until HMRC/the "
                         "devolved government publishes them, or a named approver approves a 'Payroll run with PENDING rates "
                         "(override)' giving the values to use." % (tax_year, ", ".join(items)))


def run_payroll(led, period_no, pay_date, items, who, source_document, freq="monthly", tax_year=None, overrides=None):
    """items: {employee_id: {gross?, hours?, ssp_days?, awe?, smp?, deductions?}}. Creates a DRAFT pay run.
    The tax year comes from the pay date and selects that year's rate table. A run that needs a PENDING rate raises
    PendingRates unless `overrides` (from an approved override, checked by the server) supplies every PENDING value it needs."""
    tax_year = tax_year or tax_year_for(pay_date)
    if tax_year not in RATES_BY_YEAR:
        raise LedgerError("No payroll rate table for %s." % tax_year)
    emps_needed = [e for e in employees(led) if str(e["id"]) in {str(k) for k in items}]
    missing = [m for m in pending_needed(tax_year, emps_needed, freq) if m not in (overrides or {})]
    if missing:
        raise PendingRates(tax_year, missing)
    with rates_for(tax_year, overrides):
        return _run_payroll(led, period_no, pay_date, items, who, source_document, freq, tax_year, overrides)


def _run_payroll(led, period_no, pay_date, items, who, source_document, freq, tax_year, overrides):
    if not (source_document or "").strip():
        raise LedgerError("Link the payroll instructions / timesheets as the source_document")
    if not 1 <= int(period_no) <= (53 if freq == "weekly" else PERIODS[freq]):
        raise LedgerError("Invalid period number")
    emps = {e["id"]: e for e in employees(led)}
    c = led.conn
    if c.execute("SELECT 1 FROM pay_runs WHERE tax_year=? AND frequency=? AND period_no=?", (tax_year, freq, period_no)).fetchone():
        raise LedgerError("A pay run for %s period %s already exists" % (freq, period_no))
    c.execute("BEGIN IMMEDIATE")
    try:
        cur = c.execute("INSERT INTO pay_runs(tax_year,frequency,period_no,pay_date,source_document,created_at,created_by) VALUES (?,?,?,?,?,?,?)",
                        (tax_year, freq, period_no, pay_date, source_document, _db.now(), who))
        run_id = cur.lastrowid
        slips = []
        for emp_id, it in items.items():
            emp = emps.get(int(emp_id))
            if not emp:
                raise LedgerError("Unknown employee %s" % emp_id)
            gross = it.get("gross")
            if gross in (None, ""):
                if emp.get("annual_salary"):
                    gross = (D(emp["annual_salary"]) / 100 / PERIODS[freq]).quantize(D("0.01"))
                elif emp.get("hourly_rate") and it.get("hours"):
                    gross = (D(emp["hourly_rate"]) / 100 * D(it["hours"])).quantize(D("0.01"))
                else:
                    raise LedgerError("Give gross pay or hours for %s %s" % (emp["forename"], emp["surname"]))
            res = calculate(emp, int(period_no), D(str(gross)), _ytd(led, emp["id"], tax_year, freq, int(period_no)), freq, pay_date,
                            hours=it.get("hours"), ssp_days=int(it.get("ssp_days") or 0), awe=D(str(it["awe"])) if it.get("awe") else None,
                            smp=D(str(it.get("smp") or 0)), extra_deductions=D(str(it.get("deductions") or 0)), benefits=it.get("benefits"))
            c.execute("INSERT INTO payslips(pay_run_id, employee_id, data) VALUES (?,?,?)", (run_id, emp["id"], json.dumps(_jsonable(res))))
            slips.append(res)
        _db.audit(c, who, "run_payroll", "pay_runs", run_id, {"period": period_no, "employees": len(slips), "tax_year": tax_year,
                                                            "rate_overrides": sorted(overrides) if overrides else []})
        c.execute("COMMIT")
    except Exception:
        c.execute("ROLLBACK")
        raise
    return run_id


def pay_run(led, run_id):
    r = led.conn.execute("SELECT * FROM pay_runs WHERE id=?", (run_id,)).fetchone()
    if not r:
        return None
    out = dict(r)
    out["payslips"] = [dict(json.loads(p["data"]), employee_id=p["employee_id"]) for p in
                       led.conn.execute("SELECT * FROM payslips WHERE pay_run_id=? ORDER BY id", (run_id,))]
    tot = {}
    for s in out["payslips"]:
        for k in ("total_pay", "tax", "ee_nic", "er_nic", "student_loan", "postgrad_loan", "pension_ee", "pension_er", "net_pay", "other_deductions", "ssp", "smp",
                  "pbik_total", "class1a_pbik"):
            tot[k] = str(D(tot.get(k, "0")) + D(s.get(k, "0")))
    out["totals"] = tot
    return out


def pay_runs(led):
    return _db.rows(led.conn.execute("SELECT * FROM pay_runs ORDER BY tax_year DESC, period_no DESC"))


def post_pay_run(led, run_id, who):
    """Payroll journal: Dr gross wages, Dr employer NIC, Dr employer pension; Cr PAYE/NIC control (tax + ee NIC + er NIC + loans),
    Cr pension control (ee + er), Cr net wages control, Cr other deductions."""
    run = pay_run(led, run_id)
    if not run:
        raise LedgerError("No such pay run")
    if run["status"] == "posted":
        raise LedgerError("This pay run is already posted")
    t = {k: int((D(v) * 100).quantize(D("1"))) for k, v in run["totals"].items()}
    c1a = t.get("class1a_pbik", 0)
    paye_total = t["tax"] + t["ee_nic"] + t["er_nic"] + t["student_loan"] + t["postgrad_loan"] + c1a
    lines = [{"account": SYS["wages"][0], "amount": t["total_pay"], "description": "Gross pay incl. statutory payments"},
             {"account": SYS["er_nic"][0], "amount": t["er_nic"], "description": "Employer Class 1 NIC"},
             {"account": SYS["er_pension"][0], "amount": t["pension_er"], "description": "Employer pension contributions"},
             {"account": SYS["er_nic"][0], "amount": c1a, "description": "Employer Class 1A NIC on payrolled benefits (real time)"},
             {"account": SYS["paye"][0], "amount": -paye_total, "description": "PAYE, NIC and loan deductions due to HMRC"},
             {"account": SYS["pension"][0], "amount": -(t["pension_ee"] + t["pension_er"]), "description": "Pension contributions due"},
             {"account": SYS["net_wages"][0], "amount": -t["net_pay"], "description": "Net pay due to employees"}]
    lines = [l for l in lines if l["amount"] or l["description"].startswith("Gross")]
    if t["other_deductions"]:
        lines.append({"account": "2240" if led.account("2240") else SYS["net_wages"][0], "amount": -t["other_deductions"], "description": "Other deductions"})
    c = led.conn
    c.execute("BEGIN IMMEDIATE")
    try:
        jid = led.post_journal(run["pay_date"], "Payroll %s %s period %s" % (run["tax_year"], run["frequency"], run["period_no"]), lines,
                               run["source_document"], who, kind="payroll", reference="PAYRUN-%s" % run_id, _in_tx=True)
        c.execute("UPDATE pay_runs SET status='posted', journal_id=? WHERE id=?", (jid, run_id))
        _db.audit(c, who, "post_pay_run", "pay_runs", run_id, {"journal_id": jid})
        c.execute("COMMIT")
    except Exception:
        c.execute("ROLLBACK")
        raise
    return jid


def payslip_html(company, slip):
    if isinstance(company, dict):   # accept the company settings dict as well as a plain name
        company = company.get("name") or company.get("company_name") or ""
    def m(k):
        return "£{:,.2f}".format(float(D(slip.get(k) or 0)))
    rows_pay = [("Basic / gross pay", "gross"), ("Statutory Sick Pay", "ssp"), ("Statutory Maternity Pay", "smp")]
    rows_ded = [("Income Tax (PAYE)", "tax"), ("National Insurance", "ee_nic"), ("Student loan", "student_loan"),
                ("Postgraduate loan", "postgrad_loan"), ("Pension (employee)", "pension_ee"), ("Other deductions", "other_deductions")]
    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    pay = "".join("<tr><td>%s</td><td class=r>%s</td></tr>" % (l, m(k)) for l, k in rows_pay if D(slip.get(k) or 0))
    ded = "".join("<tr><td>%s</td><td class=r>%s</td></tr>" % (l, m(k)) for l, k in rows_ded if D(slip.get(k) or 0))
    y = slip.get("ytd", {})
    ym = lambda k: "£{:,.2f}".format(float(D(y.get(k) or 0)))
    return """<!doctype html><html lang="en-GB"><head><meta charset="utf-8"><title>Payslip %(name)s period %(period)s</title>
<style>body{font:13px -apple-system,Segoe UI,Arial,sans-serif;color:#111;max-width:760px;margin:24px auto;padding:0 16px}
h1{font-size:18px;margin:0}table{width:100%%;border-collapse:collapse;margin:8px 0}td,th{padding:5px 6px;border-bottom:1px solid #ddd;text-align:left}
.r{text-align:right}.grid{display:grid;grid-template-columns:1fr 1fr;gap:18px}.box{border:1px solid #ccc;border-radius:6px;padding:10px}
.net{font-size:18px;font-weight:700}.muted{color:#666;font-size:11px}@media print{.noprint{display:none}body{margin:0}}</style></head><body>
<p class="noprint">Press Cmd+P (Mac) or Ctrl+P to print or save as PDF.</p>
<h1>%(company)s — payslip</h1><p>%(name)s · payroll ID %(pid)s · tax code %(code)s · NI letter %(ni)s<br>Pay date %(date)s · %(freq)s period %(period)s · tax year %(ty)s</p>
<div class="grid"><div class="box"><strong>Payments</strong><table>%(pay)s<tr><th>Total pay</th><th class=r>%(total)s</th></tr></table></div>
<div class="box"><strong>Deductions</strong><table>%(ded)s</table></div></div>
<div class="box" style="margin-top:14px"><span class="net">Net pay %(net)s</span></div>
<div class="box" style="margin-top:14px"><strong>Year to date</strong><table><tr><td>Taxable pay</td><td class=r>%(ytp)s</td><td>Tax</td><td class=r>%(ytt)s</td></tr>
<tr><td>Employee NI</td><td class=r>%(yen)s</td><td>Employer NI</td><td class=r>%(yer)s</td></tr></table>
<p class="muted">Employer pension contribution this period: %(per)s. Employer NIC this period: %(ern)s. Auto-enrolment: %(ae)s.</p></div>
<p class="muted">Generated by Folionyx. Check against HMRC Basic PAYE Tools before relying on these figures.</p></body></html>""" % {
        "company": esc(company), "name": esc(slip["name"]), "pid": esc(slip.get("payroll_id") or ""), "code": esc(slip["tax_code"]),
        "ni": esc(slip["ni_letter"]), "date": esc(slip.get("pay_date") or ""), "freq": esc(slip["frequency"]), "period": slip["period"],
        "pay": pay, "ded": ded, "total": m("total_pay"), "net": m("net_pay"), "ytp": ym("taxable_pay"), "ytt": ym("tax"), "yen": ym("ee_nic"),
        "yer": ym("er_nic"), "per": m("pension_er"), "ern": m("er_nic"), "ae": esc(slip.get("ae_status") or ""),
        "ty": esc((slip.get("tax_year") or TAX_YEAR).replace("-", "/"))}
