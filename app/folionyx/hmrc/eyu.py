"""Year-end payroll corrections: the Earlier Year Update (EYU) and the year-end correction FPS.

HMRC rule (GOV.UK 'Fix problems with running payroll' > 'Correcting your FPS or EPS', checked 29 Nov 2026):
  * mistake found in the CURRENT tax year -> correct the year-to-date figures on the next regular FPS;
  * mistake in a tax year between 6 April 2020 and 5 April 2026 -> 'submit another FPS with the correct year to date
    figures' for that year (an additional FPS using that year's schema);
  * tax years ending on or before 5 April 2020 -> Earlier Year Update (EYU).
Folionyx bundles the 2026-27 and 2027-28 RTI schemas, so it builds the correction FPS for those years. Corrections for
2020-21 to 2025-26 need that year's FPS schema and EYUs need HMRC's EYU schema - both are reported as PENDING (not
bundled) and are blocked rather than guessed.
In the correction FPS the in-period figures are 0.00 and the year-to-date figures are the corrected totals; the payment
date is the employee's last payment date in that year (HMRC: include the original leaving date and the same or a later
payment date than the final FPS). UNVERIFIED: HMRC does not state a 'late reporting reason' for a YTD-only correction, so
none is sent unless the user picks one (H = correction to earlier submission is HMRC's code for payment-date corrections).
"""
import datetime
import json
from decimal import Decimal

from . import rti

SOURCE = "GOV.UK 'Fix problems with running payroll: correcting your FPS or EPS' (https://www.gov.uk/payroll-errors/correcting-your-fps-or-eps)"
UNVERIFIED = ["No late reporting reason is sent on a YTD-only correction FPS unless chosen; HMRC guidance names reason H only for payment-date corrections.",
              "For 2026-27 after 5 April 2027 Folionyx applies the published rule for earlier years (additional FPS with corrected YTD)."]


class EYUError(ValueError):
    pass


def _ty_start(ty):
    return int(str(ty)[:4])


def current_tax_year(today=None):
    d = today or datetime.date.today()
    y = d.year if (d.month, d.day) >= (4, 6) else d.year - 1
    return "%d-%02d" % (y, (y + 1) % 100)


def method_for(tax_year, today=None, final_fps_sent=False):
    """How a payroll mistake in `tax_year` must be corrected, and whether Folionyx can build it."""
    y = _ty_start(tax_year)
    cur = current_tax_year(today)
    if tax_year == cur and not final_fps_sent:
        return {"method": "NEXT_FPS", "bundled": tax_year in rti.YEARS, "status": "CONFIRMED", "source": SOURCE,
                "note": "Correct the year-to-date figures on the next regular FPS for %s." % tax_year}
    if y <= 2019:
        return {"method": "EYU", "bundled": False, "status": "PENDING", "source": SOURCE,
                "note": "Tax years ending on or before 5 April 2020 are corrected with an Earlier Year Update. HMRC's EYU schema is not bundled, so Folionyx cannot build it yet."}
    if _ty_start(tax_year) > _ty_start(cur):
        raise EYUError("%s has not started yet" % tax_year)
    return {"method": "CORRECTION_FPS", "bundled": tax_year in rti.YEARS, "status": "CONFIRMED" if y <= 2025 else "CONFIRMED (rule for earlier years applied)",
            "source": SOURCE, "note": "Send an additional FPS for %s with the correct year-to-date figures%s." % (
                tax_year, "" if tax_year in rti.YEARS else " - the %s FPS schema is not bundled, so this is blocked (PENDING)" % tax_year)}


def _D(v):
    return Decimal(str(v or 0))


def correction_fps(company, tax_year, last_slips, employees_by_id, corrections, frequency="monthly", period_no=None, pay_date=None,
                   late_reason=None, test=True, today=None, final_fps_sent=True):
    """last_slips: {employee_id: last payslip dict of that tax year (as stored)}; corrections: [{employee_id, taxable_pay_ytd?, tax_ytd?,
    student_loan_ytd?, postgrad_loan_ytd?, pbik_ytd?, nic: {letter?, gross_ytd?, at_lel?, lel_to_pt?, pt_to_uel?, ee_ytd?, er_ytd?}}].
    Returns (xml, diff)."""
    m = method_for(tax_year, today, final_fps_sent)
    if m["method"] == "EYU" or not m["bundled"]:
        raise EYUError(m["note"])
    if not corrections:
        raise EYUError("Give at least one employee correction")
    slips, diff = [], []
    for c in corrections:
        eid = int(c["employee_id"])
        orig = last_slips.get(eid)
        if not orig:
            raise EYUError("No payslip for employee %s in %s to correct" % (eid, tax_year))
        y0 = orig["ytd"]
        nb0 = orig.get("nic_bands_ytd") or {}
        nic = c.get("nic") or {}
        new_ytd = dict(y0)
        changes = {}

        def setv(key, src_key, store, cur):
            if c.get(src_key) not in (None, ""):
                nv = str(_D(c[src_key]))
                if _D(nv) != _D(cur):
                    changes[key] = {"was": str(_D(cur)), "now": nv}
                store[key] = nv
        setv("taxable_pay", "taxable_pay_ytd", new_ytd, y0.get("taxable_pay"))
        setv("tax", "tax_ytd", new_ytd, y0.get("tax"))
        setv("student_loan", "student_loan_ytd", new_ytd, y0.get("student_loan"))
        setv("postgrad_loan", "postgrad_loan_ytd", new_ytd, y0.get("postgrad_loan"))
        setv("pbik_total", "pbik_ytd", new_ytd, y0.get("pbik_total"))
        nb = dict(nb0)
        for k, src in (("at_lel", "at_lel"), ("lel_to_pt", "lel_to_pt"), ("pt_to_uel", "pt_to_uel")):
            if nic.get(src) not in (None, ""):
                if _D(nic[src]) != _D(nb0.get(k)):
                    changes["nic." + k] = {"was": str(_D(nb0.get(k))), "now": str(_D(nic[src]))}
                nb[k] = str(_D(nic[src]))
        for k, src in (("pay", "gross_ytd"), ("ee_nic", "ee_ytd"), ("er_nic", "er_ytd")):
            if nic.get(src) not in (None, ""):
                if _D(nic[src]) != _D(y0.get(k)):
                    changes["nic." + k] = {"was": str(_D(y0.get(k))), "now": str(_D(nic[src]))}
                new_ytd[k] = str(_D(nic[src]))
        letter = (nic.get("letter") or orig.get("ni_letter") or "A").upper()
        if letter != orig.get("ni_letter"):
            changes["ni_letter"] = {"was": orig.get("ni_letter"), "now": letter}
        if not changes:
            raise EYUError("Employee %s: the corrected figures are the same as those already reported" % eid)
        zero = "0.00"
        s = dict(orig, ytd=new_ytd, nic_bands={"at_lel": zero, "lel_to_pt": zero, "pt_to_uel": zero} if orig.get("nic_bands") is not None or nb else None,
                 nic_bands_ytd=nb, ni_letter=letter, total_pay=zero, taxable_pay=zero, tax=zero, ee_nic=zero, er_nic=zero,
                 student_loan=zero, postgrad_loan=zero, pension_ee=zero, pension_ee_gross=zero, pbik_total=zero, pbik={}, pbik_ytd={},
                 pbik_cars=[], class1a_pbik=zero, employee_id=eid)
        slips.append(s)
        diff.append({"employee_id": eid, "name": orig.get("name"), "changes": changes})
    run = {"tax_year": tax_year, "frequency": frequency, "period_no": period_no or max(int(s.get("period") or 1) for s in slips),
           "pay_date": pay_date or max(s.get("pay_date") or "" for s in slips), "payslips": slips,
           "first_period_by_employee": {s["employee_id"]: -1 for s in slips}}
    x = rti.fps_xml(company, run, employees_by_id, test=test, correction={"late_reason": late_reason} if late_reason else None)
    return x, diff
