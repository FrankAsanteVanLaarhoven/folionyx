"""P11D and P11D(b) - PAYE expenses and benefits (EXB) internet submission.

Schemas (HMRC, bundled in data/exb):
  tax year 2025-26 (PeriodEnd 2026-04-05): EXB-2026-v1-0.xsd, namespace http://www.govtalk.gov.uk/taxation/EXB/25-26/1
  tax year 2026-27 (PeriodEnd 2027-04-05): EXB-2027-v1-0.xsd, namespace http://www.govtalk.gov.uk/taxation/EXB/26-27/1
    (HMRC: test service from October 2026, live service from April 2027; P46(Car) removed from this schema)
GovTalk class IR-PAYE-EXB, TargetDetails Organisation "IR", keys TaxOfficeNumber/TaxOfficeReference.
No IRmark: HMRC "Hints and Tips" 1.8, item 27 - IRmark "should not be used" for IR-PAYE-EXB.

Payrolling of benefits: from 6 April 2027 (tax year 2027-28) company cars and fuel, vans and fuel, and medical insurance
must be reported through payroll (FPS) and are NOT reported on P11D / P11D(b) (GOV.UK 'Prepare for mandatory payrolling
of benefits in kind', updated 9 Nov 2026). All other benefits except loans and accommodation follow from 6 April 2028.
Benefits voluntarily payrolled in earlier years (registered with HMRC before the year starts) are also left off.

Class 1A is due on the 1A boxes. Folionyx counts sections A, D, F, G, H, I, J, K, L and the Class 1A part of M, matching the
paper P11D's 1A markers and HMRC's 2025-26 valid P11D sample (where section N expenses are not in TotalBenefit).
"""
import datetime
import os
import re
import xml.etree.ElementTree as ET
from decimal import Decimal, ROUND_DOWN

from . import rti
from .rti import _sub, _finalise, govtalk_envelope, GT_NS

CLASS = "IR-PAYE-EXB"
DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "exb")
SCHEMAS = {2026: ("EXB-2026-v1-0.xsd", "http://www.govtalk.gov.uk/taxation/EXB/25-26/1"),
           2027: ("EXB-2027-v1-0.xsd", "http://www.govtalk.gov.uk/taxation/EXB/26-27/1")}
# Class 1A rate by tax year end, with status and source
CLASS1A = {2026: ("15.00", "CONFIRMED", "HMRC EXB 2025-26 valid samples (NICsRate 15.00); employer NIC 15% from 6 Apr 2025"),
           2027: ("15.00", "CONFIRMED", "HMRC P11D and P11D(b) business rules 2026-27 v1.0, items 112 and 119 (15.00%)"),
           2028: ("15.00", "ANNOUNCED", "Budget 2026 OOTLAR Annex A: employer (secondary) Class 1 rate 15% for 2027-28; "
                                        "Class 1A follows the secondary rate - subject to legislation")}
MANDATORY_PAYROLL_FROM = 2028          # tax year end: 2027-28 onwards
MANDATORY_PAYROLL_SECTIONS = ("F", "G", "I")
CLASS1A_SECTIONS = ("A", "D", "F", "G", "H", "I", "J", "K", "L", "M")
UNVERIFIED = [
    "Section N (expenses payments) is left out of the Class 1A total, following HMRC's 2025-26 valid P11D sample; confirm against "
    "the P11D guide (480) for the client's facts.",
    "NIC rounding follows the business rules example (third decimal 5 or less rounds down); with whole-pound benefits at 15% "
    "no rounding arises.",
    "No EXB schema for 2027-28 is published yet (as at 28 Nov 2026) - those returns are blocked until HMRC publishes it.",
]


class P11DError(ValueError):
    pass


def year_end(tax_year):
    """'2026-27' or 2027 -> 2027 (the year the tax year ends)."""
    if isinstance(tax_year, int):
        return tax_year
    m = re.fullmatch(r"(\d{4})-(\d{2})", str(tax_year))
    if m:
        return int(m.group(1)) + 1
    return int(str(tax_year)[:4])


def class1a_rate(ye):
    if ye not in CLASS1A:
        raise P11DError("No Class 1A rate held for the tax year ending April %d." % ye)
    return CLASS1A[ye]


def nic(total_pence, rate):
    """Class 1A NIC in pence: total x rate%. Business rules: third decimal 5 or less rounds down, 6 or more rounds up."""
    v = Decimal(int(total_pence)) * Decimal(rate) / 100           # pence, with fractional pence
    whole = int(v.to_integral_value(rounding=ROUND_DOWN))
    third = int(((v - whole) * 10).to_integral_value(rounding=ROUND_DOWN))
    return whole + (1 if third >= 6 else 0)


def _m(p):
    p = int(p or 0)
    if p < 0:
        raise P11DError("Amounts on a P11D cannot be negative.")
    return "%d.%02d" % (p // 100, p % 100)


def _amounts(parent, ns, d, pairs):
    for key, tag in pairs:
        _sub(parent, "{%s}%s" % (ns, tag), _m(d.get(key, 0)))


CMC = (("cost", "CostOrAmtForgone"), ("made_good", "MadeGood"), ("cash_equivalent", "CashEquivOrRelevantAmt"))
CMT = (("cost", "CostOrAmtForgone"), ("made_good", "MadeGood"), ("taxable", "TaxablePmtOrRelevantAmt"))


def class1a_total(sections):
    """Sum (pence) of the Class 1A amounts for one employee's sections."""
    t = 0
    for s in CLASS1A_SECTIONS:
        v = sections.get(s)
        if not v:
            continue
        if s in ("A", "H", "L"):
            t += sum(int(x.get("cash_equivalent", 0)) for x in v)
        elif s == "F":
            t += sum(int(c.get("cash_equivalent", 0)) + int(c.get("fuel_cash_equivalent", 0)) for c in v.get("cars", []))
        elif s == "G":
            t += int(v.get("cash_equivalent", 0)) + int(v.get("fuel_cash_equivalent", 0))
        elif s == "J":
            t += int(v.get("excess", 0))
        elif s == "M":
            t += sum(int(x.get("cash_equivalent", 0)) for x in v.get("class1a", []))
        else:
            t += int(v.get("cash_equivalent", 0))
    return t


def _p11d(parent, ns, e):
    sec = e.get("sections") or {}
    p = _sub(parent, "{%s}P11D" % ns)
    emp = _sub(p, "{%s}Employee" % ns)
    if e.get("director"):
        emp.set("DirInd", "yes")
    n = _sub(emp, "{%s}Name" % ns)
    if e.get("title"):
        _sub(n, "{%s}Ttl" % ns, e["title"])
    fores = e.get("forenames") or [e.get("forename")]
    if not fores or not fores[0] or not e.get("surname"):
        raise P11DError("Each P11D needs the employee's forename and surname.")
    for f in fores[:2]:
        _sub(n, "{%s}Fore" % ns, f)
    _sub(n, "{%s}Sur" % ns, e["surname"])
    if e.get("works_no"):
        _sub(emp, "{%s}WksNo" % ns, e["works_no"])
    if e.get("nino"):
        _sub(emp, "{%s}NINO" % ns, e["nino"].replace(" ", "").upper())
    elif not (e.get("birth_date") and e.get("gender")):
        raise P11DError("%s: give the NI number, or date of birth and gender." % e["surname"])
    if e.get("birth_date"):
        _sub(emp, "{%s}BirthDate" % ns, e["birth_date"])
    if e.get("gender"):
        _sub(emp, "{%s}Gender" % ns, e["gender"])
    q = lambda t: "{%s}%s" % (ns, t)
    if sec.get("A"):
        a = _sub(p, q("Transferred"), Type="A")
        for x in sec["A"][:5]:
            ae = _sub(a, q("Asset"))
            _sub(ae, q("Desc"), x.get("desc", "other"))
            if x.get("other"):
                _sub(ae, q("Other"), x["other"])
            _amounts(ae, ns, x, CMC)
    if sec.get("B"):
        b = _sub(p, q("Payments"), Type="B")
        for x in sec["B"].get("payments", [])[:7]:
            pe = _sub(b, q("Payment"))
            _sub(pe, q("Desc"), x.get("desc", "other"))
            if x.get("other"):
                _sub(pe, q("Other"), x["other"])
            _sub(pe, q("CashEquivOrRelevantAmt"), _m(x.get("amount")))
        if sec["B"].get("tax"):
            _sub(b, q("Tax"), _m(sec["B"]["tax"]))
    if sec.get("C"):
        c = _sub(p, q("VouchersOrCCs"), Type="C")
        _amounts(c, ns, sec["C"], (("gross", "GrossOrAmtForgone"), ("made_good", "MadeGood"), ("cash_equivalent", "CashEquivOrRelevantAmt")))
    if sec.get("D"):
        _amounts(_sub(p, q("LivingAccom"), Type="D"), ns, sec["D"], (("cash_equivalent", "CashEquivOrRelevantAmt"),))
    if sec.get("E"):
        _amounts(_sub(p, q("MileageAllow"), Type="E"), ns, sec["E"], (("taxable", "TaxablePmt"),))
    if sec.get("F"):
        f = _sub(p, q("Cars"), Type="F")
        cars = sec["F"].get("cars") or []
        if not cars:
            raise P11DError("Section F needs at least one car.")
        for c in cars:
            ce = _sub(f, q("Car"))
            _sub(ce, q("Make"), c["make"])
            _sub(ce, q("Registered"), c["registered"])
            for k, t in (("avail_from", "AvailFrom"), ("avail_to", "AvailTo"), ("cc", "CC")):
                if c.get(k):
                    _sub(ce, q(t), c[k])
            if c.get("registered") >= "1998-01-01":
                if c.get("fuel") not in ("F", "D", "A"):
                    raise P11DError("%s: fuel type F (Euro 6d diesel), D (other diesel) or A (all other cars) is required." % c["make"])
            if c.get("fuel"):
                _sub(ce, q("Fuel"), c["fuel"])
            if c.get("co2") is not None and c.get("co2") != "":
                _sub(ce, q("CO2"), int(c["co2"]))
                if 1 <= int(c["co2"]) <= 50:
                    if c.get("zero_emission_mileage") in (None, ""):
                        raise P11DError("%s: zero-emission mileage is required for CO2 of 1-50 g/km." % c["make"])
                    _sub(ce, q("ZeroEmissionMileage"), int(c["zero_emission_mileage"]))
            else:
                _sub(ce, q("NoAppCO2Fig"), "yes")
            _amounts(ce, ns, c, (("list_price", "List"), ("accessories", "Accs"), ("capital_contribution", "CapCont"),
                                 ("private_use_payment", "PrivUsePmt")))
            if c.get("fuel_withdrawn"):
                _sub(ce, q("FuelWithdrawn"), c["fuel_withdrawn"])
            _sub(ce, q("CashEquivOrRelevantAmt"), _m(c.get("cash_equivalent")))
            if c.get("fuel_cash_equivalent"):
                _sub(ce, q("FuelCashEquivOrRelevantAmt"), _m(c["fuel_cash_equivalent"]))
        _sub(f, q("TotalCarsOrRelevantAmt"), _m(sum(int(c.get("cash_equivalent", 0)) for c in cars)))
        fuel = sum(int(c.get("fuel_cash_equivalent", 0)) for c in cars)
        if fuel:
            _sub(f, q("TotalFuelOrRelevantAmt"), _m(fuel))
    if sec.get("G"):
        g = _sub(p, q("Vans"), Type="G")
        _sub(g, q("CashEquivOrRelevantAmt"), _m(sec["G"].get("cash_equivalent")))
        if sec["G"].get("fuel_cash_equivalent"):
            _sub(g, q("FuelCashEquivOrRelevantAmt"), _m(sec["G"]["fuel_cash_equivalent"]))
    if sec.get("H"):
        h = _sub(p, q("Loans"), Type="H")
        for x in sec["H"]:
            le = _sub(h, q("Loan"))
            _sub(le, q("Joint"), int(x.get("joint", 1)))
            _amounts(le, ns, x, (("initial", "InitOS"), ("final", "FinalOS"), ("max", "MaxOS"), ("interest_paid", "IntPaid")))
            for k, t in (("date", "Date"), ("discharge", "Discharge")):
                if x.get(k):
                    _sub(le, q(t), x[k])
            _sub(le, q("CashEquivOrRelevantAmt"), _m(x.get("cash_equivalent")))
    if sec.get("I"):
        _amounts(_sub(p, q("Medical"), Type="I"), ns, sec["I"], CMC)
    if sec.get("J"):
        _amounts(_sub(p, q("Relocation"), Type="J"), ns, sec["J"], (("excess", "Excess"),))
    if sec.get("K"):
        _amounts(_sub(p, q("Services"), Type="K"), ns, sec["K"], CMC)
    if sec.get("L"):
        l_ = _sub(p, q("AssetsAvail"), Type="L")
        for x in sec["L"][:7]:
            ae = _sub(l_, q("Asset"))
            _sub(ae, q("Desc"), x.get("desc", "other"))
            if x.get("other"):
                _sub(ae, q("Other"), x["other"])
            _amounts(ae, ns, x, (("annual_value", "AnnValProRata"), ("made_good", "MadeGood"), ("cash_equivalent", "CashEquivOrRelevantAmt")))
    if sec.get("M"):
        m = _sub(p, q("Other"), Type="M")
        for tag, key in (("Class1A", "class1a"), ("NonClass1A", "non_class1a")):
            for x in sec["M"].get(key, [])[:6]:
                xe = _sub(m, q(tag))
                _sub(xe, q("Desc"), x.get("desc", "other"))
                if x.get("other"):
                    _sub(xe, q("Other"), x["other"])
                _amounts(xe, ns, x, CMC)
        if sec["M"].get("tax_paid"):
            _sub(m, q("TaxPaid"), _m(sec["M"]["tax_paid"]))
    if sec.get("N"):
        nn = _sub(p, q("ExpPaid"), Type="N")
        for key, tag in (("travel", "TravAndSub"), ("entertainment", "Ent"), ("home_phone", "HomeTel"),
                         ("non_qualifying_relocation", "NonQualRel"), ("other", "Other")):
            x = sec["N"].get(key)
            if not x:
                continue
            xe = _sub(nn, q(tag))
            if tag == "Ent":
                xe.set("TradingOrgInd", "yes" if sec["N"].get("trading_organisation") else "no")
            if tag == "Other":
                _sub(xe, q("Desc"), x.get("desc", "other"))
            _amounts(xe, ns, x, CMT)
    return p


def exb_xml(employer, tax_year, employees, payrolled=None, adjustments=None, test=True):
    """P11D(b) with any P11Ds.
    employer: {name, paye_ref '123/AB45678'}
    employees: [{title, forename, surname, nino | birth_date+gender, works_no, director, sections: {...}, payrolling_exception}]
    payrolled: sections the employer payrolls (registered with HMRC before the year) - left off the P11D and P11D(b).
    adjustments: optional P11D(b) adjustments {amount_due: (description, pence), amount_not_due: (description, pence)}.
    Returns (xml, summary)."""
    ye = year_end(tax_year)
    if ye not in SCHEMAS:
        raise P11DError("No HMRC EXB schema is bundled for the tax year ending 5 April %d (published: %s)."
                        % (ye, ", ".join("%d-%02d" % (y - 1, y % 100) for y in sorted(SCHEMAS))))
    xsd, ns = SCHEMAS[ye]
    rate, rate_status, rate_src = class1a_rate(ye)
    payrolled = set(payrolled or ())
    if ye >= MANDATORY_PAYROLL_FROM:
        payrolled |= set(MANDATORY_PAYROLL_SECTIONS)
    notes, kept, total = [], [], 0
    for e in employees or []:
        sec = dict(e.get("sections") or {})
        for s in sorted(payrolled):
            if s in sec:
                if ye >= MANDATORY_PAYROLL_FROM and s in MANDATORY_PAYROLL_SECTIONS and e.get("payrolling_exception"):
                    continue   # exception agreed with HMRC (e.g. globally mobile employee)
                sec.pop(s)
                notes.append("%s: section %s is payrolled - reported on the FPS, not the P11D." % (e.get("surname"), s))
        if not any(sec.values()):
            notes.append("%s: nothing left to report on a P11D." % e.get("surname"))
            continue
        e = dict(e, sections=sec)
        kept.append(e)
        total += class1a_total(sec)
    office, ref = rti._split_ref(employer.get("paye_ref"))
    keys = [("TaxOfficeNumber", office), ("TaxOfficeReference", ref)]
    due = nic(total, rate)
    summary = {"tax_year": "%d-%02d" % (ye - 1, ye % 100), "schema": xsd, "class1a_rate": rate, "class1a_rate_status": rate_status,
               "class1a_rate_source": rate_src, "total_benefit": total, "nic_payable": due, "p11d_count": len(kept),
               "notes": notes, "payment_due": "%d-07-22" % ye, "filing_due": "%d-07-06" % ye}

    def build(env):
        x = _sub(env, "{%s}ExpensesAndBenefits" % ns)
        _sub(_sub(x, "{%s}Employer" % ns), "{%s}Name" % ns, employer["name"][:50])
        _sub(_sub(x, "{%s}Declarations" % ns), "{%s}P11Dincluded" % ns, "are due" if kept else "are not due")
        b = _sub(x, "{%s}P11Db" % ns)
        c = _sub(b, "{%s}Class1AcontributionsDue" % ns, NICsRate=rate)
        tb = _sub(c, "{%s}TotalBenefit" % ns, _m(total))
        if adjustments:
            tb.set("AdjustmentRequired", "yes")
            ad = _sub(c, "{%s}Adjustments" % ns)
            _sub(ad, "{%s}TotalBenefit" % ns, _m(total))
            d_desc, d_amt = adjustments.get("amount_due") or ("None", 0)
            n_desc, n_amt = adjustments.get("amount_not_due") or ("None", 0)
            if not (int(d_amt) or int(n_amt)):
                raise P11DError("An adjustment needs an amount due or an amount not due greater than 0.")
            e1 = _sub(ad, "{%s}AmountDue" % ns); _sub(e1, "{%s}Description" % ns, d_desc[:35]); _sub(e1, "{%s}Adjustment" % ns, _m(d_amt))
            e2 = _sub(ad, "{%s}AmountNotDue" % ns); _sub(e2, "{%s}Description" % ns, n_desc[:35]); _sub(e2, "{%s}Adjustment" % ns, _m(n_amt))
            adj_total = total + int(d_amt) - int(n_amt)
            if adj_total < 0:
                raise P11DError("Adjusted total benefit cannot be negative.")
            _sub(ad, "{%s}Total" % ns, _m(adj_total))
            _sub(ad, "{%s}Payable" % ns, _m(nic(adj_total, rate)))
            summary.update(adjusted_total=adj_total, nic_payable=nic(adj_total, rate))
        else:
            _sub(c, "{%s}NICpayable" % ns, _m(due))
        _sub(x, "{%s}P11DrecordCount" % ns, len(kept))
        if ye == 2026:
            _sub(x, "{%s}P46CarRecordCount" % ns, 0)
        for e in kept:
            _p11d(x, ns, e)
    root, env = govtalk_envelope(CLASS, keys, ns, build, test=test, period_end="%d-04-05" % ye, sender="Employer",
                                 organisation="IR", irmark=False)
    return _finalise(root, env, ns), summary


_SCHEMA = {}


def validate(xml_text):
    errors, notes = [], []
    try:
        root = ET.fromstring(xml_text.encode("utf-8"))
    except ET.ParseError as e:
        return {"ok": False, "errors": ["Not well-formed: %s" % e], "notes": notes}
    if root.findtext("{%s}Header/{%s}MessageDetails/{%s}Class" % (GT_NS, GT_NS, GT_NS)) != CLASS:
        return {"ok": False, "errors": ["Class must be %s" % CLASS], "notes": notes}
    body = root.find("{%s}Body" % GT_NS)
    env = body[0] if body is not None and len(body) else None
    ns = env.tag[1:].split("}")[0] if env is not None else ""
    match = [(y, x) for y, (x, n) in SCHEMAS.items() if n == ns]
    if not match:
        return {"ok": False, "errors": ["Unknown EXB namespace %s" % ns], "notes": notes}
    ye, xsd = match[0]
    gk = [(k.get("Type"), k.text) for k in root.findall("{%s}GovTalkDetails/{%s}Keys/{%s}Key" % (GT_NS, GT_NS, GT_NS))]
    ik = [(k.get("Type"), k.text) for k in env.findall("{%s}IRheader/{%s}Keys/{%s}Key" % (ns, ns, ns))]
    if gk != ik:
        errors.append("GovTalkDetails keys do not match IRheader keys")
    if env.find("{%s}IRheader/{%s}IRmark" % (ns, ns)) is not None:
        errors.append("IRmark must not be used for IR-PAYE-EXB (HMRC Hints and Tips 1.8)")
    if env.findtext("{%s}IRheader/{%s}PeriodEnd" % (ns, ns)) != "%d-04-05" % ye:
        errors.append("PeriodEnd must be %d-04-05 for this schema" % ye)
    x = env.find("{%s}ExpensesAndBenefits" % ns)
    if x is not None:
        cnt = int(x.findtext("{%s}P11DrecordCount" % ns) or 0)
        if cnt != len(x.findall("{%s}P11D" % ns)):
            errors.append("P11DrecordCount must equal the number of P11Ds")
        c = x.find("{%s}P11Db/{%s}Class1AcontributionsDue" % (ns, ns))
        if c is not None:
            rate = c.get("NICsRate")
            tb = int(Decimal(c.findtext("{%s}TotalBenefit" % ns)) * 100)
            payable = c.findtext("{%s}NICpayable" % ns)
            if payable is not None and rate and int(Decimal(payable) * 100) != nic(tb, rate):
                errors.append("NICpayable must equal TotalBenefit x %s%%" % rate)
    try:
        from lxml import etree as LX
        if xsd not in _SCHEMA:
            _SCHEMA[xsd] = LX.XMLSchema(LX.parse(os.path.join(DATA, xsd)))
        sch = _SCHEMA[xsd]
        if not sch.validate(LX.fromstring(ET.tostring(env))):
            errors += ["XSD: %s" % e.message for e in sch.error_log][:20]
        else:
            notes.append("IRenvelope validates against %s" % xsd)
    except ImportError:
        notes.append("Install lxml to validate against the EXB XSD.")
    return {"ok": not errors, "errors": errors, "notes": notes}


def submit(xml_text, transport=None):
    """Called ONLY by the server after approvals.require_approved(). PAYE Government Gateway credentials from the environment."""
    return rti.submit(xml_text, transport)
